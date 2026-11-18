"""Cadastro, preservação do histórico e manutenção local isolados por assistência."""
from datetime import date, timedelta

import pytest
from test_completion_routes import env as env
from test_completion_routes import post

from app.extensions import db
from app.models import Cliente, Equipamento, EventoLog, OrdemServico, Organization, Usuario
from app.services.equipment import (
    complete_maintenance,
    equipment_for_order,
    link_order,
    maintenance_due,
    positive_integer,
    save_equipment,
)


def create_equipment(app, **overrides):
    with app.app_context():
        item = save_equipment(1, dict(cliente_id=1, tipo_aparelho="Notebook", marca="Marca",
            modelo="Modelo", numero_serie="FICTICIO-123", **overrides))
        db.session.commit()
        return item.id


@pytest.mark.parametrize("value", [None, True, False, 1.5, [], {}, "-1", "0", "1.0", "١", "2147483648", "x", ""])
def test_integer_identifiers_reject_malformed_and_out_of_range_values(value):
    with pytest.raises(ValueError):
        positive_integer(value)


def test_integer_identifiers_preserve_boundaries():
    assert positive_integer(" 001 ") == 1
    assert positive_integer(2147483647) == 2147483647


def test_equipment_crud_local_alert_and_new_order_preserve_entry_snapshot(env):
    app, client, order_id = env
    response = post(client, "/equipamentos/novo", dict(cliente_id=1, tipo_aparelho="Notebook",
        marca="Original", modelo="Modelo", numero_serie="SERIE-FICTICIA",
        intervalo_manutencao_dias="30", proxima_manutencao=date.today().isoformat()))
    assert response.status_code == 302
    with app.app_context():
        equipment_id = Equipamento.query.one().id
        assert maintenance_due(1).count() == 1
    assert client.get("/equipamentos/novo?cliente_id=1").status_code == 200
    assert client.get("/equipamentos").status_code == 200
    assert client.get(f"/equipamentos/{equipment_id}").status_code == 200
    assert "manutenção preventiva prevista" in client.get("/app").get_data(as_text=True)
    assert client.get(f"/equipamentos/{equipment_id}/nova-os").status_code == 200
    assert post(client, f"/equipamentos/{equipment_id}/vincular-os", {"os_id": order_id}).status_code == 302
    assert post(client, f"/equipamentos/{equipment_id}/vincular-os", {"os_id": order_id}).status_code == 302
    assert client.get(f"/equipamentos/{equipment_id}/editar").status_code == 200
    assert post(client, f"/equipamentos/{equipment_id}/editar", {"tipo_aparelho": "Notebook", "marca": "Atualizada"}).status_code == 302
    with app.app_context():
        assert db.session.get(OrdemServico, order_id).marca == "Marca"
        assert db.session.get(OrdemServico, order_id).equipamento_id == equipment_id
        assert Equipamento.query.one().marca == "Atualizada"
        assert EventoLog.query.filter(EventoLog.operacao.like("Vínculo%" )).count() == 1
        serialized = " ".join(item.operacao + item.descricao for item in EventoLog.query.all())
        assert "SERIE-FICTICIA" not in serialized
    created = post(client, "/os/adicionar", {"cliente_id": 1, "tipo_aparelho": "Notebook",
        "equipamento_id": equipment_id, "marca": "Nova entrada", "valor_servico": 50})
    assert created.status_code == 302
    with app.app_context():
        orders = OrdemServico.query.order_by(OrdemServico.id).all()
        assert len(orders) == 2
        assert orders[1].equipamento_id == equipment_id
        assert orders[1].marca == "Nova entrada"
    assert post(client, f"/equipamentos/{equipment_id}/desativar").status_code == 302
    assert client.get(f"/equipamentos/{equipment_id}/nova-os").status_code == 400
    assert post(client, "/os/adicionar", {"cliente_id": 1, "tipo_aparelho": "Notebook",
        "equipamento_id": equipment_id}).status_code == 400
    assert post(client, f"/equipamentos/{equipment_id}/ativar").status_code == 302
    assert client.get(f"/equipamentos/{equipment_id}/nova-os").status_code == 200


