"""Negação explícita e conferência de auditoria sem gravações implícitas."""
import pytest
from flask import Flask
from test_portal import make_app, seed

from app.extensions import db
from app.models import EventoLog, registrar
from app.services.audit_integrity import assert_event_chain, verify_event_chain
from app.utils.permissions import _deny


@pytest.mark.parametrize("path,accept", [("/api/protected", "text/html"),
    ("/protected", "application/json")])
def test_denial_json_exposes_only_requested_permission(path, accept):
    app = Flask(__name__)
    with app.test_request_context(path, headers={"Accept": accept}):
        response, code = _deny(403, "Acesso negado", "financeiro.view")
        assert code == 403
        assert response.json == {"success": False, "erro": "Acesso negado", "permissao": "financeiro.view"}


def test_explicit_anchor_check_is_read_only(tmp_path, monkeypatch):
    app = make_app()
    seed(app)
    monkeypatch.setenv("AUDIT_ANCHOR_DIR", str(tmp_path / "ignored-env"))
    with app.app_context():
        registrar("sistema", "teste", "Evento descartável", organization_id=1)
        db.session.commit()
        before = verify_event_chain()
        assert before["checked"] == 1 and before["errors"] == []
        count = EventoLog.query.count()
        checked = assert_event_chain(anchor_dir=tmp_path)
        assert checked == before
        assert EventoLog.query.count() == count
        assert verify_event_chain() == before
        assert not db.session.new
        db.session.remove()
        db.drop_all()
    assert list(tmp_path.iterdir()) == []
