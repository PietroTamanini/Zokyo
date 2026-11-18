"""Fila futura não envia; falhas de publicação limpam versões e preservam destino."""
import io
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest
from test_completion_routes import env as env
from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.models import TenantSite
from app.services import notifications, tenant_site_bundle


def test_future_notification_is_not_claimed_or_sent(env, monkeypatch):
    app, _, _ = env
    send = Mock(side_effect=AssertionError("Não deve enviar"))
    monkeypatch.setattr(notifications, "enviar_whatsapp", send)
    with app.app_context():
        item, _ = notifications.enqueue_whatsapp(1, "47999999999", "Teste", "test", "future")
        item.next_attempt_at = datetime.now(timezone.utc) + timedelta(days=1)
        db.session.commit()
        result = notifications.process_notification(item.id)
        assert result.status == "pending" and result.attempts == 0
        send.assert_not_called()


def upload():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("index.html", "<p>Teste</p>")
        archive.writestr("assets/style.css", "body{}")
    stream.seek(0)
    return FileStorage(stream=stream, filename="site.zip")


@pytest.mark.parametrize("failure", ["database", "symlink_race"])
def test_bundle_publication_cleans_after_flush_or_filesystem_race(env, tmp_path, monkeypatch, failure):
    app, _, _ = env
    root = tmp_path / "sites"
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "style.css").write_text("preservado")
    app.config["SITES_UPLOAD_FOLDER"] = str(root)
    with app.app_context():
        site = TenantSite(organization_id=1)
        db.session.add(site)
        db.session.commit()
        if failure == "database":
            monkeypatch.setattr(db.session, "flush", Mock(side_effect=RuntimeError("flush failure")))
        else:
            original = tempfile.mkdtemp

            def with_symlink(*args, **kwargs):
                directory = original(*args, **kwargs)
                (Path(directory) / "assets").symlink_to(outside, target_is_directory=True)
                return directory
            monkeypatch.setattr(tenant_site_bundle.tempfile, "mkdtemp", with_symlink)
        with pytest.raises(tenant_site_bundle.SiteBundleError):
            tenant_site_bundle.publish_bundle(site, upload())
        db.session.rollback()
        assert list((root / "1").iterdir()) == []
        assert (outside / "style.css").read_text() == "preservado"