@pytest.mark.parametrize("data", [{}, {"cliente_id": 1}, {"cliente_id": 999, "tipo_aparelho": "Notebook"},
    {"cliente_id": 1, "tipo_aparelho": "Notebook", "intervalo_manutencao_dias": "3651"},
    {"cliente_id": 1, "tipo_aparelho": "Notebook", "proxima_manutencao": "invalid"},
    {"cliente_id": 1, "tipo_aparelho": "Notebook", "proxima_manutencao": "9999-12-31", "intervalo_manutencao_dias": "30"}])
def test_invalid_equipment_form_does_not_create_or_audit(env, data):
    app, client, _ = env
    assert post(client, "/equipamentos/novo", data).status_code == 400
    with app.app_context():
        assert Equipamento.query.count() == EventoLog.query.count() == 0


def test_equipment_queries_filters_and_cross_tenant_guards(env):
    app, client, order_id = env
    equipment_id = create_equipment(app)
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="equipment-other"))
        db.session.flush()
        customer = Cliente(organization_id=2, nome="Outra pessoa")
        db.session.add(customer)
        db.session.flush()
        foreign = Equipamento(organization_id=2, cliente_id=customer.id, tipo_aparelho="Segredo",
            proxima_manutencao=date.today())
        db.session.add(foreign)
        db.session.commit()
        foreign_id = foreign.id
        assert maintenance_due(1).count() == 0
        assert maintenance_due(2).count() == 1
        with pytest.raises(ValueError):
            equipment_for_order(1, 1, foreign_id)
    for path in [f"/equipamentos/{foreign_id}", f"/equipamentos/{foreign_id}/editar", f"/equipamentos/{foreign_id}/nova-os"]:
        assert client.get(path).status_code == 404
    for path in [f"/equipamentos/{foreign_id}/desativar", f"/equipamentos/{foreign_id}/vincular-os"]:
        assert post(client, path, {"os_id": order_id}).status_code == 404
    assert "Segredo" not in client.get("/equipamentos").get_data(as_text=True)
    assert "FICTICIO-123" in client.get("/equipamentos?q=FICTICIO&cliente_id=1").get_data(as_text=True)
    assert "FICTICIO-123" not in client.get("/equipamentos?q=%25").get_data(as_text=True)
    assert client.get("/equipamentos?cliente_id=x").status_code == 400
    assert client.get("/equipamentos?page=999").status_code == 200
    assert post(client, "/os/adicionar", {"cliente_id": 1, "tipo_aparelho": "Notebook", "equipamento_id": foreign_id}).status_code == 400
    assert post(client, f"/equipamentos/{equipment_id}/editar", {"tipo_aparelho": ""}).status_code == 400
    assert post(client, f"/equipamentos/{equipment_id}/inexistente").status_code == 400


def test_inactive_customers_and_wrong_order_links_are_refused(env):
    app, client, order_id = env
    first_id = create_equipment(app)
    second_id = create_equipment(app)
    with app.app_context():
        first = db.session.get(Equipamento, first_id)
        second = db.session.get(Equipamento, second_id)
        assert equipment_for_order(1, 1, first_id).id == first_id
        link_order(first, order_id)
        with pytest.raises(ValueError, match="outro equipamento"):
            link_order(second, order_id)
        with pytest.raises(ValueError, match="não encontrada"):
            link_order(first, 999999)
        customer = db.session.get(Cliente, 1)
        customer.ativo = False
        db.session.commit()
        assert maintenance_due(1).count() == 0
        with pytest.raises(ValueError, match="Cliente ativo"):
            save_equipment(1, {"cliente_id": 1, "tipo_aparelho": "Notebook"})
        # Edição preserva o cliente do cadastro; não cria novo vínculo com cliente inativo.
        save_equipment(1, {"tipo_aparelho": "Desktop"}, first)
        with pytest.raises(ValueError):
            link_order(first, order_id)
        db.session.commit()
    assert client.get(f"/equipamentos/{first_id}/nova-os").status_code == 400
    assert post(client, f"/equipamentos/{first_id}/vincular-os", {"os_id": 999}).status_code == 302


