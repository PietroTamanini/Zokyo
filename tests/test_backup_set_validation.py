"""Remote backup validation rejects incomplete or inconsistent local artifacts."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from scripts import backup_offsite as offsite


def artifact(tmp_path):
    archive = tmp_path / "database.enc"
    archive.write_bytes(b"encrypted-fixture")
    data = {"format": "aes256-gcm", "output_file": archive.name, "output_size_bytes": archive.stat().st_size, "output_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "created_at": datetime.now(timezone.utc).isoformat(), "kind": "database-backup"}
    Path(str(archive) + ".json").write_text(json.dumps(data))
    return archive, data


@pytest.mark.parametrize("change,message", [
    ({"format": "plain"}, "Metadata"), ({"output_file": "other"}, "Metadata"),
    ({"output_size_bytes": 0}, "Metadata"), ({"output_sha256": "invalid"}, "SHA-256"),
    ({"created_at": "2026-01-01"}, "fuso"),
    ({"created_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}, "futuro"),
    ({"kind": "unknown"}, "desconhecido"),
    ({"created_at": (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()}, "excede"),
])
def test_invalid_artifact_metadata(tmp_path, change, message):
    archive, data = artifact(tmp_path)
    Path(str(archive) + ".json").write_text(json.dumps(data | change))
    with pytest.raises(RuntimeError, match=message):
        offsite.check_backup_set(tmp_path, 26, ("database-backup",))


def test_missing_pair_and_symlink_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="positivo"):
        offsite.check_backup_set(tmp_path, 0, ())
    with pytest.raises(RuntimeError, match="Nenhum"):
        offsite.check_backup_set(tmp_path, 26, ())
    archive, _ = artifact(tmp_path)
    metadata = Path(str(archive) + ".json")
    metadata.unlink()
    with pytest.raises(RuntimeError, match="Metadata ausente"):
        offsite.check_backup_set(tmp_path, 26, ())
    archive.unlink()
    archive.mkdir()
    with pytest.raises(RuntimeError, match="Arquivo"):
        offsite.check_backup_set(tmp_path, 26, ())


def test_required_types_and_latest_artifact(tmp_path):
    archive, data = artifact(tmp_path)
    old = tmp_path / "older.enc"
    old.write_bytes(archive.read_bytes())
    old_data = data | {"output_file": old.name, "created_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()}
    Path(str(old) + ".json").write_text(json.dumps(old_data))
    assert offsite.check_backup_set(tmp_path, 26, ("database-backup",)) == {"database-backup": archive}
    with pytest.raises(RuntimeError, match="obrigatório ausente"):
        offsite.check_backup_set(tmp_path, 26, ("private-storage-backup",))
