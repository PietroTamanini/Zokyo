import hashlib
from datetime import datetime, timezone

import pytest

from app import create_app
from app.extensions import db
from app.models import Cliente, EventoLog, OrdemServico, Organization, OSHistorico, PortalToken, Transacao, Usuario
from app.services.portal import buscar_token_portal, criar_link_portal, decidir_orcamento
from app.utils.public_links import public_token_url


def make_app():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
    return app


def seed(app):
    with app.app_context():
        organization = Organization(id=1, nome="Portal Teste", slug="portal-teste")
        user = Usuario(nome="Admin", email="portal-admin@example.com", nivel="admin", ativo=True, organization_id=1)
        user.set_senha("Senha!123")
        client = Cliente(nome="Cliente Sigiloso", telefone="47999999999", organization_id=1)
        db.session.add_all([organization, user, client])
        db.session.flush()
        service_order = OrdemServico(
            organization_id=1, cliente_id=client.id, usuario_id=user.id,
            tipo_aparelho="Notebook", marca="Dell", modelo="XPS",
            numero_serie="SERIE-SECRETA", defeito_alegado="Nao liga",
            defeito_encontrado="DIAGNOSTICO INTERNO", valor_servico=200, valor_pecas=50,
            observacoes="OBSERVACAO INTERNA",
            status="aguardando_aprovacao",
        )
        db.session.add(service_order)
        db.session.commit()
        return user.id, service_order.id


def test_links_da_empresa_usam_dominio_canonico():
    app = make_app()
    seed(app)
    app.config.update(PUBLIC_BASE_URL="https://plataforma.example.test", TENANT_BASE_DOMAIN="example.test")
    with app.test_request_context("/", base_url="https://origem-invalida.example.test"):
        assert public_token_url("portal.publico", "token-ficticio", 1) == (
            "https://portal-teste.example.test/portal/os/token-ficticio"
        )
        assert public_token_url("usuarios.aceitar_convite", "token-ficticio", 1) == (
            "https://portal-teste.example.test/convite/token-ficticio"
        )


def test_links_publicos_respeitam_empresa_do_dominio():
    app = make_app()
    app.config["TENANT_BASE_DOMAIN"] = "example.test"
    user_id, order_id = seed(app)
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="outra", subdomain="outra"))
        raw = criar_link_portal(db.session.get(OrdemServico, order_id), db.session.get(Usuario, user_id), "tracking")
        db.session.commit()
    client = app.test_client()
    for suffix in ("", "/pdf"):
        path = f"/portal/os/{raw}{suffix}"
        assert client.get(path, base_url="https://portal-teste.example.test").status_code == 200
        assert client.get(path, base_url="https://outra.example.test").status_code == 404


def test_decisao_rele_o_token_revogado_antes_de_gravar():
    app = make_app()
    user_id, order_id = seed(app)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        raw = criar_link_portal(order, db.session.get(Usuario, user_id), "budget")
        db.session.commit()
        token = buscar_token_portal(raw)
        PortalToken.query.filter_by(id=token.id).update(
            {"revogado_em": datetime.now(timezone.utc)}, synchronize_session=False,
        )
        assert token.revogado_em is None
        with pytest.raises(ValueError, match="revogado"):
            decidir_orcamento(token, "approved")
        assert order.orcamento_status is None


def test_decisao_rejeita_token_removido_apos_leitura():
    app = make_app()
    user_id, order_id = seed(app)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        raw = criar_link_portal(order, db.session.get(Usuario, user_id), "budget")
        db.session.commit()
        token = buscar_token_portal(raw)
        PortalToken.query.filter_by(id=token.id).delete(synchronize_session=False)
        with pytest.raises(ValueError, match="não foi encontrado"):
            decidir_orcamento(token, "approved")
        assert order.orcamento_status is None


def test_portal_retorna_404_se_token_some_durante_decisao(monkeypatch):
    app = make_app()
    user_id, order_id = seed(app)
    with app.app_context():
        raw = criar_link_portal(db.session.get(OrdemServico, order_id), db.session.get(Usuario, user_id), "budget")
        db.session.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["_csrf_token"] = "portal-csrf"

    def withdraw(token, *_args, **_kwargs):
        monkeypatch.setattr("app.routes.portal.buscar_token_portal", lambda *_: None)
        raise ValueError("fixture token became unavailable")

    monkeypatch.setattr("app.routes.portal.decidir_orcamento", withdraw)
    response = client.post(f"/portal/os/{raw}", data={"decisao": "approved", "_csrf_token": "portal-csrf"})
    assert response.status_code == 404


