"""Acesso explícito, sessão curta e operações do cliente sem privilégio de funcionário."""
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError
from test_completion_routes import env as env

from app.extensions import db
from app.models import Cliente, EventoLog, OrdemServico, Organization, OSHistorico, PortalToken, Transacao, Usuario
from app.services.client_portal import create_client_order
from app.services.portal import criar_link_portal


@pytest.fixture
def portal_env(env):
    app, staff, order_id = env
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.observacoes = "ANOTACAO INTERNA PRIVADA"
        order.defeito_encontrado = "DIAGNOSTICO INTERNO PRIVADO"
        order.custo_hora = 987654.32
        owner = db.session.get(Usuario, 1)
        keys = {purpose: criar_link_portal(order, owner, purpose) for purpose in ("client", "tracking", "budget")}
        db.session.commit()
        client_token_id = PortalToken.query.filter_by(purpose="client").one().id
    return app, staff, order_id, keys, client_token_id


def csrf(client):
    with client.session_transaction() as state:
        return state["_csrf_token"]


def sign_in(client, key):
    assert client.get("/cliente").status_code == 200
    return client.post("/cliente/entrar", data={"chave": key, "_csrf_token": csrf(client)})


def assert_private(response):
    assert response.headers["Cache-Control"] == "no-store, private"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["X-Robots-Tag"] == "noindex, nofollow, noarchive"


def test_explicit_access_session_and_staff_boundary(portal_env, monkeypatch):
    app, staff, order_id, keys, _ = portal_env
    client = app.test_client()
    entry = client.get(f"/cliente/acesso/{keys['client']}")
    assert entry.status_code == 200
    assert_private(entry)
    assert "Cliente Paginas" not in entry.get_data(as_text=True)
    assert keys["client"] in entry.get_data(as_text=True)
    with client.session_transaction() as state:
        assert "client_portal" not in state
        assert keys["client"] not in str(dict(state))
    assert client.post("/cliente/entrar", data={"chave": keys["client"]}).status_code == 400
    regenerated = []
    monkeypatch.setattr(app.session_interface, "regenerate", lambda state: regenerated.append(bool(state)), raising=False)
    result = sign_in(client, keys["client"])
    assert result.status_code == 302 and result.location.endswith("/cliente")
    assert regenerated == [True]
    assert keys["client"] not in str(result.headers)
    with client.session_transaction() as state:
        assert "usuario_id" not in state
        assert keys["client"] not in str(dict(state))
        assert state["client_portal"]["customer_id"] == 1
    assert "Cliente Paginas" in client.get("/cliente").get_data(as_text=True)
    assert client.get("/os").status_code in (302, 401)
    assert client.get("/api/usuarios").status_code in (302, 401, 403)
    assert_private(client.get(f"/cliente/os/{order_id}"))
    # A troca explícita também encerra uma sessão antiga de funcionário.
    assert sign_in(staff, keys["client"]).status_code == 302
    with staff.session_transaction() as state:
        assert "usuario_id" not in state
    result = client.post("/cliente/sair", data={"_csrf_token": csrf(client)})
    assert result.status_code == 302
    assert "Cliente Paginas" not in client.get("/cliente").get_data(as_text=True)


@pytest.mark.parametrize("purpose", ["tracking", "budget"])
def test_single_order_links_do_not_grant_full_client_area(portal_env, purpose):
    app, _, _, keys, _ = portal_env
    client = app.test_client()
    assert client.get(f"/cliente/acesso/{keys[purpose]}").status_code == 404
    result = sign_in(client, keys[purpose])
    assert result.status_code == 401
    assert_private(result)
    with client.session_transaction() as state:
        assert "client_portal" not in state


@pytest.mark.parametrize("corruption", ["expired", "revoked", "missing_token", "deleted_order", "missing_order",
    "foreign_order", "foreign_customer", "inactive_customer", "inactive_organization", "inactive_issuer", "missing_issuer",
    "wrong_customer_id", "wrong_organization_id", "expired_session", "bad_session", "missing_field", "bool_field", "huge_field"])
