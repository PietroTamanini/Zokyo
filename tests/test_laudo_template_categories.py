"""Modelos por equipamento/serviço mantêm política fotográfica e isolamento."""
import importlib
import json
import zipfile

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from test_completion_routes import env as env
from test_completion_routes import post

from app.extensions import db
from app.models import Cliente, EventoLog, LaudoFoto, LaudoTecnico, LaudoTemplate, OrdemServico, Organization, Usuario
from app.models.laudo import LAUDO_FOTOS_OBRIGATORIAS
from app.services.laudos import (
    atualizar_laudo,
    criar_rascunho,
    duplicar_laudo,
    finalizar_laudo,
    fotos_obrigatorias,
    fotos_obrigatorias_pendentes,
    normalizar_categoria,
)
from app.services.privacy import export_subject_data


def template(name, **overrides):
    values = dict(organization_id=1, nome=name, tipo_laudo="diagnostico", versao=1,
        titulo="Modelo fictício", fotos_obrigatorias=["etiqueta"], criado_por_id=1)
    values.update(overrides)
    item = LaudoTemplate(**values)
    db.session.add(item)
    db.session.flush()
    return item


def test_automatic_selection_prefers_matching_equipment_then_service_then_version(env):
    app, _, order_id = env
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="report-category-other"))
        db.session.flush()
        generic = template("Genérico", versao=99)
        equipment = template("Notebook", categoria_equipamento="notebook", versao=2)
        service = template("Limpeza geral", categoria_servico="limpeza", versao=10)
        template("Notebook limpeza v1", categoria_equipamento="notebook", categoria_servico="limpeza")
        both = template("Notebook limpeza v2", categoria_equipamento="notebook", categoria_servico="limpeza", versao=2)
        template("Outra categoria", categoria_equipamento="smartphone", versao=200)
        template("Outro serviço", categoria_servico="reparo", versao=300)
        template("Inativo", categoria_equipamento="notebook", categoria_servico="limpeza", ativo=False, versao=999)
        template("Outra empresa", organization_id=2, categoria_equipamento="notebook", categoria_servico="limpeza", versao=999)
        user = db.session.get(Usuario, 1)
        assert criar_rascunho(order_id, user, categoria_servico="  LIMPEZA ").template_id == both.id
        assert criar_rascunho(order_id, user).template_id == equipment.id
        order = db.session.get(OrdemServico, order_id)
        order.tipo_aparelho = "TV"
        assert criar_rascunho(order_id, user, categoria_servico="limpeza").template_id == service.id
        assert criar_rascunho(order_id, user).template_id == generic.id
        assert criar_rascunho(order_id, user, tipo="entrada").template_id is None


def test_explicit_template_checks_type_equipment_service_and_tenant(env):
    app, _, order_id = env
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="explicit-report-other"))
        db.session.flush()
        good = template("Limpeza", categoria_equipamento="notebook", categoria_servico="limpeza")
        wrong_equipment = template("TV", categoria_equipamento="tv")
        wrong_type = template("Entrada", tipo_laudo="entrada")
        foreign = template("Outro tenant", organization_id=2)
        inactive = template("Inativo", ativo=False)
        user = db.session.get(Usuario, 1)
        report = criar_rascunho(order_id, user, template_id=good.id)
        assert report.categoria_servico == "limpeza"
        for identifier, service in [(wrong_equipment.id, None), (wrong_type.id, None), (good.id, "reparo"),
            (foreign.id, None), (inactive.id, None)]:
            with pytest.raises(ValueError):
                criar_rascunho(order_id, user, template_id=identifier, categoria_servico=service)
        assert LaudoTecnico.query.count() == 1
        atualizar_laudo(report, {"tipo": "diagnostico"}, user)
        with pytest.raises(ValueError, match="trocar o tipo"):
            atualizar_laudo(report, {"tipo": "entrega"}, user)
        assert report.tipo == "diagnostico"
        assert duplicar_laudo(report, user).categoria_servico == "limpeza"
        assert duplicar_laudo(report, user, revisao=True).categoria_servico == "limpeza"