def test_link_publico_nao_exibe_os_excluida():
    app = make_app()
    user_id, order_id = seed(app)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        raw = criar_link_portal(order, db.session.get(Usuario, user_id), "budget")
        order.deletado_em = datetime.now(timezone.utc)
        db.session.commit()
        with pytest.raises(ValueError, match="encontrada"):
            criar_link_portal(order, db.session.get(Usuario, user_id), "tracking")
    client = app.test_client()
    assert client.get(f"/portal/os/{raw}").status_code == 404
    invalid_pdf = client.get(f"/portal/os/{raw}/pdf")
    assert invalid_pdf.status_code == 404
    assert invalid_pdf.cache_control.no_store
    assert invalid_pdf.headers["Referrer-Policy"] == "no-referrer"


@pytest.mark.parametrize("disabled", ["cliente", "empresa"])
def test_cadastro_inativo_bloqueia_acesso_a_links_publicos(disabled):
    app = make_app()
    user_id, order_id = seed(app)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        user = db.session.get(Usuario, user_id)
        raw = criar_link_portal(order, user, "budget")
        db.session.commit()
        if disabled == "cliente":
            order.cliente.ativo = False
        else:
            db.session.get(Organization, order.organization_id).ativo = False
        db.session.commit()
        with pytest.raises(ValueError, match="encontrada"):
            criar_link_portal(order, user, "tracking")
    client = app.test_client()
    assert client.get(f"/portal/os/{raw}").status_code == 404
    assert client.get(f"/portal/os/{raw}/pdf").status_code == 404


def test_portal_armazena_so_hash_e_nao_expoe_dados_internos():
    app = make_app()
    user_id, os_id = seed(app)
    with app.app_context():
        raw = criar_link_portal(db.session.get(OrdemServico, os_id), db.session.get(Usuario, user_id), "budget")
        db.session.add(OSHistorico(
            organization_id=1, os_id=os_id, usuario_id=user_id,
            status_novo="em_reparo", justificativa="JUSTIFICATIVA INTERNA",
        ))
        db.session.commit()
        stored = PortalToken.query.one()
        assert stored.token_hash == hashlib.sha256(raw.encode()).hexdigest()
        assert raw not in stored.token_hash

    response = app.test_client().get(f"/portal/os/{raw}")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store, private"
    assert "R$ 250,00" in body
    assert "SERIE-SECRETA" not in body
    assert "DIAGNOSTICO INTERNO" not in body
    assert "Cliente Sigiloso" not in body
    assert "JUSTIFICATIVA INTERNA" not in body
    assert "Em Reparo" in body
    assert "Baixar comprovante" in body

    pdf = app.test_client().get(f"/portal/os/{raw}/pdf")
    assert pdf.status_code == 200
    assert pdf.mimetype == "application/pdf"
    assert pdf.cache_control.no_store and pdf.cache_control.private
    assert pdf.headers["Referrer-Policy"] == "no-referrer"
    assert "noindex" in pdf.headers["X-Robots-Tag"]
    assert pdf.data.startswith(b"%PDF")
    assert b"SERIE-SECRETA" not in pdf.data
    assert b"DIAGNOSTICO INTERNO" not in pdf.data


def test_aprovacao_e_idempotente_e_registra_transicao():
    app = make_app()
    user_id, os_id = seed(app)
    with app.app_context():
        raw = criar_link_portal(db.session.get(OrdemServico, os_id), db.session.get(Usuario, user_id), "budget")
        db.session.commit()

    client = app.test_client()
    with client.session_transaction() as session:
        session["_csrf_token"] = "portal-csrf"
    first = client.post(f"/portal/os/{raw}", data={"decisao": "approved", "_csrf_token": "portal-csrf"})
    assert first.status_code == 302
    second = client.post(f"/portal/os/{raw}", data={"decisao": "rejected", "_csrf_token": "portal-csrf"})
    assert second.status_code == 409
    with app.app_context():
        service_order = db.session.get(OrdemServico, os_id)
        token = PortalToken.query.one()
        assert service_order.orcamento_status == "approved"
        assert service_order.status == "em_reparo"
        assert token.usado_em is not None
        assert OSHistorico.query.filter_by(os_id=os_id, status_novo="em_reparo").count() == 1
        denied_event = EventoLog.query.filter_by(modulo="portal", tipo="seguranca").one()
        assert denied_event.organization_id == 1
        assert denied_event.operacao == f"Decisao publica rejeitada na OS #{os_id}"
        assert denied_event.descricao == "acao=orcamento"
        combined = f"{denied_event.operacao or ''} {denied_event.descricao or ''}"
        assert raw not in combined
        assert "Cliente Sigiloso" not in combined
        assert "DIAGNOSTICO INTERNO" not in combined
        replacement = criar_link_portal(service_order, db.session.get(Usuario, user_id), "budget")
        db.session.commit()

    assert client.get(f"/portal/os/{replacement}").status_code == 200
    denied = client.post(f"/portal/os/{replacement}", data={"decisao": "rejected", "_csrf_token": "portal-csrf"})
    assert denied.status_code == 409
    with app.app_context():
        assert db.session.get(OrdemServico, os_id).orcamento_status == "approved"
        assert OSHistorico.query.filter_by(os_id=os_id, status_novo="em_reparo").count() == 1