def test_access_is_revalidated_and_cleared_before_private_data(portal_env, corruption):
    app, _, order_id, keys, token_id = portal_env
    client = app.test_client()
    assert sign_in(client, keys["client"]).status_code == 302
    with app.app_context():
        token = db.session.get(PortalToken, token_id)
        order = db.session.get(OrdemServico, order_id)
        if corruption == "expired":
            token.expira_em = datetime.now(timezone.utc) - timedelta(seconds=1)
        elif corruption == "revoked":
            token.revogado_em = datetime.now(timezone.utc)
        elif corruption == "missing_token":
            db.session.delete(token)
        elif corruption == "deleted_order":
            order.deletado_em = datetime.now(timezone.utc)
        elif corruption == "missing_order":
            token.os_id = 999999
        elif corruption == "foreign_order":
            order.organization_id = 2
        elif corruption == "foreign_customer":
            db.session.get(Cliente, 1).organization_id = 2
        elif corruption == "inactive_customer":
            db.session.get(Cliente, 1).ativo = False
        elif corruption == "inactive_organization":
            db.session.get(Organization, 1).ativo = False
        elif corruption == "inactive_issuer":
            db.session.get(Usuario, 1).ativo = False
        elif corruption == "missing_issuer":
            token.criado_por_id = 999999
        db.session.commit()
    with client.session_transaction() as state:
        access = state["client_portal"]
        if corruption == "wrong_customer_id":
            access["customer_id"] = 999999
        elif corruption == "wrong_organization_id":
            access["organization_id"] = 999999
        elif corruption == "expired_session":
            access["expires"] = int(time.time()) - 1
        elif corruption == "bad_session":
            access = []
        elif corruption == "missing_field":
            access.pop("expires")
        elif corruption == "bool_field":
            access["token_id"] = True
        elif corruption == "huge_field":
            access["token_id"] = 2 ** 100
        state["client_portal"] = access
    response = client.get(f"/cliente/os/{order_id}")
    assert response.status_code == 302
    assert_private(response)
    assert "Cliente Paginas" not in client.get("/cliente").get_data(as_text=True)
    with client.session_transaction() as state:
        assert "client_portal" not in state


def test_history_payments_and_receipts_do_not_expose_foreign_or_internal_data(portal_env):
    app, _, order_id, keys, _ = portal_env
    with app.app_context():
        customer = Cliente(organization_id=1, nome="OUTRO CLIENTE PRIVADO")
        db.session.add(Organization(id=2, nome="Outra", slug="web-client-other"))
        db.session.add(customer)
        db.session.flush()
        foreign = OrdemServico(organization_id=1, cliente_id=customer.id, usuario_id=1,
            tipo_aparelho="OUTRO EQUIPAMENTO", numero=50)
        cross = OrdemServico(organization_id=2, cliente_id=1, usuario_id=1, tipo_aparelho="OUTRA EMPRESA", numero=1)
        deleted = OrdemServico(organization_id=1, cliente_id=1, usuario_id=1, tipo_aparelho="OS EXCLUIDA",
            numero=51, deletado_em=datetime.now())
        archived = OrdemServico(organization_id=1, cliente_id=1, usuario_id=1, tipo_aparelho="OS ARQUIVADA",
            numero=52, baixada_em=datetime.now())
        db.session.add_all([foreign, cross, deleted, archived])
        db.session.flush()
        ids = [item.id for item in (foreign, cross, deleted)]
        for org, target, kind, amount in [(1, order_id, "receita", 25), (1, order_id, "despesa", 500),
            (1, foreign.id, "receita", 777), (2, order_id, "receita", 888), (1, deleted.id, "receita", 999)]:
            db.session.add(Transacao(organization_id=org, os_id=target, tipo=kind, status="pendente", valor=amount,
                descricao="TEXTO FINANCEIRO INTERNO", data_vencimento=datetime.now() - timedelta(days=1)))
        db.session.commit()
    client = app.test_client()
    assert sign_in(client, keys["client"]).status_code == 302
    html = client.get("/cliente").get_data(as_text=True)
    assert "OS ARQUIVADA" in html
    assert "R$ 25,00" in html
    for path in ["/cliente", f"/cliente/os/{order_id}", "/cliente/cobrancas"]:
        response = client.get(path)
        assert response.status_code == 200
        assert_private(response)
        text = response.get_data(as_text=True)
        for marker in ["ANOTACAO INTERNA", "DIAGNOSTICO INTERNO", "987654", "OUTRO CLIENTE", "OUTRA EMPRESA",
            "OUTRO EQUIPAMENTO", "OS EXCLUIDA", "R$ 777,00", "R$ 888,00", "R$ 999,00", "TEXTO FINANCEIRO INTERNO"]:
            assert marker not in text, (path, marker)
    receipt = client.get(f"/cliente/os/{order_id}/comprovante")
    assert receipt.status_code == 200 and receipt.data.startswith(b"%PDF")
    assert_private(receipt)
    for external_id in ids:
        assert client.get(f"/cliente/os/{external_id}").status_code == 404
        assert client.get(f"/cliente/os/{external_id}/comprovante").status_code == 404
    assert client.get("/cliente?page=99999").status_code == 200
    assert client.get("/cliente/cobrancas?page=-1").status_code == 200


