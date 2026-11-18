"""A tar reader failure must not publish unverified files."""
import tarfile
from unittest.mock import MagicMock

import pytest

from scripts import backup_storage


def test_unreadable_manifest_leaves_destination_untouched(tmp_path, monkeypatch):
    archive = MagicMock()
    archive.getmembers.return_value = [tarfile.TarInfo(backup_storage.MANIFEST_NAME)]
    archive.extractfile.return_value = None
    opened = MagicMock()
    opened.__enter__.return_value = archive
    monkeypatch.setattr(backup_storage.tarfile, "open", lambda *_args, **_kwargs: opened)
    destination = tmp_path / "restore"
    with pytest.raises(ValueError, match="Manifesto invalido"):
        backup_storage.restore_backup(tmp_path / "backup.tar.gz", destination)
    archive.extract.assert_not_called()
    assert not destination.exists()