def test_novo_link_revoga_o_anterior():
    app = make_app()
    user_id, os_id = seed(app)
    with app.app_context():
        user = db.session.get(Usuario, user_id)
        service_order = db.session.get(OrdemServico, os_id)
        old = criar_link_portal(service_order, user, "tracking")
        db.session.commit()
        new = criar_link_portal(service_order, user, "tracking")
        db.session.commit()

    client = app.test_client()
    assert client.get(f"/portal/os/{old}").status_code == 404
    assert client.get(f"/portal/os/{new}").status_code == 200


def test_api_client_usa_token_portal_e_isola_cliente():
    app = make_app()
    user_id, os_id = seed(app)
    with app.app_context():
        user = db.session.get(Usuario, user_id)
        service_order = db.session.get(OrdemServico, os_id)
        raw = criar_link_portal(service_order, user, "client")
        other_client = Cliente(nome="Outro Cliente", telefone="4711111111", organization_id=1)
        db.session.add(other_client)
        db.session.flush()
        other_order = OrdemServico(
            organization_id=1,
            cliente_id=other_client.id,
            usuario_id=user.id,
            tipo_aparelho="Celular",
            defeito_alegado="Tela quebrada",
            status="recepcao",
        )
        charge = Transacao(
            organization_id=1,
            os_id=service_order.id,
            tipo="receita",
            categoria="servico",
            descricao="OS portal",
            valor=250,
            status="pendente",
            payment_payload="PIX-COPIA-COLA-SENSIVEL",
            payment_barcode="CODIGO-COBRANCA-CLIENTE",
        )
        db.session.add_all([other_order, charge])
        db.session.commit()
        other_order_id = other_order.id

    client = app.test_client()
    assert client.get("/api/v1/client").status_code == 401
    auth = client.post("/api/v1/client/auth", json={"portal_token": raw})
    assert auth.status_code == 200
    assert auth.json["cliente"]["nome"] == "Cliente Sigiloso"
    assert "observacoes" not in auth.json["os"]
    assert "OBSERVACAO INTERNA" not in auth.get_data(as_text=True)

    assert client.get(f"/api/v1/client?portal_token={raw}").status_code == 401

    headers = {"Authorization": f"Bearer {raw}"}
    orders = client.get("/api/v1/client/os", headers=headers)
    assert orders.status_code == 200
    assert [item["id"] for item in orders.json["result"]["Os"]] == [os_id]
    assert "observacoes" not in orders.json["result"]["Os"][0]
    assert "OBSERVACAO INTERNA" not in orders.get_data(as_text=True)
    assert client.get(f"/api/v1/client/os/{other_order_id}", headers=headers).status_code == 404

    compras = client.get("/api/v1/client/compras", headers=headers)
    assert compras.status_code == 200
    assert compras.json["result"]["Compras"][0]["descricao"] == "OS portal"
    assert compras.json["result"]["Compras"][0]["payment_barcode"] == "CODIGO-COBRANCA-CLIENTE"
    assert "payment_payload" not in compras.json["result"]["Compras"][0]
    assert "PIX-COPIA-COLA-SENSIVEL" not in compras.get_data(as_text=True)
    cobrancas = client.get("/api/v1/client/cobrancas", headers=headers)
    assert cobrancas.status_code == 200
    assert cobrancas.json["result"][0]["status"] == "pendente"
    assert "payment_payload" not in cobrancas.json["result"][0]

    created = client.post("/api/v1/client/os", headers=headers, json={
        "descricaoProduto": "Tablet",
        "defeito": "Nao carrega",
    })
    assert created.status_code == 201
    assert created.json["result"]["equipamento"] == "Tablet"


def test_api_publica_consulta_os_por_numero_e_documento_sem_vazar_dados():
    app = make_app()
    _user_id, os_id = seed(app)
    with app.app_context():
        service_order = db.session.get(OrdemServico, os_id)
        service_order.numero = 2668
        service_order.cliente.cpf = "12345678909"
        db.session.commit()

    client = app.test_client()
    response = client.post(
        "/api/public/os-consulta",
        json={"numero": "2668", "documento": "123.456.789-09"},
        headers={"Origin": "https://djtechinfo.com.br"},
    )
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "https://djtechinfo.com.br"
    assert response.json["status"] is True
    assert response.json["result"]["numero"] == "2668"
    assert response.json["result"]["cliente"] == "Cliente"
    assert response.json["result"]["equipamento"] == "Notebook Dell XPS"
    assert "SERIE-SECRETA" not in response.get_data(as_text=True)
    assert "DIAGNOSTICO INTERNO" not in response.get_data(as_text=True)

    wrong = client.post("/api/public/os-consulta", json={"numero": "2668", "documento": "000.000.000-00"})
    assert wrong.status_code == 400
    assert wrong.json["message"] == "CPF inválido"
