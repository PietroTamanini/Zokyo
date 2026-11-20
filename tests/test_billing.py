import hashlib
import hmac
import json

from app import create_app
from app.extensions import db
from app.models import BillingEvent, EventoLog, Organization, OrganizationSubscription, Plan, PlatformSetting, Usuario
from app.services.billing import assert_limit, assert_write_allowed, ensure_trial_subscription, process_asaas_event
from app.services.tenant_provisioning import provision_tenant


def make_app():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        organization = Organization(id=1, nome="Billing", slug="billing")
        admin = Usuario(nome="Global", email="global@example.com", nivel="admin", ativo=True, organization_id=1)
        admin.set_senha("Senha!123")
        plan = Plan(code="sandbox-basic", nome="Sandbox Basic", limites={"max_users": 1})
        db.session.add_all([organization, admin, plan])
        db.session.flush()
        db.session.add(OrganizationSubscription(
            organization_id=1, plan_id=plan.id, provider="sandbox", status="trialing",
        ))
        db.session.commit()
        return app, admin.id


def sign(payload, secret):
    return "sha256=" + hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def _as_global(app, user_id, *, explicit=True):
    with app.app_context():
        user = db.session.get(Usuario, user_id)
        user.organization_id = None
        user.is_platform_admin = explicit
        db.session.commit()


def test_webhook_sandbox_exige_hmac_e_e_idempotente(monkeypatch):
    app, _admin_id = make_app()
    monkeypatch.setenv("BILLING_SANDBOX_SECRET", "sandbox-secret")
    raw = json.dumps({
        "event_id": "evt-1", "type": "subscription.activated", "organization_id": 1,
    }, separators=(",", ":")).encode()
    client = app.test_client()
    assert client.post("/platform/webhooks/sandbox", data=raw, content_type="application/json").status_code == 400
    headers = {"X-Zokyo-Signature": sign(raw, "sandbox-secret")}
    first = client.post("/platform/webhooks/sandbox", data=raw, content_type="application/json", headers=headers)
    second = client.post("/platform/webhooks/sandbox", data=raw, content_type="application/json", headers=headers)
    assert first.json["processed"] is True
    assert second.json["processed"] is False
    with app.app_context():
        assert BillingEvent.query.count() == 1
        assert OrganizationSubscription.query.one().status == "active"
        event = EventoLog.query.filter_by(modulo="platform", tipo="billing").one()
        assert event.organization_id == 1
        assert event.operacao == "Webhook sandbox subscription.activated processado"
        assert event.descricao == "event_id=evt-1"


def test_limites_e_inadimplencia_sao_aplicados():
    app, _admin_id = make_app()
    with app.app_context():
        try:
            assert_limit(1, "max_users", 1)
        except PermissionError as exc:
            assert "max_users" in str(exc)
        else:
            raise AssertionError("Limite do plano nao foi aplicado")
        subscription = OrganizationSubscription.query.one()
        subscription.status = "past_due"
        db.session.commit()
        try:
            assert_write_allowed(1)
        except PermissionError:
            pass
        else:
            raise AssertionError("Inadimplencia nao bloqueou nova operacao")


def test_painel_global_usa_allowlist_de_email(monkeypatch):
    app, admin_id = make_app()
    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["_last_active"] = 9999999999
    monkeypatch.delenv("PLATFORM_ADMIN_EMAILS", raising=False)
    assert client.get("/platform").status_code == 403
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "global@example.com")
    assert client.get("/platform").status_code == 403
    _as_global(app, admin_id, explicit=False)
    assert client.get("/platform").status_code == 200


