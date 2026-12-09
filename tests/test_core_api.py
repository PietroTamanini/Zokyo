import os
from datetime import datetime

import pytest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key")

from zokyo_test_support import platform_client

from app import create_app
from app.extensions import db
from app.models import (
    Cliente,
    EventoLog,
    Fornecedor,
    InventoryMovement,
    OrdemServico,
    Organization,
    StockReservation,
    Transacao,
    Usuario,
    proximo_numero_os,
)


def make_client():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        organization = Organization(id=1, nome="Teste", slug="test")
        admin = Usuario(organization_id=1, nome="Admin", email="admin@api.test", nivel="admin", ativo=True)
        admin.set_senha("Senha!123")
        db.session.add_all([organization, admin])
        db.session.commit()
        admin_id = admin.id
    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["perfil"] = "admin"
        session["usuario_nome"] = "Admin"
        session["_last_active"] = 9999999999
        session["_csrf_token"] = "csrf-api"
    return app, client


def test_os_number_reservation_increments_atomically_per_organization():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        first = Organization(nome="Primeira", slug="primeira")
        second = Organization(nome="Segunda", slug="segunda")
        db.session.add_all([first, second])
        db.session.flush()

        assert proximo_numero_os(first.id) == 1
        assert proximo_numero_os(first.id) == 2
        assert proximo_numero_os(second.id) == 1
        with pytest.raises(LookupError, match="não encontrada"):
            proximo_numero_os(999999)
        db.session.commit()
        assert proximo_numero_os(first.id) == 3
        assert proximo_numero_os(second.id) == 2
        db.session.rollback()
        db.session.remove()
        db.drop_all()


def request_json(client, method, path, payload=None):
    return client.open(
        path,
        method=method,
        json=payload,
        headers={"X-CSRFToken": "csrf-api"},
    )


def test_convite_publico_invalido_nao_e_redirecionado_pelo_primeiro_acesso():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.drop_all()
        db.create_all()

    response = app.test_client().get("/convite/token-invalido")

    assert response.status_code == 410


def test_fluxo_crud_central_integrado():
    _app, client = make_client()
    response = request_json(client, "POST", "/api/clientes", {
        "nome": "Cliente Integrado", "telefone": "47999999999", "uf": "SC",
    })
    assert response.status_code == 201, response.get_data(as_text=True)
    cliente_id = response.get_json()["id"]

    response = request_json(client, "POST", "/api/fornecedores", {"nome": "Fornecedor Integrado"})
    assert response.status_code == 201
    fornecedor_id = response.get_json()["id"]

    response = request_json(client, "POST", "/api/pecas", {
        "nome": "Fonte Integrada", "quantidade": 3, "custo": 100, "margem": 20,
        "fornecedor_id": fornecedor_id,
    })
    assert response.status_code == 201
    peca_id = response.get_json()["id"]

    response = request_json(client, "POST", "/api/os", {
        "cliente_id": cliente_id, "tipo_aparelho": "Notebook", "defeito_alegado": "Nao liga",
        "valor_servico": 150, "prio": "urgente",
    })
    assert response.status_code == 201, response.get_data(as_text=True)
    os_id = response.get_json()["id"]

    reservation = request_json(client, "POST", f"/api/os/{os_id}/reservas", {
        "peca_id": peca_id, "quantidade": 1,
    })
    assert reservation.status_code == 201

    assert request_json(client, "POST", f"/api/os/{os_id}/pecas", {
        "peca_id": peca_id, "quantidade": 1, "valor_unitario": 120,
    }).status_code == 200

    response = request_json(client, "POST", "/api/transacoes", {
        "os_id": os_id, "tipo": "receita", "valor": 270, "status": "pago",
        "descricao": "Pagamento integrado",
    })
    assert response.status_code == 201
    now = datetime.now()
    resumo = client.get(f"/api/transacoes/resumo?mes={now.month}&ano={now.year}")
    assert resumo.status_code == 200
    assert resumo.get_json()["receitas"] == 270

    os_payload = client.get(f"/api/os/{os_id}").get_json()
    assert os_payload["valor_pecas"] == 120
    assert os_payload["pecas"][0]["quantidade"] == 1

    response = request_json(client, "DELETE", f"/api/clientes/{cliente_id}")
    assert response.status_code == 200
    with _app.app_context():
        assert db.session.get(Cliente, cliente_id).ativo is False
        assert db.session.get(OrdemServico, os_id) is not None
        assert Transacao.query.filter_by(os_id=os_id).count() == 1
        assert InventoryMovement.query.filter_by(part_id=peca_id).count() == 2
        assert StockReservation.query.filter_by(part_id=peca_id, status="consumed").count() == 1


