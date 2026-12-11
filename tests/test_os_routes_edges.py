import io
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app import create_app
from app.extensions import db
from app.models import (
    Cliente,
    EventoLog,
    Notification,
    OrdemServico,
    OrderSignature,
    Organization,
    OSPartAvulsa,
    Peca,
    PortalToken,
    ServiceChecklistTemplate,
    StockReservation,
    Transacao,
    Usuario,
    os_pecas,
)


def _make_client(tmp_path):
    app = create_app("development")
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        SECRET_KEY="os-route-key",
        WTF_CSRF_ENABLED=False,
        SIGNATURE_UPLOAD_FOLDER=str(tmp_path / "signatures"),
    )
    with app.app_context():
        db.create_all()
        organization = Organization(id=1, nome="OS", slug="os")
        admin = Usuario(nome="Admin", email="admin@os.test", nivel="admin", ativo=True, organization_id=1)
        admin.set_senha("Senha!123")
        client = Cliente(nome="Cliente OS", telefone="47999999999", organization_id=1)
        no_phone = Cliente(nome="Sem Telefone", organization_id=1)
        part = Peca(nome="Tela", codigo="TELA", quantidade=3, custo=50, organization_id=1)
        checklist = ServiceChecklistTemplate(organization_id=1, category="Notebook", version=1, items=["Fonte", "Cabo"], active=True)
        db.session.add_all([organization, admin, client, no_phone, part, checklist])
        db.session.flush()
        order = OrdemServico(
            organization_id=1,
            cliente_id=client.id,
            usuario_id=admin.id,
            tipo_aparelho="Notebook",
            defeito_alegado="Nao liga",
            valor_servico=100,
            status="recepcao",
        )
        no_phone_order = OrdemServico(
            organization_id=1,
            cliente_id=no_phone.id,
            usuario_id=admin.id,
            tipo_aparelho="Tablet",
            defeito_alegado="Sem tela",
        )
        db.session.add_all([order, no_phone_order])
        db.session.commit()
        ids = {
            "admin": admin.id,
            "client": client.id,
            "checklist": checklist.id,
            "no_phone_order": no_phone_order.id,
            "order": order.id,
            "part": part.id,
        }
    browser = app.test_client()
    with browser.session_transaction() as session:
        session["usuario_id"] = ids["admin"]
        session["nivel"] = "admin"
        session["perfil"] = "admin"
        session["usuario_nome"] = "Admin"
        session["_last_active"] = 9999999999
        session["_csrf_token"] = "os-csrf"
    return app, browser, ids


def _json(browser, method, path, payload=None):
    with browser.session_transaction() as session:
        session["_csrf_token"] = "os-csrf"
    return browser.open(path, method=method, json=payload or {}, headers={"X-CSRFToken": "os-csrf"})


@pytest.mark.parametrize("cancel_first", [False, True])
def test_api_devolve_pecas_uma_vez_ao_excluir(tmp_path, cancel_first):
    app, browser, ids = _make_client(tmp_path)
    with app.app_context():
        db.session.get(Peca, ids["part"]).quantidade = 1
        db.session.execute(os_pecas.insert().values(
            os_id=ids["order"], peca_id=ids["part"], quantidade=2, valor_unitario=50,
        ))
        db.session.commit()

    url = f"/api/os/{ids['order']}"
    if cancel_first:
        for _ in range(2):
            assert _json(browser, "PUT", url, {"status": "cancelado"}).status_code == 200
            with app.app_context():
                assert db.session.get(Peca, ids["part"]).quantidade == 3
    assert _json(browser, "DELETE", url).status_code == 200
    with app.app_context():
        assert db.session.get(Peca, ids["part"]).quantidade == 3