def test_selected_photo_policy_blocks_finalization_and_is_frozen_in_snapshot(env, tmp_path):
    app, client, order_id = env
    app.config["REPORTS_UPLOAD_FOLDER"] = str(tmp_path / "reports")
    with app.app_context():
        profile = template("Notebook limpeza", categoria_equipamento="notebook", categoria_servico="limpeza")
        user = db.session.get(Usuario, 1)
        report = criar_rascunho(order_id, user, categoria_servico="limpeza")
        atualizar_laudo(report, dict(inspecao_visual="Íntegro", testes_realizados="Teste fictício",
            diagnostico_tecnico="Diagnóstico fictício", conclusao_tecnica="Conclusão fictícia", estado_final="Testado"), user)
        assert fotos_obrigatorias(report) == fotos_obrigatorias_pendentes(report) == ["etiqueta"]
        with pytest.raises(ValueError, match="Fotos obrigatorias"):
            finalizar_laudo(report, user)
        assert report.status == "draft" and report.pdf_path is None
        report_id = report.id
        db.session.commit()
    response = client.get(f"/laudos/{report_id}/editar")
    assert response.status_code == 200
    assert "Fotografias obrigatórias para este modelo: 1. Pendentes: 1" in response.get_data(as_text=True)
    with app.app_context():
        report = db.session.get(LaudoTecnico, report_id)
        db.session.add(LaudoFoto(organization_id=1, laudo_id=report.id, tipo="etiqueta",
            nome_original="fictitious.jpg", storage_key="fictitious/label.jpg", mime_type="image/jpeg",
            largura=100, altura=100, tamanho_bytes=1, sha256="0" * 64, usuario_id=1))
        db.session.flush()
        finalizar_laudo(report, db.session.get(Usuario, 1))
        db.session.commit()
        assert report.template_snapshot["categoria_equipamento"] == "notebook"
        assert report.template_snapshot["categoria_servico"] == "limpeza"
        assert report.template_snapshot["categoria_servico_selecionada"] == "limpeza"
        assert fotos_obrigatorias_pendentes(report) == []
        profile = db.session.get(LaudoTemplate, report.template_id)
        profile.categoria_servico, profile.fotos_obrigatorias = "reparo", ["frontal"]
        db.session.commit()
        assert report.template_snapshot["categoria_servico"] == "limpeza"
        assert fotos_obrigatorias(report) == ["etiqueta"]
        exported = export_subject_data(db.session.get(Cliente, 1), db.session.get(Usuario, 1))
        with zipfile.ZipFile(exported) as archive:
            payload = json.loads(archive.read("dados.json"))
        assert payload["laudos"][0]["categoria_servico"] == "limpeza"


def test_legacy_empty_photo_policy_keeps_five_required_categories(env):
    app, _, order_id = env
    with app.app_context():
        profile = template("Legado vazio", fotos_obrigatorias=[])
        report = criar_rascunho(order_id, db.session.get(Usuario, 1), template_id=profile.id)
        assert fotos_obrigatorias(report) == list(LAUDO_FOTOS_OBRIGATORIAS)
        assert fotos_obrigatorias_pendentes(report) == list(LAUDO_FOTOS_OBRIGATORIAS)
    assert normalizar_categoria(None) == ""
    assert normalizar_categoria("  NOTEBOOK   GAMER ") == "notebook gamer"
    assert len(normalizar_categoria("ß" * 100)) == 100