def test_ajuste_de_estoque_exige_justificativa_e_gera_livro():
    app, client = make_client()
    response = request_json(client, "POST", "/api/pecas", {"nome": "Memoria", "quantidade": 2})
    part_id = response.get_json()["id"]
    assert request_json(client, "POST", f"/api/pecas/{part_id}/ajuste-estoque", {"delta": 1}).status_code == 400
    response = request_json(client, "POST", f"/api/pecas/{part_id}/ajuste-estoque", {
        "delta": 3, "justificativa": "Contagem de inventario",
    })
    assert response.status_code == 200
    assert response.get_json()["quantidade"] == 5
    with app.app_context():
        movement = InventoryMovement.query.filter_by(part_id=part_id, movement_type="adjustment").one()
        assert (movement.quantity_before, movement.quantity_after) == (2, 5)
        event = EventoLog.query.filter_by(modulo="estoque", tipo="ajuste").one()
        assert event.organization_id == 1
        assert event.operacao == f"Estoque da peca #{part_id} ajustado"
        assert event.descricao == "delta=3"
        assert "Contagem de inventario" not in f"{event.operacao} {event.descricao}"


def test_entrada_por_lote_calcula_custo_medio_e_registra_validade():
    app, client = make_client()
    part = request_json(client, "POST", "/api/pecas", {
        "nome": "SSD", "quantidade": 10, "custo": 10,
    }).get_json()
    response = request_json(client, "POST", f"/api/pecas/{part['id']}/lotes", {
        "codigo": "LOTE-2026-01", "quantidade": 10, "custo_unitario": 20,
        "localizacao": "A-01", "validade": "2027-12-31", "justificativa": "Compra fornecedor",
    })
    assert response.status_code == 201
    payload = response.get_json()
    assert payload["peca"]["quantidade"] == 20
    assert payload["peca"]["custo"] == 15
    assert payload["lote"]["codigo"] == "LOTE-2026-01"
    assert payload["lote"]["validade"].startswith("2027-12-31")
    with app.app_context():
        movement = InventoryMovement.query.filter_by(movement_type="lot_receipt").one()
        assert movement.lot_id == payload["lote"]["id"]
        event = EventoLog.query.filter_by(modulo="estoque", tipo="recebimento").one()
        assert event.organization_id == 1
        assert event.operacao == f"Lote #{payload['lote']['id']} recebido para peca #{part['id']}"
        assert event.descricao == "quantidade=10"
        assert "Compra fornecedor" not in f"{event.operacao} {event.descricao}"