def test_maintenance_completes_once_and_uses_completion_day_for_next_cycle(env):
    app, client, _ = env
    equipment_id = create_equipment(app, intervalo_manutencao_dias=30,
        proxima_manutencao=(date.today() - timedelta(days=10)).isoformat())
    assert post(client, f"/equipamentos/{equipment_id}/manutencao").status_code == 302
    with app.app_context():
        item = db.session.get(Equipamento, equipment_id)
        assert item.ultima_manutencao == date.today()
        assert item.proxima_manutencao == date.today() + timedelta(days=30)
        assert maintenance_due(1).count() == 0
        with pytest.raises(ValueError):
            complete_maintenance(item)
    assert post(client, f"/equipamentos/{equipment_id}/manutencao").status_code == 302
    with app.app_context():
        assert EventoLog.query.filter(EventoLog.operacao.like("Manutenção concluída%" )).count() == 1
        item = db.session.get(Equipamento, equipment_id)
        item.proxima_manutencao = date.today()
        item.intervalo_manutencao_dias = None
        db.session.commit()
        complete_maintenance(item)
        db.session.commit()
        assert item.proxima_manutencao is None
        with pytest.raises(ValueError):
            complete_maintenance(item)
        item.proxima_manutencao = date.today()
        item.intervalo_manutencao_dias = 30
        db.session.commit()
        with pytest.raises(ValueError, match="intervalo suportado"):
            complete_maintenance(item, date.max)


@pytest.mark.parametrize("role,can_write", [("admin", True), ("operacional", True), ("cadastro", True),
    ("consulta", False), ("financeiro", False)])
def test_equipment_read_and_write_permissions_and_csrf(env, role, can_write):
    app, client, _ = env
    equipment_id = create_equipment(app)
    with app.app_context():
        db.session.get(Usuario, 1).nivel = role
        db.session.commit()
    with client.session_transaction() as state:
        state["nivel"] = state["perfil"] = role
    assert client.get("/equipamentos").status_code == 200
    assert client.get(f"/equipamentos/{equipment_id}").status_code == 200
    assert client.get("/equipamentos/novo").status_code == (200 if can_write else 403)
    assert post(client, f"/equipamentos/{equipment_id}/editar", {"tipo_aparelho": "Notebook"}).status_code == (302 if can_write else 403)
    assert client.post(f"/equipamentos/{equipment_id}/desativar").status_code == 400


def test_concurrent_link_or_maintenance_change_is_not_overwritten(env, monkeypatch):
    from flask_sqlalchemy.query import Query

    app, _, order_id = env
    equipment_id = create_equipment(app, proxima_manutencao=date.today().isoformat())
    with app.app_context():
        item = db.session.get(Equipamento, equipment_id)
        monkeypatch.setattr(Query, "update", lambda *args, **kwargs: 0)
        with pytest.raises(ValueError, match="outra operação"):
            link_order(item, order_id)
        with pytest.raises(ValueError, match="já foi alterada"):
            complete_maintenance(item)
        assert db.session.get(OrdemServico, order_id).equipamento_id is None
        assert item.ultima_manutencao is None
        assert EventoLog.query.count() == 1


def test_equipment_migration_refuses_loss_of_real_records(env):
    import importlib

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    app, _, _ = env
    create_equipment(app)
    migration = importlib.import_module("migrations.versions.20261114_0060_equipment_maintenance")
    with app.app_context(), db.engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            with pytest.raises(RuntimeError, match="Downgrade recusado"):
                migration.downgrade()
        assert connection.execute(db.text("SELECT COUNT(*) FROM equipamentos")).scalar() == 1


def test_equipment_writes_obey_read_only_subscription(env, monkeypatch):
    from app.routes import equipment as routes

    app, client, order_id = env
    equipment_id = create_equipment(app)
    def denied(*args):
        raise PermissionError("Assinatura em modo de leitura")
    monkeypatch.setattr(routes, "assert_write_allowed", denied)
    assert post(client, "/equipamentos/novo", {"cliente_id": 1, "tipo_aparelho": "TV"}).status_code == 400
    assert post(client, f"/equipamentos/{equipment_id}/editar", {"tipo_aparelho": "TV"}).status_code == 400
    assert post(client, f"/equipamentos/{equipment_id}/desativar").status_code == 302
    assert post(client, f"/equipamentos/{equipment_id}/vincular-os", {"os_id": order_id}).status_code == 302
    with app.app_context():
        assert Equipamento.query.one().tipo_aparelho == "Notebook"
        assert Equipamento.query.one().ativo is True
        assert db.session.get(OrdemServico, order_id).equipamento_id is None


