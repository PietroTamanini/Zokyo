"""Limites financeiros e de autorização da API autenticada pelo portal."""
from datetime import datetime, timedelta, timezone

import pytest
from test_portal import make_app, seed

from app.extensions import db
from app.models import Cliente, OrdemServico, Organization, PortalToken, Transacao, Usuario
from app.services.portal import criar_link_portal


@pytest.fixture
def portal():
    app = make_app()
    app.config.update(RATE_LIMIT_ENABLED=False)
    user_id, order_id = seed(app)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        raw = criar_link_portal(order, db.session.get(Usuario, user_id), "client")
        archived = OrdemServico(organization_id=1, cliente_id=order.cliente_id, usuario_id=user_id,
            tipo_aparelho="Arquivo", status="recepcao", deletado_em=datetime.now(timezone.utc))
        db.session.add(archived)
        db.session.flush()
        rows = [
            Transacao(organization_id=1, os_id=order_id, tipo="receita", valor=50,
                descricao="Cobrança do cliente", status="pendente"),
            Transacao(organization_id=1, os_id=order_id, tipo="despesa", valor=20,
                descricao="CUSTO INTERNO SIGILOSO", status="pendente"),
            Transacao(organization_id=1, os_id=archived.id, tipo="receita", valor=30,
                descricao="OS EXCLUIDA", status="pendente"),
        ]
        db.session.add_all(rows)
        db.session.commit()
        ids = [row.id for row in rows]
    yield app, {"Authorization": f"Bearer {raw}"}, ids
    with app.app_context():
        db.session.remove()
        db.drop_all()


def test_summary_excludes_internal_expenses_and_deleted_orders(portal):
    app, headers, ids = portal
    response = app.test_client().get("/api/v1/client", headers=headers)
    assert response.status_code == 200
    assert [row["id"] for row in response.json["result"]["compras"]] == [ids[0]]
    assert "CUSTO INTERNO" not in response.get_data(as_text=True)
    assert "OS EXCLUIDA" not in response.get_data(as_text=True)


def test_authorized_order_detail_preserves_public_field_whitelist(portal):
    app, headers, ids = portal
    with app.app_context():
        order_id = db.session.get(Transacao, ids[0]).os_id
    response = app.test_client().get(f"/api/v1/client/os/{order_id}", headers=headers)
    assert response.status_code == 200
    assert response.json["result"]["os"]["id"] == order_id
    assert "observacoes" not in response.json["result"]["os"]


@pytest.mark.parametrize("collection,key", [("compras", "Compras"), ("cobrancas", None)])
def test_financial_collections_and_details_hide_deleted_orders(portal, collection, key):
    app, headers, ids = portal
    client = app.test_client()
    response = client.get(f"/api/v1/client/{collection}", headers=headers)
    assert response.status_code == 200
    rows = response.json["result"][key] if key else response.json["result"]
    assert [row["id"] for row in rows] == [ids[0]]
    assert client.get(f"/api/v1/client/{collection}/{ids[0]}", headers=headers).status_code == 200
    for hidden_id in ids[1:]:
        assert client.get(f"/api/v1/client/{collection}/{hidden_id}", headers=headers).status_code == 404


@pytest.mark.parametrize("method,path", [
    ("post", "/api/v1/client/auth"), ("get", "/api/v1/client"),
    ("get", "/api/v1/client/os"), ("post", "/api/v1/client/os"),
    ("get", "/api/v1/client/os/1"), ("get", "/api/v1/client/compras"),
    ("get", "/api/v1/client/cobrancas"),
])
def test_invalid_token_never_exposes_client_data(portal, method, path):
    app, _, _ = portal
    response = getattr(app.test_client(), method)(path, headers={"X-Portal-Token": "invalid"})
    assert response.status_code == 401
    assert response.json == {"status": False, "message": "Token inválido ou expirado"}


@pytest.mark.parametrize("invalidity", ["expired", "revoked", "missing_order", "deleted_order",
    "wrong_token_tenant", "missing_client", "wrong_client_tenant"])