def test_crud_estoque_api_gera_eventos_gerais():
    app, client = make_client()
    created = request_json(client, "POST", "/api/pecas", {
        "nome": "Bateria",
        "quantidade": 0,
        "custo": 80,
    })
    assert created.status_code == 201
    part_id = created.get_json()["id"]
    updated = request_json(client, "PUT", f"/api/pecas/{part_id}", {
        "nome": "Bateria sigilosa",
        "codigo": "BAT-1",
    })
    assert updated.status_code == 200
    removed = request_json(client, "DELETE", f"/api/pecas/{part_id}")
    assert removed.status_code == 200

    with app.app_context():
        events = EventoLog.query.filter_by(modulo="estoque").order_by(EventoLog.id).all()
        assert [event.tipo for event in events] == ["criacao", "edicao", "exclusao"]
        assert {event.organization_id for event in events} == {1}
        assert events[1].operacao == f"Peca #{part_id} atualizada"
        assert events[2].operacao == f"Peca #{part_id} removida"
        combined = " ".join(f"{event.operacao or ''} {event.descricao or ''}" for event in events)
        assert "Bateria sigilosa" not in combined


def test_financeiro_rejeita_parcelamento_invalido_sem_gravar():
    _, client = make_client()
    before = client.get("/api/transacoes").get_json()
    payload = {"tipo": "receita", "valor": 100, "descricao": "Contrato", "parcelas": 2}
    assert request_json(client, "POST", "/api/transacoes", {
        **payload, "comissao_percentual": "NaN",
    }).status_code == 400
    assert request_json(client, "POST", "/api/transacoes", {
        **payload, "data_vencimento": "9999-12-01",
    }).status_code == 400
    assert client.get("/api/transacoes").get_json() == before


def test_financeiro_parcela_concilia_calcula_dre_e_exporta():
    app, client = make_client()
    response = request_json(client, "POST", "/api/transacoes", {
        "tipo": "receita", "valor": 100, "status": "pago", "descricao": "Contrato",
        "parcelas": 3, "recorrencia": "mensal", "comissao_percentual": 10,
        "data_pagamento": datetime.now().isoformat(),
    })
    assert response.status_code == 201
    transactions = response.get_json()["transactions"]
    assert len(transactions) == 3
    assert round(sum(item["valor"] for item in transactions), 2) == 100
    first_id = transactions[0]["id"]
    reconciled = request_json(client, "POST", f"/api/transacoes/{first_id}/conciliar", {
        "referencia": "extrato-001",
    })
    assert reconciled.status_code == 200
    assert reconciled.get_json()["conciliacao_ref"] == "extrato-001"
    dre = client.get("/api/transacoes/dre").get_json()
    assert dre["receita_bruta"] == 100
    assert dre["comissoes"] == 10
    with app.app_context():
        from app.models import Transacao

        item = db.session.get(Transacao, first_id)
        item.categoria = "  +1"
        item.conciliacao_ref = "@extrato-001"
        db.session.commit()
    export = client.get("/api/transacoes/contabilidade.csv")
    assert export.status_code == 200
    assert b";'  +1;" in export.data
    assert b";'@extrato-001" in export.data


def test_exportacoes_legadas_exigem_permissoes_do_relatorio_e_financeiro():
    app, client = make_client()
    with app.app_context():
        user = Usuario.query.one()
        user.nivel = "consulta"
        db.session.commit()
    with client.session_transaction() as state:
        state["nivel"] = state["perfil"] = "consulta"
    assert client.get("/relatorios/clientes").status_code == 403
    assert client.get("/relatorios/financeiroRapid").status_code == 403
    with app.app_context():
        user = Usuario.query.one()
        user.permissoes_extra = ["relatorios.export"]
        db.session.commit()
    assert client.get("/relatorios/clientes").status_code == 200
    assert client.get("/relatorios/financeiroRapid").status_code == 403


