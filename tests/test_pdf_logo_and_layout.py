"""PDF logos reject unsafe sources and release HTTP responses on every path."""

import io
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image
from reportlab.pdfgen import canvas

from app import create_app
from app.extensions import db
from app.models import Configuracao, Organization
from app.utils import pdf_gen


@pytest.fixture
def setup(tmp_path, monkeypatch):
    app = create_app("development")
    app.config.update(TESTING=True)
    app.instance_path = str(tmp_path / "instance")
    app.static_folder = str(tmp_path / "static")
    (tmp_path / "instance").mkdir()
    (tmp_path / "static").mkdir()
    texts, images = [], []
    original = canvas.Canvas

    class TracedCanvas(original):
        def drawString(self, x, y, text, *args, **kwargs):
            texts.append(text)
            return super().drawString(x, y, text, *args, **kwargs)

        def drawImage(self, *args, **kwargs):
            images.append(args[0])
            return super().drawImage(*args, **kwargs)

    monkeypatch.setattr(canvas, "Canvas", TracedCanvas)
    with app.app_context():
        db.create_all()
        db.session.add(Organization(id=1, nome="PDF", slug="pdf-boundaries"))
        cfg = Configuracao(
            organization_id=1, nome_empresa="W" * 140, telefone="1133334444", endereco="Street", cidade="City", uf="SC"
        )
        db.session.add(cfg)
        db.session.commit()
        labels = ["Liga", "Tela"]
        order = SimpleNamespace(
            id=1,
            data_entrada=datetime(2026, 1, 2),
            cliente=SimpleNamespace(
                nome="Test customer",
                telefone="1133334444",
                email="pdf@example.test",
                cpf=None,
                cnpj="12.345.678/0001-00",
            ),
            tipo_aparelho="Notebook",
            marca="Brand",
            modelo="W" * 200,
            numero_serie="Serial",
            observacoes="Words " * 100,
            defeito_alegado="Long words " * 80,
            defeito_encontrado="Diagnosis",
            solucao="Repair",
            valor_servico=10,
            valor_pecas=2,
            desconto=0,
            valor_total=12,
            checklist_snapshot=labels,
            checklist_answers={labels[0]: False, labels[1]: True},
        )
        yield app, cfg, order, texts, images, tmp_path
        db.session.remove()
        db.drop_all()


def png():
    stream = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(stream, "PNG")
    return stream.getvalue()


def test_long_text_contacts_and_missing_customer_render_valid_pdf(setup):
    _, _, order, texts, _, _ = setup
    assert pdf_gen.gerar_pdf_os(order).startswith(b"%PDF")
    assert any("(11) 3333-4444" in text for text in texts)
    assert "12345678000100" in texts
    assert "02/01/2026" in texts
    assert "CHECKLIST DE ENTRADA" in texts
    texts.clear()
    order.cliente = None
    order.checklist_snapshot = []
    assert pdf_gen.gerar_pdf_os(order).startswith(b"%PDF")
    assert "CHECKLIST DE ENTRADA" not in texts


@pytest.mark.parametrize("kind", ["static", "instance", "outside", "corrupt"])
def test_local_logo_is_limited_to_allowed_roots(setup, monkeypatch, kind):
    _, cfg, order, _, images, root = setup
    request = Mock(side_effect=AssertionError("external request forbidden"))
    monkeypatch.setattr("requests.get", request)
    if kind == "static":
        path = root / "static/logo.png"
        cfg.logo_url = "/static/logo.png"
    elif kind == "instance":
        path = root / "instance/logo.png"
        cfg.logo_url = str(path)
    elif kind == "outside":
        path = root / "outside.png"
        cfg.logo_url = str(path)
    else:
        path = root / "instance/corrupt.png"
        cfg.logo_url = str(path)
    path.write_bytes(b"invalid" if kind == "corrupt" else png())
    assert pdf_gen.gerar_pdf_os(order).startswith(b"%PDF")
    assert len(images) == (2 if kind in {"static", "instance"} else 0)
    request.assert_not_called()


def test_warranty_and_order_pdf_use_uploaded_company_logo(setup):
    app, cfg, order, _, images, root = setup
    cfg.logo_url = "/logos-empresa/1/" + "a" * 64 + ".png"
    logo = root / "instance/uploads/logos/1" / ("a" * 64 + ".png")
    logo.parent.mkdir(parents=True)
    logo.write_bytes(png())
    order.organization_id = 1
    order.codigo_os = "0001"
    order.data_saida = None
    order.garantia_dias = 0
    assert pdf_gen.gerar_pdf_os(order).startswith(b"%PDF")
    assert images
    assert pdf_gen.gerar_pdf_garantia(order).startswith(b"%PDF")
    logo.unlink()
    images.clear()
    assert pdf_gen.gerar_pdf_os(order).startswith(b"%PDF")
    assert not images
    assert app.instance_path == str(root / "instance")


@pytest.mark.parametrize("url", [
    "https://images.example.test/logo.png",
    "https://127.0.0.1/logo.png",
    "http://images.example.test/logo.png",
])
def test_pdf_ignores_remote_logos_without_network_io(setup, monkeypatch, url):
    _, cfg, order, _, images, _ = setup
    cfg.logo_url = url
    request = Mock(side_effect=AssertionError("PDF triggered an outgoing request"))
    resolve = Mock(side_effect=AssertionError("PDF attempted DNS resolution"))
    monkeypatch.setattr("requests.get", request)
    monkeypatch.setattr("socket.getaddrinfo", resolve)
    assert pdf_gen.gerar_pdf_os(order).startswith(b"%PDF")
    assert images == []
    request.assert_not_called()
    resolve.assert_not_called()


def test_pdf_uses_order_organization_even_without_ambient_tenant_context(setup):
    _, cfg, order, texts, _, _ = setup
    cfg.nome_empresa = "Company One"
    db.session.add(Organization(id=2, nome="Company Two", slug="pdf-company-two"))
    db.session.add(Configuracao(organization_id=2, nome_empresa="Company Two"))
    db.session.commit()
    order.organization_id = 2
    assert pdf_gen.gerar_pdf_os(order).startswith(b"%PDF")
    assert "COMPANY TWO" in texts
    assert "COMPANY ONE" not in texts


def test_pdf_inclui_servicos_pecas_e_totais_sem_expor_custo_ou_lucro_interno(setup):
    _, cfg, order, texts, _, _ = setup
    texts.clear()
    cfg.nome_empresa = "A" * 25
    cfg.endereco = ""
    cfg.cidade = ""
    cfg.uf = ""
    db.session.commit()
    order.valor_servico = 120
    order.valor_pecas = 150
    order.desconto = 20
    order.valor_total = 250
    order.servicos_executados = [
        {"descricao": "Limpeza quimica da placa", "quantidade": 1, "valor_unitario": 120, "valor_total": 120},
    ]
    order.pecas_lista = [
        {
            "nome": "Conector HDMI",
            "quantidade": 2,
            "custo_unitario": 31.17,
            "lucro_unitario": 43.83,
            "valor_unitario": 75.00,
            "subtotal": 150.00,
        },
    ]
    assert pdf_gen.gerar_pdf_os(order).startswith(b"%PDF")
    joined = " ".join(texts)
    assert "Limpeza quimica da placa" in joined
    assert "Conector HDMI" in joined
    assert "R$ 150,00" in joined
    assert "R$ 250,00" in joined
    assert "31,17" not in joined
    assert "43,83" not in joined
