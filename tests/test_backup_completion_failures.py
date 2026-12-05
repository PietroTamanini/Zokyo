"""Publicação atômica e falhas tardias de backup/restore, sem subprocessos reais."""
import base64
import gzip
import io
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import backup_secure, restore_database


@pytest.mark.parametrize("when", ["write", "close"])
def test_restore_broken_pipe_with_zero_exit_is_not_success(tmp_path, monkeypatch, when):
    class Stdin(io.BytesIO):
        def write(self, data):
            if when == "write":
                raise BrokenPipeError("interrompido")
            return super().write(data)

        def close(self):
            super().close()
            if when == "close":
                raise BrokenPipeError("interrompido")

    backup = tmp_path / "dump.sql"
    backup.write_bytes(b"SELECT 1;")
    defaults = tmp_path / "client.cnf"
    defaults.write_text("synthetic")
    process = SimpleNamespace(stdin=Stdin(), stdout=io.BytesIO(), stderr=io.BytesIO(), wait=lambda: 0)
    monkeypatch.setattr(restore_database.shutil, "which", lambda _: "mysql")
    monkeypatch.setattr(restore_database, "write_defaults_file", lambda _: defaults)
    monkeypatch.setattr(restore_database.subprocess, "Popen", Mock(return_value=process))
    with pytest.raises(RuntimeError, match="pipe"):
        restore_database.restore(backup, "mysql://synthetic:unused@localhost/disposable")  # pragma: allowlist secret
    assert not defaults.exists()


@pytest.fixture
def backup_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", base64.urlsafe_b64encode(b"x" * 32).decode())
    monkeypatch.setattr(backup_secure.backup_database, "resolve_mysqldump", lambda _: "mysqldump")
    monkeypatch.setattr(backup_secure, "datetime", SimpleNamespace(now=lambda _: datetime(2026, 1, 1, tzinfo=timezone.utc)))

    def dump(command, target, compress):
        with gzip.open(target, "wb") as stream:
            stream.write(b"SELECT 1;")
    monkeypatch.setattr(backup_secure.backup_database, "run_dump", dump)
    return tmp_path / "backups"


def test_secure_backup_same_second_preserves_both_copies(backup_setup, monkeypatch):
    output = backup_setup
    first = backup_secure.create_secure_database_backup("mysql://synthetic:unused@localhost/disposable", output)
    saved = first.read_bytes()
    second = backup_secure.create_secure_database_backup("mysql://synthetic:unused@localhost/disposable", output)
    assert first != second
    assert first.name.rsplit("_", 1)[0] == second.name.rsplit("_", 1)[0]
    assert first.read_bytes() == saved
    monkeypatch.setattr(backup_secure, "uuid4", lambda: SimpleNamespace(hex=first.name.rsplit("_", 1)[1].split(".")[0]))
    with pytest.raises(FileExistsError):
        backup_secure.create_secure_database_backup("mysql://synthetic:unused@localhost/disposable", output)
    assert first.read_bytes() == saved


def test_secure_backup_verifies_roundtrip_before_publishing(backup_setup, monkeypatch):
    monkeypatch.setattr(backup_secure.backup_crypto, "decrypt_file", lambda src, dst, key: dst.write_bytes(b"wrong"))
    with pytest.raises(RuntimeError, match="reproduz"):
        backup_secure.create_secure_database_backup("mysql://synthetic:unused@localhost/disposable", backup_setup)
    assert list(backup_setup.iterdir()) == []


@pytest.mark.parametrize("suffix", [".json", ".sql.gz.enc"])
def test_secure_backup_leaves_no_partial_pair_on_publish_failure(backup_setup, monkeypatch, suffix):
    original = Path.replace

    def fail_publication(path, target):
        target = Path(target)
        if target.parent == backup_setup and target.name.endswith(suffix):
            if suffix == ".sql.gz.enc":
                assert target.with_name(target.name + ".json").is_file()
            raise OSError("disk failure")
        return original(path, target)
    monkeypatch.setattr(Path, "replace", fail_publication)
    with pytest.raises(OSError, match="disk failure"):
        backup_secure.create_secure_database_backup("mysql://synthetic:unused@localhost/disposable", backup_setup)
    assert list(backup_setup.iterdir()) == []


@pytest.mark.parametrize("configured", [True, False])
def test_secure_backup_cli_reads_env_without_touching_database(tmp_path, monkeypatch, capsys, configured):
    import sys

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    values = {"DATABASE_URL": "mysql://synthetic:unused@localhost/disposable", "BACKUP_ENCRYPTION_KEY": "fake"} if configured else {}
    monkeypatch.setattr(backup_secure.backup_database, "load_env_file", lambda _: values)
    create = Mock(return_value=tmp_path / "backup.enc")
    monkeypatch.setattr(backup_secure, "create_secure_database_backup", create)
    monkeypatch.setattr(sys, "argv", ["backup_secure", "--output-dir", str(tmp_path)])
    if configured:
        backup_secure.main()
        create.assert_called_once()
        assert "fake" not in capsys.readouterr().out
    else:
        with pytest.raises(ValueError, match="DATABASE_URL"):
            backup_secure.main()
        create.assert_not_called()


def test_secure_backup_cli_keeps_absent_file_key_unset(tmp_path, monkeypatch):
    import sys

    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.setenv("DATABASE_URL", "mysql://synthetic:unused@localhost/disposable")
    monkeypatch.setattr(backup_secure.backup_database, "load_env_file", lambda _: {})
    create = Mock(return_value=tmp_path / "backup.enc")
    monkeypatch.setattr(backup_secure, "create_secure_database_backup", create)
    monkeypatch.setattr(sys, "argv", ["backup_secure"])
    backup_secure.main()
    create.assert_called_once()