def test_crud_financeiro_api_gera_evento_log_sem_descricao_livre():
    app, client = make_client()
    response = request_json(client, "POST", "/api/transacoes", {
        "tipo": "despesa",
        "valor": 50,
        "status": "pendente",
        "descricao": "Documento sensivel 123.456.789-09",
    })
    assert response.status_code == 201
    transaction_id = response.get_json()["id"]

    updated = request_json(client, "PUT", f"/api/transacoes/{transaction_id}", {
        "status": "pago",
        "descricao": "Token secreto atualizado",
    })
    assert updated.status_code == 200
    removed = request_json(client, "DELETE", f"/api/transacoes/{transaction_id}")
    assert removed.status_code == 200

    with app.app_context():
        events = EventoLog.query.order_by(EventoLog.id).all()
        financial_events = [event for event in events if event.modulo == "financeiro"]
        assert [event.tipo for event in financial_events] == ["criacao", "edicao", "exclusao"]
        assert {event.organization_id for event in financial_events} == {1}
        combined = " ".join(
            f"{event.operacao or ''} {event.descricao or ''}" for event in financial_events
        )
        assert "Documento sensivel" not in combined
        assert "123.456.789-09" not in combined
        assert "Token secreto" not in combined


def test_checklist_versionado_snapshot_e_aceite_da_os():
    app, client = make_client()
    template = request_json(client, "POST", "/api/checklists", {
        "categoria": "Notebook", "itens": ["Carcaca sem avarias", "Fonte recebida"],
    })
    assert template.status_code == 201
    customer = request_json(client, "POST", "/api/clientes", {"nome": "Cliente Checklist"}).get_json()
    payload = {"cliente_id": customer["id"], "tipo_aparelho": "Notebook", "defeito_alegado": "Nao liga"}
    without_selection = request_json(client, "POST", "/api/os", payload)
    assert without_selection.status_code == 201
    assert without_selection.get_json()["checklist_snapshot"] == []
    assert request_json(client, "POST", "/api/os", {**payload, "checklist_template_id": 999999}).status_code == 400
    order = request_json(client, "POST", "/api/os", {
        **payload, "checklist_template_id": template.get_json()["id"],
    }).get_json()
    assert order["checklist_snapshot"] == ["Carcaca sem avarias", "Fonte recebida"]
    result = request_json(client, "PUT", f"/api/os/{order['id']}/checklist", {
        "respostas": {"Carcaca sem avarias": True, "Fonte recebida": False},
    })
    assert result.status_code == 200
    accepted = request_json(client, "POST", f"/api/os/{order['id']}/autorizacao", {
        "aceito": True, "aceito_por": "Cliente Checklist",
    })
    assert accepted.status_code == 200
    assert accepted.get_json()["authorization_accepted_at"]
    with app.app_context():
        stored = db.session.get(OrdemServico, order["id"])
        assert stored.checklist_answers["Carcaca sem avarias"] is True


def test_template_de_mensagem_e_versionado_por_evento_e_canal():
    app, _tenant = make_client()
    client = platform_client(app, "csrf-api")
    first = request_json(client, "POST", "/api/message-templates", {
        "organization_id": 1, "event_type": "os_status_pronto", "channel": "email",
        "subject": "OS {{os_id}} pronta", "body": "Ola {{cliente}}, seu {{equipamento}} esta pronto.",
    })
    second = request_json(client, "POST", "/api/message-templates", {
        "organization_id": 1, "event_type": "os_status_pronto", "channel": "email",
        "subject": "Atualizacao {{os_id}}", "body": "Novo texto para {{cliente}}.",
    })
    assert first.status_code == second.status_code == 201
    assert first.get_json()["version"] == 1
    assert second.get_json()["version"] == 2
    templates = client.get("/api/message-templates?organization_id=1").get_json()
    assert sum(item["active"] for item in templates) == 1


def test_convite_continua_disponivel_quando_envio_falha(monkeypatch, caplog):
    app, client = make_client()

    def fail(*_args):
        raise RuntimeError("detalhe-privado-do-convite")

    monkeypatch.setattr("app.utils.email_delivery.send_email", fail)
    app.logger.addHandler(caplog.handler)
    try:
        response = request_json(client, "POST", "/api/usuarios/convites", {
            "email": "convidado@example.com", "nivel": "operacional",
        })
    finally:
        app.logger.removeHandler(caplog.handler)
    assert response.status_code == 201
    assert "/convite/" in response.json["link"]
    assert response.json["delivery"]["sucesso"] is False
    assert "Falha no envio de convite: RuntimeError" in caplog.text
    assert "detalhe-privado-do-convite" not in caplog.text


