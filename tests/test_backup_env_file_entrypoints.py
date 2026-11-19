from __future__ import annotations

import base64
from contextlib import nullcontext
from pathlib import Path

from scripts import backup_secure, restore_database, secure_storage


def _protected_key_file(tmp_path: Path) -> Path:
    key_file = tmp_path / "backup.key"
    key_file.write_text(base64.urlsafe_b64encode(b"k" * 32).decode("ascii"), encoding="ascii")
    key_file.chmod(0o600)
    return key_file


def test_backup_secure_main_loads_protected_key_path(monkeypatch, tmp_path, capsys):
    key_file = _protected_key_file(tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text(
        f"DATABASE_URL=mysql://synthetic:unused@localhost/disposable\n"  # pragma: allowlist secret
        f"BACKUP_ENCRYPTION_KEY_FILE={key_file}\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY_FILE", raising=False)
    monkeypatch.setattr(backup_secure, "create_secure_database_backup", lambda *args, **kwargs: "synthetic.enc")
    monkeypatch.setattr(
        "sys.argv",
        ["backup_secure.py", "--env-file", str(env_file), "--output-dir", str(tmp_path / "out")],
    )

    backup_secure.main()

    assert backup_secure.os.environ["BACKUP_ENCRYPTION_KEY_FILE"] == str(key_file)
    assert "Backup criptografado criado" in capsys.readouterr().out


def test_restore_database_main_loads_protected_key_path(monkeypatch, tmp_path, capsys):
    key_file = _protected_key_file(tmp_path)
    env_file = tmp_path / ".env.restore"
    env_file.write_text(
        f"DATABASE_URL=mysql://synthetic:unused@localhost/disposable\n"
        f"BACKUP_ENCRYPTION_KEY_FILE={key_file}\n",
        encoding="utf-8",
    )
    backup = tmp_path / "backup.enc"
    backup.write_bytes(b"synthetic")
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY_FILE", raising=False)
    monkeypatch.setattr(restore_database, "verify_backup", lambda *_: {"output_file": backup.name})
    monkeypatch.setattr(restore_database, "prepared_backup", lambda *_: nullcontext(backup))
    monkeypatch.setattr(
        "sys.argv",
        ["restore_database.py", "--backup", str(backup), "--env-file", str(env_file), "--verify-only"],
    )

    assert restore_database.main() == 0

    assert restore_database.os.environ["BACKUP_ENCRYPTION_KEY_FILE"] == str(key_file)
    assert "Backup valido" in capsys.readouterr().out


def test_secure_storage_main_loads_protected_key_path(monkeypatch, tmp_path, capsys):
    key_file = _protected_key_file(tmp_path)
    env_file = tmp_path / ".env.storage"
    env_file.write_text(f"BACKUP_ENCRYPTION_KEY_FILE={key_file}\n", encoding="utf-8")
    source = tmp_path / "instance"
    source.mkdir()
    output = tmp_path / "backups"
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY_FILE", raising=False)
    monkeypatch.setattr(
        secure_storage,
        "create_encrypted_storage_backup",
        lambda src, dst, key: Path("synthetic.enc"),
    )
    monkeypatch.setattr(
        "sys.argv",
        [
            "secure_storage.py", "--env-file", str(env_file), "create",
            "--source", str(source), "--output-dir", str(output),
        ],
    )

    secure_storage.main()

    assert secure_storage.os.environ["BACKUP_ENCRYPTION_KEY_FILE"] == str(key_file)
    assert "Backup cifrado dos uploads criado" in capsys.readouterr().out