def test_client_request_ignores_submitted_identity_and_audits_without_free_text(portal_env):
    app, _, order_id, keys, _ = portal_env
    client = app.test_client()
    assert sign_in(client, keys["client"]).status_code == 302
    assert client.get("/cliente/solicitar").status_code == 200
    assert client.post("/cliente/solicitar", data={"descricao": "Tablet"}).status_code == 400
    response = client.post("/cliente/solicitar", data={"descricao": "Tablet", "defeito": "Relato livre privado",
        "observacoes": "Nota do cliente", "cliente_id": 999, "organization_id": 2, "usuario_id": 999,
        "valor_servico": 99999, "status": "entregue", "_csrf_token": csrf(client)})
    assert response.status_code == 302
    with app.app_context():
        order = OrdemServico.query.filter(OrdemServico.id != order_id).one()
        assert (order.organization_id, order.cliente_id, order.usuario_id) == (1, 1, 1)
        assert order.numero is not None and order.status == "recepcao" and order.valor_total == 0
        assert order.defeito_alegado == "Relato livre privado"
        assert OSHistorico.query.filter_by(os_id=order.id).one().status_novo == "recepcao"
        logs = EventoLog.query.filter(EventoLog.operacao.like("Solicitação de atendimento%" )).all()
        assert len(logs) == 1
        assert "Relato livre" not in str([(row.operacao, row.descricao) for row in logs])


@pytest.mark.parametrize("data", [{}, {"descricao": "x" * 121}, {"descricao": "Tablet", "defeito": "x" * 5001}])
def test_invalid_request_keeps_form_and_creates_no_order(portal_env, data):
    app, _, _, keys, _ = portal_env
    client = app.test_client()
    sign_in(client, keys["client"])
    response = client.post("/cliente/solicitar", data={**data, "_csrf_token": csrf(client)})
    assert response.status_code == 400
    assert_private(response)
    with app.app_context():
        assert OrdemServico.query.count() == 1


@pytest.mark.parametrize("failure", [PermissionError("Limite do plano atingido"), LookupError("Responsável indisponível"),
    IntegrityError("synthetic", {}, Exception("SEGREDO SQL QUE NAO DEVE VAZAR"))])
def test_failed_request_rolls_back_and_never_exposes_database_detail(portal_env, monkeypatch, failure):
    from app.routes import client_portal

    app, _, _, keys, _ = portal_env
    client = app.test_client()
    sign_in(client, keys["client"])
    def fail(*args):
        raise failure
    monkeypatch.setattr(client_portal, "create_client_order", fail)
    response = client.post("/cliente/solicitar", data={"descricao": "Tablet", "_csrf_token": csrf(client)})
    assert response.status_code == (409 if isinstance(failure, IntegrityError) else 400)
    assert "SEGREDO SQL" not in response.get_data(as_text=True)
    with app.app_context():
        assert OrdemServico.query.count() == 1