def test_convite_invalido_quando_emissor_perde_papel_administrativo():
    app, client = make_client()
    response = request_json(client, "POST", "/api/usuarios/convites", {
        "email": "convidado@example.com", "nivel": "operacional",
    })
    assert response.status_code == 201
    token = response.json["link"].rsplit("/", 1)[-1]
    with app.app_context():
        from app.models import UserInvite
        from app.services.user_invites import claim_invite

        invite = UserInvite.query.one()
        invite.invited_by.nivel = "operacional"
        db.session.commit()
        assert not claim_invite(invite)
    assert app.test_client().get(f"/convite/{token}").status_code == 410


def test_troca_de_senha_limita_tentativas_por_conta():
    app, client = make_client()
    legacy = "/api/usuarios/alterar-senha"
    versioned = "/api/v1/usuarios/alterar-senha"
    for path in (legacy, versioned) * 4:
        response = request_json(client, "POST", path, {"senha_atual": "incorreta", "nova_senha": "Outra!Senha123"})
        assert response.status_code == 401
    for path in (legacy, versioned):
        response = request_json(client, "POST", path, {"senha_atual": "Senha!123", "nova_senha": "Outra!Senha123"})
        assert response.status_code == 429
        assert int(response.headers["Retry-After"]) > 0

    with app.app_context():
        operator = Usuario(organization_id=1, nome="Operador", email="limite@example.test", nivel="operacional", ativo=True)
        operator.set_senha("Senha!123")
        db.session.add(operator)
        db.session.commit()
        operator_id = operator.id
    other = app.test_client()
    with other.session_transaction() as state:
        state.update(usuario_id=operator_id, nivel="operacional", perfil="operacional", _last_active=9999999999)
        state["_csrf_token"] = "csrf-api"
    assert request_json(other, "POST", versioned, {
        "senha_atual": "Senha!123", "nova_senha": "Outra!Senha123",
    }).status_code == 200


@pytest.mark.parametrize("role", ["operacional", "financeiro", "consulta"])
def test_perfis_internos_podem_alterar_apenas_a_propria_senha(role, monkeypatch):
    app, client = make_client()
    with app.app_context():
        user = Usuario(organization_id=1, nome="Usuário", email="conta@example.test", nivel=role, ativo=True)
        user.set_senha("Senha!123")
        db.session.add(user)
        db.session.commit()
        user_id = user.id
    with client.session_transaction() as state:
        state.update(usuario_id=user_id, nivel=role, perfil=role)
    account = client.get("/api/v1/conta")
    assert account.status_code == 200
    assert account.json["id"] == user_id

    def read_only(_organization_id):
        raise PermissionError("Empresa em modo somente leitura.")

    monkeypatch.setattr("app.services.billing.assert_write_allowed", read_only)
    assert request_json(client, "POST", "/api/os", {}).status_code == 403
    for fields in ({"senha_atual": ["Senha!123"]}, {"nova_senha": 123}):
        invalid = request_json(client, "POST", "/api/v1/usuarios/alterar-senha", {
            "senha_atual": "Senha!123", "nova_senha": "Outra!Senha123", **fields,
        })
        assert invalid.status_code == 400
    response = request_json(client, "POST", "/api/v1/usuarios/alterar-senha", {
        "senha_atual": "Senha!123", "nova_senha": "Outra!Senha123", "usuario_id": 1,
    })
    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(Usuario, user_id).check_senha("Outra!Senha123")
        assert db.session.get(Usuario, 1).check_senha("Senha!123")


