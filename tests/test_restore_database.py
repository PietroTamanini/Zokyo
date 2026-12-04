import gzip
import hashlib
import json

import pytest

from scripts.restore_database import validate_portable_dump, verify_backup


@pytest.mark.parametrize("checksum", [123, "a" * 63, "é" * 64])
def test_restore_rejects_invalid_checksum_before_reading_dump(tmp_path, monkeypatch, checksum):
    archive = tmp_path / "test.sql.gz"
    archive.write_bytes(b"fixture")
    manifest = tmp_path / "test.sql.gz.json"
    manifest.write_text(json.dumps({
        "kind": "database-backup",
        "output_file": archive.name,
        "output_size_bytes": archive.stat().st_size,
        "output_sha256": checksum,
    }), encoding="utf-8")

    def unexpected_read(_path):
        pytest.fail("Dump read before validating the checksum format")

    monkeypatch.setattr("scripts.restore_database.sha256_file", unexpected_read)
    with pytest.raises(ValueError, match="SHA-256 do backup invalido"):
        verify_backup(archive, manifest)


def test_verificacao_de_backup_do_banco_detecta_integridade(tmp_path):
    backup = tmp_path / "zokyo_test.sql.gz"
    with gzip.open(backup, "wb") as handle:
        handle.write(b"CREATE DATABASE zokyo_test;\n")
    metadata = tmp_path / "zokyo_test.sql.gz.json"
    metadata.write_text(json.dumps({
        "application": "Zokyo",
        "kind": "database-backup",
        "output_file": backup.name,
        "output_size_bytes": backup.stat().st_size,
        "output_sha256": hashlib.sha256(backup.read_bytes()).hexdigest(),
    }), encoding="utf-8")
    assert verify_backup(backup, metadata)["kind"] == "database-backup"
    backup.write_bytes(backup.read_bytes() + b"corrompido")
    try:
        verify_backup(backup, metadata)
    except ValueError as exc:
        assert "Tamanho" in str(exc) or "SHA-256" in str(exc)
    else:
        raise AssertionError("Backup corrompido foi aceito")


def test_restore_rejeita_dump_que_seleciona_outro_banco(tmp_path):
    backup = tmp_path / "legado.sql.gz"
    with gzip.open(backup, "wb") as handle:
        handle.write(b"-- dump legado\nCREATE DATABASE `zokyo`;\nUSE `zokyo`;\n")
    try:
        validate_portable_dump(backup)
    except ValueError as exc:
        assert "nao portavel" in str(exc)
    else:
        raise AssertionError("Dump com troca de banco foi aceito")


def test_restore_aceita_dump_portavel(tmp_path):
    backup = tmp_path / "portavel.sql"
    backup.write_bytes(b"CREATE TABLE exemplo (id INT);\nINSERT INTO exemplo VALUES (1);\n")
    validate_portable_dump(backup)