def test_admin_global_atualiza_dominio_base_pelo_endpoint_de_configuracao():
    app, admin_id = make_app()
    with app.app_context():
        admin = db.session.get(Usuario, admin_id)
        admin.organization_id = None
        admin.is_platform_admin = True
        security_version = admin.security_version
        db.session.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["security_version"] = security_version
        session["_last_active"] = 9999999999
        session["_csrf_token"] = "csrf"
    response = client.post(
        "/platform/settings/domain/",
        data={"_csrf_token": "csrf", "base_domain": "zokyo.localhost"},
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/platform?view=domains")
    with app.app_context():
        assert PlatformSetting.get_value("tenant_base_domain") == "zokyo.localhost"


def test_painel_global_aceita_platform_admin_sem_allowlist(monkeypatch):
    app, admin_id = make_app()
    with app.app_context():
        admin = db.session.get(Usuario, admin_id)
        admin.is_platform_admin = True
        admin.organization_id = None
        db.session.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["_last_active"] = 9999999999
    monkeypatch.delenv("PLATFORM_ADMIN_EMAILS", raising=False)
    assert client.get("/platform").status_code == 200
    assert client.get("/platform/subscription").status_code == 404
    home = client.get("/", follow_redirects=False)
    assert home.status_code == 302
    assert home.headers["Location"].endswith("/platform")
    response = client.get("/clientes", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/platform")
    with client.session_transaction() as session:
        session["_csrf_token"] = "csrf"
    logout = client.post("/logout", data={"_csrf_token": "csrf"}, follow_redirects=False)
    assert logout.status_code == 302


def test_painel_global_usa_dashboard_compartilhada_e_modulos(monkeypatch):
    app, admin_id = make_app()
    with app.app_context():
        admin = db.session.get(Usuario, admin_id)
        admin.is_platform_admin = True
        admin.organization_id = None
        db.session.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["_last_active"] = 9999999999
    response = client.get("/platform?view=organizations&status=trialing")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Admin global" in body
    assert "Empresas" in body
    assert "Billing" in body
    assert "/clientes" not in body
    assert "/ordens" not in body

    active = client.get("/platform?view=organizations&status=active")
    assert active.status_code == 200
    assert "Billing" not in active.get_data(as_text=True)


def test_painel_global_detalhe_empresa_e_404_isolado(monkeypatch):
    app, admin_id = make_app()
    _as_global(app, admin_id)
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "global@example.com")
    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["_last_active"] = 9999999999
    detail = client.get("/platform?view=company&organization_id=1")
    assert detail.status_code == 200
    assert "Gerenciar empresa" in detail.get_data(as_text=True)
    assert client.get("/platform?view=company&organization_id=999").status_code == 404


def test_platform_cria_empresa_dono_subdominio_e_trial(monkeypatch):
    app, admin_id = make_app()
    _as_global(app, admin_id)
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "global@example.com")
    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["_last_active"] = 9999999999
        session["_csrf_token"] = "csrf"
    response = client.post("/platform/organizations", data={
        "_csrf_token": "csrf",
        "name": "Loja A",
        "slug": "loja-a",
        "owner_name": "Dono Loja",
        "owner_email": "dono@loja.test",
        "owner_password": "Senha!123",  # pragma: allowlist secret — fixture, placeholder ou caminho sem segredo
        "trial_days": "10",
        "active": "on",
    })
    assert response.status_code == 302
    with app.app_context():
        organization = Organization.query.execution_options(include_all_tenants=True).filter_by(slug="loja-a").one()
        owner = Usuario.query.execution_options(include_all_tenants=True).filter_by(email="dono@loja.test").one()
        subscription = OrganizationSubscription.query.filter_by(organization_id=organization.id).one()
        assert organization.custom_domain == "loja-a.tamanini.dev.br"
        assert organization.dns_status == "manual"
        assert owner.organization_id == organization.id
        assert owner.nivel == "admin"
        assert subscription.status == "trialing"