def test_api_valida_prazo_de_garantia_e_preserva_zero(tmp_path):
    app, browser, ids = _make_client(tmp_path)
    payload = {"cliente_id": ids["client"], "tipo_aparelho": "Notebook"}
    for invalid in (-1, 1.5, True, 2_147_483_648):
        assert _json(browser, "POST", "/api/os", {**payload, "garantia_dias": invalid}).status_code == 400
        assert _json(browser, "PUT", f"/api/os/{ids['order']}", {"garantia_dias": invalid}).status_code == 400
    response = _json(browser, "POST", "/api/os", {**payload, "garantia_dias": 0})
    assert response.status_code == 201
    assert response.json["garantia_dias"] == 0
    with app.app_context():
        order = db.session.get(OrdemServico, ids["order"])
        order.data_saida = datetime.now()
        order.garantia_dias = 2_147_483_647
        assert order.em_garantia


def test_assinatura_fica_inacessivel_quando_os_e_excluida(tmp_path):
    from PIL import Image

    app, browser, ids = _make_client(tmp_path)
    path = f"/api/os/{ids['order']}/assinatura"

    def upload():
        image = io.BytesIO()
        Image.new("RGB", (200, 80), "white").save(image, format="PNG")
        image.seek(0)
        return browser.post(path, data={
            "_csrf_token": "os-csrf",
            "signatario": "Cliente",
            "assinatura": (image, "assinatura.png"),
        })

    assert upload().status_code == 201
    assert browser.get(path).status_code == 200
    with app.app_context():
        order = db.session.get(OrdemServico, ids["order"])
        order.deletado_em = datetime.now()
        db.session.commit()
    assert browser.get(path).status_code == 404
    assert upload().status_code == 404
    assert _json(browser, "PUT", f"/api/os/{ids['order']}/checklist", {"respostas": {}}).status_code == 404
    assert _json(browser, "POST", f"/api/os/{ids['order']}/autorizacao", {
        "aceito": True, "aceito_por": "Cliente",
    }).status_code == 404


def test_cross_tenant_os_part_link_is_rejected_without_stock_change(tmp_path):
    app, browser, ids = _make_client(tmp_path)
    with app.app_context():
        organization = Organization(id=2, nome="Outra OS", slug="outra-os")
        admin = Usuario(
            nome="Admin Outra", email="admin@outra-os.test", nivel="admin", ativo=True, organization_id=2,
        )
        admin.set_senha("Senha!123")
        client = Cliente(nome="Cliente Outra", organization_id=2)
        part = Peca(nome="Peça Outra", quantidade=7, custo=12, organization_id=2)
        db.session.add_all([organization, admin, client, part])
        db.session.flush()
        order = OrdemServico(
            organization_id=2, cliente_id=client.id, usuario_id=admin.id,
            tipo_aparelho="Notebook", status="recepcao",
        )
        db.session.add(order)
        db.session.flush()
        # Simula uma relação histórica/inconsistente que une OS e peça de empresas distintas.
        db.session.execute(os_pecas.insert().values(
            os_id=order.id, peca_id=ids["part"], quantidade=2, valor_unitario=10,
        ))
        db.session.commit()
        admin_id = admin.id
        order_id = order.id

    with browser.session_transaction() as session:
        session["usuario_id"] = admin_id
        session["nivel"] = "admin"
        session["perfil"] = "admin"
    response = _json(browser, "DELETE", f"/api/v1/os/{order_id}/pecas/{ids['part']}")
    assert response.status_code == 404

    with app.app_context():
        assert db.session.get(Peca, ids["part"]).quantidade == 3
        row = db.session.execute(
            db.select(os_pecas).where(os_pecas.c.os_id == order_id, os_pecas.c.peca_id == ids["part"])
        ).one()
        assert row.quantidade == 2

    assert _json(browser, "DELETE", f"/api/v1/os/{order_id}").status_code == 200
    with app.app_context():
        assert db.session.get(OrdemServico, order_id).deletado_em is not None
        assert db.session.get(Peca, ids["part"]).quantidade == 3


