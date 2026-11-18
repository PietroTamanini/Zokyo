"""Formulários inválidos preservam histórico, estoque e valores persistidos."""
import inspect
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import g, url_for
from test_completion_routes import env as env
from test_completion_routes import post
from werkzeug.exceptions import NotFound

from app.extensions import db
from app.models import OrdemServico, Peca, Transacao
from app.routes import pages


@pytest.mark.parametrize("path,data", [
    ("/os/adicionar-produto", {}),
    ("/os/adicionar-produto", {"os_id": 1, "peca_id": 1, "quantidade": 0}),
    ("/os/adicionar-produto", {"os_id": 1, "peca_id": 1, "preco": -1}),
    ("/os/adicionar-produto", {"os_id": 1, "peca_id": 1, "quantidade": 6}),
    ("/os/excluir-produto", {}), ("/os/adicionar-servico", {}),
    ("/os/adicionar-servico", {"os_id": 1, "quantidade": 0}),
    ("/os/excluir-servico", {}), ("/os/adicionar-desconto", {}), ("/os/faturar", {}),
    ("/garantias/adicionar", {"os_id": 99999}),
    ("/cobrancas/gerarPagamento", {}), ("/cobrancas/enviarEmail", {}),
])
def test_invalid_alias_forms_do_not_change_financial_or_stock_values(env, path, data):
    app, client, _ = env
    response = post(client, path, data)
    assert response.status_code == 302
    with app.app_context():
        assert OrdemServico.query.count() == 1
        assert Transacao.query.count() == 1
        assert Peca.query.one().quantidade == 5
        assert OrdemServico.query.one().valor_servico == 100


@pytest.mark.parametrize("action", ["create", "edit"])
@pytest.mark.parametrize("payload", [{"valor_servico": "NaN", "tipo_aparelho": "Notebook"},
    {"tipo_aparelho": ""}])
def test_order_form_refuses_nonfinite_value_and_missing_device(env, action, payload):
    app, client, order_id = env
    path = "/os/adicionar" if action == "create" else f"/os/{order_id}/editar"
    response = post(client, path, {"cliente_id": 1, **payload})
    assert response.status_code == 400
    with app.app_context():
        assert OrdemServico.query.count() == 1
        assert db.session.get(OrdemServico, order_id).valor_servico == 100


def test_product_with_order_history_is_preserved(env):
    app, client, order_id = env
    with app.app_context():
        part = Peca.query.one()
        order = db.session.get(OrdemServico, order_id)
        order.pecas.append(part)
        db.session.commit()
        part_id = part.id
    assert post(client, f"/estoque/{part_id}/deletar").status_code == 302
    with app.app_context():
        assert db.session.get(Peca, part_id) is not None


def test_delivered_order_edit_sets_departure_and_productivity_counts_payments(env):
    app, client, order_id = env
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.data_prev = datetime.now() - timedelta(days=1)
        payment = Transacao.query.one()
        payment.os_id = order_id
        payment.status = "pago"
        payment.data_pagamento = datetime.now()
        db.session.commit()
    assert client.get("/produtividade").status_code == 200
    response = post(client, f"/os/{order_id}/editar", {"tipo_aparelho": "Notebook", "status": "entregue", "valor_servico": 100})
    assert response.status_code == 302
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        assert order.status == "entregue" and order.data_saida is not None
    assert client.get("/produtividade").status_code == 200
    assert client.get("/vendas/imprimir/1").status_code == 200


def test_backup_page_handles_failed_counts_and_checks_upload_directory(env, monkeypatch, tmp_path):
    app, _, _ = env
    app.config["REPORTS_UPLOAD_FOLDER"] = str(tmp_path / "missing-uploads")
    with app.test_request_context("/backup"):
        g.organization_id = 1
        monkeypatch.setattr(db.session, "execute", Mock(side_effect=RuntimeError("unavailable")))
        render = Mock(return_value="rendered")
        monkeypatch.setattr(pages, "render_template", render)
        assert inspect.unwrap(pages.zokyo_backup)() == "rendered"
        context = render.call_args.kwargs
        assert "-" in str(context)
        assert str(tmp_path / "missing-uploads") in str(context)


def test_configuration_aliases_keep_post_redirect_and_permission_guard(env, monkeypatch):
    app, _, _ = env
    with app.test_request_context("/configurar"):
        g.organization_id = 1
        monkeypatch.setattr(pages, "render_template", Mock(return_value="rendered"))
        assert inspect.unwrap(pages.zokyo_configurar)() == "rendered"
        assert inspect.unwrap(pages.zokyo_emitente_alias)() == "rendered"
    with app.test_request_context("/editarEmitente", method="POST"):
        assert inspect.unwrap(pages.zokyo_emitente_alias)().status_code == 307
    with app.test_request_context("/permissoes/editar/1", method="POST"):
        g.organization_id = None
        with pytest.raises(NotFound):
            inspect.unwrap(pages.zokyo_permissoes_editar)(1)


def test_legacy_login_decorator_and_address_variants(env):
    app, _, _ = env
    with app.test_request_context("/"):
        assert pages.login_required(lambda: "private")().location == url_for("auth.login_page")
    for address, city, state, expected in [("Rua", "Cidade", "UF", "Rua, Cidade/UF"),
        (None, None, "UF", "UF"), (None, None, None, "")]:
        assert pages._endereco_assistencia(SimpleNamespace(endereco=address, cidade=city, uf=state)) == expected


def test_payment_generation_failure_is_reported_without_mutation(env, monkeypatch):
    app, client, _ = env
    monkeypatch.setattr("app.services.payment_gateways.generate_payment", Mock(side_effect=ValueError("Gateway inválido")))
    response = post(client, "/api/v1/cobrancas/1/pagamento", json={})
    assert response.status_code == 400
    with app.app_context():
        assert Transacao.query.one().payment_provider_id is None


def test_billing_update_paid_date_and_invalid_invoice_status(env):
    app, client, order_id = env
    assert post(client, "/cobrancas/atualizar", {"id": 1, "status": "pago"}).status_code == 302
    with app.app_context():
        assert Transacao.query.one().data_pagamento is not None
    assert post(client, "/os/faturar", {"os_id": order_id, "status": "invalid"}).status_code == 302
    with app.app_context():
        assert Transacao.query.filter_by(os_id=order_id).one().status == "pendente"


def test_local_pix_and_queued_email_html_flow_without_delivery(env):
    from app.models import Notification

    app, client, order_id = env
    with app.app_context():
        payment = Transacao.query.one()
        payment.os_id = order_id
        db.session.commit()
    assert post(client, "/cobrancas/gerarPagamento", {"id": 1, "gateway": "pix"}).status_code == 302
    assert post(client, "/cobrancas/enviarEmail", {"id": 1}).status_code == 302
    response = client.post("/cobrancas/enviarEmail", data={"id": 1},
        headers={"X-CSRFToken": "csrf-pages", "Accept": "application/json"})
    assert response.status_code == 200 and response.json["result"] is True
    with app.app_context():
        assert Transacao.query.one().payment_gateway == "pix"
        assert Notification.query.one().status == "pending"


def test_photo_alias_redirects_to_authorized_download(env):
    from app.models import OSFoto

    app, client, order_id = env
    with app.app_context():
        photo = OSFoto(organization_id=1, os_id=order_id, usuario_id=1, filename="synthetic.jpg",
            mime_type="image/jpeg", tamanho_bytes=1)
        db.session.add(photo)
        db.session.commit()
        photo_id = photo.id
    response = client.get(f"/arquivos/download/{photo_id}")
    assert response.status_code == 302 and str(photo_id) in response.location
