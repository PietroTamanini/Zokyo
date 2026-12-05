"""Idempotência e estados vazios no fechamento dos fluxos operacionais."""
import inspect
from datetime import datetime

import pytest
from test_completion_routes import env as env
from test_completion_routes import post

from app.extensions import db
from app.models import Configuracao, OrdemServico, Peca, Transacao, Usuario
from app.routes import pages


def test_empty_search_no_alerts_and_unrestricted_workbench(env):
    app, client, order_id = env
    with app.app_context():
        cfg = Configuracao.get(1)
        cfg.alerta_caixa_minimo = 0
        payment = Transacao.query.one()
        payment.status = "pago"
        payment.data_pagamento = datetime.now()
        order = db.session.get(OrdemServico, order_id)
        order.baixada_em = datetime.now()
        db.session.commit()
    for path in ("/app", "/bancada?minhas=0", "/os/baixadas?q=Cliente", "/clientes?q=Cliente", "/pesquisar", "/produtividade"):
        assert client.get(path).status_code == 200
    assert post(client, "/login/verificarLogin").status_code == 307
    with app.test_request_context("/relatorios/inexistente"):
        from flask import g
        g.current_user = db.session.get(Usuario, 1)
        assert inspect.unwrap(pages.zokyo_relatorios_alias)().status_code == 302
    with app.test_request_context("/login/sair", method="POST"):
        assert inspect.unwrap(pages.zokyo_logout)().status_code == 302


def test_non_admin_help_and_existing_status_keep_access_and_history(env):
    app, client, order_id = env
    with app.app_context():
        user = db.session.get(Usuario, 1)
        user.nivel = "operacional"
        db.session.commit()
    with client.session_transaction() as state:
        state["nivel"] = "operacional"
    assert client.get("/ajuda").status_code == 200
    assert client.get("/api/os?status=not-a-status").status_code == 200
    assert client.put(f"/api/os/{order_id}", json={"status": "recepcao"},
        headers={"X-CSRFToken": "csrf-pages"}).status_code == 200
    assert post(client, f"/os/{order_id}/status", {"status": "recepcao"}).status_code == 302
    assert post(client, f"/os/{order_id}/baixar").status_code == 302
    assert post(client, f"/os/{order_id}/baixar").status_code == 302
    assert post(client, f"/os/{order_id}/restaurar").status_code == 302
    assert post(client, f"/os/{order_id}/restaurar").status_code == 302


def test_product_reprice_same_quantity_does_not_consume_more_stock(env):
    app, client, order_id = env
    for price in (10, 12):
        assert post(client, "/os/adicionar-produto", {"os_id": order_id, "peca_id": 1,
            "quantidade": 1, "preco": price}).status_code == 302
    with app.app_context():
        assert db.session.get(Peca, 1).quantidade == 4
        assert db.session.get(OrdemServico, order_id).valor_pecas == 12
    assert post(client, "/os/adicionar-servico", {"os_id": order_id, "preco": 5}).status_code == 302


def test_empty_stock_creation_and_warranty_without_note(env):
    app, client, order_id = env
    assert post(client, "/estoque/nova", {"nome": "Sem estoque", "quantidade": 0}).status_code == 302
    with app.app_context():
        payment = Transacao.query.one()
        payment.os_id = order_id
        payment.status = "pago"
        db.session.commit()
    assert post(client, "/garantias/adicionar", {"os_id": order_id, "garantia_dias": 90}).status_code == 302
    assert post(client, f"/garantias/editar/{order_id}", {"garantia_dias": 120}).status_code == 302
    with app.app_context():
        assert Peca.query.filter_by(nome="Sem estoque").one().quantidade == 0
        assert db.session.get(OrdemServico, order_id).garantia_dias == 120


def test_warranty_cannot_deliver_unpaid_order(env):
    app, client, order_id = env
    assert post(client, "/garantias/adicionar", {"os_id": order_id, "garantia_dias": 90}).status_code == 302
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        assert order.status == "recepcao" and order.data_saida is None
        assert Transacao.query.one().status == "pendente"


def test_warranty_does_not_bypass_loss_confirmation(env):
    app, client, order_id = env
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.horas_trabalho = 1
        order.custo_hora = 200
        payment = Transacao.query.one()
        payment.os_id = order_id
        payment.status = "pago"
        db.session.commit()
    assert post(client, "/garantias/adicionar", {"os_id": order_id, "garantia_dias": 90}).status_code == 302
    with app.app_context():
        assert db.session.get(OrdemServico, order_id).status == "recepcao"


@pytest.mark.parametrize("action", ["edit_cancel", "status_cancel", "delete", "remove_part"])
def test_missing_part_after_join_does_not_crash_history_operation(env, monkeypatch, action):
    app, client, order_id = env
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        part = db.session.get(Peca, 1)
        order.pecas.append(part)
        db.session.commit()
    original = db.session.get
    monkeypatch.setattr(db.session, "get", lambda model, *args, **kwargs: None if model is Peca else original(model, *args, **kwargs))
    if action == "remove_part":
        response = client.delete(f"/api/os/{order_id}/pecas/1", headers={"X-CSRFToken": "csrf-pages"})
        assert response.status_code == 200
    else:
        suffix = "editar" if action == "edit_cancel" else "status" if action == "status_cancel" else "deletar"
        response = post(client, f"/os/{order_id}/{suffix}", {"tipo_aparelho": "Notebook", "status": "cancelado", "valor_servico": 100})
        assert response.status_code == 302


def test_remove_unlinked_part_and_read_notes_are_safe(env):
    app, client, order_id = env
    response = client.delete(f"/api/os/{order_id}/pecas/1", headers={"X-CSRFToken": "csrf-pages"})
    assert response.status_code == 200
    assert client.get(f"/api/v1/os/{order_id}/anotacoes").status_code == 200
    with app.app_context():
        assert db.session.get(Peca, 1).quantidade == 5