def test_os_api_cobre_criacao_atualizacao_checklist_pdf_whatsapp_e_assinatura(monkeypatch, tmp_path):
    app, browser, ids = _make_client(tmp_path)
    import app.routes.os as os_routes

    assert os_routes._normalizar_status("") is None
    assert browser.get("/api/os?status=analise&cliente_id=1&per_page=999").get_json()["per_page"] == 200
    assert browser.get(f"/api/os/{ids['order']}").status_code == 200

    for payload, expected in (
        ({}, 400),
        ({"cliente_id": 9999}, 404),
        ({"cliente_id": ids["client"], "warranty_return_of_id": "bad"}, 400),
        ({"cliente_id": ids["client"], "valor_servico": "x"}, 400),
        ({"cliente_id": ids["client"], "valor_servico": -1}, 400),
        ({"cliente_id": ids["client"], "valor_servico": 1, "desconto": 2}, 400),
        ({"cliente_id": ids["client"], "prio": "fora"}, 400),
        ({"cliente_id": ids["client"], "tipo_atendimento": "fora"}, 400),
        ({"cliente_id": ids["client"], "defeito_alegado": "x" * 5001}, 400),
    ):
        assert _json(browser, "POST", "/api/os", payload).status_code == expected
    monkeypatch.setattr(os_routes, "assert_write_allowed", lambda _organization_id: (_ for _ in ()).throw(PermissionError("plano bloqueado")))
    assert _json(browser, "POST", "/api/os", {"cliente_id": ids["client"], "tipo_aparelho": "Notebook"}).status_code == 403
    monkeypatch.setattr(os_routes, "assert_write_allowed", lambda _organization_id: None)

    warranty_payload = {
        "cliente_id": ids["client"],
        "tipo_aparelho": "Notebook",
        "defeito_alegado": "Retorno garantia",
        "warranty_return_of_id": ids["order"],
        "status": "reparo",
        "data_entrada": "data ruim",
        "data_prev": datetime.now().isoformat(),
    }
    assert _json(browser, "POST", "/api/os", warranty_payload).status_code == 400
    with app.app_context():
        origin = db.session.get(OrdemServico, ids["order"])
        origin.garantia_dias = 90
        origin.data_saida = datetime.now() - timedelta(days=91)
        db.session.commit()
    assert _json(browser, "POST", "/api/os", warranty_payload).status_code == 400
    with app.app_context():
        origin = db.session.get(OrdemServico, ids["order"])
        origin.data_saida = datetime.now()
        origin.deletado_em = datetime.now()
        db.session.commit()
    assert _json(browser, "POST", "/api/os", warranty_payload).status_code == 400
    with app.app_context():
        origin = db.session.get(OrdemServico, ids["order"])
        origin.deletado_em = None
        db.session.commit()
    warranty = _json(browser, "POST", "/api/os", {**warranty_payload, "checklist_template_id": ids["checklist"]})
    assert warranty.status_code == 201
    warranty_id = warranty.get_json()["id"]
    assert warranty.get_json()["checklist_snapshot"] == ["Fonte", "Cabo"]

    assert _json(browser, "POST", "/api/checklists", {"categoria": "", "itens": []}).status_code == 400
    assert _json(browser, "POST", "/api/checklists", {"categoria": "Notebook", "itens": ["x"]}).status_code == 400
    assert _json(browser, "POST", "/api/checklists", {"categoria": "Notebook", "itens": ["Carcaca"]}).status_code == 201
    assert browser.get("/api/checklists").status_code == 200
    assert _json(browser, "PUT", f"/api/os/{warranty_id}/checklist", {"respostas": []}).status_code == 400
    assert _json(browser, "PUT", f"/api/os/{warranty_id}/checklist", {"respostas": {"Invalido": True}}).status_code == 400
    assert _json(browser, "PUT", f"/api/os/{warranty_id}/checklist", {"respostas": {"Fonte": True, "Cabo": None}}).status_code == 200
    assert _json(browser, "POST", f"/api/os/{warranty_id}/autorizacao", {"aceito": False, "aceito_por": "A"}).status_code == 400
    assert _json(browser, "POST", f"/api/os/{warranty_id}/autorizacao", {"aceito": True, "aceito_por": "Cliente"}).status_code == 200

    for payload in (
        {"prio": "fora"},
        {"tipo_atendimento": "fora"},
        {"valor_servico": "x"},
        {"valor_servico": -1},
        {"valor_servico": 1, "valor_pecas": 0, "desconto": 2},
        {"status": "invalido"},
    ):
        assert _json(browser, "PUT", f"/api/os/{warranty_id}", payload).status_code == 400
    with app.app_context():
        technician = Usuario(
            organization_id=1, nome="Técnico identificado", email="identified-tech@example.com",
            nivel="operacional", ativo=True, is_technician=True,
        )
        technician.set_senha("Senha!123")
        db.session.add(technician)
        db.session.commit()
        technician_id = technician.id
    atualizado = _json(browser, "PUT", f"/api/os/{warranty_id}", {
        "tipo_aparelho": "Notebook Pro",
        "marca": "Dell",
        "tecnico_nome": "Técnico identificado",
        "defeito_alegado": "Falha intermitente",
        "observacoes": "Observacao tecnica",
        "prio": "urgente",
        "tipo_atendimento": "coleta",
    })
    assert atualizado.status_code == 200
    assert atualizado.get_json()["prio"] == "urgente"
    assert atualizado.get_json()["tipo_atendimento"] == "coleta"
    assert atualizado.get_json()["tecnico_id"] == technician_id
    with app.app_context():
        db.session.add(Transacao(
            organization_id=1,
            os_id=warranty_id,
            tipo="receita",
            categoria="servico",
            descricao="Pagamento OS teste",
            valor=100,
            status="pago",
        ))
        db.session.commit()
    for invalid_reason in (["motivo"], "x" * 501):
        response = _json(browser, "PUT", f"/api/os/{warranty_id}", {
            "status": "entregue",
            "justificativa": invalid_reason,
        })
        assert response.status_code == 400
    entregue = _json(browser, "PUT", f"/api/os/{warranty_id}", {
        "status": "entregue",
        "justificativa": "Cliente retirou o equipamento.",
        "valor_servico": 100,
        "valor_pecas": 0,
        "desconto": 0,
        "data_saida": "data ruim",
    })
    assert entregue.status_code == 200
    assert entregue.get_json()["status"] == "entregue"
    notes = f"/api/v1/os/{warranty_id}/anotacoes"
    assert _json(browser, "POST", notes, {"anotacao": ["texto"]}).status_code == 400
    assert _json(browser, "POST", notes, {"anotacao": "  "}).status_code == 400
    for note in ("Cliente avisado.", "Equipamento retirado."):
        assert _json(browser, "POST", notes, {"anotacao": note}).status_code == 200
    details = browser.get(notes).get_json()
    assert "Cliente avisado." in details["observacoes"]
    assert "Equipamento retirado." in details["observacoes"]
    history = details["items"]
    delivery = next(event for event in history if event["status_novo"] == "entregue")
    assert delivery["justificativa"] == "Cliente retirou o equipamento."
    with app.app_context():
        order = db.session.get(OrdemServico, warranty_id)
        order.observacoes = "x" * 65_535
        db.session.commit()
    assert _json(browser, "POST", notes, {"anotacao": "Sem espaço"}).status_code == 400

    for payload in (
        {},
        {"peca_id": ids["part"], "quantidade": "x"},
        {"peca_id": ids["part"], "quantidade": 0},
        {"peca_id": ids["part"], "quantidade": 1, "valor_unitario": -1},
        {"peca_id": ids["part"], "quantidade": 1, "custo_unitario": "x", "margem": 10},
        {"peca_id": ids["part"], "quantidade": 1, "custo_unitario": 10, "margem": "nan"},
        {"peca_id": ids["part"], "quantidade": 1, "custo_unitario": 10, "margem": 10_000_000},
        {"peca_id": ids["part"], "quantidade": 1, "custo_unitario": 10, "lucro_unitario": -1},
        {"peca_id": ids["part"], "quantidade": 1, "custo_unitario": 10, "lucro_unitario": "nan"},
        {"peca_id": 9999, "quantidade": 1},
        {"peca_id": ids["part"], "quantidade": 99},
    ):
        assert _json(browser, "POST", f"/api/os/{ids['order']}/pecas", payload).status_code in {400, 404}
    assert _json(browser, "POST", f"/api/os/{ids['order']}/reservas", {}).status_code == 400
    reservation = _json(browser, "POST", f"/api/os/{ids['order']}/reservas", {"peca_id": ids["part"], "quantidade": 2})
    assert reservation.status_code == 201
    reservation_id = reservation.get_json()["id"]
    adicionada = _json(browser, "POST", f"/api/os/{ids['order']}/pecas", {
        "peca_id": ids["part"],
        "quantidade": 2,
        "valor_unitario": 80,
        "link_compra": "https://fornecedor.example/tela",
    })
    assert adicionada.status_code == 200
    assert adicionada.get_json()["pecas"][0]["link_compra"] == "https://fornecedor.example/tela"
    with app.app_context():
        custo_catalogo = db.session.get(Peca, ids["part"]).custo
    reprecificada = _json(browser, "POST", f"/api/os/{ids['order']}/pecas", {
        "peca_id": ids["part"], "quantidade": 2, "custo_unitario": 25, "margem": 20,
    })
    assert reprecificada.status_code == 200
    assert reprecificada.get_json()["pecas"][0]["valor_unitario"] == 30
    somada = _json(browser, "POST", f"/api/os/{ids['order']}/pecas", {
        "peca_id": ids["part"], "quantidade": 2, "custo_unitario": 40, "lucro_unitario": 15.5,
    })
    assert somada.status_code == 200
    assert somada.get_json()["pecas"][0]["valor_unitario"] == 55.5
    assert somada.get_json()["pecas"][0]["lucro_unitario"] == 15.5
    assert somada.get_json()["lucro_pecas"] == 31.0
    with app.app_context():
        assert db.session.get(Peca, ids["part"]).custo == custo_catalogo
    assert _json(browser, "POST", f"/api/os/{ids['order']}/pecas", {
        "peca_id": ids["part"],
        "quantidade": 2,
        "valor_unitario": 80,
        "link_compra": "javascript:alert(1)",
    }).status_code == 400
    assert _json(browser, "POST", f"/api/os/{ids['order']}/pecas", {"peca_id": ids["part"], "quantidade": 1, "valor_unitario": 70}).status_code == 200
    with app.app_context():
        part = db.session.get(Peca, ids["part"])
        part.quantidade = 1
        db.session.commit()
    assert _json(browser, "POST", f"/api/os/{ids['order']}/pecas", {"peca_id": ids["part"], "quantidade": 5, "valor_unitario": 70}).status_code == 400
    with app.app_context():
        part = db.session.get(Peca, ids["part"])
        part.quantidade = 4
        active = StockReservation(
            organization_id=1,
            part_id=ids["part"],
            order_id=ids["order"],
            user_id=ids["admin"],
            quantity=2,
        )
        db.session.add(active)
        db.session.commit()
    assert _json(browser, "POST", f"/api/os/{ids['order']}/pecas", {"peca_id": ids["part"], "quantidade": 3, "valor_unitario": 70}).status_code == 200
    with app.app_context():
        part = db.session.get(Peca, ids["part"])
        part.quantidade = 1
        cancelable = StockReservation(
            organization_id=1,
            part_id=ids["part"],
            order_id=ids["order"],
            user_id=ids["admin"],
            quantity=1,
        )
        db.session.add(cancelable)
        db.session.commit()
        cancelable_id = cancelable.id
    assert _json(browser, "POST", f"/api/os/{ids['order']}/reservas", {"peca_id": ids["part"], "quantidade": 99}).status_code == 400
    assert _json(browser, "DELETE", f"/api/os/{ids['order']}/reservas/{cancelable_id}").status_code == 200
    assert _json(browser, "DELETE", f"/api/os/{ids['order']}/pecas/{ids['part']}").status_code == 200
    assert _json(browser, "DELETE", f"/api/os/{ids['order']}/pecas/9999").status_code == 200
    assert _json(browser, "DELETE", f"/api/os/{ids['order']}/reservas/{reservation_id}").status_code in {200, 404}

    assert browser.post(f"/api/os/{ids['order']}/assinatura", data={"_csrf_token": "os-csrf"}, headers={"X-CSRFToken": "os-csrf"}).status_code == 400
    monkeypatch.setattr(os_routes, "capture_signature", lambda *_args, **_kwargs: (_ for _ in ()).throw(ValueError("assinatura invalida")))
    assert browser.post(
        f"/api/os/{ids['order']}/assinatura",
        data={"_csrf_token": "os-csrf", "signatario": "Cliente", "assinatura": (io.BytesIO(b"png"), "assinatura.png")},
        headers={"X-CSRFToken": "os-csrf"},
        content_type="multipart/form-data",
    ).status_code == 400
    with app.app_context():
        missing = OrderSignature(
            organization_id=1,
            order_id=ids["order"],
            captured_by_id=ids["admin"],
            signer_name="Cliente",
            storage_key="missing.png",
            size_bytes=1,
            sha256="a" * 64,
        )
        db.session.add(missing)
        db.session.commit()
    assert browser.get(f"/api/os/{ids['order']}/assinatura").status_code == 404

    monkeypatch.setattr(os_routes, "gerar_pdf_os", lambda order: (_ for _ in ()).throw(RuntimeError("pdf")))
    assert browser.get(f"/api/os/{ids['order']}/pdf").status_code == 500
    monkeypatch.setattr(os_routes, "gerar_pdf_os", lambda order: b"%PDF-1.4\n")
    assert browser.get(f"/api/os/{ids['order']}/pdf").status_code == 200

    assert _json(browser, "POST", f"/api/os/{ids['no_phone_order']}/whatsapp").status_code == 400
    monkeypatch.setattr("app.services.notifications.enviar_whatsapp", lambda numero, mensagem: {"sucesso": True, "numero": numero})
    assert _json(browser, "POST", f"/api/os/{ids['order']}/whatsapp").get_json()["sucesso"] is True

    with app.app_context():
        from app.services.portal import criar_link_portal

        order = db.session.get(OrdemServico, warranty_id)
        user = db.session.get(Usuario, ids["admin"])
        criar_link_portal(order, user, "tracking")
        criar_link_portal(order, user, "budget")
        pending = Notification(
            organization_id=1, os_id=warranty_id, channel="email",
            recipient="cliente@example.test", event_type="os_status_pronto",
            idempotency_key="cancel-on-delete", payload={},
        )
        db.session.add(pending)
        db.session.commit()
        notification_id = pending.id
    assert _json(browser, "DELETE", f"/api/os/{warranty_id}").status_code == 200
    assert browser.get(f"/api/os/{warranty_id}").status_code == 404

    with app.app_context():
        assert db.session.get(Notification, notification_id).status == "superseded"
        tokens = PortalToken.query.filter_by(os_id=warranty_id).all()
        assert len(tokens) == 2
        assert all(token.revogado_em is not None for token in tokens)
        events = EventoLog.query.filter_by(modulo="ordens_servico").order_by(EventoLog.id).all()
        operations = [event.operacao for event in events]
        assert any(operation == f"OS #{warranty_id} criada pela API" for operation in operations)
        assert any(operation == f"OS #{warranty_id} atualizada pela API" for operation in operations)
        assert any(operation == f"Peca #{ids['part']} vinculada a OS #{ids['order']}" for operation in operations)
        assert any(operation == f"Peca #{ids['part']} removida da OS #{ids['order']}" for operation in operations)
        assert any(operation == f"Reserva #{reservation_id} criada para OS #{ids['order']}" for operation in operations)
        assert any(operation == f"OS #{warranty_id} removida pela API" for operation in operations)
        assert {event.organization_id for event in events} == {1}
        combined = " ".join(f"{event.operacao or ''} {event.descricao or ''}" for event in events)
        assert "Falha intermitente" not in combined
        assert "Observacao tecnica" not in combined
        assert "Retorno garantia" not in combined