def test_platform_audita_plano_e_assinatura_sem_dados_livres(monkeypatch):
    app, admin_id = make_app()
    _as_global(app, admin_id)
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "global@example.com")
    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["_last_active"] = 9999999999
        session["_csrf_token"] = "csrf"

    plan_response = client.post("/platform/plans", data={
        "_csrf_token": "csrf",
        "code": "Plano Privado",
        "nome": "Plano com nome livre",
        "max_users": "3",
    })
    assert plan_response.status_code == 302
    with app.app_context():
        plan = Plan.query.filter_by(code="plano-privado").one()
        plan_id = plan.id

    subscription_response = client.post("/platform/subscriptions", data={
        "_csrf_token": "csrf",
        "organization_id": "1",
        "plan_id": str(plan_id),
        "status": "active",
    })
    assert subscription_response.status_code == 302

    with app.app_context():
        events = EventoLog.query.filter_by(modulo="platform").order_by(EventoLog.id).all()
        assert [event.tipo for event in events] == ["criacao", "assinatura"]
        assert events[0].organization_id is None
        assert events[0].operacao == f"Plano #{plan_id} criado"
        assert events[0].descricao == "code=plano-privado"
        assert events[1].organization_id == 1
        assert events[1].operacao == "Assinatura da organizacao #1 atualizada"
        assert events[1].descricao == f"status=active; plan_id={plan_id}"
        combined = " ".join(f"{event.operacao or ''} {event.descricao or ''}" for event in events)
        assert "Plano com nome livre" not in combined


def test_checkout_e_cancelamento_asaas_geram_auditoria_sem_documento(monkeypatch):
    app, admin_id = make_app()
    with app.app_context():
        plan = Plan.query.filter_by(code="sandbox-basic").one()
        plan.preco_mensal = 99
        db.session.commit()
        plan_id = plan.id

    import app.services.asaas_subscriptions as asaas_subscriptions

    def fake_create(subscription, organization, admin, document, billing_type, trial_days):
        subscription.provider = "asaas"
        subscription.external_id = "sub_sensitive"
        subscription.status = "trialing"
        return {"id": "sub_sensitive"}

    def fake_cancel(subscription):
        subscription.status = "cancelled"
        subscription.cancelar_no_fim = False

    monkeypatch.setattr(asaas_subscriptions, "create_subscription", fake_create)
    monkeypatch.setattr(asaas_subscriptions, "cancel_subscription", fake_cancel)

    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["_last_active"] = 9999999999
        session["_csrf_token"] = "csrf"
    checkout = client.post("/platform/subscription/checkout", data={
        "_csrf_token": "csrf",
        "plan_id": str(plan_id),
        "cpf_cnpj": "529.982.247-25",
        "billing_type": "PIX",
        "trial_days": "7",
    })
    cancel = client.post("/platform/subscription/cancel", data={"_csrf_token": "csrf"})
    assert checkout.status_code == 201
    assert cancel.status_code == 200

    with app.app_context():
        events = EventoLog.query.filter_by(modulo="platform").order_by(EventoLog.id).all()
        assert [event.tipo for event in events] == ["assinatura", "cancelamento"]
        assert {event.organization_id for event in events} == {1}
        assert events[0].operacao == "Checkout Asaas criado para organizacao #1"
        assert events[0].descricao == f"plan_id={plan_id}; status=trialing"
        assert events[1].operacao == "Assinatura da organizacao #1 cancelada"
        assert events[1].descricao == "provider=asaas"
        combined = " ".join(f"{event.operacao or ''} {event.descricao or ''}" for event in events)
        assert "52998224725" not in combined
        assert "529.982.247-25" not in combined
        assert "sub_sensitive" not in combined


def test_platform_gera_subdominio_automatico_com_wildcard(monkeypatch):
    app, admin_id = make_app()
    _as_global(app, admin_id)
    app.config.update(TENANT_DNS_MODE="wildcard")
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "global@example.com")
    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["_last_active"] = 9999999999
        session["_csrf_token"] = "csrf"
    response = client.post("/platform/organizations", data={
        "_csrf_token": "csrf",
        "name": "Assistencia Acao",
        "owner_name": "Dono Acao",
        "owner_email": "dono-acao@loja.test",
        "owner_password": "Senha!123",  # pragma: allowlist secret — credencial fictícia de teste
        "trial_days": "7",
        "active": "on",
        "provision_dns": "on",
    })
    assert response.status_code == 302
    with app.app_context():
        organization = Organization.query.execution_options(include_all_tenants=True).filter_by(slug="assistencia-acao").one()
        assert organization.custom_domain == "assistencia-acao.tamanini.dev.br"
        assert organization.dns_status == "active"
        assert organization.dns_last_error is None


