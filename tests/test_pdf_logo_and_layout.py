"""PDF logos reject unsafe sources and release HTTP responses on every path."""

import io
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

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
        labels = [item["label"] for item in cfg.get_entry_checklist_options()]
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
    order.cliente = None
    assert pdf_gen.gerar_pdf_os(order).startswith(b"%PDF")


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


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.1", "224.0.0.1"])
def test_external_logo_rejects_private_and_multicast_addresses(setup, monkeypatch, address):
    _, cfg, order, _, images, _ = setup
    cfg.logo_url = "https://images.example.test/logo.png"
    monkeypatch.setattr(pdf_gen.socket, "getaddrinfo", lambda *_: [(2, 1, 6, "", (address, 443))])
    request = Mock()
    monkeypatch.setattr("requests.get", request)
    assert pdf_gen.gerar_pdf_os(order).startswith(b"%PDF")
    assert images == []
    request.assert_not_called()


@pytest.mark.parametrize(
    "case", ["valid", "status", "content_type", "declared_size", "actual_size", "bad_length", "read_error"]
)
def test_external_response_is_closed_on_success_rejection_and_error(setup, monkeypatch, case):
    _, cfg, order, _, images, _ = setup
    cfg.logo_url = "https://images.example.test/logo.png"
    monkeypatch.setattr(pdf_gen.socket, "getaddrinfo", lambda *_: [(2, 1, 6, "", ("8.8.8.8", 443))])
    response = MagicMock(status_code=200, headers={"content-type": "image/png"})
    response.raw.read.return_value = png()
    response.__enter__.return_value = response

    def close_response(*_):
        response.close()
        return False

    response.__exit__.side_effect = close_response
    if case == "status":
        response.status_code = 302
    if case == "content_type":
        response.headers["content-type"] = "text/html"
    if case == "declared_size":
        response.headers["content-length"] = "1000001"
    if case == "actual_size":
        response.raw.read.return_value = b"x" * 1000001
    if case == "bad_length":
        response.headers["content-length"] = "invalid"
    if case == "read_error":
        response.raw.read.side_effect = OSError("sensitive-query-value")
    request = Mock(return_value=response)
    warning = Mock()
    monkeypatch.setattr("requests.get", request)
    monkeypatch.setattr(pdf_gen.logger, "warning", warning)
    assert pdf_gen.gerar_pdf_os(order).startswith(b"%PDF")
    assert len(images) == (2 if case == "valid" else 0)
    response.close.assert_called_once()
    assert request.call_args.kwargs["allow_redirects"] is False
    assert request.call_args.kwargs["stream"] is True
    assert "sensitive-query-value" not in str(warning.call_args_list)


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