@pytest.mark.parametrize("change", ["inactive", "role", "email", "password"])
def test_restaurar_conta_ou_perfil_nao_reativa_sessao_antiga(change):
    from flask import session

    from app.models import UserSession
    from app.services.password_reset import criar_token, localizar_token
    from app.services.user_sessions import create_session_record

    app, client = make_client()
    with app.app_context():
        user = Usuario(organization_id=1, nome="Operador", email="operador@example.test", nivel="operacional", ativo=True)
        user.set_senha("Senha!123")
        db.session.add(user)
        db.session.flush()
        user_id = user.id
        _, token = criar_token(user, "127.0.0.1")
        with app.test_request_context():
            record = create_session_record(user)
            session_token = session["session_token"]
        db.session.commit()
        assert localizar_token(token) is not None
        record_id, security_version = record.id, user.security_version
    operator = app.test_client()
    with operator.session_transaction() as state:
        state.update(usuario_id=user_id, nivel="operacional", perfil="operacional",
                     session_token=session_token, security_version=security_version, _last_active=9999999999)
    assert operator.get("/app").status_code == 200
    path = f"/api/usuarios/{user_id}"
    updates = {
        "inactive": ({"ativo": False}, {"ativo": True}),
        "role": ({"nivel": "consulta"}, {"nivel": "operacional"}),
        "email": ({"email": "novo-operador@example.test"},),
        "password": ({"senha": "Outra!Senha123"},),
    }[change]
    for update in updates:
        assert request_json(client, "PUT", path, update).status_code == 200
    with app.app_context():
        assert (localizar_token(token) is None) == (change != "role")
        assert db.session.get(UserSession, record_id).revoked_at is not None
    assert operator.get("/app").location.endswith("/login")


def test_convites_revogados_na_alteracao_de_papel_nao_voltam_a_funcionar():
    from app.services.user_invites import create_invite

    app, client = make_client()
    with app.app_context():
        issuer = Usuario(organization_id=1, nome="Emissor", email="emissor@example.test", nivel="admin", ativo=True)
        issuer.set_senha("Senha!123")
        db.session.add(issuer)
        db.session.flush()
        issuer_id = issuer.id
        _, token = create_invite(1, "convidado@example.com", "operacional", issuer_id)
        db.session.commit()
    path = f"/api/usuarios/{issuer_id}"
    assert request_json(client, "PUT", path, {"nivel": "operacional"}).status_code == 200
    assert request_json(client, "PUT", path, {"nivel": "admin"}).status_code == 200
    assert app.test_client().get(f"/convite/{token}").status_code == 410


def test_convite_e_uso_unico_com_token_armazenado_por_hash(monkeypatch):
    app, client = make_client()
    app.config["TENANT_BASE_DOMAIN"] = "example.test"
    response = request_json(client, "POST", "/api/usuarios/convites", {
        "email": "convidado@example.com", "nivel": "operacional",
    })
    assert response.status_code == 201
    link = response.get_json()["link"]
    token = link.rsplit("/", 1)[-1]
    with app.app_context():
        from app.models import UserInvite
        db.session.add(Organization(id=2, nome="Outra", slug="outra", subdomain="outra"))
        db.session.commit()
        stored_invite = UserInvite.query.one()
        assert stored_invite.token_hash != token
        assert len(stored_invite.token_hash) == 64
        invite_id = stored_invite.id
    invited = app.test_client()
    assert invited.get(f"/convite/{token}", base_url="https://outra.example.test").status_code == 410
    assert invited.get(f"/convite/{token}", base_url="https://test.example.test").status_code == 200
    with invited.session_transaction() as current:
        current["_csrf_token"] = "invite-csrf"
    with monkeypatch.context() as patch:
        patch.setattr("app.routes.usuarios.claim_invite", lambda _invite: False)
        rejected = invited.post(f"/convite/{token}", data={
            "nome": "Usuario Convidado", "senha": "Senha!123", "_csrf_token": "invite-csrf",  # pragma: allowlist secret
        })
        assert rejected.status_code == 410
    accepted = invited.post(f"/convite/{token}", data={
        "nome": "Usuario Convidado", "senha": "Senha!123", "_csrf_token": "invite-csrf",
    })
    assert accepted.status_code == 302
    with app.app_context():
        user = Usuario.query.filter_by(email="convidado@example.com").one()
        assert user.organization_id == 1
        assert user.nivel == "operacional"
        events = EventoLog.query.filter_by(modulo="usuarios", tipo="convite").order_by(EventoLog.id).all()
        assert [event.operacao for event in events] == [
            f"Convite #{invite_id} criado",
            f"Convite #{invite_id} aceito por usuario #{user.id}",
        ]
        assert {event.organization_id for event in events} == {1}
        combined = " ".join(f"{event.operacao or ''} {event.descricao or ''}" for event in events)
        assert "convidado@example.com" not in combined
        assert token not in combined
    assert invited.get(f"/convite/{token}").status_code == 410


