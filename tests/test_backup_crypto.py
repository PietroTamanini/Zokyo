import base64
import os

import pytest
from cryptography.exceptions import InvalidTag

from scripts import backup_crypto
from scripts.backup_crypto import decrypt_file, encrypt_file


def test_backup_criptografado_restaura_byte_a_byte(tmp_path):
    key = os.urandom(32)
    source = tmp_path / "database.sql.gz"
    encrypted = tmp_path / "database.sql.gz.enc"
    restored = tmp_path / "restored.sql.gz"
    source.write_bytes(os.urandom(1024 * 1024 + 123))

    encrypt_file(source, encrypted, key)
    decrypt_file(encrypted, restored, key)

    assert encrypted.read_bytes() != source.read_bytes()
    assert restored.read_bytes() == source.read_bytes()


def test_backup_criptografado_rejeita_adulteracao_sem_criar_destino(tmp_path):
    source = tmp_path / "storage.tar.gz"
    encrypted = tmp_path / "storage.enc"
    restored = tmp_path / "restored.tar.gz"
    source.write_bytes(b"conteudo confidencial")
    key = os.urandom(32)
    encrypt_file(source, encrypted, key)
    payload = bytearray(encrypted.read_bytes())
    payload[-8] ^= 1
    encrypted.write_bytes(payload)

    with pytest.raises((InvalidTag, ValueError)):
        decrypt_file(encrypted, restored, key)
    assert not restored.exists()


def test_key_from_protected_file(monkeypatch, tmp_path):
    key_file = tmp_path / "backup.key"
    key_file.write_text(base64.urlsafe_b64encode(b"b" * 32).decode("ascii"), encoding="ascii")
    key_file.chmod(0o600)
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY_FILE", str(key_file))

    assert backup_crypto.key_from_env() == b"b" * 32


def test_key_from_file_rejects_group_readable_file(monkeypatch, tmp_path):
    key_file = tmp_path / "backup.key"
    key_file.write_text(base64.urlsafe_b64encode(b"c" * 32).decode("ascii"), encoding="ascii")
    key_file.chmod(0o640)
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY_FILE", str(key_file))

    with pytest.raises(ValueError, match="somente ao proprietário"):
        backup_crypto.key_from_env()


def test_key_from_env_reports_missing_and_non_ascii_protected_files(monkeypatch, tmp_path):
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY_FILE", raising=False)
    with pytest.raises(ValueError, match="32 bytes"):
        backup_crypto.key_from_env()

    missing = tmp_path / "missing.key"
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY_FILE", str(missing))
    with pytest.raises(ValueError, match="indisponível"):
        backup_crypto.key_from_env()

    unreadable = tmp_path / "non-ascii.key"
    unreadable.write_bytes(b"\xff")
    unreadable.chmod(0o600)
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY_FILE", str(unreadable))
    with pytest.raises(ValueError, match="ler o arquivo"):
        backup_crypto.key_from_env()