def test_subject_export_includes_equipment_and_maintenance_without_foreign_records(env):
    import json
    import zipfile

    from app.services.privacy import export_subject_data

    app, _, order_id = env
    equipment_id = create_equipment(app, proxima_manutencao=date.today().isoformat())
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="equipment-export"))
        db.session.flush()
        db.session.add(Equipamento(organization_id=2, cliente_id=1, tipo_aparelho="Segredo"))
        item = db.session.get(Equipamento, equipment_id)
        link_order(item, order_id)
        db.session.commit()
        output = export_subject_data(db.session.get(Cliente, 1), db.session.get(Usuario, 1))
        with zipfile.ZipFile(output) as archive:
            payload = json.loads(archive.read("dados.json"))
        assert len(payload["equipamentos"]) == 1
        assert payload["equipamentos"][0]["id"] == equipment_id
        assert payload["equipamentos"][0]["proxima_manutencao"] == date.today().isoformat()
        assert payload["ordens_servico"][0]["equipamento_id"] == equipment_id
        assert "Segredo" not in json.dumps(payload)


def test_equipment_participates_in_central_tenant_scope(env):
    from flask import g

    app, _, _ = env
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="equipment-central-scope"))
        db.session.flush()
        foreign = Equipamento(organization_id=2, cliente_id=1, tipo_aparelho="Outro")
        db.session.add(foreign)
        db.session.commit()
        foreign_id = foreign.id
    with app.test_request_context("/equipamentos"):
        g.organization_id = 1
        item = Equipamento(cliente_id=1, tipo_aparelho="Notebook")
        db.session.add(item)
        db.session.flush()
        assert item.organization_id == 1
        assert Equipamento.query.count() == 1
        db.session.rollback()
        foreign = Equipamento.query.execution_options(include_all_tenants=True).filter_by(id=foreign_id).one()
        foreign.modelo = "Alteração proibida"
        with pytest.raises(ValueError, match="Operacao entre tenants bloqueada"):
            db.session.flush()
        db.session.rollback()


def test_newly_inserted_equipment_refreshes_last_maintenance_in_same_transaction(env):
    app, _, _ = env
    with app.app_context():
        item = save_equipment(1, {"cliente_id": 1, "tipo_aparelho": "Notebook",
            "proxima_manutencao": date.today().isoformat(), "intervalo_manutencao_dias": "30"})
        complete_maintenance(item)
        assert item.ultima_manutencao == date.today()
        assert item.proxima_manutencao == date.today() + timedelta(days=30)


@pytest.mark.parametrize("value", [False, True, 0, -1, [], {}, 1.5, "x", "999999"])
def test_order_api_refuses_invalid_equipment_before_creating_order(env, value):
    app, client, _ = env
    response = post(client, "/api/os", json={"cliente_id": 1, "tipo_aparelho": "Notebook", "equipamento_id": value})
    assert response.status_code == 400
    with app.app_context():
        assert OrdemServico.query.count() == 1


def test_order_api_and_warranty_returns_keep_equipment_identity(env):
    from datetime import datetime

    app, client, order_id = env
    equipment_id = create_equipment(app)
    another_id = create_equipment(app)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        link_order(db.session.get(Equipamento, equipment_id), order_id)
        order.status = "entregue"
        order.data_saida = datetime.now()
        db.session.commit()
    result = post(client, "/api/os", json={"cliente_id": 1, "tipo_aparelho": "Notebook", "equipamento_id": equipment_id})
    assert result.status_code == 201
    assert result.json["equipamento_id"] == equipment_id
    for extra in [{}, {"equipamento_id": equipment_id}]:
        result = post(client, "/api/os", json={"cliente_id": 1, "warranty_return_of_id": order_id, **extra})
        assert result.status_code == 201
        assert result.json["equipamento_id"] == equipment_id
    assert post(client, "/api/os", json={"cliente_id": 1, "warranty_return_of_id": order_id,
        "equipamento_id": another_id}).status_code == 400
    result = post(client, f"/os/{order_id}/retorno-garantia")
    assert result.status_code == 302
    with app.app_context():
        returns = OrdemServico.query.filter_by(warranty_return_of_id=order_id).all()
        assert len(returns) == 3
        assert all(item.equipamento_id == equipment_id for item in returns)
