import builtins
import hashlib
import json
import os
import runpy
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts.check_backup_freshness import check_backup_freshness


def _write_backup(directory, filename, kind, created_at):
    archive = directory / filename
    archive.write_bytes(b"encrypted fixture")
    os.utime(archive, (created_at, created_at))
    metadata = {
        "kind": kind,
        "output_file": filename,
        "output_size_bytes": archive.stat().st_size,
        "output_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "created_at": datetime.fromtimestamp(created_at, timezone.utc).isoformat(),
    }
    Path(str(archive) + ".json").write_text(json.dumps(metadata), encoding="utf-8")
    return archive


def test_freshness_accepts_current_pairs(tmp_path):
    now = time.time()
    _write_backup(tmp_path, "zokyo_db.sql.gz.enc", "database-backup", now - 30)
    _write_backup(tmp_path, "zokyo_uploads_one.tar.gz.enc", "private-storage-backup", now - 60)

    ages = check_backup_freshness(tmp_path, 30, now=now)

    assert set(ages) == {"database-backup", "private-storage-backup"}
    assert ages["database-backup"] < 0.02


def test_freshness_rejects_missing_backup(tmp_path):
    with pytest.raises(RuntimeError, match="ausente: database-backup"):
        check_backup_freshness(tmp_path, 30, now=100)


def test_freshness_rejects_corrupt_archive_with_matching_size(tmp_path):
    archive = _write_backup(tmp_path, "zokyo_db.sql.gz.enc", "database-backup", 90)
    archive.write_bytes(b"x" * archive.stat().st_size)
    os.utime(archive, (90, 90))

    with pytest.raises(RuntimeError, match="Checksum do backup divergente: database-backup"):
        check_backup_freshness(tmp_path, 1, now=100)


def test_freshness_rejects_stale_backup(tmp_path):
    _write_backup(tmp_path, "zokyo_db.sql.gz.enc", "database-backup", 1)
    _write_backup(tmp_path, "zokyo_uploads_one.tar.gz.enc", "private-storage-backup", 1)

    with pytest.raises(RuntimeError, match="vencido: database-backup"):
        check_backup_freshness(tmp_path, 1, now=10_000)


def test_freshness_rejects_future_backup(tmp_path):
    _write_backup(tmp_path, "zokyo_db.sql.gz.enc", "database-backup", 110)

    with pytest.raises(RuntimeError, match="no futuro: database-backup"):
        check_backup_freshness(tmp_path, 1, now=100)


def test_freshness_rejects_stale_archive_with_recent_mtime(tmp_path):
    archive = _write_backup(tmp_path, "zokyo_db.sql.gz.enc", "database-backup", 1)
    os.utime(archive, (9999, 9999))

    with pytest.raises(RuntimeError, match="vencido: database-backup"):
        check_backup_freshness(tmp_path, 1, now=10_000)


@pytest.mark.parametrize("created_at", [None, "invalid", "2026-12-04T02:15:00"])
def test_freshness_rejects_invalid_manifest_timestamp(tmp_path, monkeypatch, created_at):
    archive = _write_backup(tmp_path, "zokyo_db.sql.gz.enc", "database-backup", 90)
    sidecar = Path(str(archive) + ".json")
    metadata = json.loads(sidecar.read_text(encoding="utf-8"))
    if created_at is None:
        del metadata["created_at"]
    else:
        metadata["created_at"] = created_at
    sidecar.write_text(json.dumps(metadata), encoding="utf-8")

    def unexpected_read(_path):
        pytest.fail("Archive checksum read before validating the timestamp")

    monkeypatch.setattr("scripts.check_backup_freshness.file_sha256", unexpected_read)
    with pytest.raises(RuntimeError, match="Data de criação do backup inválida"):
        check_backup_freshness(tmp_path, 1, now=100)


def test_freshness_rejects_divergent_metadata(tmp_path):
    archive = _write_backup(tmp_path, "zokyo_db.sql.gz.enc", "database-backup", 90)
    sidecar = Path(str(archive) + ".json")
    sidecar.write_text("{}", encoding="utf-8")
    _write_backup(tmp_path, "zokyo_uploads_one.tar.gz.enc", "private-storage-backup", 90)

    with pytest.raises(RuntimeError, match="Metadata do backup divergente: database-backup"):
        check_backup_freshness(tmp_path, 1, now=100)


