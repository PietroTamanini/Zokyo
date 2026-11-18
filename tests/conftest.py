"""Ambiente deterministico carregado pelo pytest antes dos modulos de teste."""
import os
from pathlib import Path

os.environ.setdefault("COVERAGE_PROJECT_ROOT", str(Path(__file__).resolve().parents[1]))

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["ZOKYO_TEST_MODE"] = "1"
os.environ["SECRET_KEY"] = "pytest-secret-key"  # pragma: allowlist secret
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["DISABLE_CREATE_ALL"] = "true"