def test_inconsistent_or_expired_token_cannot_authenticate_or_create_order(portal, invalidity):
    app, headers, _ = portal
    with app.app_context():
        token = PortalToken.query.one()
        order = db.session.get(OrdemServico, token.os_id)
        if invalidity == "expired":
            token.expira_em = datetime.now(timezone.utc) - timedelta(seconds=1)
        elif invalidity == "revoked":
            token.revogado_em = datetime.now(timezone.utc)
        elif invalidity == "missing_order":
            token.os_id = 999999
        elif invalidity == "deleted_order":
            order.deletado_em = datetime.now(timezone.utc)
        elif invalidity == "wrong_token_tenant":
            db.session.add(Organization(id=2, nome="Outra", slug="outra-portal"))
            token.organization_id = 2
        elif invalidity == "missing_client":
            order.cliente_id = 999999
        else:
            db.session.add(Organization(id=2, nome="Outra", slug="outra-portal"))
            other = Cliente(organization_id=2, nome="Cliente externo")
            db.session.add(other)
            db.session.flush()
            order.cliente_id = other.id
        db.session.commit()
        before = OrdemServico.query.count()
    client = app.test_client()
    assert client.post("/api/v1/client/auth", headers=headers).status_code == 401
    assert client.post("/api/v1/client/os", headers=headers,
        json={"descricaoProduto": "Novo"}).status_code == 401
    with app.app_context():
        assert OrdemServico.query.count() == before


def test_order_creation_requires_description_and_creator_from_token_tenant(portal):
    app, headers, _ = portal
    client = app.test_client()
    assert client.post("/api/v1/client/os", headers=headers, json={}).status_code == 400
    with app.app_context():
        token = PortalToken.query.one()
        token.criado_por_id = 999999
        db.session.commit()
        before = OrdemServico.query.count()
    assert client.post("/api/v1/client/os", headers=headers,
        json={"descricaoProduto": "Novo"}).status_code == 401
    with app.app_context():
        assert OrdemServico.query.count() == before


@pytest.mark.parametrize("source", ["header", "body_token", "body_portal_token"])
def test_portal_token_supported_sources(portal, source):
    app, headers, _ = portal
    raw = headers["Authorization"].split()[1]
    kwargs = {"headers": {"X-Portal-Token": raw}} if source == "header" else {
        "json": {"portal_token" if source == "body_portal_token" else "token": raw}}
    response = app.test_client().post("/api/v1/client/auth", **kwargs)
    assert response.status_code == 200
    assert response.json["cliente"]["nome"] == "Cliente Sigiloso"


def test_financial_reads_preserve_other_clients_and_tenants(portal):
    app, headers, ids = portal
    with app.app_context():
        own_order = db.session.get(OrdemServico, PortalToken.query.one().os_id)
        db.session.add(Organization(id=2, nome="Externa", slug="externa-portal"))
        others = [Cliente(organization_id=1, nome="Outro cliente"),
                  Cliente(organization_id=2, nome="Outra assistência")]
        db.session.add_all(others)
        db.session.flush()
        external_rows = []
        for other in others:
            order = OrdemServico(organization_id=other.organization_id, cliente_id=other.id,
                usuario_id=own_order.usuario_id, tipo_aparelho="Externo")
            db.session.add(order)
            db.session.flush()
            external_rows.append(Transacao(organization_id=other.organization_id, os_id=order.id,
                tipo="receita", status="pendente", valor=777, descricao="EXTERNA"))
        external_rows.append(Transacao(organization_id=2, os_id=own_order.id, tipo="receita",
            status="pendente", valor=888, descricao="VINCULO INCONSISTENTE"))
        db.session.add_all(external_rows)
        db.session.commit()
        external_ids = [row.id for row in external_rows]
        before = Transacao.query.count()
    client = app.test_client()
    for collection in ("compras", "cobrancas"):
        listing = client.get(f"/api/v1/client/{collection}", headers=headers)
        assert listing.status_code == 200
        assert "EXTERNA" not in listing.get_data(as_text=True)
        assert "INCONSISTENTE" not in listing.get_data(as_text=True)
        for item_id in external_ids:
            assert client.get(f"/api/v1/client/{collection}/{item_id}", headers=headers).status_code == 404
    summary = client.get("/api/v1/client", headers=headers)
    assert [row["id"] for row in summary.json["result"]["compras"]] == [ids[0]]
    with app.app_context():
        assert Transacao.query.count() == before
        assert [db.session.get(Transacao, item_id).valor for item_id in external_ids] == [777, 777, 888]