@pytest.mark.parametrize("invalid", ["empty_archive", "metadata_list", "metadata_symlink"])
def test_freshness_rejects_invalid_backup_pair(tmp_path, invalid):
    archive = _write_backup(tmp_path, "zokyo_db.sql.gz.enc", "database-backup", 90)
    sidecar = Path(str(archive) + ".json")
    if invalid == "empty_archive":
        metadata = json.loads(sidecar.read_text(encoding="utf-8"))
        archive.write_bytes(b"")
        metadata["output_size_bytes"] = 0
        sidecar.write_text(json.dumps(metadata), encoding="utf-8")
    elif invalid == "metadata_list":
        sidecar.write_text("[]", encoding="utf-8")
    else:
        target = sidecar.rename(tmp_path / "external.json")
        sidecar.symlink_to(target)

    with pytest.raises(RuntimeError, match="Metadata do backup .*: database-backup"):
        check_backup_freshness(tmp_path, 1, now=100)


@pytest.mark.parametrize("age", [0, float("nan"), float("inf")])
def test_freshness_rejects_invalid_directory_and_age(tmp_path, age):
    with pytest.raises(ValueError, match="positiva"):
        check_backup_freshness(tmp_path, age, now=1)
    with pytest.raises(ValueError, match="Diretório"):
        check_backup_freshness(tmp_path / "missing", 1, now=1)


def test_freshness_rejects_invalid_json_and_missing_sidecar(tmp_path):
    archive = tmp_path / "zokyo_db.sql.gz.enc"
    archive.write_bytes(b"encrypted")
    Path(str(archive) + ".json").write_text("{broken", encoding="utf-8")
    _write_backup(tmp_path, "zokyo_uploads_one.tar.gz.enc", "private-storage-backup", time.time())

    with pytest.raises(RuntimeError, match="Metadata do backup inválida: database-backup"):
        check_backup_freshness(tmp_path, 30)

    Path(str(archive) + ".json").unlink()
    with pytest.raises(RuntimeError, match="Metadata do backup inválida: database-backup"):
        check_backup_freshness(tmp_path, 30)


def test_freshness_cli_prints_age(monkeypatch, tmp_path, capsys):
    now = time.time()
    _write_backup(tmp_path, "zokyo_db.sql.gz.enc", "database-backup", now)
    _write_backup(tmp_path, "zokyo_uploads_one.tar.gz.enc", "private-storage-backup", now)
    monkeypatch.setattr(sys, "argv", ["check_backup_freshness.py", "--directory", str(tmp_path)])

    from scripts.check_backup_freshness import main

    assert main() == 0
    assert "database-backup: age=" in capsys.readouterr().out

    _write_backup(tmp_path, "zokyo_db.sql.gz.enc", "database-backup", time.time())
    _write_backup(tmp_path, "zokyo_uploads_two.tar.gz.enc", "private-storage-backup", time.time())
    monkeypatch.setattr(sys, "argv", ["check_backup_freshness.py", "--directory", str(tmp_path)])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path("scripts/check_backup_freshness.py", run_name="__main__")
    assert exc.value.code == 0


def test_freshness_cli_reports_failure_without_traceback(monkeypatch, tmp_path, capsys):
    from scripts.check_backup_freshness import main

    monkeypatch.setattr(sys, "argv", ["check_backup_freshness.py", "--directory", str(tmp_path)])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    captured = capsys.readouterr()
    assert "database-backup" in captured.err
    assert str(tmp_path) not in captured.err


def test_freshness_cli_hides_paths_from_os_errors(monkeypatch, tmp_path, capsys):
    from scripts import check_backup_freshness as watchdog

    def unreadable(*args):
        raise OSError("private-path-fixture")

    monkeypatch.setattr(watchdog, "check_backup_freshness", unreadable)
    monkeypatch.setattr(sys, "argv", ["check_backup_freshness.py", "--directory", str(tmp_path)])
    with pytest.raises(SystemExit) as exc:
        watchdog.main()
    assert exc.value.code == 1
    assert "ao acessar os arquivos" in capsys.readouterr().err


def test_freshness_supports_execution_from_scripts_directory(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    original_import = builtins.__import__

    def import_without_package(name, *args, **kwargs):
        if name == "scripts.backup_secure":
            raise ModuleNotFoundError(name)
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_package)
    script = runpy.run_path("scripts/check_backup_freshness.py")
    assert callable(script["file_sha256"])