def test_pecas_avulsas_ficam_so_na_os_e_podem_ser_removidas(tmp_path):
    app, browser, ids = _make_client(tmp_path)
    url = f"/api/os/{ids['order']}/pecas"

    assert _json(browser, "POST", url, {"modo": "avulsa", "nome": "P", "quantidade": 1}).status_code == 400
    assert _json(browser, "POST", url, {"modo": "avulsa", "nome": "Peça teste", "quantidade": "x"}).status_code == 400
    assert _json(browser, "POST", url, {"modo": "avulsa", "nome": "Peça teste", "quantidade": 0}).status_code == 400
    assert _json(browser, "POST", url, {"modo": "avulsa", "nome": "Peça teste", "valor_unitario": -1}).status_code == 400
    assert _json(browser, "POST", url, {"modo": "avulsa", "nome": "Peça teste", "valor_unitario": "nan"}).status_code == 400
    assert _json(browser, "POST", url, {
        "modo": "avulsa", "nome": "Peça teste", "custo_unitario": 25, "margem": "nan",
    }).status_code == 400
    assert _json(browser, "POST", url, {
        "modo": "avulsa", "nome": "Peça teste", "custo_unitario": "nan", "margem": 10,
    }).status_code == 400
    assert _json(browser, "POST", url, {
        "modo": "avulsa", "nome": "Peça teste", "custo_unitario": 10, "lucro_unitario": -5,
    }).status_code == 400
    assert _json(browser, "POST", url, {
        "modo": "avulsa", "nome": "Peça teste", "custo_unitario": 10, "lucro_unitario": "nan",
    }).status_code == 400
    assert _json(browser, "POST", url, {
        "modo": "avulsa", "nome": "Peça teste", "link_compra": "file:///tmp/peca",
    }).status_code == 400

    with app.app_context():
        original_stock = db.session.get(Peca, ids["part"]).quantidade
        original_catalog_size = Peca.query.count()
    response = _json(browser, "POST", url, {
        "modo": "avulsa", "nome": "Peça de uso único", "quantidade": 2,
        "custo_unitario": 10, "lucro_unitario": 5.5, "link_compra": "https://fornecedor.example/peca",
    })
    assert response.status_code == 200
    payload = response.get_json()
    item = payload["pecas"][0]
    assert item["avulsa"] is True
    assert item["quantidade"] == 2
    assert item["subtotal"] == 31
    assert item["custo_unitario"] == 10
    assert item["lucro_unitario"] == 5.5
    assert item["lucro_total"] == 11
    assert item["margem"] == 55
    assert item["valor_unitario"] == 15.5
    assert payload["custo_pecas"] == 20
    assert payload["lucro_pecas"] == 11
    assert item["link_compra"] == "https://fornecedor.example/peca"

    legacy_avulsa = _json(browser, "POST", url, {
        "modo": "avulsa", "nome": "Peça margem legada", "quantidade": 1,
        "custo_unitario": 20, "margem": 50,
    })
    assert legacy_avulsa.status_code == 200
    with app.app_context():
        assert Peca.query.count() == original_catalog_size
        assert db.session.get(Peca, ids["part"]).quantidade == original_stock
        avulsa_ids = [row.id for row in OSPartAvulsa.query.filter_by(os_id=ids["order"]).all()]
    for avulsa_id in avulsa_ids:
        removed = browser.open(
            f"/api/os/{ids['order']}/pecas/{avulsa_id}?tipo=avulsa", method="DELETE",
            headers={"X-CSRFToken": "os-csrf"},
        )
        assert removed.status_code == 200
    assert removed.get_json()["pecas"] == []