def test_client_service_rejects_nontext_data_and_invalid_scope(portal_env):
    app, _, _, _, token_id = portal_env
    with app.app_context():
        token = db.session.get(PortalToken, token_id)
        customer = db.session.get(Cliente, 1)
        for data in [{"descricao": {"bad": "shape"}}, {"descricao": "Tablet", "observacoes": [1]}]:
            with pytest.raises(ValueError):
                create_client_order(token, customer, data)
        customer.ativo = False
        with pytest.raises(PermissionError):
            create_client_order(token, customer, {"descricao": "Tablet"})
        db.session.rollback()


def test_client_access_rejects_another_tenant_host(portal_env, monkeypatch):
    from app.utils import tenancy

    app, _, _, keys, _ = portal_env
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="web-client-host"))
        db.session.commit()
    monkeypatch.setattr(tenancy, "resolve_tenant_from_host", lambda *args: SimpleNamespace(id=2))
    client = app.test_client()
    assert client.get(f"/cliente/acesso/{keys['client']}").status_code == 404
    assert sign_in(client, keys["client"]).status_code == 401


def test_login_rate_limit_and_all_error_responses_remain_private(portal_env):
    app, _, _, _, _ = portal_env
    client = app.test_client()
    client.get("/cliente")
    for _ in range(20):
        assert client.post("/cliente/entrar", data={"chave": "invalid", "_csrf_token": csrf(client)}).status_code == 401
    response = client.post("/cliente/entrar", data={"chave": "invalid", "_csrf_token": csrf(client)})
    assert response.status_code == 429
    assert_private(response)
    assert_private(client.get("/cliente/acesso/invalid"))
    assert_private(client.get("/cliente/recurso-inexistente"))


def test_existing_tracking_portal_preserves_no_referrer_header(portal_env):
    app, _, _, keys, _ = portal_env
    assert app.test_client().get(f"/portal/os/{keys['tracking']}").headers["Referrer-Policy"] == "no-referrer"


def test_client_login_is_independent_of_expired_or_invalid_staff_session(portal_env):
    app, staff, _, keys, _ = portal_env
    with staff.session_transaction() as state:
        state["usuario_id"] = 999999
        state["_last_active"] = 1
    # Uma sessão de funcionário inválida não deve bloquear uma autenticação pública própria.
    entry = staff.get(f"/cliente/acesso/{keys['client']}")
    assert entry.status_code == 200
    assert sign_in(staff, keys["client"]).status_code == 302
    assert "Cliente Paginas" in staff.get("/cliente").get_data(as_text=True)
    assert staff.get("/app").status_code == 302


@pytest.mark.parametrize("path", ["/cliente?page=9999999999999999999999999999", "/cliente/cobrancas?page=9999999999999999999999999999",
    "/cliente/os/9999999999999999999999999999", "/cliente/os/9999999999999999999999999999/comprovante", "/cliente/os/0"])
def test_extreme_pagination_and_identifiers_never_cause_server_error(portal_env, path):
    app, _, _, keys, _ = portal_env
    client = app.test_client()
    sign_in(client, keys["client"])
    response = client.get(path)
    assert response.status_code == (200 if "page=" in path else 404)
    assert_private(response)


def test_customer_requests_obey_real_plan_limits_in_web_and_legacy_api(portal_env):
    from app.models import OrganizationSubscription, Plan

    app, _, _, keys, _ = portal_env
    client = app.test_client()
    sign_in(client, keys["client"])
    with app.app_context():
        plan = Plan(code="client-limit", nome="Limitado", limites={"max_open_orders": 1})
        db.session.add(plan)
        db.session.flush()
        db.session.add(OrganizationSubscription(organization_id=1, plan_id=plan.id, status="active", provider="sandbox"))
        db.session.commit()
    response = client.post("/cliente/solicitar", data={"descricao": "Tablet", "_csrf_token": csrf(client)})
    assert response.status_code == 400
    assert "max_open_orders" not in response.get_data(as_text=True)
    response = app.test_client().post("/api/v1/client/os", headers={"Authorization": f"Bearer {keys['client']}"}, json={"descricaoProduto": "Tablet"})
    assert response.status_code == 400
    assert "max_open_orders" not in response.get_data(as_text=True)
    with app.app_context():
        assert OrdemServico.query.count() == 1