def test_platform_cria_admin_e_reseta_senha_de_tenant(monkeypatch):
    app, admin_id = make_app()
    _as_global(app, admin_id)
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "global@example.com")
    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["_last_active"] = 9999999999
        session["_csrf_token"] = "csrf"
    created = client.post("/platform/organizations/1/admins", data={
        "_csrf_token": "csrf",
        "owner_name": "Admin Loja",
        "owner_email": "admin-loja@test.local",
        "owner_password": "Senha!123",  # pragma: allowlist secret — credencial fictícia de teste
    })
    assert created.status_code == 302
    with app.app_context():
        user = Usuario.query.execution_options(include_all_tenants=True).filter_by(email="admin-loja@test.local").one()
        assert user.organization_id == 1
        assert user.nivel == "admin"
        assert user.check_senha("Senha!123")
        original_version = user.security_version
        user_id = user.id
    reset = client.post(f"/platform/users/{user_id}/reset-password", data={"_csrf_token": "csrf"})
    assert reset.status_code == 302
    with app.app_context():
        user = db.session.get(Usuario, user_id)
        assert user.security_version == original_version + 1
        assert not user.check_senha("Senha!123")


def test_resolve_tenant_por_subdominio_e_bloqueio_central():
    app, _admin_id = make_app()
    with app.app_context():
        organization, owner = provision_tenant(
            name="Tenant Host",
            slug="tenant-host",
            owner_name="Dono Host",
            owner_email="host-owner@test.local",
            owner_password="Senha!123",  # pragma: allowlist secret — credencial fictícia de teste
            provision_dns=False,
        )
        subscription = OrganizationSubscription.query.filter_by(organization_id=organization.id).one()
        subscription.status = "suspended"
        db.session.commit()
        owner_id = owner.id

    client = app.test_client()
    response = client.get("/", headers={"Host": "tenant-host.tamanini.dev.br"})
    assert response.status_code == 302  # Sem ZIP publicado, abre o login do tenant.
    assert response.headers["Location"].endswith("/login")
    with client.session_transaction() as session:
        session["usuario_id"] = owner_id
        session["nivel"] = "admin"
        session["_last_active"] = 9999999999
        session["_csrf_token"] = "csrf"
    blocked = client.post(
        "/api/usuarios",
        json={"nome": "Bloqueado", "email": "blocked@test.local", "senha": "Senha!123", "nivel": "consulta"},
        headers={"X-CSRFToken": "csrf"},
    )
    assert blocked.status_code == 403
    assert "Assinatura" in blocked.get_json()["erro"]


def test_trial_automatico_e_webhook_asaas_idempotente(monkeypatch):
    app, _admin_id = make_app()
    with app.app_context():
        current = OrganizationSubscription.query.one()
        db.session.delete(current)
        db.session.commit()
        trial = ensure_trial_subscription(1)
        trial.provider = "asaas"
        trial.external_id = "sub_123"
        db.session.commit()
        assert trial.status == "trialing"
        assert trial.trial_fim is not None
        payload = {"id": "evt_asaas_1", "event": "PAYMENT_RECEIVED", "payment": {"subscription": "sub_123"}}
        event, processed = process_asaas_event(payload)
        db.session.commit()
        assert processed is True
        assert event.provider == "asaas"
        assert OrganizationSubscription.query.one().status == "active"
        audit = EventoLog.query.filter_by(modulo="platform", tipo="billing").one()
        assert audit.organization_id == 1
        assert audit.operacao == "Webhook Asaas PAYMENT_RECEIVED processado"
        assert audit.descricao == "event_id=evt_asaas_1"
        _event, processed_again = process_asaas_event(payload)
        assert processed_again is False

    monkeypatch.setenv("ASAAS_WEBHOOK_TOKEN", "a" * 40)
    client = app.test_client()
    assert client.post("/platform/webhooks/asaas", json={}).status_code == 401
    duplicate = client.post(
        "/platform/webhooks/asaas", json=payload, headers={"asaas-access-token": "a" * 40},
    )
    assert duplicate.status_code == 200
    assert duplicate.json["processed"] is False
