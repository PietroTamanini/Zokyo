"""Manifestos malformados e metadata contraditória são recusados sem publicar dados."""
import io
import json
import runpy
import sys
import tarfile
from unittest.mock import Mock

import pytest

from scripts import backup_crypto, backup_offsite, backup_storage, restore_database


@pytest.mark.parametrize("files,message", [(None, "Lista de arquivos"),
    ([{"path": "same"}, {"path": "same"}], "divergem")])
def test_manifest_shape_and_duplicate_entries_are_refused(tmp_path, files, message):
    archive = tmp_path / "backup.tar.gz"
    data = json.dumps({"files": files}).encode()
    with tarfile.open(archive, "w:gz") as tar:
        info = tarfile.TarInfo(backup_storage.MANIFEST_NAME)
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    with pytest.raises(ValueError, match=message):
        backup_storage.restore_backup(archive, tmp_path / "destination")
    assert not (tmp_path / "destination").exists()


def test_upload_name_reserved_for_manifest_is_not_backed_up(tmp_path):
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    (uploads / backup_storage.MANIFEST_NAME).write_text("reserved")
    target = tmp_path / "backup.tar.gz"
    with pytest.raises(ValueError, match="reservado"):
        backup_storage.create_backup(uploads, target)
    assert not target.exists()


@pytest.mark.parametrize("filename,metadata", [("plain.sql", {"format": "aes256-gcm"}),
    ("cipher.enc", {"format": "other"}), ("cipher.enc", {"format": "aes256-gcm"})])
def test_contradictory_encryption_metadata_is_rejected(tmp_path, filename, metadata):
    with pytest.raises(ValueError, match="Metadata"):
        with restore_database.prepared_backup(tmp_path / filename, metadata):
            pytest.fail("Não deve disponibilizar plaintext")


def test_decrypted_dump_hash_is_checked(tmp_path, monkeypatch):
    import base64

    key = b"x" * 32
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", base64.urlsafe_b64encode(key).decode())
    original = tmp_path / "plain.sql"
    original.write_bytes(b"SELECT 1;")
    encrypted = tmp_path / "cipher.enc"
    backup_crypto.encrypt_file(original, encrypted, key)
    with pytest.raises(ValueError, match="SHA-256"):
        with restore_database.prepared_backup(encrypted, {"format": "aes256-gcm", "plaintext_sha256": "0" * 64}):
            pytest.fail("Não deve disponibilizar plaintext")


def test_restore_cli_requires_url_even_with_confirmation(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["restore", "--backup", str(tmp_path / "backup"), "--confirm-in-place"])
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("RESTORE_DATABASE_URL", raising=False)
    monkeypatch.setattr(restore_database, "load_env_file", lambda _: {})
    monkeypatch.setattr(restore_database, "verify_backup", lambda *args: {})
    assert restore_database.main() == 1


def test_offsite_default_age_check_without_external_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["offsite", "--source", str(tmp_path), "--remote", "fake:backup"])
    check = Mock()
    monkeypatch.setattr(backup_offsite, "check_backup_age", check)
    monkeypatch.setattr(backup_offsite, "build_rclone_command", lambda *args: ["fake-rclone"])
    monkeypatch.setattr(backup_offsite.subprocess, "run", Mock())
    assert backup_offsite.main() == 0
    check.assert_called_once()
    monkeypatch.setattr(sys, "argv", ["offsite", "--source", str(tmp_path), "--remote", "fake:backup",
        "--require-kind", "database-backup"])
    check_set = Mock()
    monkeypatch.setattr(backup_offsite, "check_backup_set", check_set)
    assert backup_offsite.main() == 0
    check_set.assert_called_once()


def test_runtime_provision_script_entrypoint_validates_before_connecting(monkeypatch):
    import pymysql

    monkeypatch.setenv("MYSQL_DATABASE", "invalid-name!")
    connect = Mock(side_effect=AssertionError("Não deve conectar"))
    monkeypatch.setattr(pymysql, "connect", connect)
    with pytest.raises(ValueError, match="MYSQL_DATABASE"):
        runpy.run_path("scripts/provision_runtime_db.py", run_name="__main__")
    connect.assert_not_called()


def test_djtech_server_entrypoint_without_opening_socket(monkeypatch):
    import http.server

    server = Mock()
    factory = Mock(return_value=server)
    monkeypatch.setattr(http.server, "ThreadingHTTPServer", factory)
    runpy.run_path("dj-tech/server.py", run_name="__main__")
    factory.assert_called_once()
    server.serve_forever.assert_called_once()


def test_env_reader_ignores_empty_key_and_database_cli_reports_pruned_files(tmp_path, monkeypatch, capsys):
    from scripts import backup_database

    env_file = tmp_path / "fake.env"
    env_file.write_text("=ignored\nDATABASE_URL=mysql://synthetic:unused@localhost/disposable\n")  # pragma: allowlist secret
    assert "" not in backup_database.load_env_file(env_file)
    monkeypatch.setenv("DATABASE_URL", "mysql://synthetic:unused@localhost/disposable")
    monkeypatch.setattr(sys, "argv", ["backup", "--output-dir", str(tmp_path / "backups"), "--env-file", str(env_file)])
    monkeypatch.setattr(backup_database, "resolve_mysqldump", lambda _: "fake-dump")
    monkeypatch.setattr(backup_database, "run_dump", lambda command, target, **kwargs: target.write_bytes(b"dump"))
    monkeypatch.setattr(backup_database, "prune_old_backups", lambda *args: [tmp_path / "previous"])
    assert backup_database.main() == 0
    assert "Removed old backup files: 1" in capsys.readouterr().out
    monkeypatch.setattr(backup_database, "prune_old_backups", lambda *args: [])
    assert backup_database.main() == 0
    assert "Removed old backup files" not in capsys.readouterr().out


def test_unreadable_tar_data_member_never_extracts_files(tmp_path, monkeypatch):
    import hashlib

    target = tmp_path / "backup.tar.gz"
    content = b"synthetic"
    manifest = json.dumps({"files": [{"path": "data.txt", "size": len(content),
        "sha256": hashlib.sha256(content).hexdigest()}]}).encode()
    with tarfile.open(target, "w:gz") as archive:
        for name, data in [(backup_storage.MANIFEST_NAME, manifest), ("data.txt", content)]:
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    original = tarfile.TarFile.extractfile

    def unreadable(archive, member):
        return None if member.name == "data.txt" else original(archive, member)
    monkeypatch.setattr(tarfile.TarFile, "extractfile", unreadable)
    with pytest.raises(ValueError, match="integridade"):
        backup_storage.restore_backup(target, tmp_path / "destination")
    assert not (tmp_path / "destination").exists()