def test_criacao_de_convite_reverte_quando_link_nao_pode_ser_gerado(monkeypatch):
    from app.models import UserInvite

    app, client = make_client()

    def invalid_origin(*args):
        raise ValueError("fixture invalid origin")

    monkeypatch.setattr("app.routes.usuarios.public_token_url", invalid_origin)
    response = request_json(client, "POST", "/api/usuarios/convites", {
        "email": "convidado@example.com", "nivel": "operacional",
    })
    assert response.status_code == 503
    with app.app_context():
        assert UserInvite.query.count() == 0


def test_criacao_de_convite_revalida_papel_do_emissor(monkeypatch):
    from app.models import UserInvite

    app, client = make_client()

    def demote_issuer(_organization_id):
        Usuario.query.filter_by(email="admin@api.test").update({"nivel": "operacional"})

    monkeypatch.setattr("app.routes.usuarios.assert_write_allowed", demote_issuer)
    response = request_json(client, "POST", "/api/usuarios/convites", {
        "email": "convidado@example.com", "nivel": "operacional",
    })
    assert response.status_code == 403
    with app.app_context():
        assert UserInvite.query.count() == 0


def test_troca_de_senha_revalida_conta_apos_limite(monkeypatch):
    _app, client = make_client()

    def disable_account(*args, **kwargs):
        Usuario.query.filter_by(email="admin@api.test").update({"ativo": False})
        return 0

    monkeypatch.setattr("app.routes.usuarios.hit_rate_limit", disable_account)
    response = request_json(client, "POST", "/api/v1/usuarios/alterar-senha", {
        "senha_atual": "Senha!123", "nova_senha": "Outra!Senha123",  # pragma: allowlist secret
    })
    assert response.status_code == 403


def test_convite_revalida_empresa_apos_localizar_token(monkeypatch):
    from app.services.user_invites import find_valid_invite

    app, client = make_client()
    response = request_json(client, "POST", "/api/usuarios/convites", {
        "email": "convidado@example.com", "nivel": "operacional",
    })
    assert response.status_code == 201
    token = response.json["link"].rsplit("/", 1)[-1]

    def disable_organization(raw_token):
        invite = find_valid_invite(raw_token)
        db.session.get(Organization, invite.organization_id).ativo = False
        db.session.flush()
        return invite

    monkeypatch.setattr("app.routes.usuarios.find_valid_invite", disable_organization)
    assert app.test_client().get(f"/convite/{token}").status_code == 410


