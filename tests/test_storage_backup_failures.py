"""Storage recovery must reject inconsistent metadata before publishing files."""
import base64
import json
import runpy
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import secure_storage as storage

KEY = b"s" * 32


@pytest.fixture
def backup(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "datetime", SimpleNamespace(now=lambda _: datetime(2026, 1, 1, tzinfo=timezone.utc)))
    source = tmp_path / "uploads"
    source.mkdir()
    (source / "report.pdf").write_bytes(b"synthetic private report")
    archive = storage.create_encrypted_storage_backup(source, tmp_path / "backups", KEY)
    return source, archive


@pytest.mark.parametrize("changes,message", [
    ({"kind": "database-backup"}, "Metadata"), ({"format": "plain"}, "Metadata"),
    ({"output_file": "other.enc"}, "nome"), ({"output_size_bytes": 0}, "Tamanho"),
    ({"output_sha256": "invalid"}, "cifrado"), ({"plaintext_sha256": "invalid"}, "decriptado"),
    ({"file_count": 999}, "Quantidade"),
])
def test_metadata_tampering_prevents_restore(tmp_path, backup, changes, message):
    source, archive = backup
    metadata = Path(str(archive) + ".json")
    metadata.write_text(json.dumps(json.loads(metadata.read_text()) | changes))
    destination = tmp_path / "restore"
    with pytest.raises(ValueError, match=message):
        storage.restore_encrypted_storage_backup(archive, destination, KEY, active_source=source)
    assert not destination.exists()
    assert (source / "report.pdf").read_bytes() == b"synthetic private report"


def test_create_guards_and_distinct_backup(tmp_path, backup, monkeypatch):
    source, archive = backup
    second = storage.create_encrypted_storage_backup(source, archive.parent, KEY)
    assert second != archive and archive.is_file()
    monkeypatch.setattr(storage, "uuid4", lambda: SimpleNamespace(hex=archive.name.rsplit("_", 1)[1].split(".")[0]))
    with pytest.raises(FileExistsError):
        storage.create_encrypted_storage_backup(source, archive.parent, KEY)
    with pytest.raises(ValueError, match="fora"):
        storage.create_encrypted_storage_backup(source, source / "backups", KEY)
    with pytest.raises(ValueError, match="existente"):
        storage.create_encrypted_storage_backup(tmp_path / "missing", archive.parent, KEY)
    linked = tmp_path / "link"
    linked.symlink_to(source, target_is_directory=True)
    with pytest.raises(ValueError, match="simbólico"):
        storage.create_encrypted_storage_backup(linked, archive.parent, KEY)
    with pytest.raises(ValueError, match="obrigatórios"):
        storage.restore_encrypted_storage_backup(tmp_path / "missing", tmp_path / "restore", KEY)


@pytest.mark.parametrize("failure", ["roundtrip", "manifest", "metadata_publish", "archive_publish"])
def test_create_failure_publishes_no_partial_backup(tmp_path, monkeypatch, failure):
    source = tmp_path / "uploads"
    source.mkdir()
    (source / "report.pdf").write_bytes(b"test")
    if failure == "roundtrip":
        original = storage.backup_crypto.decrypt_file
        def corrupt(src, dst, key):
            original(src, dst, key)
            dst.write_bytes(b"corrupt")
        monkeypatch.setattr(storage.backup_crypto, "decrypt_file", corrupt)
    elif failure == "manifest":
        monkeypatch.setattr(storage.backup_storage, "restore_backup", lambda *_args, **_kwargs: {})
    else:
        original = Path.replace
        def reject_publication(path, target):
            suffix = ".json" if failure == "metadata_publish" else ".enc"
            if Path(target).parent == tmp_path / "backups" and path.name.endswith(suffix):
                raise OSError("backup publication failed")
            return original(path, target)
        monkeypatch.setattr(Path, "replace", reject_publication)
    output = tmp_path / "backups"
    with pytest.raises((RuntimeError, OSError)):
        storage.create_encrypted_storage_backup(source, output, KEY)
    assert list(output.iterdir()) == []


def test_restore_detects_manifest_change(tmp_path, backup, monkeypatch):
    source, archive = backup
    original = storage.backup_storage.restore_backup
    def changed(*args, **kwargs):
        result = original(*args, **kwargs)
        return result if kwargs.get("verify_only") else {"files": []}
    monkeypatch.setattr(storage.backup_storage, "restore_backup", changed)
    with pytest.raises(RuntimeError, match="mudou"):
        storage.restore_encrypted_storage_backup(archive, tmp_path / "restore", KEY, active_source=source)


def test_cli_create_verify_and_restore(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    env_file = tmp_path / "backup.env"
    env_file.write_text("BACKUP_ENCRYPTION_KEY=" + base64.urlsafe_b64encode(KEY).decode())
    source = tmp_path / "uploads"
    source.mkdir()
    (source / "test.txt").write_text("test")
    output = tmp_path / "backups"
    monkeypatch.setattr(sys, "argv", ["secure_storage", "--env-file", str(env_file), "create", "--source", str(source), "--output-dir", str(output)])
    runpy.run_path(storage.__file__, run_name="__main__")
    archive = next(output.glob("*.enc"))
    monkeypatch.setattr(sys, "argv", ["secure_storage", "restore", "--archive", str(archive), "--verify-only"])
    storage.main()
    monkeypatch.setattr(sys, "argv", ["secure_storage", "restore", "--archive", str(archive)])
    with pytest.raises(ValueError, match="destination"):
        storage.main()
    target = tmp_path / "restore"
    monkeypatch.setattr(sys, "argv", ["secure_storage", "restore", "--archive", str(archive), "--destination", str(target)])
    storage.main()
    assert (target / "test.txt").read_text() == "test"
    assert "verificados" in capsys.readouterr().out


def test_key_from_environment_has_precedence(tmp_path, monkeypatch):
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", base64.urlsafe_b64encode(KEY).decode())
    env_file = tmp_path / "backup.env"
    env_file.write_text("BACKUP_ENCRYPTION_KEY=invalid")
    assert storage._key_from_env_file(env_file) == KEY


def test_failed_manifest_verification_does_not_create_destination(tmp_path, backup, monkeypatch):
    source, archive = backup
    check = Mock(side_effect=ValueError("invalid manifest"))
    monkeypatch.setattr(storage.backup_storage, "restore_backup", check)
    destination = tmp_path / "restore"
    with pytest.raises(ValueError, match="invalid manifest"):
        storage.restore_encrypted_storage_backup(archive, destination, KEY, active_source=source)
    assert not destination.exists()
