import os
import re
from datetime import datetime, timedelta
from io import BytesIO
from urllib.parse import quote_plus

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key")

from werkzeug.datastructures import FileStorage
from zokyo_test_support import platform_client

from app import create_app
from app.extensions import db
from app.models import (
    Cliente,
    ColetaAgendada,
    Configuracao,
    DefeitoPadrao,
    EventoLog,
    Fornecedor,
    InventoryMovement,
    LaudoFoto,
    LaudoTecnico,
    Notification,
    OrdemServico,
    OrderSignature,
    Organization,
    OSFoto,
    OSHistorico,
    Peca,
    ServiceChecklistTemplate,
    Transacao,
    Usuario,
)


def _png_upload():
    from PIL import Image

    image = BytesIO()
    Image.new("RGB", (80, 60), "blue").save(image, format="PNG")
    image.seek(0)
    return image


def test_kanban_exige_e_registra_justificativa(tmp_path):
    from app.models import OSHistorico

    app, client, ordem_id = _make_pages_client(tmp_path)
    endpoint = f"/os/kanban/{ordem_id}/status"
    for justification in ({}, {"justificativa": "  "}, {"justificativa": "x" * 501}):
        response = _post(client, endpoint, {"status": "em_reparo", **justification})
        assert response.location.endswith("/os/kanban")
        with app.app_context():
            assert db.session.get(OrdemServico, ordem_id).status == "recepcao"
            assert OSHistorico.query.filter_by(os_id=ordem_id, status_novo="em_reparo").count() == 0
    response = _post(client, endpoint, {"status": "em_reparo", "justificativa": "Cliente autorizou o reparo."})
    assert response.location.endswith("/os/kanban")
    repeated = _post(client, endpoint, {"status": "em_reparo", "justificativa": "Reenvio da movimentação."})
    assert repeated.location.endswith("/os/kanban")
    with app.app_context():
        assert db.session.get(OrdemServico, ordem_id).status == "em_reparo"
        transition = OSHistorico.query.filter_by(os_id=ordem_id, status_novo="em_reparo").one()
        assert transition.justificativa == "Cliente autorizou o reparo."
    assert b"Cliente autorizou o reparo." in client.get(f"/os/visualizar/{ordem_id}").data


def test_relatorios_aceitam_ultimo_dia_do_calendario(tmp_path):
    _app, client, _order_id = _make_pages_client(tmp_path)
    for route in ("/relatorios", "/relatorios/rentabilidade-servicos"):
        response = client.get(f"{route}?inicio=9999-12-31&fim=9999-12-31")
        assert response.status_code == 200


