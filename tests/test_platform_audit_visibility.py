"""The global audit page must include events from each tenant."""
import pytest
from zokyo_test_support import platform_client

from app import create_app
from app.extensions import db
from app.models import Organization, Usuario, registrar


@pytest.fixture
def audit_page():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        db.session.add_all([
            Organization(id=1, nome="Empresa um", slug="audit-um"),
            Organization(id=2, nome="Empresa dois", slug="audit-dois"),
        ])
        user = Usuario(
            id=20, organization_id=2, nome="Operador empresa dois",
            email="operator-audit@example.test", nivel="admin", ativo=True,
        )
        user.set_senha("Synthetic-Audit!123")
        db.session.add(user)
        db.session.flush()
        registrar("acesso", "clientes", "Evento da empresa um", organization_id=1)
        registrar("edicao", "estoque", "Evento da empresa dois", usuario_id=user.id,
                  usuario_nome=user.nome, organization_id=2)
        db.session.commit()
    client = platform_client(app, "audit-platform-csrf")
    yield app, client
    with app.app_context():
        db.session.remove()
        db.drop_all()


def test_platform_audit_page_lists_and_filters_events_across_tenants(audit_page):
    _app, client = audit_page
    response = client.get("/platform/audit")
    assert response.status_code == 200, response.location
    assert "Evento da empresa um" in response.get_data(as_text=True)
    assert "Evento da empresa dois" in response.get_data(as_text=True)
    assert "Operador empresa dois" in response.get_data(as_text=True)
    assert b'<option value="estoque"' in response.data
    filtered = client.get("/platform/audit?tipo=edicao&modulo=estoque")
    body = filtered.get_data(as_text=True)
    assert filtered.status_code == 200
    assert "Evento da empresa dois" in body
    assert "Evento da empresa um" not in body