def test_nova_peca_pode_ser_criada_e_consumida_direto_na_os(tmp_path):
    app, browser, ids = _make_client(tmp_path)

    def post_form(**values):
        return browser.post("/estoque/nova", data={"_csrf_token": "os-csrf", **values})

    assert post_form(os_id="invalido").status_code == 302
    assert post_form(os_id="99999").status_code == 302
    assert post_form(os_id=ids["order"], nome="Peça", quantidade=2, corredor="X" * 51).status_code == 302
    assert post_form(os_id=ids["order"], nome="", quantidade=2).status_code == 302
    assert post_form(os_id=ids["order"], nome="Peça válida", quantidade="x").status_code == 302
    assert post_form(os_id=ids["order"], nome="Peça válida", quantidade=2, custo="nan").status_code == 302
    assert post_form(os_id=ids["order"], nome="Peça válida", quantidade=2, lucro="nan").status_code == 302
    assert post_form(os_id=ids["order"], nome="Peça válida", quantidade=2, lucro=-1).status_code == 302
    assert post_form(os_id=ids["order"], nome="Peça válida", quantidade=2, margem=10_000_000).status_code == 302
    assert post_form(os_id=ids["order"], nome="Peça válida", quantidade=-1).status_code == 302
    assert post_form(
        os_id=ids["order"], nome="Peça válida", quantidade=3, quantidade_os="x",
    ).status_code == 302
    assert post_form(
        os_id=ids["order"], nome="Peça válida", quantidade=3, quantidade_os=0,
    ).status_code == 302
    assert post_form(
        os_id=ids["order"], nome="Peça válida", quantidade=3, quantidade_os=1,
        valor_unitario_os="nan",
    ).status_code == 302
    assert post_form(
        os_id=ids["order"], nome="Peça válida", quantidade=3, quantidade_os=1,
        valor_unitario_os="-1",
    ).status_code == 302
    assert post_form(
        os_id=ids["order"], nome="Peça válida", quantidade=1, quantidade_os=2,
    ).status_code == 302

    response = post_form(
        os_id=ids["order"], nome="Peça nova para OS", quantidade=4,
        quantidade_os=2, valor_unitario_os="80", custo=25, margem=10,
        link_compra_os="https://fornecedor.example/nova",
    )
    assert response.status_code == 302
    with app.app_context():
        part = Peca.query.filter_by(nome="Peça nova para OS").one()
        order = db.session.get(OrdemServico, ids["order"])
        assert part.quantidade == 2
        assert part.preco_venda == 27.5
        assert order.valor_pecas == 55
        line = db.session.execute(
            text("SELECT quantidade, valor_unitario, custo_unitario, link_compra FROM os_pecas WHERE os_id=:o AND peca_id=:p"),
            {"o": ids["order"], "p": part.id},
        ).one()
        assert tuple(line) == (2, 27.5, 25, "https://fornecedor.example/nova")
        reservation = StockReservation.query.filter_by(part_id=part.id, order_id=order.id).one()
        assert reservation.status == "consumed"

    somada_direta = post_form(
        os_id=ids["order"], nome="Peça somada na OS", quantidade=2,
        quantidade_os=2, valor_unitario_os="65", custo=40, lucro=25,
    )
    assert somada_direta.status_code == 302
    sem_custo = post_form(
        os_id=ids["order"], nome="Peça custo zero na OS", quantidade=1,
        quantidade_os=1, valor_unitario_os="35", custo=0, lucro=35,
    )
    assert sem_custo.status_code == 302
    with app.app_context():
        part_sum = Peca.query.filter_by(nome="Peça somada na OS").one()
        assert part_sum.quantidade == 0
        assert part_sum.preco_venda == 65
        order = db.session.get(OrdemServico, ids["order"])
        assert order.valor_pecas == 55 + 130 + 35

    assert post_form(nome="Produto de estoque", quantidade=0).status_code == 302
    with app.app_context():
        part = Peca.query.filter_by(nome="Produto de estoque").one()
        assert part.quantidade == 0