@pytest.mark.parametrize("concurrent_registration", [False, True])
def test_aceitar_convite_trata_colisao_de_email_no_flush(monkeypatch, concurrent_registration):
    from sqlalchemy.exc import IntegrityError

    from app.services.user_invites import claim_invite

    app, client = make_client()
    email = "convidado@example.com"
    response = request_json(client, "POST", "/api/usuarios/convites", {"email": email, "nivel": "operacional"})
    assert response.status_code == 201
    token = response.json["link"].rsplit("/", 1)[-1]
    public = app.test_client()
    with public.session_transaction() as state:
        state["_csrf_token"] = "invite-csrf"

    flush, rollback = db.session.flush, db.session.rollback

    def flush_conflict():
        monkeypatch.setattr(db.session, "flush", flush)
        raise IntegrityError("fixture", {}, RuntimeError("fixture insert rejected"))

    def rollback_with_concurrent_account():
        rollback()
        monkeypatch.setattr(db.session, "rollback", rollback)
        if concurrent_registration:
            db.session.add(Usuario(organization_id=1, email=email, nome="Existing user", nivel="consulta", senha_hash="fixture"))
            db.session.commit()

    def claim_then_conflict(invite):
        claimed = claim_invite(invite)
        monkeypatch.setattr(db.session, "flush", flush_conflict)
        monkeypatch.setattr(db.session, "rollback", rollback_with_concurrent_account)
        return claimed

    monkeypatch.setattr("app.routes.usuarios.claim_invite", claim_then_conflict)
    app.config["PROPAGATE_EXCEPTIONS"] = False
    result = public.post(f"/convite/{token}", data={
        "nome": "Usuario Convidado", "senha": "Senha!123", "_csrf_token": "invite-csrf",  # pragma: allowlist secret
    })
    assert result.status_code == (409 if concurrent_registration else 500)


def test_branding_por_organizacao_valida_cores():
    app, _tenant = make_client()
    client = platform_client(app, "csrf-api")
    response = client.post("/platform/companies/1/settings/save", data={
        "_csrf_token": "csrf-api", "nome_empresa": "Marca Tenant",
        "primary_color": "#123456", "accent_color": "#abcdef",
        "subtitulo_empresa": "Assistência técnica premium",
        "site_url": "https://example.com",
        "instagram_url": "https://instagram.com/marcateste",
        "whatsapp_publico": "(47) 99999-8888",
    })
    assert response.status_code == 302
    with app.app_context():
        from app.models import Configuracao
        config = Configuracao.query.one()
        assert config.primary_color == "#123456"
        assert config.accent_color == "#abcdef"
        assert config.subtitulo_empresa == "Assistência técnica premium"
        assert config.site_url == "https://example.com"
        assert config.instagram_url == "https://instagram.com/marcateste"
        assert config.whatsapp_publico == "47999998888"

    invalid = client.post("/platform/companies/1/settings/save", data={
        "_csrf_token": "csrf-api", "nome_empresa": "Marca Tenant",
        "primary_color": "#123456", "accent_color": "#abcdef",
        "site_url": "ftp://example.com",
    })
    assert invalid.status_code == 302


def test_chaves_estrangeiras_de_outro_tenant_sao_rejeitadas():
    app, client = make_client()
    with app.app_context():
        other = Organization(id=2, nome="Outro", slug="outro")
        db.session.add(other)
        db.session.flush()
        supplier = Fornecedor(organization_id=2, nome="Fornecedor externo")
        db.session.add(supplier)
        db.session.commit()
        supplier_id = supplier.id
    response = request_json(client, "POST", "/api/pecas", {
        "nome": "Peca invalida", "quantidade": 1, "custo": 1,
        "margem": 1, "fornecedor_id": supplier_id,
    })
    assert response.status_code == 400


def test_perfil_consulta_nao_executa_mutacoes_operacionais():
    app, client = make_client()
    with app.app_context():
        user = Usuario.query.filter_by(email="admin@api.test").one()
        user.nivel = "consulta"
        db.session.commit()
    with client.session_transaction() as session:
        session["nivel"] = "consulta"
        session["perfil"] = "consulta"
    assert request_json(client, "POST", "/api/clientes", {"nome": "Bloqueado"}).status_code == 403
    assert request_json(client, "POST", "/api/os", {"cliente_id": 1}).status_code == 403
    assert request_json(client, "POST", "/api/whatsapp/teste", {"numero": "47999999999"}).status_code == 403