def test_admin_versions_categories_and_rejects_ambiguous_photo_policy(env):
    app, client, order_id = env
    payload = dict(nome="Nome administrativo privado", tipo_laudo="diagnostico", titulo="Relatório",
        categoria_equipamento=" NOTEBOOK ", categoria_servico=" LIMPEZA ", fotos_obrigatorias="etiqueta")
    for _ in range(2):
        assert post(client, "/laudos/templates", payload).status_code == 302
    assert client.get("/laudos/templates").status_code == 200
    assert client.get(f"/laudos/novo?os_id={order_id}").status_code == 200
    assert post(client, "/laudos/novo", dict(os_id=order_id, tipo="diagnostico", categoria_servico="Limpeza")).status_code == 302
    with app.app_context():
        profiles = LaudoTemplate.query.order_by(LaudoTemplate.versao).all()
        assert [item.versao for item in profiles] == [1, 2]
        assert all(item.categoria_equipamento == "notebook" and item.categoria_servico == "limpeza" for item in profiles)
        assert LaudoTecnico.query.one().template_id == profiles[1].id
        latest_id = profiles[1].id
    assert post(client, f"/laudos/templates/{latest_id}/toggle").status_code == 302
    for photos in [[], ["frontal", "invalid"]]:
        bad = dict(payload)
        bad["fotos_obrigatorias"] = photos
        assert post(client, "/laudos/templates", bad).status_code == 302
    with app.app_context():
        assert LaudoTemplate.query.count() == 2
        assert EventoLog.query.filter(EventoLog.operacao.like("Modelo de laudo%" )).count() == 3
        assert all("Nome administrativo" not in item.operacao for item in EventoLog.query.all())


def test_category_migration_preserves_legacy_data_and_blocks_lossy_downgrade(monkeypatch):
    migration = importlib.import_module("migrations.versions.20261114_0061_report_template_categories")
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(sa.text("CREATE TABLE laudo_templates (id INTEGER PRIMARY KEY, titulo TEXT, fotos_obrigatorias JSON)"))
        connection.execute(sa.text("CREATE TABLE laudos_tecnicos (id INTEGER PRIMARY KEY, template_snapshot JSON)"))
        connection.execute(sa.text("INSERT INTO laudo_templates VALUES (1, 'Legado', '[]')"))
        connection.execute(sa.text('INSERT INTO laudos_tecnicos VALUES (1, :snapshot)'), {"snapshot": '{"titulo":"Imutável"}'})
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(connection)))
        migration.upgrade()
        assert connection.execute(sa.text("SELECT categoria_servico FROM laudos_tecnicos")).scalar() is None
        assert connection.execute(sa.text("SELECT fotos_obrigatorias FROM laudo_templates")).scalar() == "[]"
        connection.execute(sa.text("UPDATE laudo_templates SET categoria_equipamento='notebook'"))
        with pytest.raises(RuntimeError, match="Downgrade recusado"):
            migration.downgrade()
        connection.execute(sa.text("UPDATE laudo_templates SET categoria_equipamento=NULL"))
        connection.execute(sa.text("UPDATE laudos_tecnicos SET categoria_servico='limpeza'"))
        with pytest.raises(RuntimeError, match="Downgrade recusado"):
            migration.downgrade()
        connection.execute(sa.text("UPDATE laudos_tecnicos SET categoria_servico=NULL"))
        migration.downgrade()
        assert "categoria_servico" not in {c["name"] for c in sa.inspect(connection).get_columns("laudos_tecnicos")}
        assert connection.execute(sa.text("SELECT template_snapshot FROM laudos_tecnicos")).scalar() == '{"titulo":"Imutável"}'
    engine.dispose()


def test_equipment_changed_after_draft_cannot_finalize_incompatible_report(env):
    app, _, order_id = env
    with app.app_context():
        template("Notebook", categoria_equipamento="notebook")
        report = criar_rascunho(order_id, db.session.get(Usuario, 1))
        db.session.get(OrdemServico, order_id).tipo_aparelho = "Smartphone"
        with pytest.raises(ValueError, match="modelo mudou"):
            finalizar_laudo(report, db.session.get(Usuario, 1))
        assert report.status == "draft" and report.numero is None and report.pdf_path is None