def test_relatorios_contam_decisoes_do_portal_e_legadas(tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        now = datetime.now()
        order.data_entrada = now
        order.orcamento_status = "approved"
        for status in ("approved", "rejected", "aprovado", None):
            db.session.add(OrdemServico(
                organization_id=order.organization_id, cliente_id=order.cliente_id,
                usuario_id=order.usuario_id, tipo_aparelho="Notebook",
                data_entrada=now, orcamento_status=status,
            ))
        db.session.commit()
    response = client.get(f"/relatorios?inicio={now:%Y-%m-%d}&fim={now:%Y-%m-%d}")
    assert response.status_code == 200
    assert b"75.0%" in response.data


def test_pdf_de_garantia_e_especifico_para_os_entregue(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    url = f"/garantias/imprimir/{ordem_id}"
    assert client.get(url).status_code == 404
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        ordem.status = "entregue"
        ordem.data_saida = datetime(2020, 11, 29)
        ordem.garantia_dias = 90
        db.session.commit()
    response = client.get(url)
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert response.data.startswith(b"%PDF")
    assert b"Termo de Garantia" in response.data
    assert "Garantia_OS_" in response.headers["Content-Disposition"]
    assert response.headers["Cache-Control"] == "private, no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    anonymous = app.test_client().get(url)
    assert anonymous.status_code == 302
    assert "/login" in anonymous.location
    assert anonymous.mimetype != "application/pdf"
    assert client.get(f"/garantias/imprimirGarantiaOs/{ordem_id}").status_code == 200
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        ordem.garantia_dias = 2_147_483_647
        db.session.commit()
    assert client.get(url).status_code == 200
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        ordem.garantia_dias = 0
        db.session.commit()
    assert client.get(url).status_code == 404
    assert b"PDF da garantia" not in client.get(f"/garantias/visualizar/{ordem_id}").data


def test_upload_de_foto_valida_conteudo_e_remove_metadados():
    from PIL import Image
    from PIL.PngImagePlugin import PngInfo
    from werkzeug.datastructures import FileStorage

    from app.routes.pages import _validar_fotos

    png = BytesIO()
    metadata = PngInfo()
    metadata.add_text("private", "remove")
    Image.new("RGB", (80, 60), "blue").save(png, format="PNG", pnginfo=metadata)
    png.seek(0)
    validos, erros = _validar_fotos([
        FileStorage(BytesIO(b"<svg></svg>"), filename="falsa.png", content_type="image/png"),
        FileStorage(png, filename="real.png", content_type="image/png"),
    ])
    assert len(erros) == 1 and "falsa.png" in erros[0]
    assert len(validos) == 1
    with validos[0].stream as stream, Image.open(stream) as image:
        assert image.size == (80, 60)
        assert "private" not in image.info

    app = create_app("development")
    with app.test_request_context("/arquivos/adicionar", method="POST"):
        validos, erros = _validar_fotos([
            FileStorage(BytesIO(png.getvalue()), filename="real.png", content_type="image/png"),
        ])
        assert not erros
        normalized = validos[0].stream
        assert not normalized.closed
    assert normalized.closed


def test_upload_de_foto_rejeita_limites_antes_e_depois_da_conversao(monkeypatch):
    from PIL import Image
    from werkzeug.datastructures import FileStorage

    from app.routes.pages import _validar_fotos

    large = BytesIO()
    Image.new("RGB", (4097, 1)).save(large, format="PNG")
    small = BytesIO()
    Image.new("RGB", (80, 60)).save(small, format="PNG")
    validas, erros = _validar_fotos([FileStorage(large, filename="grande.png", content_type="image/png")])
    assert not validas and "imagem inválida" in erros[0]
    monkeypatch.setattr("app.utils.security.MAX_UPLOAD_BYTES", 1)
    validas, erros = _validar_fotos([FileStorage(small, filename="foto.png", content_type="image/png")])
    assert not validas and erros
    monkeypatch.setattr("app.routes.pages.validar_upload", lambda *_: [])
    small.seek(0)
    validas, erros = _validar_fotos([FileStorage(small, filename="foto.png", content_type="image/png")])
    assert not validas and "imagem inválida" in erros[0]


def _make_pages_client(instance_path=None):
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    if instance_path is not None:
        app.instance_path = str(instance_path)
    with app.app_context():
        db.drop_all()
        db.create_all()
        organization = Organization(id=1, nome="Teste", slug="teste")
        admin = Usuario(
            organization_id=1,
            nome="Admin",
            email="admin.pages@example.com",
            nivel="admin",
            ativo=True,
            onboarding_completed=True,
        )
        admin.set_senha("Senha!123")
        config = Configuracao(
            organization_id=1,
            nome_empresa="Empresa Teste",
            cnpj="04252011000110",
            cidade="Joinville",
            pix_chave="financeiro@example.com",
        )
        cliente = Cliente(
            organization_id=1,
            nome="Cliente Paginas",
            telefone="47999999999",
            email="cliente@example.com",
            cidade="Joinville",
            uf="SC",
        )
        fornecedor = Fornecedor(organization_id=1, nome="Fornecedor Paginas", telefone="4733333333")
        peca = Peca(
            organization_id=1,
            nome="Peca Paginas",
            codigo="PAG-1",
            quantidade=5,
            estoque_minimo=2,
            custo=10,
            margem=50,
        )
        db.session.add_all([organization, admin, config, cliente, fornecedor, peca])
        db.session.flush()
        ordem = OrdemServico(
            organization_id=1,
            numero=1,
            cliente_id=cliente.id,
            usuario_id=admin.id,
            tipo_aparelho="Notebook",
            marca="Marca",
            modelo="Modelo",
            defeito_alegado="Nao liga",
            valor_servico=100,
            status="recepcao",
            data_prev=datetime.now() + timedelta(days=2),
        )
        transacao = Transacao(
            organization_id=1,
            os_id=None,
            tipo="receita",
            categoria="servico",
            descricao="Entrada",
            valor=100,
            status="pendente",
            data_vencimento=datetime.now() + timedelta(days=1),
        )
        db.session.add_all([ordem, transacao])
        db.session.commit()
        user_id = admin.id
        ordem_id = ordem.id
    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = user_id
        session["nivel"] = "admin"
        session["perfil"] = "admin"
        session["usuario_nome"] = "Admin"
        session["_last_active"] = 9999999999
        session["_csrf_token"] = "csrf-pages"
    return app, client, ordem_id


def test_edicao_de_os_mostra_campos_ausentes_em_branco(tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.garantia_dias = 0
        db.session.commit()

    response = client.get(f"/os/editar/{order_id}")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for field in ("defeito_encontrado", "solucao", "observacoes"):
        assert re.search(rf'<textarea name="{field}"[^>]*></textarea>', html)
    assert 'name="numero_serie" value=""' in html
    assert 'name="garantia_dias" value="0"' in html
    assert "Nao liga</textarea>" in html


def test_os_ordena_colunas_antes_de_paginar_e_preserva_filtros(tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    with app.app_context():
        first = db.session.get(OrdemServico, order_id)
        first.prio = "baixa"
        cfg = Configuracao.get()
        cfg.set_os_status_options([
            {"key": "recepcao", "label": "Recepção"},
            {"key": "em_teste", "label": "Em teste"},
            {"key": "pronto", "label": "Pronto"},
        ])
        for number in range(2, 28):
            db.session.add(OrdemServico(
                organization_id=1, numero=number, cliente_id=first.cliente_id,
                usuario_id=first.usuario_id, prio="critico" if number == 2 else "normal",
                status="em_teste" if number == 2 else "pronto", marca="Marca",
            ))
        db.session.commit()

    def numbers(html):
        return [int(n) for n in re.findall(r'<td class="td-blue fw7">#(\d+)</td>', html)]

    page_one = client.get("/os/", query_string={"ordem": "numero-asc", "q": "Marca"})
    page_one_html = page_one.get_data(as_text=True)
    assert numbers(page_one_html) == list(range(1, 26))
    assert 'aria-sort="ascending"' in page_one_html
    assert "ordem=numero-desc" in page_one_html
    assert "page=2&amp;q=Marca" in page_one_html
    assert "ordem=numero-asc" in page_one_html
    assert numbers(client.get("/os/", query_string={
        "ordem": "numero-asc", "q": "Marca", "page": 2,
    }).get_data(as_text=True)) == [26, 27]
    assert numbers(client.get("/os/?ordem=numero-desc").get_data(as_text=True))[:3] == [27, 26, 25]
    assert numbers(client.get("/os/?ordem=status-asc").get_data(as_text=True))[:2] == [1, 2]
    assert numbers(client.get("/os/?ordem=prioridade-desc").get_data(as_text=True))[0] == 2
    assert numbers(client.get("/os/?ordem=prioridade-asc").get_data(as_text=True))[0] == 1
    assert numbers(client.get("/os/?ordem=numero-invalido").get_data(as_text=True)) == numbers(
        client.get("/os/").get_data(as_text=True),
    )

    with app.app_context():
        OrdemServico.query.filter(OrdemServico.numero.in_([1, 2])).update({"baixada_em": datetime.now()})
        db.session.commit()
    assert numbers(client.get("/os/baixadas?ordem=numero-desc").get_data(as_text=True)) == [2, 1]


def test_os_baixada_some_da_lista_principal_e_pode_restaurar(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)

    lista_ativa = client.get("/os")
    assert lista_ativa.status_code == 200
    assert b"#0001" in lista_ativa.data

    response = _post(client, f"/os/{ordem_id}/baixar", {"observacao": "Concluida e arquivada"})
    assert response.status_code == 302
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        assert ordem.baixada is True
        assert ordem.baixa_observacao == "Concluida e arquivada"

    lista_ativa = client.get("/os")
    assert b"#0001" not in lista_ativa.data
    baixadas = client.get("/os/baixadas")
    assert baixadas.status_code == 200
    assert b"#0001" in baixadas.data

    api_ativa = _json(client, "get", "/api/v1/os").get_json()
    assert api_ativa["total"] == 0
    api_baixadas = _json(client, "get", "/api/v1/os?baixadas=1").get_json()
    assert api_baixadas["total"] == 1
    assert api_baixadas["items"][0]["codigo_os"] == "0001"

    response = _post(client, f"/os/{ordem_id}/restaurar", {})
    assert response.status_code == 302
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        assert ordem.baixada is False
    assert b"#0001" in client.get("/os").data


def test_dashboard_help_menu_and_module_guides_render(tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    with app.app_context():
        db.session.get(OrdemServico, order_id).status = "cancelado"
        db.session.commit()
    response = client.get("/app")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Como usar o Zokyo" in html
    assert "Atendimento e OS" in html
    assert "Estoque e compras" in html
    assert "Financeiro e caixa" in html
    help_response = client.get("/ajuda")
    assert help_response.status_code == 200
    help_html = help_response.get_data(as_text=True)
    assert 'id="clientes"' in help_html
    assert 'id="estoque"' in help_html
    assert 'id="financeiro"' in help_html
    assert 'id="agenda"' in help_html
    assert 'id="relatorios"' in help_html
    assert "Portal do cliente e notificações" in help_html


def test_dashboard_tour_salva_preferencia_replay_e_retorno_de_configuracoes(tmp_path):
    app, client, _order_id = _make_pages_client(tmp_path)
    dashboard = client.get("/app")
    assert b'data-start="1"' in dashboard.data

    saved = client.post("/ajuda/tour/preferencia", data={"_csrf_token": "csrf-pages"})
    assert saved.headers["Location"].endswith("/app")
    dashboard = client.get("/app")
    assert b'data-start="0"' in dashboard.data

    replay = client.get("/app?tour=1")
    assert b'data-start="1"' in replay.data
    client.post("/ajuda/tour/preferencia", data={
        "_csrf_token": "csrf-pages", "dashboard_tour_auto": "1",
    })
    assert b'data-start="1"' in client.get("/app").data

    denied = client.post("/ajuda/tour/preferencia", data={
        "_csrf_token": "csrf-pages", "return_to": "settings", "organization_id": "1",
    })
    assert denied.headers["Location"].endswith("/app")
    with app.app_context():
        user = Usuario.query.filter_by(email="admin.pages@example.com").one()
        user.organization_id = None
        user.is_platform_admin = True
        db.session.commit()
        from app.admin.security import can_manage_platform
        assert can_manage_platform(user)
        assert db.session.get(Organization, 1, execution_options={"include_all_tenants": True})
        security_version = user.security_version
    with client.session_transaction() as flask_session:
        flask_session["security_version"] = security_version

    no_company = client.post("/platform/tour/preference", data={
        "_csrf_token": "csrf-pages", "return_to": "settings",
    })
    assert no_company.headers["Location"].endswith("/app")
    missing_company = client.post("/platform/tour/preference", data={
        "_csrf_token": "csrf-pages", "return_to": "settings", "organization_id": "9999",
    })
    assert missing_company.headers["Location"].endswith("/app")
    settings = client.post("/platform/tour/preference", data={
        "_csrf_token": "csrf-pages", "return_to": "settings", "organization_id": "1",
        "dashboard_tour_auto": "1",
    })
    assert settings.headers["Location"].endswith("/platform/companies/1/settings#tab-dashboard")
    page = client.get("/platform/companies/1/settings")
    assert page.status_code == 200
    assert b"Tour guiado do sistema" in page.data
    assert b"Rever tour agora" in page.data
    assert b"/platform/companies/1/tour?tour=1" in page.data
    tour = client.get("/platform/companies/1/tour?tour=1")
    assert tour.status_code == 200
    assert b'data-start="1"' in tour.data
    back_to_tour = client.post("/platform/tour/preference", data={
        "_csrf_token": "csrf-pages", "return_to": "platform_tour", "organization_id": "1",
    })
    assert back_to_tour.headers["Location"].endswith("/platform/companies/1/tour")


def test_os_baixadas_filtros_rapidos_pelo_cliente_e_operacao(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    archived = _post(client, f"/os/{ordem_id}/baixar", {})
    assert archived.status_code == 302
    response = client.get(
        "/os/baixadas?status=recepcao&prio=normal&atendimento=balcao&q=47999999999"
    )
    assert response.status_code == 200
    assert b"#0001" in response.data
    with app.app_context():
        assert db.session.get(OrdemServico, ordem_id).baixada


def test_cancelar_os_devolve_pecas_consumidas_ao_estoque(monkeypatch, tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    from app.services import order_notifications

    monkeypatch.setattr(order_notifications, "queue_order_event", lambda *_args: [])
    with app.app_context():
        part = Peca.query.filter_by(codigo="PAG-1").one()
        part_id = part.id
    assert _post(client, "/os/adicionarProduto", {
        "idOs": str(order_id), "idProduto": str(part_id),
        "quantidade": "2", "preco": "10",
    }).status_code == 302
    with app.app_context():
        assert db.session.get(Peca, part_id).quantidade == 3

    canceled = _post(client, f"/os/{order_id}/editar", {
        "tipo_aparelho": "Notebook", "marca": "Marca", "modelo": "Modelo",
        "defeito_alegado": "Nao liga", "valor_servico": "100", "desconto": "0",
        "horas_trabalho": "0", "custo_hora": "0", "garantia_dias": "90",
        "status": "cancelado", "prio": "normal", "tipo_atendimento": "balcao",
    })
    assert canceled.status_code == 302
    with app.app_context():
        assert db.session.get(OrdemServico, order_id).status == "cancelado"
        assert db.session.get(Peca, part_id).quantidade == 5
    assert _post(client, f"/os/{order_id}/deletar", {}).status_code == 302
    with app.app_context():
        assert db.session.get(OrdemServico, order_id).deletado_em is not None
        assert db.session.get(Peca, part_id).quantidade == 5


def test_retorno_de_garantia_exige_prazo_vigente_e_vincula_nova_os(monkeypatch, tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    from app.services import order_notifications

    queued = []
    monkeypatch.setattr(order_notifications, "queue_order_event", lambda *args: queued.append(args))
    blocked = _post(client, f"/os/{ordem_id}/retorno-garantia", {})
    assert blocked.status_code == 302
    with app.app_context():
        assert OrdemServico.query.count() == 1
        origem = db.session.get(OrdemServico, ordem_id)
        origem.data_saida = datetime.now()
        origem.garantia_dias = 30
        origem.tecnico_nome = ""
        origem.tipo_atendimento = ""
        db.session.commit()

    created = _post(client, f"/os/{ordem_id}/retorno-garantia", {
        "defeito_alegado": "  Falha recorrente  ",
    })
    assert created.status_code == 302
    assert created.location.endswith("/os/visualizar/2")
    with app.app_context():
        returned = OrdemServico.query.filter_by(warranty_return_of_id=ordem_id).one()
        assert returned.organization_id == 1
        assert returned.cliente_id == db.session.get(OrdemServico, ordem_id).cliente_id
        assert returned.defeito_alegado == "Falha recorrente"
        assert returned.valor_total == 0
        assert returned.prio == "alta"
        assert returned.tecnico_nome == "Admin"
        assert returned.tipo_atendimento == "balcao"
        assert OSHistorico.query.filter_by(os_id=returned.id, status_novo="recepcao").count() == 1
    assert len(queued) == 1
    assert queued[0][1:] == ("warranty_return", "warranty-return-2")


def test_aliases_json_de_produtos_servicos_descontos_e_faturamento(monkeypatch, tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    from app.services import order_notifications

    queued = []
    monkeypatch.setattr(order_notifications, "queue_order_event", lambda *args: queued.append(args))
    with app.app_context():
        peca = Peca.query.filter_by(codigo="PAG-1").one()
        peca_id = peca.id

    headers = {"Accept": "application/json"}
    payload = {
        "idOsProduto": str(ordem_id), "idProduto": str(peca_id),
        "quantidade": "2", "preco": "12.50", "link_compra": "https://shop.example/item",
    }
    added = client.post("/os/adicionar-produto", data={"_csrf_token": "csrf-pages", **payload}, headers=headers)
    assert added.status_code == 200
    assert added.get_json()["result"] is True
    with app.app_context():
        assert db.session.get(Peca, peca_id).quantidade == 3
        assert db.session.get(OrdemServico, ordem_id).valor_pecas == 25

    payload["quantidade"] = "1"
    updated = client.post("/os/adicionarProduto", data={"_csrf_token": "csrf-pages", **payload}, headers=headers)
    assert updated.status_code == 200
    assert client.post("/os/adicionarProduto", data={
        "_csrf_token": "csrf-pages", **{**payload, "link_compra": "javascript:bad"},
    }, headers=headers).status_code == 400
    with app.app_context():
        assert db.session.get(Peca, peca_id).quantidade == 4

    service = client.post("/os/adicionar-servico", data={
        "_csrf_token": "csrf-pages", "idOsServico": str(ordem_id),
        "quantidade": "2", "preco": "10", "descricao": "Diagnóstico",
    }, headers=headers)
    assert service.status_code == 200
    assert service.get_json()["result"] is True
    discount = client.post("/os/adicionar-desconto", data={
        "_csrf_token": "csrf-pages", "idOs": str(ordem_id),
        "resultado": "10", "tipo_desconto": "porcentagem",
    }, headers=headers)
    assert discount.status_code == 200
    invalid_discount = client.post("/os/adicionarDesconto", data={
        "_csrf_token": "csrf-pages", "idOs": str(ordem_id), "desconto": "9999",
    }, headers=headers)
    assert invalid_discount.status_code == 400
    assert client.post(f"/os/{ordem_id}/pagamento-parcial", data={
        "_csrf_token": "csrf-pages", "valor": "0",
    }, headers=headers).status_code == 400
    assert client.post(f"/os/{ordem_id}/pagamento-parcial", data={
        "_csrf_token": "csrf-pages", "valor": "9999",
    }, headers=headers).status_code == 400
    partial = client.post(f"/os/{ordem_id}/pagamento-parcial", data={
        "_csrf_token": "csrf-pages", "valor": "10", "forma_pagamento": "PIX",
    }, headers=headers)
    assert partial.status_code == 200
    assert partial.get_json()["result"] is True

    invoice = client.post("/os/faturar", data={
        "_csrf_token": "csrf-pages", "idOs": str(ordem_id),
        "status": "pago", "forma_pagamento": "PIX", "data_pagamento": "2026-11-08",
    }, headers=headers)
    assert invoice.status_code == 200
    assert invoice.get_json()["result"] is True
    with app.app_context():
        transaction = Transacao.query.filter_by(os_id=ordem_id, tipo="receita").one()
        assert transaction.status == "pago"
        assert transaction.forma_pagamento == "PIX"
    pending_invoice = client.post("/os/faturar", data={
        "_csrf_token": "csrf-pages", "idOs": str(ordem_id), "status": "pendente",
    }, headers=headers)
    assert pending_invoice.status_code == 200
    assert queued[-1][1:] == ("payment_due", f"payment-due-{transaction.id}")

    removed_service = client.post("/os/excluir-servico", data={
        "_csrf_token": "csrf-pages", "idOs": str(ordem_id), "valor": "20",
    }, headers=headers)
    assert removed_service.status_code == 200
    removed_product = client.post("/os/excluir-produto", data={
        "_csrf_token": "csrf-pages", "idOs": str(ordem_id), "idProduto": str(peca_id),
    }, headers=headers)
    assert removed_product.status_code == 200
    assert client.post("/os/excluirProduto", data={
        "_csrf_token": "csrf-pages", "idOs": str(ordem_id), "idProduto": str(peca_id),
    }, headers=headers).status_code == 404
    with app.app_context():
        assert db.session.get(Peca, peca_id).quantidade == 5
        assert db.session.get(OrdemServico, ordem_id).valor_pecas == 0


def test_os_pdf_falha_controlada_e_resposta_pdf_inline(monkeypatch, tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    from app.utils import pdf_gen

    monkeypatch.setattr(pdf_gen, "gerar_pdf_os", lambda _order: (_ for _ in ()).throw(RuntimeError("PDF indisponível")))
    failed = client.get(f"/os/{ordem_id}/pdf")
    assert failed.status_code == 302
    assert failed.location.endswith(f"/os/visualizar/{ordem_id}")

    monkeypatch.setattr(pdf_gen, "gerar_pdf_os", lambda _order: b"%PDF-1.4\nconteudo de teste")
    response = client.get(f"/os/{ordem_id}/pdf")
    assert response.status_code == 200
    assert b"%PDF-1.4" in response.data


def test_upload_de_foto_de_usuario_legado_redireciona_para_cadastro(tmp_path):
    _app, client, _ordem_id = _make_pages_client(tmp_path)
    response = _post(client, "/zokyo/uploadUserImage", {})
    assert response.status_code == 302
    assert response.location.endswith("/usuarios")


def test_empresa_configura_status_e_seleciona_checklist_na_os(tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra empresa", slug="outra-empresa"))
        db.session.add(Configuracao(organization_id=2, nome_empresa="Outra empresa"))
        customer_id = db.session.get(OrdemServico, order_id).cliente_id
        db.session.commit()

    assert b"Adicionar status" in client.get("/configuracoes", follow_redirects=True).data
    assert _post(client, "/configuracoes/os-opcoes", {
        "status_key[]": "", "status_label[]": "Em teste final",
        "priority_key[]": "normal", "priority_label[]": "Normal",
        "attendance_key[]": "balcao", "attendance_label[]": "Balcão",
    }).status_code == 302
    with app.app_context():
        assert Configuracao.get(1).get_os_status_map()["em_teste_final"] == "Em teste final"
        assert "em_teste_final" not in Configuracao.get(2).get_os_status_map()
    assert b'name="checklist_template_id"' not in client.get("/os/nova").data

    assert _post(client, "/checklists/criar", {"category": "Notebook", "items[]": "Fonte"}).status_code == 302
    with app.app_context():
        active = ServiceChecklistTemplate.query.one()
        template_id = active.id
        foreign = ServiceChecklistTemplate(
            organization_id=2, category="Notebook", version=1, items=["Tela"], active=True,
        )
        db.session.add(foreign)
        db.session.commit()
        foreign_id = foreign.id
    form = client.get("/os/nova")
    assert b"Em teste final" in form.data
    assert b'<option value="">Sem checklist</option>' in form.data
    payload = {"cliente_id": str(customer_id), "tipo_aparelho": "Notebook", "marca": "Marca",
               "modelo": "Modelo", "defeito_alegado": "Teste", "status": "em_teste_final"}
    assert _post(client, "/os/nova", {**payload, "checklist_template_id": str(foreign_id)}).status_code == 400
    assert _post(client, "/os/nova", payload).status_code == 302
    assert _post(client, "/os/nova", {**payload, "checklist_template_id": str(template_id)}).status_code == 302
    with app.app_context():
        orders = OrdemServico.query.filter_by(status="em_teste_final").order_by(OrdemServico.id).all()
        assert [(order.checklist_template_id, order.checklist_snapshot) for order in orders] == [
            (None, []), (template_id, ["Fonte"]),
        ]
        collection = ColetaAgendada(organization_id=1, cliente_id=customer_id, usuario_id=orders[0].usuario_id)
        db.session.add(collection)
        db.session.commit()
        collection_id = collection.id

    collection_url = f"/coletas/{collection_id}/concluir"
    assert b'<option value="">Sem checklist</option>' in client.get(collection_url).data
    invalid = _post(client, collection_url, {
        **payload, "checklist_template_id": "invalido", "fotos": (_png_upload(), "equipamento.png"),
    })
    assert invalid.status_code == 400
    assert b"Selecione um checklist ativo" in invalid.data
    assert _post(client, collection_url, {
        **payload, "checklist_template_id": str(template_id), "fotos": (_png_upload(), "equipamento.png"),
    }).status_code == 302
    with app.app_context():
        order = db.session.get(ColetaAgendada, collection_id).os
        assert order.checklist_template_id == template_id
        assert order.checklist_snapshot == ["Fonte"]


def test_checklist_page_cria_versao_e_desativa_a_anterior(tmp_path):
    app, client, _ordem_id = _make_pages_client(tmp_path)
    assert client.post("/checklists/criar", data={
        "_csrf_token": "csrf-pages", "category": "", "items[]": ["Item"],
    }).status_code == 302
    assert client.post("/checklists/criar", data={
        "_csrf_token": "csrf-pages", "category": "Notebook", "items[]": ["", "  "],
    }).status_code == 302
    first = client.post("/checklists/criar", data={
        "_csrf_token": "csrf-pages", "category": " Notebook ", "items[]": [" Fonte ", "Cabo"],
    })
    assert first.status_code == 302
    replacement = client.post("/checklists/criar", data={
        "_csrf_token": "csrf-pages", "category": "Notebook", "items[]": ["Tela"],
    })
    assert replacement.status_code == 302
    with app.app_context():
        versions = ServiceChecklistTemplate.query.filter_by(category="notebook").order_by(
            ServiceChecklistTemplate.version,
        ).all()
        assert [(item.version, item.items, item.active) for item in versions] == [
            (1, ["Fonte", "Cabo"], False), (2, ["Tela"], True),
        ]


def test_edicao_de_lancamento_rejeita_campos_invalidos_e_normaliza_status(tmp_path):
    app, client, _ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        transaction = Transacao.query.filter_by(descricao="Entrada").one()
        transaction_id = transaction.id

    for invalid_data in (
        {"tipo": "receita", "valor": "inválido", "descricao": "Teste"},
        {"tipo": "receita", "valor": "-1", "descricao": "Teste"},
        {"tipo": "receita", "valor": "NaN", "descricao": "Teste"},
        {"tipo": "receita", "valor": "10", "descricao": "Teste", "comissao_percentual": "Infinity"},
        {"tipo": "desconhecido", "valor": "10", "descricao": "Teste"},
        {"tipo": "receita", "valor": "10", "descricao": "  "},
        {"tipo": "receita", "valor": "10000000", "descricao": "Teste"},
    ):
        response = _post(client, f"/financeiro/editar/{transaction_id}", invalid_data)
        assert response.status_code == 302

    with app.app_context():
        assert db.session.get(Transacao, transaction_id).descricao == "Entrada"

    updated = _post(client, f"/lancamentos/editar/{transaction_id}", {
        "tipo": "despesa", "valor": "250", "status": "inexistente",
        "descricao": "Despesa revisada", "categoria": "compra",
        "data_vencimento": "data inválida", "forma_pagamento": "PIX",
        "comissao_percentual": "invalida",
    })
    assert updated.status_code == 302
    with app.app_context():
        transaction = db.session.get(Transacao, transaction_id)
        assert transaction.tipo == "despesa"
        assert transaction.status == "pendente"
        assert float(transaction.valor) == 250
        assert transaction.data_vencimento is None
        assert transaction.data_pagamento is None
        assert transaction.comissao_percentual == 0

    paid = _post(client, f"/vendas/editar/{transaction_id}", {
        "tipo": "receita", "valor": "300", "status": "pago",
        "descricao": "Venda aprovada", "comissao_percentual": "12.5",
    })
    assert paid.status_code == 302
    assert paid.location.endswith(f"/vendas/visualizar/{transaction_id}")
    with app.app_context():
        transaction = db.session.get(Transacao, transaction_id)
        assert transaction.status == "pago"
        assert transaction.data_pagamento is not None
        assert transaction.comissao_percentual == 12.5


def test_alias_de_cobranca_gera_pix_local_e_rejeita_gateway_invalido(tmp_path):
    app, client, _ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        transaction = Transacao.query.filter_by(descricao="Entrada").one()
        transaction_id = transaction.id
    headers = {"Accept": "application/json"}

    missing_id = client.post("/cobrancas/gerar-pagamento", data={
        "_csrf_token": "csrf-pages",
    }, headers=headers)
    assert missing_id.status_code == 400
    invalid_gateway = client.post("/cobrancas/gerarPagamento", data={
        "_csrf_token": "csrf-pages", "id": str(transaction_id), "gateway": "nao-existe",
    }, headers=headers)
    assert invalid_gateway.status_code == 400
    generated = client.post("/cobrancas/gerar-pagamento", data={
        "_csrf_token": "csrf-pages", "id": str(transaction_id),
        "gateway": "pix", "metodo": "pix", "dias": "14",
    }, headers=headers)
    assert generated.status_code == 200
    result = generated.get_json()
    assert result["result"] is True
    assert result["payment"]["payment_gateway"] == "pix"
    assert result["payment"]["payload"].startswith("000201")
    with app.app_context():
        transaction = db.session.get(Transacao, transaction_id)
        assert transaction.payment_status == "pending"
        assert transaction.payment_method == "pix"
        assert transaction.payment_payload == result["payment"]["payload"]


def test_aliases_de_cobranca_cobrem_validacoes_e_respostas_json(tmp_path):
    _app, client, _ordem_id = _make_pages_client(tmp_path)
    with _app.app_context():
        transaction = Transacao.query.filter_by(descricao="Entrada").one()
        transaction_id = transaction.id
    headers = {"Accept": "application/json"}

    for path in (
        "/cobrancas/confirmarPagamento",
        "/cobrancas/cancelar",
        "/cobrancas/atualizar",
        "/cobrancas/enviarEmail",
        "/cobrancas/gerarPagamento",
    ):
        response = client.post(path, data={"_csrf_token": "csrf-pages"}, headers=headers)
        assert response.status_code == 400
        assert response.get_json()["result"] is False

    no_customer_email = client.post("/cobrancas/enviarEmail", data={
        "_csrf_token": "csrf-pages", "id": str(transaction_id),
    }, headers=headers)
    assert no_customer_email.status_code == 400
    assert "cliente com e-mail" in no_customer_email.get_json()["erro"]

    invalid_update = client.post("/cobrancas/atualizar", data={
        "_csrf_token": "csrf-pages", "id": str(transaction_id),
        "valor": "-1", "status": "pendente",
    }, headers=headers)
    assert invalid_update.status_code == 400
    assert invalid_update.get_json()["result"] is False

    updated = client.post("/cobrancas/atualizar", data={
        "_csrf_token": "csrf-pages", "id": str(transaction_id),
        "valor": "35", "status": "pendente", "descricao": "Atualizada via JSON",
    }, headers=headers)
    assert updated.status_code == 200
    assert updated.get_json()["transacao"]["descricao"] == "Atualizada via JSON"

    confirmed = client.post("/cobrancas/confirmarPagamento", data={
        "_csrf_token": "csrf-pages", "id": str(transaction_id),
        "recebimento": "2026-11-08",
    }, headers=headers)
    assert confirmed.status_code == 200
    assert confirmed.get_json()["transacao"]["status"] == "pago"

    canceled = client.post("/cobrancas/cancelar", data={
        "_csrf_token": "csrf-pages", "id": str(transaction_id),
    }, headers=headers)
    assert canceled.status_code == 200
    assert canceled.get_json()["transacao"]["status"] == "cancelado"


def test_lista_de_arquivos_agrega_fotos_laudo_pdf_e_assinatura(tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        user_id = order.usuario_id
        db.session.add(OSFoto(
            organization_id=1, os_id=order_id, usuario_id=user_id,
            filename="foto-os.bin", original_filename="foto-os.jpg",
            mime_type="image/jpeg", tamanho_bytes=2048,
        ))
        report = LaudoTecnico(
            organization_id=1, os_id=order_id, cliente_id=order.cliente_id,
            criado_por_id=user_id, tipo="diagnostico", numero="LT-2026-01",
            pdf_path="storage/reports/lt-2026-01.pdf", pdf_gerado_em=datetime.now(),
        )
        db.session.add(report)
        db.session.flush()
        db.session.add(LaudoFoto(
            organization_id=1, laudo_id=report.id, tipo="evidencia",
            nome_original="foto-laudo.jpg", storage_key="reports/fotos/foto-laudo.jpg",
            mime_type="image/jpeg", tamanho_bytes=1024, sha256="a" * 64,
            usuario_id=user_id,
        ))
        db.session.add(OrderSignature(
            organization_id=1, order_id=order_id, captured_by_id=user_id,
            signer_name="Titular de teste", storage_key="signatures/teste.png",
            mime_type="image/png", size_bytes=512, sha256="b" * 64,
        ))
        db.session.commit()

    listing = client.get("/arquivos")
    assert listing.status_code == 200
    for filename in ("foto-os.jpg", "foto-laudo.jpg", "LT-2026-01.pdf", "Assinatura OS"):
        assert filename.encode() in listing.data


def test_upload_de_arquivo_recusa_os_ausente_e_foto_invalida(tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    no_order = client.post("/arquivos/adicionar", data={
        "_csrf_token": "csrf-pages", "os_id": "9999",
    })
    assert no_order.status_code == 302
    invalid_file = client.post("/arquivos/adicionar", data={
        "_csrf_token": "csrf-pages", "os_id": str(order_id),
        "fotos": (BytesIO(b"not an image"), "not-an-image.txt"),
    }, content_type="multipart/form-data")
    assert invalid_file.status_code == 302
    with app.app_context():
        assert OSFoto.query.count() == 0


def test_upload_de_foto_da_os_envia_stream_quando_storage_esta_ativo(tmp_path, monkeypatch):
    from PIL import Image

    app, client, order_id = _make_pages_client(tmp_path)
    image = BytesIO()
    Image.new("RGB", (80, 60), "red").save(image, format="PNG")
    image.seek(0)
    uploaded = []

    def mirror(key, stream, content_type):
        uploaded.append((key, stream.read(), content_type))

    monkeypatch.setattr("app.services.object_storage.enabled", lambda: True)
    monkeypatch.setattr("app.services.object_storage.put", mirror)
    response = client.post("/arquivos/adicionar", data={
        "_csrf_token": "csrf-pages", "os_id": str(order_id), "fotos": (image, "foto.png"),
    })
    assert response.status_code == 302
    with app.app_context():
        stored = OSFoto.query.one()
        assert uploaded == [(stored.filename, (tmp_path / "uploads" / stored.filename).read_bytes(), "image/png")]


def test_download_de_foto_da_os_bloqueia_traversal_e_falha_de_storage(monkeypatch, tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        user_id = order.usuario_id
        traversal = OSFoto(
            organization_id=1, os_id=order_id, usuario_id=user_id,
            filename="../outside.txt", original_filename="fora.txt",
        )
        stored = OSFoto(
            organization_id=1, os_id=order_id, usuario_id=user_id,
            filename="missing-image.jpg", original_filename="foto.jpg", mime_type="image/jpeg",
        )
        db.session.add_all([traversal, stored])
        db.session.commit()
        traversal_id, stored_id = traversal.id, stored.id

    blocked = client.get(f"/uploads/os-fotos/{traversal_id}")
    assert blocked.status_code == 404

    from app.services import object_storage

    assert client.get(f"/uploads/os-fotos/{stored_id}").status_code == 404
    monkeypatch.setattr(object_storage, "hydrate", lambda *_args: (_ for _ in ()).throw(OSError("offline")))
    failed = client.get(f"/uploads/os-fotos/{stored_id}")
    assert failed.status_code == 404


def test_visualizacao_de_arquivo_inexistente_redireciona_para_lista(tmp_path):
    _app, client, _order_id = _make_pages_client(tmp_path)
    response = client.get("/arquivos/visualizar/9999")
    assert response.status_code == 302
    assert response.location.endswith("/arquivos/")


def test_lista_de_vendas_filtra_status_e_descricao(tmp_path):
    app, client, _order_id = _make_pages_client(tmp_path)
    assert client.get("/vendas?status=pendente&q=Entrada").status_code == 200
    page = client.get("/vendas?status=pago&q=nao-encontrada")
    assert page.status_code == 200
    assert b"Nenhuma venda encontrada" in page.data


def test_garantia_edicao_rejeita_prazo_e_data_invalidos(tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    for data in (
        {"garantia_dias": "invalida", "data_saida": "2026-11-01"},
        {"garantia_dias": "-1", "data_saida": "2026-11-01"},
        {"garantia_dias": "30", "data_saida": "data-invalida"},
    ):
        assert _post(client, f"/garantias/editar/{order_id}", data).status_code == 302
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        assert order.garantia_dias == 90
        assert order.status == "recepcao"


def test_garantia_nao_entrega_os_sem_permissao_de_gestao(tmp_path):
    app, client, order_id = _make_pages_client(tmp_path)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        user = db.session.get(Usuario, order.usuario_id)
        user.nivel = "operacional"
        user.permissoes_negadas = ["os.manage"]
        db.session.commit()
    with client.session_transaction() as state:
        state["nivel"] = "operacional"
        state["perfil"] = "operacional"
    response = _post(client, f"/garantias/editar/{order_id}", {"garantia_dias": "30"})
    assert response.status_code == 403
    with app.app_context():
        assert db.session.get(OrdemServico, order_id).status == "recepcao"




def test_os_exibe_historico_de_mensagens_e_reenvia_preservando_original(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        notification = Notification(
            organization_id=1,
            os_id=ordem_id,
            channel="whatsapp",
            recipient="47999999999",
            event_type="os_status_pronto",
            idempotency_key="os-history-source",
            payload={"message": "Seu equipamento está pronto."},
            status="sent",
            attempts=1,
        )
        unrelated = Notification(
            organization_id=1,
            channel="email",
            recipient="outro@example.test",
            event_type="test",
            idempotency_key="unrelated-message",
            payload={"message": "Não pertence à OS."},
        )
        db.session.add_all([notification, unrelated])
        db.session.commit()
        notification_id = notification.id
        unrelated_id = unrelated.id

    detail = client.get(f"/os/{ordem_id}")
    page = detail.get_data(as_text=True)
    assert detail.status_code == 200
    assert "Mensagens ao cliente" in page
    assert "Seu equipamento está pronto." in page
    assert "Não pertence à OS." not in page

    resend = _post(client, f"/os/{ordem_id}/notificacoes/{notification_id}/reenviar", {})
    assert resend.status_code == 302
    assert _post(client, f"/os/{ordem_id}/notificacoes/{unrelated_id}/reenviar", {}).status_code == 404
    with app.app_context():
        items = Notification.query.filter_by(os_id=ordem_id).order_by(Notification.id).all()
        assert len(items) == 2
        assert items[0].id == notification_id
        assert items[0].status == "sent"
        assert items[1].status == "pending"
        assert items[1].payload == {"message": "Seu equipamento está pronto."}
        event = EventoLog.query.filter_by(tipo="retry", modulo="notifications").one()
        event_text = f"{event.operacao} {event.descricao}"
        assert str(notification_id) in event_text
        assert "47999999999" not in event_text
        assert "Seu equipamento" not in event_text
        db.session.get(Notification, notification_id).redacted_at = datetime.now()
        db.session.commit()
    rejected = _post(client, f"/os/{ordem_id}/notificacoes/{notification_id}/reenviar", {})
    assert rejected.status_code == 302
    with app.app_context():
        assert Notification.query.filter_by(os_id=ordem_id).count() == 2


def test_os_so_entrega_quando_pagamento_estiver_completo(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)

    edicao_bloqueada = _post(client, f"/os/{ordem_id}/editar", {
        "tipo_aparelho": "Notebook",
        "marca": "Marca",
        "modelo": "Modelo",
        "defeito_alegado": "Nao liga",
        "valor_servico": "100",
        "desconto": "0",
        "horas_trabalho": "0",
        "custo_hora": "0",
        "garantia_dias": "90",
        "status": "entregue",
        "prio": "normal",
        "tipo_atendimento": "balcao",
    })
    assert edicao_bloqueada.status_code == 400
    assert "saldo em aberto" in edicao_bloqueada.get_data(as_text=True)
    with app.app_context():
        assert db.session.get(OrdemServico, ordem_id).status == "recepcao"
        assert Transacao.query.filter_by(os_id=ordem_id).count() == 0

    parcial = _post(client, f"/os/{ordem_id}/pagamento-parcial", {
        "valor": "40",
        "forma_pagamento": "PIX",
    })
    assert parcial.status_code == 302
    detalhe = client.get(f"/os/{ordem_id}").get_data(as_text=True)
    assert "Pago" in detalhe
    assert "R$ 40,00" in detalhe
    assert "R$ 60,00" in detalhe

    bloqueada = _post(client, f"/os/{ordem_id}/status", {
        "status": "entregue",
    })
    assert bloqueada.status_code == 302
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        assert ordem.status == "recepcao"
        assert Transacao.query.filter_by(os_id=ordem_id, tipo="receita", status="pago").count() == 1

    api_bloqueada = _json(client, "put", f"/api/v1/os/{ordem_id}", {
        "status": "entregue",
    })
    assert api_bloqueada.status_code == 400
    assert "saldo em aberto" in api_bloqueada.json["erro"]
    with app.app_context():
        assert db.session.get(OrdemServico, ordem_id).status == "recepcao"

    restante = _post(client, f"/os/{ordem_id}/pagamento-parcial", {
        "valor": "60",
        "forma_pagamento": "Dinheiro",
    })
    assert restante.status_code == 302

    entrega = _post(client, f"/os/{ordem_id}/status", {
        "status": "entregue",
    })
    assert entrega.status_code == 302
    with app.app_context():
        receitas = Transacao.query.filter_by(os_id=ordem_id, tipo="receita", status="pago").order_by(Transacao.id).all()
        assert [float(item.valor) for item in receitas] == [40.0, 60.0]
        assert sum(float(item.valor) for item in receitas) == 100.0
        assert db.session.get(OrdemServico, ordem_id).status == "entregue"

    with app.app_context():
        db.session.get(OrdemServico, ordem_id).status = "recepcao"
        db.session.commit()
    api_entrega = _json(client, "put", f"/api/v1/os/{ordem_id}", {
        "status": "entregue",
    })
    assert api_entrega.status_code == 200
    with app.app_context():
        assert db.session.get(OrdemServico, ordem_id).status == "entregue"


def test_entrega_com_prejuizo_exige_confirmacao_consciente_no_painel_e_api(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        ordem.horas_trabalho = 2
        ordem.custo_hora = 75
        db.session.commit()

    assert _post(client, f"/os/{ordem_id}/pagamento-parcial", {
        "valor": "100",
        "forma_pagamento": "PIX",
    }).status_code == 302

    detail = client.get(f"/os/{ordem_id}").get_data(as_text=True)
    assert "Risco de prejuízo antes da entrega" in detail
    assert "-R$ 50,00" in detail or "R$ -50,00" in detail

    unconfirmed = _post(client, f"/os/{ordem_id}/status", {"status": "entregue"})
    assert unconfirmed.status_code == 302
    with app.app_context():
        assert db.session.get(OrdemServico, ordem_id).status == "recepcao"

    api_unconfirmed = _json(client, "put", f"/api/v1/os/{ordem_id}", {"status": "entregue"})
    assert api_unconfirmed.status_code == 409
    assert api_unconfirmed.json["code"] == "loss_risk_confirmation_required"
    assert api_unconfirmed.json["projected_profit"] == -50

    confirmed = _post(client, f"/os/{ordem_id}/status", {
        "status": "entregue",
        "confirm_loss_risk": "yes",
    })
    assert confirmed.status_code == 302
    with app.app_context():
        assert db.session.get(OrdemServico, ordem_id).status == "entregue"
        event = EventoLog.query.filter_by(tipo="status", modulo="os").order_by(EventoLog.id.desc()).first()
        assert event.descricao == "loss_risk_confirmed=true"

        db.session.get(OrdemServico, ordem_id).status = "recepcao"
        db.session.commit()

    api_confirmed = _json(client, "put", f"/api/v1/os/{ordem_id}", {
        "status": "entregue",
        "confirm_loss_risk": True,
    })
    assert api_confirmed.status_code == 200
    with app.app_context():
        event = EventoLog.query.filter_by(
            tipo="edicao",
            modulo="ordens_servico",
        ).order_by(EventoLog.id.desc()).first()
        assert "loss_risk_confirmed=true" in event.descricao


def _post(client, path, data):
    payload = {"_csrf_token": "csrf-pages"}
    payload.update(data)
    return client.post(path, data=payload)


def _json(client, method, path, payload=None):
    return getattr(client, method)(
        path,
        json={**(payload or {}), "_csrf_token": "csrf-pages"},
        headers={"X-CSRFToken": "csrf-pages"},
    )


def test_paginas_principais_autenticadas_renderizam_sem_erro(monkeypatch, tmp_path):
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "admin.pages@example.com")
    _app, client, ordem_id = _make_pages_client(tmp_path)
    paths = [
        "/",
        "/ajuda",
        "/clientes",
        "/os",
        "/os/kanban",
        "/os/nova",
        f"/os/{ordem_id}",
        f"/os/{ordem_id}/imprimir",
        f"/os/{ordem_id}/editar",
        "/agenda",
        "/estoque",
        "/estoque/movimentacoes",
        "/compras-pecas",
        "/fornecedores",
        "/financeiro",
        "/coleta",
        "/coletas/rota",
        "/bancada",
        "/checklists",
        "/relatorios",
        "/produtividade",
        "/usuarios",
        "/backup",
        "/minhaConta",
        "/alterarSenha",
        "/pesquisar?termo=Cliente",
        "/logs",
        "/laudos/",
        "/laudos/novo",
        "/laudos/templates",
    ]

    for path in paths:
        response = client.get(path, follow_redirects=path in {"/minhaConta", "/alterarSenha"})
        assert response.status_code == 200, f"{path}: {response.status_code} {response.get_data(as_text=True)[:300]}"

    for path in ("/configuracoes", "/configurar", "/emitente"):
        assert client.get(path, follow_redirects=True).status_code == 200
    for path in ("/configuracoes/notificacoes", "/importacao/bancos", "/privacidade/retencao"):
        assert client.get(path).status_code in (302, 403)
    assert client.get("/platform").status_code == 403
    global_client = platform_client(_app, "pages-csrf")
    for path in ("/platform", "/platform/companies/1/settings", "/platform/companies/1/settings/notifications", "/platform/companies/1/settings/importacao", "/privacidade/retencao"):
        assert global_client.get(path).status_code == 200


def test_frontend_nao_regride_logout_e_scripts_globais(tmp_path):
    _app, client, _ordem_id = _make_pages_client(tmp_path)
    dashboard = client.get("/").get_data(as_text=True)
    assert 'action="/logout"' in dashboard
    assert 'href="/login/sair"' not in dashboard

    for path in ("/clientes/adicionar", "/fornecedores/adicionar"):
        html = client.get(path).get_data(as_text=True)
        assert html.count("/static/js/masks.js") == 1


def test_pesquisa_global_encontra_fluxos_principais(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        ordem.numero_serie = "SERIAL-TOP-9988"
        ordem.defeito_encontrado = "Placa oxidada"
        fornecedor = Fornecedor.query.filter_by(nome="Fornecedor Paginas").one()
        fornecedor.cidade = "Joinville"
        servico = DefeitoPadrao(
            organization_id=1,
            tipo_aparelho="Notebook",
            sintoma="Troca de conector de carga",
            solucao="Substituição e teste de carregamento",
        )
        laudo = LaudoTecnico(
            organization_id=1,
            os_id=ordem.id,
            cliente_id=ordem.cliente_id,
            criado_por_id=ordem.usuario_id,
            numero="LT-OS-0001",
            status="draft",
            diagnostico_tecnico="Oxidação no setor de alimentação",
        )
        db.session.add_all([servico, laudo])
        db.session.commit()

    checks = [
        ("SERIAL-TOP-9988", "OS0001"),
        ("Joinville", "Fornecedor Paginas"),
        ("conector de carga", "Troca de conector de carga"),
        ("LT-OS-0001", "Laudo"),
    ]
    for termo, esperado in checks:
        html = client.get(f"/pesquisar?termo={quote_plus(termo)}").get_data(as_text=True)
        assert esperado in html


def test_pesquisa_por_modulo_restringe_resultados_e_preserva_permissoes(tmp_path):
    app, client, _ = _make_pages_client(tmp_path)

    def search(term):
        return client.get(f"/pesquisar?termo={quote_plus(term)}").get_data(as_text=True)

    clients = search("Cliente: Paginas")
    assert "Cliente Paginas" in clients and "Peca Paginas" not in clients and "OS0001" not in clients
    parts = search("Peça: Paginas")
    assert "Peca Paginas" in parts and "Cliente Paginas" not in parts
    assert "value=\"Peça: Paginas\"" in parts
    assert "Peca Paginas" in search("peca: Paginas")
    assert "receita / pendente" in search("financeiro: Entrada")
    assert "Cliente Paginas" not in search("cliente: ")
    with app.app_context():
        user = Usuario.query.filter_by(email="admin.pages@example.com").one()
        user.nivel = "consulta"
        db.session.commit()
    assert "receita / pendente" not in search("financeiro: Entrada")


def test_pesquisa_clientes_por_cidade_sem_confundir_com_nome(tmp_path):
    app, client, _ = _make_pages_client(tmp_path)
    with app.app_context():
        db.session.add(Cliente(organization_id=1, nome="Loja Joinville", cidade="Curitiba"))
        db.session.commit()

    response = client.get("/pesquisar", query_string={"q": "Clientes na cidade de joinville"})
    assert response.status_code == 200
    results = response.get_data(as_text=True)
    assert "Cliente Paginas" in results and "Loja Joinville" not in results and "OS0001" not in results


def test_pesquisa_reconhece_estoque_baixo_e_contas_a_receber_vencidas(tmp_path):
    app, client, _ = _make_pages_client(tmp_path)
    with app.app_context():
        part = Peca.query.filter_by(codigo="PAG-1").one()
        part.quantidade = part.estoque_minimo
        db.session.add(Transacao(
            organization_id=1, descricao="Receita vencida", tipo="receita", status="pendente",
            valor=50, data_vencimento=datetime.now() - timedelta(days=1),
        ))
        db.session.commit()

    stock = client.get("/pesquisar", query_string={"q": "Peças com estoque baixo"}).get_data(as_text=True)
    assert "Peca Paginas" in stock and "Cliente Paginas" not in stock
    overdue = client.get("/pesquisar", query_string={"q": "contas a receber vencidas"}).get_data(as_text=True)
    assert "Receita vencida" in overdue and "Entrada" not in overdue

    with app.app_context():
        user = Usuario.query.filter_by(email="admin.pages@example.com").one()
        user.nivel = "consulta"
        db.session.commit()
    denied = client.get("/pesquisar", query_string={"q": "contas a receber vencidas"}).get_data(as_text=True)
    assert "Receita vencida" not in denied


def test_pesquisa_por_numero_aceita_os_legada_e_termos_fora_do_intervalo(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        order = db.session.get(OrdemServico, ordem_id)
        order.numero = None
        db.session.commit()

    legacy = client.get(f"/pesquisar?termo={ordem_id:04d}")
    assert legacy.status_code == 200
    assert f"OS{ordem_id:04d}" in legacy.get_data(as_text=True)

    for term in ("999999999999999999999", "%C2%B2"):
        response = client.get(f"/pesquisar?termo={term}")
        assert response.status_code == 200
        assert f"OS{ordem_id:04d}" not in response.get_data(as_text=True)


def test_pesquisa_por_frase_reconhece_intencoes_de_os_e_filtra_por_permissao(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        order = db.session.get(OrdemServico, ordem_id)
        order.numero = 2731
        order.status = "em_reparo"
        order.data_prev = datetime.now() - timedelta(days=1)
        db.session.commit()

    overdue = client.get("/pesquisar?termo=Mostre+as+OS+atrasadas").get_data(as_text=True)
    repair = client.get("/pesquisar?termo=OS+em+reparo").get_data(as_text=True)
    numeric = client.get("/pesquisar?termo=2731").get_data(as_text=True)
    assert "OS2731" in overdue and "OS2731" in repair and "OS2731" in numeric
    assert "Filtro reconhecido: OS atrasadas" in overdue

    with app.app_context():
        user = Usuario.query.filter_by(email="admin.pages@example.com").one()
        user.nivel = "consulta"
        db.session.commit()
    finance = client.get("/pesquisar?termo=Entrada").get_data(as_text=True)
    assert "Financeiro" not in finance

    with app.app_context():
        user = Usuario.query.filter_by(email="admin.pages@example.com").one()
        user.permissoes_negadas = ["os.view"]
        db.session.commit()
    hidden_orders = client.get("/pesquisar?termo=OS+em+reparo").get_data(as_text=True)
    assert "OS2731" not in hidden_orders

    with app.app_context():
        user = Usuario.query.filter_by(email="admin.pages@example.com").one()
        user.permissoes_negadas = ["pesquisa.view"]
        db.session.commit()
    assert client.get("/pesquisar?termo=Cliente").status_code == 403


def test_pesquisa_operacional_filtra_estoque_e_contas_vencidas_com_permissao(tmp_path):
    app, client, _ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        vencimento = datetime.now() - timedelta(days=2)
        peca_critica = Peca(
            organization_id=1,
            nome="Tela estoque crítico",
            codigo="TELA-CRITICA",
            quantidade=1,
            estoque_minimo=3,
        )
        recebimento_vencido = Transacao(
            organization_id=1,
            tipo="receita",
            descricao="Recebimento vencido de teste",
            valor=120,
            status="pendente",
            data_vencimento=vencimento,
        )
        pagamento_vencido = Transacao(
            organization_id=1,
            tipo="despesa",
            descricao="Pagamento vencido de teste",
            valor=80,
            status="pendente",
            data_vencimento=vencimento,
        )
        recebimento_futuro = Transacao(
            organization_id=1,
            tipo="receita",
            descricao="Recebimento futuro de teste",
            valor=60,
            status="pendente",
            data_vencimento=datetime.now() + timedelta(days=2),
        )
        recebimento_pago = Transacao(
            organization_id=1,
            tipo="receita",
            descricao="Recebimento pago de teste",
            valor=60,
            status="pago",
            data_vencimento=vencimento,
        )
        db.session.add_all([peca_critica, recebimento_vencido, pagamento_vencido, recebimento_futuro, recebimento_pago])
        db.session.commit()

    stock = client.get("/pesquisar?termo=estoque+crítico").get_data(as_text=True)
    receivables = client.get("/pesquisar?termo=contas+a+receber+vencidas").get_data(as_text=True)
    payables = client.get("/pesquisar?termo=contas+a+pagar+vencidas").get_data(as_text=True)
    assert "Filtro reconhecido: Peças no estoque mínimo ou abaixo" in stock
    assert "TELA-CRITICA" in stock
    assert "Recebimento vencido de teste" in receivables
    assert "Recebimento futuro de teste" not in receivables
    assert "Recebimento pago de teste" not in receivables
    assert "Pagamento vencido de teste" in payables
    assert "Recebimento vencido de teste" not in payables

    with app.app_context():
        user = Usuario.query.filter_by(email="admin.pages@example.com").one()
        user.nivel = "consulta"
        user.permissoes_negadas = ["estoque.view", "financeiro.view"]
        db.session.commit()
    assert "TELA-CRITICA" not in client.get("/pesquisar?termo=estoque+crítico").get_data(as_text=True)
    assert "Recebimento vencido de teste" not in client.get(
        "/pesquisar?termo=contas+a+receber+vencidas"
    ).get_data(as_text=True)


def test_logout_legado_exige_post_para_encerrar_sessao(tmp_path):
    _app, client, _ordem_id = _make_pages_client(tmp_path)

    response = client.get("/login/sair")
    assert response.status_code == 200
    with client.session_transaction() as session:
        assert session["usuario_id"]

    response = _post(client, "/login/sair", {})
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert "usuario_id" not in session


def test_rotas_mutaveis_nao_aceitam_visitante_sem_autenticacao():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.drop_all()
        db.create_all()
        organization = Organization(id=1, nome="Audit", slug="audit")
        admin = Usuario(id=1, organization_id=1, nome="Admin", email="admin.audit@example.com", nivel="admin", ativo=True)
        admin.set_senha("Senha!123")
        db.session.add_all([organization, admin])
        db.session.commit()

    client = app.test_client()
    samples = {
        "id": 1,
        "os_id": 1,
        "ordem_id": 1,
        "cliente_id": 1,
        "client_id": 1,
        "peca_id": 1,
        "servico_id": 1,
        "usuario_id": 1,
        "fornecedor_id": 1,
        "transacao_id": 1,
        "foto_id": 1,
        "template_id": 1,
        "report_id": 1,
        "record_id": 1,
        "notification_id": 1,
        "reservation_id": 1,
        "anexo_id": 1,
        "anotacao_id": 1,
        "token": "invalid-token-audit",
    }
    allowed_public_prefixes = (
        "/login",
        "/platform/login",
        "/privacidade/solicitacao",
        "/2fa",
        "/recuperar-senha",
        "/redefinir-senha/",
        "/primeiro-acesso",
        "/convite/",
        "/portal/os/",
        "/platform/webhooks/sandbox",
    )
    issues = []
    for rule in app.url_map.iter_rules():
        methods = sorted((rule.methods - {"HEAD", "OPTIONS"}) & {"POST", "PUT", "PATCH", "DELETE"})
        if not methods or any(arg not in samples for arg in rule.arguments):
            continue
        values = {arg: samples[arg] for arg in rule.arguments}
        with app.test_request_context():
            path = rule.build(values)[1]
        if path.startswith(allowed_public_prefixes):
            continue
        for method in methods:
            response = getattr(client, method.lower())(path, data={})
            if response.status_code < 300:
                issues.append((method, path, response.status_code, rule.endpoint))
    assert issues == []


def test_rotas_get_privadas_nao_vazam_para_visitante():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.drop_all()
        db.create_all()
        organization = Organization(id=1, nome="Audit", slug="audit")
        admin = Usuario(id=1, organization_id=1, nome="Admin", email="admin.audit@example.com", nivel="admin", ativo=True)
        admin.set_senha("Senha!123")
        db.session.add_all([organization, admin])
        db.session.commit()

    client = app.test_client()
    samples = {
        "id": 1,
        "os_id": 1,
        "ordem_id": 1,
        "cliente_id": 1,
        "client_id": 1,
        "peca_id": 1,
        "servico_id": 1,
        "usuario_id": 1,
        "fornecedor_id": 1,
        "transacao_id": 1,
        "foto_id": 1,
        "template_id": 1,
        "report_id": 1,
        "record_id": 1,
        "notification_id": 1,
        "reservation_id": 1,
        "anexo_id": 1,
        "anotacao_id": 1,
        "token": "invalid-token-audit",
        "filename": "missing.txt",
        "path": "missing.txt",
    }
    public_prefixes = (
        "/platform/login",
        "/privacidade/solicitacao",
        "/login",
        "/register",
        "/primeiro-acesso",
        "/recuperar-senha",
        "/redefinir-senha/",
        "/convite/",
        "/portal/os/",
        "/healthz",
        "/readyz",
        "/metrics",
        "/service-worker.js",
        "/pwa-start",
        "/laudos/verificar/",
    )
    public_exact = {"/api/v1", "/cliente"}
    issues = []
    for rule in app.url_map.iter_rules():
        if "GET" not in (rule.methods - {"HEAD", "OPTIONS"}) or rule.rule.startswith("/static/"):
            continue
        if any(arg not in samples for arg in rule.arguments):
            continue
        values = {arg: samples[arg] for arg in rule.arguments}
        with app.test_request_context():
            path = rule.build(values)[1]
        if path in public_exact or path.startswith(public_prefixes):
            continue
        response = client.get(path, follow_redirects=False)
        if response.status_code < 300:
            issues.append((path, response.status_code, rule.endpoint))
    assert issues == []


def test_rotas_mutaveis_logadas_exigem_csrf_quando_nao_exentas(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    samples = {
        "id": 1,
        "os_id": ordem_id,
        "ordem_id": ordem_id,
        "cliente_id": 1,
        "client_id": 1,
        "peca_id": 1,
        "servico_id": 1,
        "usuario_id": 1,
        "fornecedor_id": 1,
        "transacao_id": 1,
        "foto_id": 1,
        "template_id": 1,
        "report_id": 1,
        "record_id": 1,
        "notification_id": 1,
        "reservation_id": 1,
        "anexo_id": 1,
        "anotacao_id": 1,
        "token": "invalid-token-audit",
    }
    allowed_prefixes = ("/api/v1/login", "/api/v1/client/auth", "/platform/webhooks/sandbox")
    allowed_statuses = {400, 401, 403, 404, 405}
    csrf_exempt = set(app.config.get("CSRF_EXEMPT_ENDPOINTS", set()))
    issues = []
    for rule in app.url_map.iter_rules():
        methods = sorted((rule.methods - {"HEAD", "OPTIONS"}) & {"POST", "PUT", "PATCH", "DELETE"})
        if not methods or rule.endpoint in csrf_exempt or any(arg not in samples for arg in rule.arguments):
            continue
        values = {arg: samples[arg] for arg in rule.arguments}
        with app.test_request_context():
            path = rule.build(values)[1]
        if path.startswith(allowed_prefixes):
            continue
        for method in methods:
            response = getattr(client, method.lower())(path, data={})
            if response.status_code not in allowed_statuses and not (300 <= response.status_code < 400):
                issues.append((method, path, response.status_code, rule.endpoint))
    assert issues == []


def test_api_v1_mutavel_nao_aceita_bearer_invalido():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.drop_all()
        db.create_all()
        organization = Organization(id=1, nome="Audit", slug="audit")
        admin = Usuario(id=1, organization_id=1, nome="Admin", email="admin.audit@example.com", nivel="admin", ativo=True)
        admin.set_senha("Senha!123")
        db.session.add_all([organization, admin])
        db.session.commit()

    client = app.test_client()
    samples = {
        "id": 1,
        "os_id": 1,
        "ordem_id": 1,
        "cliente_id": 1,
        "client_id": 1,
        "peca_id": 1,
        "servico_id": 1,
        "usuario_id": 1,
        "fornecedor_id": 1,
        "transacao_id": 1,
        "foto_id": 1,
        "template_id": 1,
        "report_id": 1,
        "record_id": 1,
        "notification_id": 1,
        "reservation_id": 1,
        "anexo_id": 1,
        "anotacao_id": 1,
        "token": "invalid-token-audit",
    }
    issues = []
    for rule in app.url_map.iter_rules():
        methods = sorted((rule.methods - {"HEAD", "OPTIONS"}) & {"POST", "PUT", "PATCH", "DELETE"})
        if not methods or not rule.rule.startswith("/api/v1/"):
            continue
        if rule.rule in {"/api/v1/login", "/api/v1/client/auth"}:
            continue
        if any(arg not in samples for arg in rule.arguments):
            continue
        values = {arg: samples[arg] for arg in rule.arguments}
        with app.test_request_context():
            path = rule.build(values)[1]
        for method in methods:
            response = getattr(client, method.lower())(
                path,
                json={},
                headers={"Authorization": "Bearer token-invalido"},
            )
            if response.status_code < 400:
                issues.append((method, path, response.status_code, rule.endpoint))
    assert issues == []


def test_respostas_principais_mantem_headers_de_seguranca(tmp_path):
    _app, client, _ordem_id = _make_pages_client(tmp_path)
    required = {
        "X-Content-Type-Options",
        "X-Frame-Options",
        "Referrer-Policy",
        "Permissions-Policy",
        "Content-Security-Policy",
    }
    for path in ("/", "/clientes", "/api/v1"):
        response = client.get(path)
        missing = [name for name in required if not response.headers.get(name)]
        assert missing == [], f"{path} sem headers: {missing}"
        assert "'unsafe-inline'" not in response.headers["Content-Security-Policy"]


def test_formularios_zokyo_criam_e_editam_registros(tmp_path):
    app, client, _ordem_id = _make_pages_client(tmp_path)

    produto = _post(client, "/produtos/adicionar", {
        "nome": "Tela LCD 15",
        "codigo": "LCD-15",
        "categoria": "Tela",
        "localizacao": "A1",
        "quantidade": "3",
        "estoque_minimo": "1",
        "custo": "120.50",
        "margem": "35",
    })
    fornecedor = _post(client, "/fornecedores/adicionar", {
        "nome": "Fornecedor Novo",
        "telefone": "47988887777",
        "email": "novo.fornecedor@example.com",
        "cidade": "Joinville",
    })
    servico = _post(client, "/servicos/adicionar", {
        "nome": "Troca de tela",
        "tipo_aparelho": "Notebook",
        "causa": "Tela quebrada",
        "descricao": "Substituir display",
    })
    transacao = _post(client, "/financeiro/adicionar", {
        "tipo": "despesa",
        "categoria": "fornecedor",
        "descricao": "Compra de tela",
        "valor": "120.50",
        "data_vencimento": "2026-07-30",
        "status": "pendente",
        "forma_pagamento": "PIX",
        "parcelas": "1",
        "comissao_percentual": "0",
    })
    assert produto.status_code == 302
    assert fornecedor.status_code == 302
    assert servico.status_code == 302
    assert transacao.status_code == 302

    with app.app_context():
        peca = Peca.query.filter_by(codigo="LCD-15").one()
        fornecedor_obj = Fornecedor.query.filter_by(nome="Fornecedor Novo").one()
        servico_obj = DefeitoPadrao.query.filter_by(sintoma="Troca de tela").one()
        transacao_obj = Transacao.query.filter_by(descricao="Compra de tela").one()
        assert peca.quantidade == 3
        assert fornecedor_obj.email == "novo.fornecedor@example.com"
        assert servico_obj.solucao == "Substituir display"
        assert transacao_obj.tipo == "despesa"

        peca_id = peca.id
        fornecedor_id = fornecedor_obj.id
        servico_id = servico_obj.id
        transacao_id = transacao_obj.id

    assert _post(client, f"/produtos/editar/{peca_id}", {
        "nome": "Tela LCD 15 Slim",
        "codigo": "LCD-15S",
        "categoria": "Tela",
        "localizacao": "A2",
        "estoque_minimo": "2",
        "custo": "130",
        "margem": "40",
    }).status_code == 302
    assert _post(client, f"/fornecedores/editar/{fornecedor_id}", {
        "nome": "Fornecedor Editado",
        "telefone": "47977776666",
        "email": "editado.fornecedor@example.com",
        "cidade": "Blumenau",
    }).status_code == 302
    assert _post(client, f"/servicos/editar/{servico_id}", {
        "nome": "Troca de tela premium",
        "tipo_aparelho": "Notebook",
        "causa": "Tela sem imagem",
        "descricao": "Substituir display e testar",
    }).status_code == 302
    assert _post(client, f"/financeiro/editar/{transacao_id}", {
        "tipo": "despesa",
        "categoria": "fornecedor",
        "descricao": "Compra de tela editada",
        "valor": "130",
        "data_vencimento": "2026-07-31",
        "status": "pago",
        "forma_pagamento": "PIX",
        "comissao_percentual": "0",
    }).status_code == 302

    with app.app_context():
        assert db.session.get(Peca, peca_id).codigo == "LCD-15S"
        assert db.session.get(Fornecedor, fornecedor_id).nome == "Fornecedor Editado"
        assert db.session.get(DefeitoPadrao, servico_id).sintoma == "Troca de tela premium"
        assert db.session.get(Transacao, transacao_id).status == "pago"


def test_api_v1_aliases_preservam_fluxos_centrais(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        peca_id = Peca.query.filter_by(codigo="PAG-1").one().id
        cliente_id = Cliente.query.filter_by(nome="Cliente Paginas").one().id
        servico = DefeitoPadrao(
            organization_id=1,
            tipo_aparelho="Notebook",
            sintoma="Servico API",
            solucao="Execucao via API",
        )
        db.session.add(servico)
        db.session.commit()
        servico_id = servico.id

    assert client.get("/api/v1/clientes").status_code == 200
    assert client.get(f"/api/v1/clientes/{cliente_id}").status_code == 200
    assert client.get("/api/v1/produtos").status_code == 200
    assert client.get(f"/api/v1/produtos/{peca_id}").status_code == 200
    assert client.get("/api/v1/pecas").status_code == 200
    assert client.get("/api/v1/servicos").status_code == 200
    assert client.get("/api/v1/os").status_code == 200
    assert client.get(f"/api/v1/os/{ordem_id}").status_code == 200
    assert client.get("/api/v1/usuarios").status_code == 200
    assert client.get("/api/v1/conta").status_code == 200
    api_index = client.get("/api/v1")
    assert api_index.status_code == 200
    assert "calendario" in api_index.json["resources"]
    audit = client.get("/api/v1/audit")
    assert audit.status_code == 200
    assert "items" in audit.json
    calendario = client.get("/api/v1/calendario")
    assert calendario.status_code == 200
    assert any(item["id"] == ordem_id for item in calendario.json)
    emitente = client.get("/api/v1/emitente")
    assert emitente.status_code == 200
    assert emitente.json["nome_empresa"] == "Empresa Teste"
    assert "site_url" in emitente.json
    assert "instagram_url" in emitente.json
    assert "whatsapp_publico" in emitente.json
    assert "logo_url" in emitente.json
    assert "evolution_api_key" not in emitente.json
    assert "evolution_api_url" not in emitente.json

    novo_cliente = _json(client, "post", "/api/v1/clientes", {
        "nome": "Cliente API V1",
        "telefone": "47977776666",
        "email": "cliente.api@example.com",
    })
    assert novo_cliente.status_code == 201
    produto_os = _json(client, "post", f"/api/v1/os/{ordem_id}/pecas", {
        "peca_id": peca_id,
        "quantidade": 1,
        "valor_unitario": 20,
    })
    assert produto_os.status_code == 200
    produto_alias = _json(client, "post", f"/api/v1/os/{ordem_id}/produtos", {
        "produto_id": peca_id,
        "quantidade": 1,
        "preco": 30,
    })
    assert produto_alias.status_code == 200
    desconto_alias = _json(client, "post", f"/api/v1/os/{ordem_id}/desconto", {"desconto": 5})
    assert desconto_alias.status_code == 200
    assert desconto_alias.json["desconto"] == 5
    servico_alias = _json(client, "post", f"/api/v1/os/{ordem_id}/servicos", {
        "servico_id": servico_id,
        "quantidade": 1,
        "preco": 15,
    })
    assert servico_alias.status_code == 200
    anotacao_alias = _json(client, "post", f"/api/v1/os/{ordem_id}/anotacoes", {"anotacao": "Cliente avisado"})
    assert anotacao_alias.status_code == 200
    assert "Cliente avisado" in anotacao_alias.json["observacoes"]
    assert client.get(f"/api/v1/os/{ordem_id}/anexos").status_code == 200
    remove_produto_os = _json(client, "delete", f"/api/v1/os/{ordem_id}/produtos/{peca_id}")
    assert remove_produto_os.status_code == 200


def test_api_v1_login_e_regeneracao_token_bearer(tmp_path):
    app, _client, _ordem_id = _make_pages_client(tmp_path)
    api = app.test_client()
    login = api.post("/api/v1/login", json={"email": "admin.pages@example.com", "password": "Senha!123"})
    assert login.status_code == 200
    assert login.cache_control.private and login.cache_control.no_store
    token = login.json["token"]

    bearer = {"Authorization": f"Bearer {token}"}
    conta = app.test_client().get("/api/v1/conta", headers=bearer)
    assert conta.status_code == 200
    assert conta.json["email"] == "admin.pages@example.com"

    regen = app.test_client().post("/api/v1/reGenToken", headers=bearer)
    assert regen.status_code == 200
    assert regen.cache_control.private and regen.cache_control.no_store
    new_token = regen.json["token"]
    assert new_token != token

    assert app.test_client().get("/api/v1/conta", headers=bearer).status_code == 401
    rejected = app.test_client().post("/api/v1/reGenToken", headers=bearer)
    assert rejected.status_code == 401
    assert rejected.cache_control.private and rejected.cache_control.no_store
    assert app.test_client().get("/api/v1/conta", headers={"Authorization": f"Bearer {new_token}"}).status_code == 200
    with app.app_context():
        token_event = EventoLog.query.filter_by(modulo="sessoes", tipo="seguranca").one()
        assert token_event.organization_id == 1
        assert token_event.operacao.startswith("Token API regenerado para usuario #")
        combined = f"{token_event.operacao or ''} {token_event.descricao or ''}"
        assert token not in combined
        assert new_token not in combined


def test_formularios_html_principais_executam_fluxos_de_mutacao(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)

    assert _post(client, "/clientes/novo", {"nome": ""}).status_code == 400
    assert _post(client, "/clientes/novo", {
        "nome": "Cliente Form",
        "telefone": "47988887777",
        "email": "cliente.form@example.com",
        "cidade": "Joinville",
        "uf": "SC",
    }).status_code == 302
    with app.app_context():
        cliente = Cliente.query.filter_by(nome="Cliente Form").one()
        cliente_id = cliente.id
    assert _post(client, f"/clientes/{cliente_id}/editar", {
        "nome": "Cliente Form Editado",
        "telefone": "47988887777",
        "email": "cliente.editado@example.com",
        "cidade": "Joinville",
        "uf": "SC",
    }).status_code == 302
    assert _post(client, f"/clientes/{cliente_id}/deletar", {}).status_code == 302

    assert _post(client, "/fornecedores/novo", {"nome": ""}).status_code == 302
    assert _post(client, "/fornecedores/novo", {
        "nome": "Fornecedor Form",
        "telefone": "4733333333",
        "email": "fornecedor@example.com",
        "cep": "89000000",
        "cidade": "Joinville",
    }).status_code == 302
    with app.app_context():
        fornecedor_id = Fornecedor.query.filter_by(nome="Fornecedor Form").one().id
    assert _post(client, f"/fornecedores/{fornecedor_id}/editar", {
        "nome": "Fornecedor Form Editado",
        "telefone": "4733333333",
        "email": "fornecedor.editado@example.com",
        "cep": "89000000",
        "cidade": "Joinville",
    }).status_code == 302
    assert _post(client, f"/fornecedores/{fornecedor_id}/deletar", {}).status_code == 302

    assert _post(client, "/estoque/nova", {"nome": "A"}).status_code == 302
    assert _post(client, "/estoque/nova", {
        "nome": "Peca Form",
        "codigo": "PF-1",
        "categoria": "Teste",
        "localizacao": "A1",
        "quantidade": "3",
        "estoque_minimo": "1",
        "custo": "10",
        "margem": "25",
    }).status_code == 302
    with app.app_context():
        peca_id = Peca.query.filter_by(nome="Peca Form").one().id
    assert _post(client, f"/estoque/{peca_id}/movimentacao", {
        "tipo": "entrada",
        "quantidade": "2",
        "justificativa": "Compra inicial",
    }).status_code == 302
    assert _post(client, f"/estoque/{peca_id}/movimentacao", {
        "tipo": "saida",
        "quantidade": "1",
        "justificativa": "Uso teste",
    }).status_code == 302
    assert _post(client, f"/estoque/{peca_id}/movimentacao", {
        "tipo": "ajuste",
        "quantidade": "4",
        "justificativa": "Contagem teste",
    }).status_code == 302
    assert _post(client, f"/estoque/{peca_id}/deletar", {}).status_code == 302

    assert _post(client, "/financeiro/nova", {"valor": "abc"}).status_code == 302
    assert _post(client, "/financeiro/nova", {
        "tipo": "receita",
        "categoria": "servico",
        "descricao": "Transacao Form",
        "valor": "120",
        "status": "pendente",
        "parcelas": "1",
        "data_vencimento": datetime.now().date().isoformat(),
    }).status_code == 302
    with app.app_context():
        transacao_id = Transacao.query.filter_by(descricao="Transacao Form").one().id
    assert _post(client, f"/financeiro/{transacao_id}/conciliar", {"referencia": "extrato-1"}).status_code == 302
    assert _post(client, f"/financeiro/{transacao_id}/pagar", {}).status_code == 302
    assert _post(client, f"/financeiro/{transacao_id}/deletar", {}).status_code == 302

    assert _post(client, "/os/nova", {"cliente_id": ""}).status_code == 400
    with app.app_context():
        cliente_base_id = Cliente.query.filter_by(nome="Cliente Paginas").one().id
    response = _post(client, "/os/nova", {
        "cliente_id": str(cliente_base_id),
        "tipo_aparelho": "Desktop",
        "marca": "Marca",
        "modelo": "Modelo",
        "defeito_alegado": "Liga e desliga",
        "valor_servico": "150",
        "desconto": "0",
        "garantia_dias": "90",
        "prio": "urgente",
        "status": "recepcao",
        "opening_duration_seconds": "42",
        "entrada_acessorios": "Carregador e capa",
        "entrada_estado_visual": "Riscos na tampa",
        "entrada_senha_padrao": "1234",
    })
    assert response.status_code == 302
    with app.app_context():
        nova_os = OrdemServico.query.filter_by(tipo_aparelho="Desktop").one()
        nova_os_id = nova_os.id
        assert "Acessorios recebidos: Carregador e capa" in nova_os.observacoes
        assert "Estado visual: Riscos na tampa" in nova_os.observacoes
        assert "Senha/padrao: 1234" in nova_os.observacoes
        log = EventoLog.query.filter_by(modulo="os", tipo="criacao").order_by(EventoLog.id.desc()).first()
        assert log.descricao == "tempo_abertura_segundos=42"
    assert _post(client, f"/os/{nova_os_id}/editar", {
        "tipo_aparelho": "Desktop",
        "marca": "Marca Editada",
        "modelo": "Modelo",
        "defeito_alegado": "Atualizado",
        "valor_servico": "180",
        "desconto": "10",
        "garantia_dias": "120",
        "status": "pronto",
        "prio": "normal",
    }).status_code == 302
    with app.app_context():
        assert OSHistorico.query.filter_by(
            os_id=nova_os_id,
            status_anterior="recepcao",
            status_novo="pronto",
        ).count() == 1
        assert Notification.query.filter_by(
            event_type="os_status_pronto",
            organization_id=1,
        ).count() >= 1
    assert _post(client, f"/os/{nova_os_id}/status", {"status": "status-invalido"}).status_code == 302
    assert _post(client, f"/os/{ordem_id}/deletar", {}).status_code == 302

    assert _post(client, "/coleta/agendar", {"nome": ""}).status_code == 400
    assert _post(client, "/coleta/agendar", {
        "nome": "Cliente Coleta",
        "telefone": "47977776666",
        "endereco": "Rua Teste",
        "numero_casa": "10",
        "cidade": "Joinville",
        "uf": "SC",
        "observacoes": "Buscar na recepcao",
    }).status_code == 302
    with app.app_context():
        coleta_id = ColetaAgendada.query.join(Cliente).filter(Cliente.nome == "Cliente Coleta").one().id
    assert client.get(f"/coletas/{coleta_id}/concluir").status_code == 200
    assert _post(client, f"/coletas/{coleta_id}/concluir", {
        "tipo_aparelho": "Notebook",
        "marca": "Marca",
        "modelo": "Modelo",
        "defeito_alegado": "Nao carrega",
        "garantia_dias": "90",
        "fotos": (_png_upload(), "foto.png"),
    }).status_code == 302


def test_pwa_e_guardas_de_login_cobrem_fluxos_publicos_e_primeiro_acesso(tmp_path):
    app, client, _ordem_id = _make_pages_client(tmp_path)

    service_worker = client.get("/service-worker.js")
    assert service_worker.status_code == 200
    assert service_worker.headers["Service-Worker-Allowed"] == "/"

    anon = app.test_client()
    assert anon.get("/pwa-start").status_code == 200
    assert anon.get("/").status_code == 302

    empty_app = create_app("development")
    empty_app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with empty_app.app_context():
        db.drop_all()
        db.create_all()
        from flask import session as flask_session

        from app.routes.pages import login_required

        with empty_app.test_request_context("/"):
            flask_session["usuario_id"] = 999
            response = login_required(lambda: "ok")()
    assert response.status_code == 302
    assert "/primeiro-acesso" in response.location


def test_aliases_zokyo_renderizam_ou_redirecionam_sem_erro(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        cliente_id = Cliente.query.filter_by(nome="Cliente Paginas").one().id
        fornecedor_id = Fornecedor.query.filter_by(nome="Fornecedor Paginas").one().id
        peca_id = Peca.query.filter_by(codigo="PAG-1").one().id
        transacao_id = Transacao.query.filter_by(descricao="Entrada").one().id
        admin_id = Usuario.query.filter_by(email="admin.pages@example.com").one().id
        evento = EventoLog(
            organization_id=1,
            usuario_id=admin_id,
            usuario_nome="Admin",
            tipo="edicao",
            modulo="teste",
            operacao="Evento Zokyo",
            descricao="Auditoria Zokyo",
        )
        servico = DefeitoPadrao(
            organization_id=1,
            tipo_aparelho="Notebook",
            sintoma="Limpeza preventiva",
            solucao="Limpeza interna e troca de pasta termica",
        )
        db.session.add_all([evento, servico])
        db.session.commit()
        servico_id = servico.id
        evento_id = evento.id

    paths = [
        "/zokyo",
        "/home",
        "/zokyo/pesquisar?termo=Cliente",
        "/login/verificarLogin",
        "/zokyo/minhaConta",
        "/zokyo/alterarSenha",
        "/mine",
        "/mine/painel",
        "/mine/conta",
        "/mine/editarDados",
        "/mine/os",
        "/mine/minha_ordem_de_servico",
        f"/mine/visualizarOs/{ordem_id}",
        f"/mine/detalhesOs/{ordem_id}",
        f"/mine/imprimirOs/{ordem_id}",
        f"/mine/imprimirCompra/{transacao_id}",
        "/mine/adicionarOs",
        "/mine/compras",
        f"/mine/visualizarCompra/{transacao_id}",
        "/mine/cobrancas",
        f"/mine/atualizarcobranca/{transacao_id}",
        "/mine/cadastrar",
        "/mine/resetarSenha",
        "/zokyo/configurar",
        "/zokyo/emitente",
        "/zokyo/cadastrarEmitente",
        "/zokyo/editarEmitente",
        "/zokyo/editarLogo",
        "/zokyo/atualizarBanco",
        "/zokyo/atualizarZokyo",
        "/zokyo/emails",
        "/zokyo/excluirEmail",
        "/zokyo/backup",
        "/permissoes",
        "/auditoria",
        "/relatorios/clientes",
        "/relatorios/produtos",
        "/relatorios/servicos",
        "/relatorios/os",
        "/relatorios/vendas",
        "/relatorios/financeiro",
        "/relatorios/sku",
        "/relatorios/receitasBrutasMei",
        "/clientes/",
        "/clientes/adicionar",
        f"/clientes/editar/{cliente_id}",
        f"/clientes/visualizar/{cliente_id}",
        "/fornecedores/adicionar",
        f"/fornecedores/editar/{fornecedor_id}",
        f"/fornecedores/visualizar/{fornecedor_id}",
        "/produtos/",
        "/produtos/adicionar",
        f"/produtos/editar/{peca_id}",
        f"/produtos/visualizar/{peca_id}",
        "/servicos/",
        "/servicos/index",
        "/servicos/adicionar",
        f"/servicos/editar/{servico_id}",
        f"/servicos/visualizar/{servico_id}",
        "/vendas/",
        "/vendas/index",
        "/vendas/adicionar",
        "/financeiro/",
        "/financeiro/lancamentos/",
        "/lancamentos/",
        "/financeiro/adicionar",
        "/financeiro/adicionarReceita",
        "/financeiro/adicionarDespesa",
        "/financeiro/adicionarReceita_parc",
        "/lancamentos/adicionar",
        f"/lancamentos/visualizar/{transacao_id}",
        f"/lancamentos/editar/{transacao_id}",
        "/cobrancas/",
        "/cobrancas/cobrancas",
        "/cobrancas/adicionar",
        f"/cobrancas/visualizar/{transacao_id}",
        "/garantias/",
        "/garantias/index",
        "/garantias/adicionar",
        f"/garantias/editar/{ordem_id}",
        f"/garantias/visualizar/{ordem_id}",
        "/arquivos/",
        "/arquivos/adicionar",
        "/arquivos/download/1",
        "/os/",
        "/os/adicionar",
        f"/os/imprimir/{ordem_id}",
        f"/os/imprimirTermica/{ordem_id}",
        f"/os/visualizar/{ordem_id}",
        f"/os/editar/{ordem_id}",
    ]
    for path in paths:
        response = client.get(path, follow_redirects=True)
        assert response.status_code == 200, f"{path}: {response.status_code} {response.get_data(as_text=True)[:300]}"

    assert client.get("/auditoria/clean").status_code == 405
    assert _post(client, "/auditoria/clean", {}).status_code == 302

    relatorio_clientes = client.get("/relatorios/clientes")
    assert relatorio_clientes.status_code == 200
    assert relatorio_clientes.mimetype == "text/csv"
    assert b"Cliente Paginas" in relatorio_clientes.data
    relatorio_produtos_rapid = client.get("/relatorios/produtosRapid")
    assert relatorio_produtos_rapid.status_code == 200
    assert relatorio_produtos_rapid.mimetype == "text/csv"
    assert b"Peca Paginas" in relatorio_produtos_rapid.data

    produto_novo = client.get("/produtos/adicionar")
    assert produto_novo.status_code == 200
    assert b"Adicionar Produto" in produto_novo.data

    produto_editar = client.get(f"/produtos/editar/{peca_id}")
    assert produto_editar.status_code == 200
    assert b"Editar Produto" in produto_editar.data

    produto_ver = client.get(f"/produtos/visualizar/{peca_id}")
    assert produto_ver.status_code == 200
    assert b"Visualizar Produto" in produto_ver.data
    assert b"Peca Paginas" in produto_ver.data

    adiciona_produto_os = _post(client, "/os/adicionarProduto", {
        "idOsProduto": str(ordem_id),
        "idProduto": str(peca_id),
        "quantidade": "2",
        "preco": "25.50",
    })
    assert adiciona_produto_os.status_code == 302
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        peca = db.session.get(Peca, peca_id)
        assert float(ordem.valor_pecas) == 51
        assert peca.quantidade == 3

    adiciona_servico_os = _post(client, "/os/adicionarServico", {
        "idOsServico": str(ordem_id),
        "idServico": str(servico_id),
        "quantidade": "1",
        "preco": "40",
    })
    assert adiciona_servico_os.status_code == 302
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        assert float(ordem.valor_servico) == 140
        assert "Limpeza preventiva" in (ordem.observacoes or "")

    desconto_os = _post(client, "/os/adicionarDesconto", {
        "idOs": str(ordem_id),
        "tipoDesconto": "valor",
        "desconto": "10",
    })
    assert desconto_os.status_code == 302
    faturar_os = _post(client, "/os/faturar", {
        "idOs": str(ordem_id),
        "status": "pago",
        "forma_pagamento": "PIX",
        "vencimento": "2026-07-30",
        "recebimento": "2026-07-30",
    })
    assert faturar_os.status_code == 302
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        receita = Transacao.query.filter_by(os_id=ordem_id, tipo="receita").one()
        receita_os_id = receita.id
        assert float(ordem.desconto) == 10
        assert float(receita.valor) == ordem.valor_total
        assert receita.status == "pago"

    remove_produto_os = _post(client, "/os/excluirProduto", {
        "idOs": str(ordem_id),
        "idProduto": str(peca_id),
    })
    assert remove_produto_os.status_code == 302
    with app.app_context():
        ordem = db.session.get(OrdemServico, ordem_id)
        peca = db.session.get(Peca, peca_id)
        assert float(ordem.valor_pecas) == 0
        assert peca.quantidade == 5

    cliente_novo = client.get("/clientes/adicionar")
    assert cliente_novo.status_code == 200
    assert b"Adicionar Cliente" in cliente_novo.data

    cliente_editar = client.get(f"/clientes/editar/{cliente_id}")
    assert cliente_editar.status_code == 200
    assert b"Editar Cliente" in cliente_editar.data

    cliente_ver = client.get(f"/clientes/visualizar/{cliente_id}")
    assert cliente_ver.status_code == 200
    assert b"Visualizar Cliente" in cliente_ver.data
    assert b"Cliente Paginas" in cliente_ver.data

    fornecedor_novo = client.get("/fornecedores/adicionar")
    assert fornecedor_novo.status_code == 200
    assert b"Adicionar Fornecedor" in fornecedor_novo.data

    fornecedor_editar = client.get(f"/fornecedores/editar/{fornecedor_id}")
    assert fornecedor_editar.status_code == 200
    assert b"Editar Fornecedor" in fornecedor_editar.data

    fornecedor_ver = client.get(f"/fornecedores/visualizar/{fornecedor_id}")
    assert fornecedor_ver.status_code == 200
    assert b"Visualizar Fornecedor" in fornecedor_ver.data
    assert b"Fornecedor Paginas" in fornecedor_ver.data

    lancamento_novo = client.get("/financeiro/adicionar")
    assert lancamento_novo.status_code == 200
    assert "Adicionar Lançamento".encode("utf-8") in lancamento_novo.data

    lancamento_editar = client.get(f"/lancamentos/editar/{transacao_id}")
    assert lancamento_editar.status_code == 200
    assert "Editar Lançamento".encode("utf-8") in lancamento_editar.data

    lancamento_ver = client.get(f"/lancamentos/visualizar/{transacao_id}")
    assert lancamento_ver.status_code == 200
    assert "Visualizar Lançamento".encode("utf-8") in lancamento_ver.data
    assert b"Entrada" in lancamento_ver.data

    venda_nova = client.get("/vendas/adicionar")
    assert venda_nova.status_code == 200
    assert b"Adicionar Venda" in venda_nova.data

    venda_editar = client.get(f"/vendas/editar/{transacao_id}")
    assert venda_editar.status_code == 200
    assert b"Editar Venda" in venda_editar.data

    venda_ver = client.get(f"/vendas/visualizar/{transacao_id}")
    assert venda_ver.status_code == 200
    assert b"Visualizar Venda" in venda_ver.data
    assert client.get(f"/vendas/imprimir/{transacao_id}").mimetype == "application/pdf"
    assert client.get(f"/vendas/imprimirVendaOrcamento/{transacao_id}").mimetype == "application/pdf"
    venda_termica = client.get(f"/vendas/imprimirTermica/{transacao_id}")
    assert venda_termica.status_code == 200
    assert venda_termica.mimetype == "text/plain"
    assert b"COMPROVANTE DE VENDA" in venda_termica.data

    cobranca_ver = client.get(f"/cobrancas/visualizar/{transacao_id}")
    assert cobranca_ver.status_code == 200
    assert "Visualizar Cobrança".encode("utf-8") in cobranca_ver.data

    cobranca_atualizar = _post(client, "/cobrancas/atualizar", {
        "id": str(transacao_id),
        "descricao": "Cobranca Atualizada",
        "valor": "200.50",
        "status": "pendente",
        "vencimento": "2026-07-31",
        "forma_pagamento": "Boleto",
    })
    assert cobranca_atualizar.status_code == 302
    assert _post(client, "/cobrancas/confirmarPagamento", {"id": str(transacao_id), "recebimento": "2026-08-01"}).status_code == 302
    with app.app_context():
        cobranca = db.session.get(Transacao, transacao_id)
        assert cobranca.descricao == "Cobranca Atualizada"
        assert float(cobranca.valor) == 200.5
        assert cobranca.status == "pago"
    assert _post(client, "/cobrancas/enviarEmail", {"id": str(receita_os_id)}).status_code == 302
    with app.app_context():
        notification = Notification.query.filter_by(event_type="billing_charge").one()
        assert notification.recipient == "cliente@example.com"
        assert "Cobrança" in notification.payload["subject"]

    with app.app_context():
        cobranca = db.session.get(Transacao, receita_os_id)
        cobranca.status = "pendente"
        db.session.commit()
    pagamento = _json(client, "post", f"/api/v1/cobrancas/{receita_os_id}/pagamento", {
        "gateway": "asaas",
        "metodo": "pix",
        "dias": 10,
    })
    assert pagamento.status_code == 200
    payload = pagamento.get_json()
    assert payload["payment"]["payment_gateway"] == "pix"
    assert payload["payment"]["payment_method"] == "pix"
    assert payload["payment"]["payload"].startswith("000201")
    assert payload["payment"]["barcode"]
    detalhe_pagamento = _json(client, "get", f"/api/v1/cobrancas/{receita_os_id}/pagamento")
    assert detalhe_pagamento.status_code == 200
    assert detalhe_pagamento.get_json()["payment"]["payload"] == payload["payment"]["payload"]

    assert _post(client, "/cobrancas/cancelar", {"id": str(transacao_id)}).status_code == 302
    with app.app_context():
        assert db.session.get(Transacao, transacao_id).status == "cancelado"

    garantia_nova = client.get("/garantias/adicionar")
    assert garantia_nova.status_code == 200
    assert b"Adicionar Garantia" in garantia_nova.data

    garantia_editar = client.get(f"/garantias/editar/{ordem_id}")
    assert garantia_editar.status_code == 200
    assert b"Editar Garantia" in garantia_editar.data

    with app.app_context():
        pagamento_garantia = db.session.get(Transacao, receita_os_id)
        pagamento_garantia.status = "pago"
        pagamento_garantia.valor = db.session.get(OrdemServico, ordem_id).valor_total
        pagamento_garantia.data_pagamento = datetime.now()
        db.session.commit()

    garantia_post = _post(client, "/garantias/adicionar", {
        "os_id": str(ordem_id),
        "data_saida": "2026-07-28",
        "garantia_dias": "120",
        "observacoes": "Garantia Zokyo",
    })
    assert garantia_post.status_code == 302
    with app.app_context():
        event = OSHistorico.query.filter_by(os_id=ordem_id, status_novo="entregue").one()
        assert event.justificativa == "Entrega registrada na configuração da garantia."

    garantia_ver = client.get(f"/garantias/visualizar/{ordem_id}")
    assert garantia_ver.status_code == 200
    assert b"Visualizar Garantia" in garantia_ver.data
    assert b"120 dias" in garantia_ver.data

    assert client.get("/permissoes").status_code == 302
    assert _post(client, f"/permissoes/editar/{admin_id}", {"permissoes_extra": "logs.view"}).status_code == 302
    with app.app_context():
        assert "logs.view" not in (db.session.get(Usuario, admin_id).permissoes_extra or [])
    audit_alias = client.get("/auditoria?modulo=teste")
    assert audit_alias.status_code == 302
    assert audit_alias.location.endswith("/logs?modulo=teste")
    audit_clean = client.post("/auditoria/clean", data={"_csrf_token": "csrf-pages"})
    assert audit_clean.status_code == 302
    assert audit_clean.location.endswith("/logs")
    with app.app_context():
        assert db.session.get(EventoLog, evento_id) is not None
    assert client.get("/zokyo/configurar").status_code == 200
    assert client.get("/zokyo/emitente").status_code == 200

    backup_page = client.get("/zokyo/backup")
    assert backup_page.status_code == 200
    assert b"Backup" in backup_page.data
    assert b"clientes" in backup_page.data

    arquivo_novo = client.get("/arquivos/adicionar")
    assert arquivo_novo.status_code == 200
    assert b"Adicionar Arquivo" in arquivo_novo.data

    upload = client.post(
        "/arquivos/adicionar",
        data={
            "_csrf_token": "csrf-pages",
            "os_id": str(ordem_id),
            "descricao": "Foto teste Zokyo",
            "fotos": (_png_upload(), "zokyo-test.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert upload.status_code == 302
    with app.app_context():
        foto_id = OSFoto.query.filter_by(original_filename="zokyo-test.png").one().id

    arquivo_ver = client.get(f"/arquivos/visualizar/{foto_id}")
    assert arquivo_ver.status_code == 200
    assert b"Visualizar Arquivo" in arquivo_ver.data
    assert b"zokyo-test.png" in arquivo_ver.data

    assert _post(client, f"/lancamentos/editar/{transacao_id}", {
        "tipo": "receita",
        "categoria": "servico",
        "descricao": "Entrada Editada",
        "valor": "150.25",
        "status": "pendente",
        "data_vencimento": "2026-07-30",
        "forma_pagamento": "PIX",
        "comissao_percentual": "0",
    }).status_code == 302


def test_paginas_html_cobrem_filtros_alertas_e_consultas(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        cfg = Configuracao.get()
        cfg.alerta_caixa_minimo = 500
        cfg.meta_receita_mensal = 100
        cfg.alerta_vencimento_dias = 10
        cliente = Cliente.query.filter_by(nome="Cliente Paginas").one()
        cliente.ativo = False
        peca = Peca.query.filter_by(codigo="PAG-1").one()
        peca.categoria = "Filtro"
        peca.quantidade = 1
        peca.estoque_minimo = 5
        ordem = db.session.get(OrdemServico, ordem_id)
        ordem.status = "pronto"
        ordem.prio = "urgente"
        ordem.data_prev = datetime.now() - timedelta(days=2)
        atrasada = OrdemServico(
            organization_id=1,
            cliente_id=cliente.id,
            usuario_id=ordem.usuario_id,
            tipo_aparelho="Tablet",
            marca="BuscaEspecial",
            modelo="Modelo_%_Busca",
            defeito_alegado="Tela",
            status="em_reparo",
            prio="normal",
            data_prev=datetime.now() - timedelta(days=3),
        )
        receita_paga = Transacao(
            organization_id=1,
            tipo="receita",
            categoria="servico",
            descricao="Receita paga",
            valor=80,
            status="pago",
            data_vencimento=datetime.now(),
            data_pagamento=datetime.now(),
        )
        despesa_paga = Transacao(
            organization_id=1,
            tipo="despesa",
            categoria="compra",
            descricao="Despesa paga",
            valor=120,
            status="pago",
            data_vencimento=datetime.now(),
            data_pagamento=datetime.now(),
        )
        db.session.add_all([atrasada, receita_paga, despesa_paga])
        db.session.commit()

    assert client.get("/").status_code == 200
    assert client.get("/os?q=Busca%25_&status=em_reparo&prio=normal&page=1").status_code == 200
    assert client.get("/clientes?q=47999999999&ativo=0").status_code == 200
    assert client.get("/estoque?q=PAG%25&cat=Filtro&critico=1&page=1").status_code == 200
    assert client.get("/fornecedores?q=Fornecedor%25").status_code == 200
    assert client.get("/financeiro?preset=semana&tipo=receita&status=pendente").status_code == 200
    assert client.get("/financeiro?preset=ano").status_code == 200
    assert client.get("/financeiro?data_ini=invalida&data_fim=invalida").status_code == 200
    assert client.get("/pwa-start").status_code == 200


def test_coleta_html_cobre_cancelamento_e_erros_de_conclusao(tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        cliente = Cliente.query.filter_by(nome="Cliente Paginas").one()
        admin = Usuario.query.filter_by(email="admin.pages@example.com").one()
        coleta_agendada = ColetaAgendada(
            organization_id=1,
            cliente_id=cliente.id,
            usuario_id=admin.id,
            status="agendada",
            observacoes="Buscar no balcao",
            endereco="Rua A",
            numero_casa="10",
            cidade="Joinville",
            uf="SC",
        )
        coleta_concluida = ColetaAgendada(
            organization_id=1,
            cliente_id=cliente.id,
            usuario_id=admin.id,
            status="concluida",
            os_id=ordem_id,
        )
        coleta_cancelada = ColetaAgendada(
            organization_id=1,
            cliente_id=cliente.id,
            usuario_id=admin.id,
            status="cancelada",
        )
        db.session.add_all([coleta_agendada, coleta_concluida, coleta_cancelada])
        db.session.commit()
        agendada_id = coleta_agendada.id
        concluida_id = coleta_concluida.id
        cancelada_id = coleta_cancelada.id

    assert _post(client, f"/coletas/{agendada_id}/cancelar", {}).status_code == 302
    assert _post(client, f"/coletas/{concluida_id}/cancelar", {}).status_code == 302
    assert client.get(f"/coletas/{concluida_id}/concluir").status_code == 302
    assert _post(client, f"/coletas/{concluida_id}/concluir", {}).status_code == 302
    assert _post(client, f"/coletas/{cancelada_id}/concluir", {}).status_code == 302

    with app.app_context():
        cliente = Cliente.query.filter_by(nome="Cliente Paginas").one()
        admin = Usuario.query.filter_by(email="admin.pages@example.com").one()
        coleta_erro = ColetaAgendada(organization_id=1, cliente_id=cliente.id, usuario_id=admin.id)
        coleta_upload = ColetaAgendada(organization_id=1, cliente_id=cliente.id, usuario_id=admin.id)
        coleta_garantia = ColetaAgendada(organization_id=1, cliente_id=cliente.id, usuario_id=admin.id)
        db.session.add_all([coleta_erro, coleta_upload, coleta_garantia])
        db.session.commit()
        erro_id = coleta_erro.id
        upload_id = coleta_upload.id
        garantia_id = coleta_garantia.id

    assert _post(client, f"/coletas/{erro_id}/concluir", {
        "tipo_aparelho": "",
        "marca": "",
        "modelo": "",
        "defeito_alegado": "",
    }).status_code == 400
    assert _post(client, f"/coletas/{upload_id}/concluir", {
        "tipo_aparelho": "Notebook",
        "marca": "Marca",
        "modelo": "Modelo",
        "defeito_alegado": "Falha",
        "fotos": (BytesIO(b"texto"), "foto.txt"),
    }).status_code == 400
    assert _post(client, f"/coletas/{garantia_id}/concluir", {
        "tipo_aparelho": "Notebook",
        "marca": "Marca",
        "modelo": "Modelo",
        "defeito_alegado": "Falha",
        "garantia_dias": "abc",
    }).status_code == 400


def test_os_html_cobre_validacoes_status_pdf_foto_e_devolucao_estoque(monkeypatch, tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)
    with app.app_context():
        cliente_id = Cliente.query.filter_by(nome="Cliente Paginas").one().id
        peca = Peca.query.filter_by(codigo="PAG-1").one()
        peca.quantidade = 4
        db.session.execute(
            db.text("INSERT INTO os_pecas (os_id, peca_id, quantidade, valor_unitario) VALUES (:os, :peca, 2, 10)"),
            {"os": ordem_id, "peca": peca.id},
        )
        db.session.commit()

    assert _post(client, "/os/nova", {"cliente_id": "999999"}).status_code == 400
    assert _post(client, "/os/nova", {
        "cliente_id": str(cliente_id),
        "valor_servico": "abc",
    }).status_code == 400
    assert _post(client, "/os/nova", {
        "cliente_id": str(cliente_id),
        "valor_servico": "-1",
        "desconto": "0",
        "garantia_dias": "90",
    }).status_code == 400
    assert _post(client, "/os/nova", {
        "cliente_id": str(cliente_id),
        "valor_servico": "10",
        "desconto": "20",
        "garantia_dias": "90",
    }).status_code == 400
    response = _post(client, "/os/nova", {
        "cliente_id": str(cliente_id),
        "tipo_aparelho": "Monitor",
        "marca": "Marca",
        "modelo": "Modelo",
        "defeito_alegado": "Imagem",
        "valor_servico": "20",
        "desconto": "0",
        "garantia_dias": "30",
        "status": "fora-da-lista",
        "prio": "fora-da-lista",
    })
    assert response.status_code == 302

    base_update = {
        "tipo_aparelho": "Notebook",
        "marca": "Marca",
        "modelo": "Modelo",
        "defeito_alegado": "Falha",
        "valor_servico": "100",
        "desconto": "0",
        "garantia_dias": "90",
        "status": "recepcao",
        "prio": "normal",
    }
    for extra in (
        {"valor_servico": "abc"},
        {"valor_servico": "-1"},
        {"desconto": "200"},
        {"data_entrada": "data-ruim"},
        {"data_saida": "data-ruim"},
        {"data_prev": "data-ruim"},
    ):
        payload = {**base_update, **extra}
        assert _post(client, f"/os/{ordem_id}/editar", payload).status_code == 400

    fake_notification = type("NotificationStub", (), {"id": 1, "payload": {"last_result": {"sucesso": True}}})()
    monkeypatch.setattr("app.services.notifications.enqueue_email", lambda *args, **kwargs: (fake_notification, True))
    monkeypatch.setattr("app.services.notifications.enqueue_whatsapp", lambda *args, **kwargs: (fake_notification, True))
    monkeypatch.setattr("app.services.notifications.process_notification", lambda *_args, **_kwargs: fake_notification)
    monkeypatch.setattr("app.services.message_templates.render_template", lambda *args, **kwargs: ("Assunto", "Corpo"))
    assert _post(client, f"/os/{ordem_id}/status", {"status": "pronto"}).status_code == 302
    assert _post(client, f"/os/{ordem_id}/status", {"status": "cancelado"}).status_code == 302

    monkeypatch.setattr("app.utils.pdf_gen.gerar_pdf_os", lambda _os: (_ for _ in ()).throw(RuntimeError("sem pdf")))
    assert client.get(f"/os/{ordem_id}/pdf").status_code == 302

    with app.app_context():
        admin = Usuario.query.filter_by(email="admin.pages@example.com").one()
        foto = OSFoto(
            organization_id=1,
            os_id=ordem_id,
            usuario_id=admin.id,
            filename="os_fotos/inexistente.png",
            original_filename="inexistente.png",
            mime_type="image/png",
        )
        db.session.add(foto)
        db.session.commit()
        foto_id = foto.id
    assert client.get(f"/uploads/os-fotos/{foto_id}").status_code == 404


def test_estoque_fornecedores_clientes_e_financeiro_cobrem_erros_restantes(tmp_path):
    app, client, _ordem_id = _make_pages_client(tmp_path)

    assert _post(client, "/estoque/nova", {
        "nome": "Peca Invalida",
        "quantidade": "abc",
    }).status_code == 302
    assert _post(client, "/estoque/nova", {
        "nome": "Peca Negativa",
        "quantidade": "-1",
        "estoque_minimo": "1",
        "custo": "0",
        "margem": "0",
    }).status_code == 302
    with app.app_context():
        admin = Usuario.query.filter_by(email="admin.pages@example.com").one()
        peca_sem_historico = Peca(organization_id=1, nome="Peca Sem Historico", quantidade=0, estoque_minimo=1)
        peca_movimento = Peca(organization_id=1, nome="Peca Movimento", quantidade=1, estoque_minimo=1)
        db.session.add_all([peca_sem_historico, peca_movimento])
        db.session.flush()
        movimento = InventoryMovement(
            organization_id=1,
            part_id=peca_movimento.id,
            user_id=admin.id,
            movement_type="entrada",
            quantity_delta=1,
            quantity_before=0,
            quantity_after=1,
            reason="Historico",
        )
        db.session.add(movimento)
        db.session.commit()
        sem_historico_id = peca_sem_historico.id
        movimento_id = peca_movimento.id

    assert _post(client, f"/estoque/{movimento_id}/movimentacao", {"tipo": "x"}).status_code == 302
    assert _post(client, f"/estoque/{movimento_id}/movimentacao", {
        "tipo": "entrada",
        "quantidade": "abc",
    }).status_code == 302
    assert _post(client, f"/estoque/{movimento_id}/movimentacao", {
        "tipo": "entrada",
        "quantidade": "-1",
    }).status_code == 302
    assert _post(client, f"/estoque/{movimento_id}/movimentacao", {
        "tipo": "entrada",
        "quantidade": "1000000",
    }).status_code == 302
    assert _post(client, f"/estoque/{movimento_id}/movimentacao", {
        "tipo": "entrada",
        "quantidade": "1",
        "justificativa": "abc",
    }).status_code == 302
    assert _post(client, f"/estoque/{movimento_id}/movimentacao", {
        "tipo": "saida",
        "quantidade": "999",
        "justificativa": "Teste estoque",
    }).status_code == 302
    assert _post(client, f"/estoque/{movimento_id}/deletar", {}).status_code == 302
    assert _post(client, f"/estoque/{sem_historico_id}/deletar", {}).status_code == 302

    assert _post(client, "/fornecedores/novo", {"nome": "Fornecedor X", "cnpj": "111"}).status_code == 302
    assert _post(client, "/fornecedores/novo", {
        "nome": "Fornecedor X",
        "email": "email-invalido",
    }).status_code == 302
    assert _post(client, "/fornecedores/novo", {
        "nome": "Fornecedor X",
        "cep": "123",
    }).status_code == 302
    with app.app_context():
        fornecedor_id = Fornecedor.query.filter_by(nome="Fornecedor Paginas").one().id
    assert _post(client, f"/fornecedores/{fornecedor_id}/editar", {"nome": ""}).status_code == 302
    assert _post(client, f"/fornecedores/{fornecedor_id}/editar", {
        "nome": "Fornecedor Paginas",
        "cnpj": "111",
    }).status_code == 302
    assert _post(client, f"/fornecedores/{fornecedor_id}/editar", {
        "nome": "Fornecedor Paginas",
        "email": "email-invalido",
    }).status_code == 302
    assert _post(client, f"/fornecedores/{fornecedor_id}/editar", {
        "nome": "Fornecedor Paginas",
        "cep": "123",
    }).status_code == 302

    assert _post(client, "/clientes/novo", {
        "nome": "Cliente Paginas",
        "telefone": "47999999999",
    }).status_code == 400
    with app.app_context():
        cliente_id = Cliente.query.filter_by(nome="Cliente Paginas").one().id
        outro = Cliente(organization_id=1, nome="Outro Cliente", telefone="47999999999")
        db.session.add(outro)
        db.session.commit()
        outro_id = outro.id
    assert _post(client, f"/clientes/{outro_id}/editar", {
        "nome": "Cliente Paginas",
        "telefone": "47999999999",
    }).status_code == 400
    assert client.get("/clientes?ativo=1").status_code == 200
    assert _post(client, f"/clientes/{cliente_id}/deletar", {}).status_code == 302

    assert _post(client, "/financeiro/nova", {"valor": "-1"}).status_code == 302
    assert _post(client, "/financeiro/nova", {"valor": "10", "tipo": "invalido"}).status_code == 302
    assert _post(client, "/financeiro/nova", {
        "valor": "10",
        "tipo": "receita",
        "descricao": "",
    }).status_code == 302
    assert _post(client, "/financeiro/nova", {
        "valor": "10000000",
        "tipo": "receita",
        "descricao": "Valor alto",
    }).status_code == 302
    assert _post(client, "/financeiro/nova", {
        "valor": "10",
        "tipo": "receita",
        "descricao": "Comissao invalida",
        "comissao_usuario_id": "999999",
    }).status_code == 302
    assert _post(client, "/financeiro/nova", {
        "valor": "10",
        "tipo": "receita",
        "descricao": "Status fallback",
        "status": "fora",
        "parcelas": "1",
    }).status_code == 302
    with app.app_context():
        transacao_id = Transacao.query.filter_by(descricao="Status fallback").one().id
    assert _post(client, f"/financeiro/{transacao_id}/conciliar", {"referencia": "ab"}).status_code == 302


def test_pages_cobre_bordas_restantes_de_coleta_os_pdf_foto_e_notificacao(monkeypatch, tmp_path):
    app, client, ordem_id = _make_pages_client(tmp_path)

    from app.routes.pages import _date_trunc_day, _date_trunc_month, _validar_fotos

    class _Dialect:
        name = "mysql"

    class _Bind:
        dialect = _Dialect()

    monkeypatch.setattr("app.routes.pages.db.session.get_bind", lambda: _Bind())
    assert "date_format" in str(_date_trunc_month(Transacao.criado_em)).lower()
    assert "date_format" in str(_date_trunc_day(Transacao.criado_em)).lower()
    fotos_demais = [
        FileStorage(stream=BytesIO(b"png"), filename=f"foto-{idx}.png", content_type="image/png")
        for idx in range(13)
    ]
    assert _validar_fotos(fotos_demais)[1] == ["Envie no maximo 12 fotos por coleta."]

    assert _post(client, "/coleta/agendar", {
        "nome": "Cliente Invalido",
        "cpf_cnpj": "111",
        "telefone": "123",
        "cep": "123",
        "uf": "XX",
        "data_agendada": "data-ruim",
    }).status_code == 400

    with app.app_context():
        admin = Usuario.query.filter_by(email="admin.pages@example.com").one()
        admin_id = admin.id
        cliente_cpf = Cliente(
            organization_id=1,
            nome="Cliente CPF",
            cpf="52998224725",
            telefone=None,
            cep=None,
            endereco=None,
            numero_casa=None,
            cidade=None,
            uf=None,
        )
        cliente_cnpj = Cliente(organization_id=1, nome="Cliente CNPJ", cnpj="04252011000110")
        db.session.add_all([cliente_cpf, cliente_cnpj])
        db.session.commit()

    assert _post(client, "/coleta/agendar", {
        "nome": "Cliente CPF",
        "cpf_cnpj": "52998224725",
        "telefone": "47911112222",
        "cep": "89201000",
        "endereco": "Rua Atualizada",
        "numero_casa": "100",
        "cidade": "Joinville",
        "uf": "SC",
    }).status_code == 302
    assert _post(client, "/coleta/agendar", {
        "nome": "Cliente CNPJ",
        "cpf_cnpj": "04252011000110",
    }).status_code == 302

    with app.app_context():
        cliente = Cliente.query.filter_by(nome="Cliente Paginas").one()
        coleta = ColetaAgendada(organization_id=1, cliente_id=cliente.id, usuario_id=admin_id, observacoes="Obs")
        coleta_limite = ColetaAgendada(organization_id=1, cliente_id=cliente.id, usuario_id=admin_id)
        db.session.add_all([coleta, coleta_limite])
        db.session.commit()
        coleta_id = coleta.id
        coleta_limite_id = coleta_limite.id
        cliente_id = cliente.id

    monkeypatch.setattr("app.routes.pages._check_order_limit", lambda: (_ for _ in ()).throw(PermissionError("limite")))
    assert _post(client, f"/coletas/{coleta_limite_id}/concluir", {
        "tipo_aparelho": "Notebook",
        "marca": "Marca",
        "modelo": "Modelo",
        "defeito_alegado": "Falha",
        "garantia_dias": "90",
        "fotos": (_png_upload(), "foto.png"),
    }).status_code == 302
    assert _post(client, "/os/nova", {"cliente_id": str(cliente_id)}).status_code == 400
    monkeypatch.setattr("app.routes.pages._check_order_limit", lambda: None)

    assert _post(client, f"/coletas/{coleta_id}/concluir", {
        "tipo_aparelho": "Notebook",
        "marca": "Marca",
        "modelo": "Modelo",
        "defeito_alegado": "Falha",
        "garantia_dias": "abc",
        "fotos": (_png_upload(), "foto.png"),
    }).status_code == 400
    assert _post(client, f"/coletas/{coleta_id}/concluir", {
        "tipo_aparelho": "Notebook",
        "marca": "Marca",
        "modelo": "Modelo",
        "defeito_alegado": "Falha",
        "prio": "fora",
        "garantia_dias": "90",
        "fotos": (_png_upload(), "foto.png"),
    }).status_code == 302

    assert client.get("/os?q=47999999999").status_code == 200
    assert _post(client, f"/os/{ordem_id}/editar", {
        "tipo_aparelho": "Notebook",
        "marca": "Marca",
        "modelo": "Modelo",
        "defeito_alegado": "Falha",
        "valor_servico": "120",
        "desconto": "10",
        "garantia_dias": "90",
        "status": "recepcao",
        "prio": "normal",
        "data_entrada": "2026-01-01",
        "data_saida": "2026-01-02",
        "data_prev": "2026-01-03",
    }).status_code == 302

    fake_notification = type("NotificationStub", (), {"id": 1, "payload": {"last_result": {"sucesso": False, "modo": "simulacao", "link": "https://wa.me/1"}}})()
    monkeypatch.setattr("app.services.notifications.enqueue_email", lambda *args, **kwargs: (fake_notification, True))
    monkeypatch.setattr("app.services.notifications.enqueue_whatsapp", lambda *args, **kwargs: (fake_notification, True))
    monkeypatch.setattr("app.services.notifications.process_notification", lambda *_args, **_kwargs: fake_notification)
    monkeypatch.setattr("app.services.message_templates.render_template", lambda *args, **kwargs: ("Assunto", "Corpo"))
    assert _post(client, f"/os/{ordem_id}/status", {"status": "pronto"}).status_code == 302

    with app.app_context():
        cliente_sem_fone = Cliente(organization_id=1, nome="Sem Fone", email="")
        db.session.add(cliente_sem_fone)
        db.session.flush()
        sem_fone = OrdemServico(
            organization_id=1,
            cliente_id=cliente_sem_fone.id,
            usuario_id=admin_id,
            tipo_aparelho="Desktop",
            defeito_alegado="Falha",
            status="recepcao",
            valor_servico=50,
        )
        falha_wpp = OrdemServico(
            organization_id=1,
            cliente_id=cliente_id,
            usuario_id=admin_id,
            tipo_aparelho="Desktop",
            defeito_alegado="Falha",
            status="recepcao",
            valor_servico=60,
        )
        entrega = OrdemServico(
            organization_id=1,
            cliente_id=cliente_id,
            usuario_id=admin_id,
            tipo_aparelho="Desktop",
            defeito_alegado="Falha",
            status="recepcao",
            valor_servico=70,
        )
        db.session.add_all([sem_fone, falha_wpp, entrega])
        db.session.commit()
        sem_fone_id = sem_fone.id
        falha_wpp_id = falha_wpp.id
        entrega_id = entrega.id

    assert _post(client, f"/os/{sem_fone_id}/status", {"status": "pronto"}).status_code == 302
    fake_notification.payload["last_result"] = {"sucesso": False, "erro": "fora", "link": "https://wa.me/1"}
    assert _post(client, f"/os/{falha_wpp_id}/status", {"status": "pronto"}).status_code == 302
    fake_notification.payload["last_result"] = {"sucesso": False, "erro": "fora"}
    assert _post(client, f"/os/{falha_wpp_id}/status", {"status": "em_reparo"}).status_code == 302
    assert _post(client, f"/os/{falha_wpp_id}/status", {"status": "pronto"}).status_code == 302
    assert _post(client, f"/os/{entrega_id}/status", {"status": "entregue"}).status_code == 302

    monkeypatch.setattr("app.utils.pdf_gen.gerar_pdf_os", lambda _os: b"%PDF-pages")
    pdf_response = client.get(f"/os/{entrega_id}/pdf")
    assert pdf_response.status_code == 200
    assert pdf_response.mimetype == "application/pdf"

    with app.app_context():
        photo_path = tmp_path / "uploads" / "os_fotos" / "ok.png"
        photo_path.parent.mkdir(parents=True, exist_ok=True)
        photo_path.write_bytes(b"png")
        foto = OSFoto(
            organization_id=1,
            os_id=entrega_id,
            usuario_id=admin_id,
            filename="os_fotos/ok.png",
            original_filename="ok.png",
            mime_type="image/png",
        )
        db.session.add(foto)
        db.session.execute(
            db.text("INSERT INTO os_pecas (os_id, peca_id, quantidade, valor_unitario) VALUES (:os, :peca, 1, 10)"),
            {"os": entrega_id, "peca": Peca.query.filter_by(codigo="PAG-1").one().id},
        )
        db.session.commit()
        foto_id = foto.id

    assert client.get(f"/uploads/os-fotos/{foto_id}").status_code == 200
    attachment = f"/api/v1/os/{entrega_id}/anexos/{foto_id}"
    assert client.get(attachment).status_code == 200
    assert _post(client, f"/os/{entrega_id}/deletar", {}).status_code == 302
    assert client.get(attachment).status_code == 404
    assert client.get(f"/uploads/os-fotos/{foto_id}").status_code == 404
    assert client.get(f"/arquivos/visualizar/{foto_id}").status_code == 302

    with app.app_context():
        from flask import session as flask_session

        from app.routes.pages import os_deletar

        with app.test_request_context(f"/os/{ordem_id}/deletar", method="POST"):
            flask_session["usuario_id"] = admin_id
            flask_session["nivel"] = "operacional"
            flask_session["_csrf_token"] = "csrf-pages"
            response = os_deletar.__wrapped__(ordem_id)
    assert response.status_code == 302

    with app.app_context():
        outro = Cliente(organization_id=1, nome="Cliente Outro", telefone="47911112222")
        db.session.add(outro)
        db.session.commit()
        outro_id = outro.id
    assert _post(client, f"/clientes/{outro_id}/editar", {
        "nome": "Cliente CPF",
        "telefone": "47911112222",
    }).status_code == 400
    assert _post(client, f"/clientes/{outro_id}/editar", {
        "nome": "A",
        "telefone": "123",
        "cep": "123",
    }).status_code == 400
