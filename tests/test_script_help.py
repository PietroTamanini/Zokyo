"""Real script bootstraps must support help without touching databases or storage."""
import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("script", ["backup_crypto.py", "backup_database.py", "backup_storage.py", "backup_offsite.py", "backup_secure.py", "secure_storage.py", "restore_database.py", "generate_production_env.py", "benchmark_performance.py", "load_test.py"])
def test_direct_script_help_is_safe_from_another_directory(tmp_path, script):
    root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    result = subprocess.run([sys.executable, str(root / "scripts" / script), "--help"], cwd=tmp_path, env=environment, capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout
    assert list(tmp_path.iterdir()) == []