def test_legacy_api_database_failure_is_generic_and_does_not_mutate(portal_env, monkeypatch):
    from app.routes import client_api

    app, _, _, keys, _ = portal_env
    def fail(*args):
        raise IntegrityError("synthetic", {}, Exception("DETALHE SQL PRIVADO"))
    monkeypatch.setattr(client_api, "create_client_order", fail)
    response = app.test_client().post("/api/v1/client/os", headers={"Authorization": f"Bearer {keys['client']}"}, json={"descricaoProduto": "Tablet"})
    assert response.status_code == 409
    assert "DETALHE SQL" not in response.get_data(as_text=True)
    with app.app_context():
        assert OrdemServico.query.count() == 1


def test_staff_issues_scoped_client_link_and_replaces_previous_access(portal_env):
    import re
    from urllib.parse import urlsplit

    app, staff, order_id, keys, _ = portal_env
    customer = app.test_client()
    sign_in(customer, keys["client"])
    result = staff.post(f"/os/{order_id}/portal-link", data={"purpose": "client", "_csrf_token": "csrf-pages"})
    assert result.status_code == 200
    body = result.get_data(as_text=True)
    assert "histórico completo" in body
    link = re.search(r'id="portal-link" value="([^"]+)"', body).group(1)
    path = urlsplit(link).path
    assert path.startswith("/cliente/acesso/")
    assert "Cliente Paginas" not in customer.get("/cliente").get_data(as_text=True)
    assert customer.get(path).status_code == 200
    assert sign_in(customer, path.rsplit("/", 1)[1]).status_code == 302
    assert "Cliente Paginas" in customer.get("/cliente").get_data(as_text=True)


@pytest.mark.parametrize("purpose", ["tracking", "budget"])
def test_single_order_links_cannot_bypass_scope_through_client_api(portal_env, purpose):
    app, _, order_id, keys, _ = portal_env
    browser = app.test_client()
    headers = {"Authorization": f"Bearer {keys[purpose]}"}
    for method, path in [("post", "/api/v1/client/auth"), ("get", "/api/v1/client"),
        ("get", "/api/v1/client/os"), ("get", f"/api/v1/client/os/{order_id}"),
        ("get", "/api/v1/client/compras"), ("get", "/api/v1/client/cobrancas"), ("post", "/api/v1/client/os")]:
        response = getattr(browser, method)(path, headers=headers)
        assert response.status_code == 401
        assert_private(response)
        assert "Cliente Paginas" not in response.get_data(as_text=True)
    with app.app_context():
        assert OrdemServico.query.count() == 1


def test_client_api_handles_issuer_loss_between_authentication_and_write(portal_env, monkeypatch):
    from app.routes import client_api

    app, _, _, keys, token_id = portal_env
    def unavailable(*args):
        raise LookupError("DETALHE INTERNO DO RESPONSAVEL")
    monkeypatch.setattr(client_api, "create_client_order", unavailable)
    result = app.test_client().post("/api/v1/client/os", headers={"Authorization": f"Bearer {keys['client']}"}, json={"descricaoProduto": "Tablet"})
    assert result.status_code == 500
    assert "DETALHE INTERNO" not in result.get_data(as_text=True)
    with app.app_context():
        token = db.session.get(PortalToken, token_id)
        customer = db.session.get(Cliente, 1)
        db.session.get(Usuario, token.criado_por_id).ativo = False
        db.session.flush()
        with pytest.raises(LookupError):
            create_client_order(token, customer, {"descricao": "Tablet"})
        db.session.rollback()
