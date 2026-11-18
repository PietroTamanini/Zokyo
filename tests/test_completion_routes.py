"""Contratos de limites e preservação nos caminhos operacionais restantes."""
import inspect
from types import SimpleNamespace

import pytest
from flask import session, url_for
from sqlalchemy.dialects import mysql
from test_pages_smoke import _make_pages_client
from werkzeug.exceptions import Forbidden

from app.extensions import db
from app.models import DefeitoPadrao, EventoLog, OrdemServico, OSFoto, Peca, Transacao
from app.routes import os as os_routes
from app.routes import pages


@pytest.fixture
def env(tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    app.config.update(RATE_LIMIT_ENABLED=False)
    yield app, client, order_id
    with app.app_context():
        db.session.remove()
        db.drop_all()


def post(client, path, data=None, **kwargs):
    return client.post(path, data=data, headers={"X-CSRFToken": "csrf-pages"}, **kwargs)


@pytest.mark.parametrize("value", ["bad", "-1", "86401", "NaN", "Infinity"])
def test_opening_duration_ignores_invalid_values(value):
    assert pages._opening_duration_seconds({"opening_duration_seconds": value}) is None


def test_pure_form_helpers_and_expression_contracts(env, monkeypatch):
    app, _, _ = env
    assert pages._order_waiting_days(SimpleNamespace(data_entrada=None)) == 0
    assert pages._normalizar_tipo_aparelho({"tipo_aparelho": "Outros", "tipo_aparelho_outro": "Console"}) == "Console"
    with app.test_request_context("/", data={"bad": "abc"}):
        assert pages._active_checklist_for_category("") is None
        assert os_routes._active_checklist_for_category("", 1) is None
        assert pages._form_int("bad", default=7) == 7
        assert pages._form_float("bad", default=8) == 8
        assert pages._form_float("missing", default=9) == 9
        assert pages._json_or_error("Erro").location.rstrip("/").endswith("/os")
        assert pages._json_or_error("Erro", 1).location == url_for("pages.os_detalhe", id=1)
    with app.app_context():
        expression = pages._caixa_expression()
        assert db.session.query(expression).scalar() == 100
        assert "strftime" in str(pages._date_trunc_day(Transacao.criado_em))
        assert "strftime" in str(pages._date_trunc_month(Transacao.criado_em))
        monkeypatch.setattr(db.session, "get_bind", lambda: SimpleNamespace(dialect=SimpleNamespace(name="mysql")))
        assert "date_format" in str(pages._date_trunc_day(Transacao.criado_em).compile(dialect=mysql.dialect()))
        assert "date_format" in str(pages._date_trunc_month(Transacao.criado_em).compile(dialect=mysql.dialect()))


def test_api_archive_restore_is_idempotent(env):
    app, client, order_id = env
    for _ in range(2):
        assert post(client, f"/api/os/{order_id}/baixar", json={"observacao": "Arquivo"}).status_code == 200
    with app.app_context():
        assert db.session.get(OrdemServico, order_id).baixada_em is not None
        assert EventoLog.query.filter_by(tipo="status").count() == 1
    for _ in range(2):
        assert post(client, f"/api/os/{order_id}/restaurar").status_code == 200
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        assert order.baixada_em is None and order.baixa_observacao is None
        assert EventoLog.query.filter_by(tipo="status").count() == 2


@pytest.mark.parametrize("payload", [{"servico_id": "bad"}, {"valor": "bad"},
    {"valor": -1}, {"quantidade": -2}, {}, {"descricao": "Serviço", "valor": "NaN"},
    {"descricao": "Serviço", "valor": "Infinity"}])
def test_service_api_invalid_inputs_preserve_order(env, payload):
    app, client, order_id = env
    response = post(client, f"/api/v1/os/{order_id}/servicos", json=payload)
    assert response.status_code == 400
    with app.app_context():
        assert db.session.get(OrdemServico, order_id).valor_servico == 100


@pytest.mark.parametrize("discount", ["bad", -1, 101, "NaN", "Infinity"])
def test_discount_api_rejects_invalid_values(env, discount):
    app, client, order_id = env
    response = client.put(f"/api/v1/os/{order_id}/desconto", json={"desconto": discount},
        headers={"X-CSRFToken": "csrf-pages"})
    assert response.status_code == 400
    with app.app_context():
        assert db.session.get(OrdemServico, order_id).desconto == 0


def test_service_notes_attachment_read_and_preservation(env):
    app, client, order_id = env
    assert client.get(f"/api/v1/os/{order_id}/servicos").status_code == 200
    assert post(client, f"/api/v1/os/{order_id}/anotacoes", json={}).status_code == 400
    for suffix in ("servicos/1", "anotacoes/1"):
        response = client.delete(f"/api/v1/os/{order_id}/{suffix}", headers={"X-CSRFToken": "csrf-pages"})
        assert response.status_code == 405
    with app.app_context():
        photo = OSFoto(organization_id=1, os_id=order_id, usuario_id=1, filename="synthetic.jpg", original_filename="Foto",
                       mime_type="image/jpeg", tamanho_bytes=3)
        db.session.add(photo)
        db.session.commit()
        photo_id = photo.id
    assert client.get(f"/api/v1/os/{order_id}/anexos/{photo_id}").json["nome"] == "Foto"
    assert client.get("/api/os?tipo_atendimento=balcao").status_code == 200
    assert client.get("/api/v1/calendario?inicio=2000-01-01&fim=2100-01-01").status_code == 200


@pytest.mark.parametrize("path", ["/app?period=hoje", "/os?atendimento=balcao", "/agenda?tecnico=Teste",
    "/financeiro?q=Entrada", "/financeiro/adicionar?tipo=invalido", "/arquivos?q=sem-resultados",
    "/arquivos/download/99999", "/servicos?q=nada", "/vendas?q=Entrada", "/cobrancas?q=Entrada",
    "/garantias?q=Teste"])
def test_operational_filtered_pages_render_or_redirect(env, path):
    _, client, _ = env
    assert client.get(path).status_code in (200, 302)


@pytest.mark.parametrize("payload", [{"nome": ""}, {"nome": "Peça", "custo": "bad"},
    {"nome": "Peça", "custo": "-1"}])
def test_part_edit_failure_preserves_values(env, payload):
    app, client, _ = env
    with app.app_context():
        part_id = Peca.query.one().id
    assert post(client, f"/estoque/{part_id}/editar", payload).status_code == 302
    with app.app_context():
        assert db.session.get(Peca, part_id).nome == "Peca Paginas"
        assert db.session.get(Peca, part_id).custo == 10


def test_service_forms_require_name_and_soft_delete(env):
    app, client, _ = env
    assert post(client, "/servicos/adicionar", {"nome": ""}).status_code == 302
    with app.app_context():
        item = DefeitoPadrao(organization_id=1, sintoma="Teste", ativo=True)
        db.session.add(item)
        db.session.commit()
        item_id = item.id
    assert post(client, f"/servicos/editar/{item_id}", {"nome": ""}).status_code == 302
    assert post(client, f"/servicos/excluir/{item_id}").status_code == 302
    with app.app_context():
        assert db.session.get(DefeitoPadrao, item_id).ativo is False


def test_guards_keep_unscoped_requests_out(env):
    app, _, order_id = env
    with app.test_request_context("/backup"):
        with pytest.raises(Forbidden):
            inspect.unwrap(pages.zokyo_backup)()
        with pytest.raises(Forbidden):
            inspect.unwrap(pages.zokyo_permissoes)()
        session["usuario_id"] = 1
        with pytest.raises(ValueError):
            pages._registrar_pagamento_os(db.session.get(OrdemServico, order_id), 0, "dinheiro")
