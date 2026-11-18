"""Bordas de data, publicação atômica e lotes exatos de dados fictícios."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_benchmark_tool import app as app
from test_completion_routes import env as env

from app.extensions import db
from app.models import OrdemServico, Organization
from app.services import billing, domain_resolution
from app.utils.pdf_gen import gerar_pdf_os
from scripts import audit_anchor, backup_crypto
from scripts import benchmark_performance as benchmark


def test_aware_trial_date_uses_utc_without_replacing_timezone(env, monkeypatch):
    _, _, _ = env
    subscription = SimpleNamespace(status="trialing", trial_fim=datetime.now(timezone.utc) + timedelta(days=1))
    monkeypatch.setattr(billing, "subscription_for", lambda _: subscription)
    billing.assert_write_allowed(1)
    assert subscription.status == "trialing"


def test_domain_and_subdomain_update_keep_current_tenant(env):
    application, _, _ = env
    with application.app_context():
        org = db.session.get(Organization, 1)
        org.subdomain = "current"
        db.session.commit()
        assert domain_resolution.validate_unique_domain("current.example.test", organization_id=1,
            base_domain="example.test") == "current.example.test"
        assert domain_resolution.validate_unique_subdomain("current", organization_id=1) == "current"
        assert domain_resolution.validate_unique_subdomain("available") == "available"
        assert domain_resolution.validate_unique_domain("available.example.test", base_domain="example.test") == "available.example.test"


def test_pdf_wrapping_handles_character_wider_than_column(env, monkeypatch):
    application, _, order_id = env
    monkeypatch.setattr("reportlab.pdfbase.pdfmetrics.stringWidth", lambda text, *args: 1e9 if text else 0)
    with application.app_context():
        assert gerar_pdf_os(db.session.get(OrdemServico, order_id)).startswith(b"%PDF")


def test_anchor_creation_failure_leaves_no_artifact(tmp_path, monkeypatch):
    monkeypatch.setattr(audit_anchor.tempfile, "NamedTemporaryFile", Mock(side_effect=OSError("disk")))
    with pytest.raises(OSError, match="disk"):
        audit_anchor.publish_anchor(tmp_path, {"errors": [], "legacy": 0, "checked": 0,
            "last_event_id": None, "head_hash": "GENESIS"})
    assert list(tmp_path.iterdir()) == []


def test_decryption_source_open_failure_does_not_publish(tmp_path, monkeypatch):
    from pathlib import Path

    source = tmp_path / "unreadable.enc"
    source.write_bytes(b"invalid")
    target = tmp_path / "destination"
    original = Path.open

    def open_file(path, *args, **kwargs):
        if path == source:
            raise OSError("read failure")
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "open", open_file)
    with pytest.raises(OSError, match="read failure"):
        backup_crypto.decrypt_file(source, target, b"x" * 32)
    assert not target.exists()


def test_benchmark_flushes_exact_batch_without_extra_records(app):
    org, user = benchmark.ensure_base()
    benchmark.populate(org, user, clients=1, parts=1, orders=500, transactions=500)
    from app.models import OrdemServico, Transacao
    assert OrdemServico.query.count() == 500
    assert Transacao.query.count() == 500
