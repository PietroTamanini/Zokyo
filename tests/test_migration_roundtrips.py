"""Upgrade/downgrade reais em SQLite descartável, sem acessar banco operacional."""
import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from flask_migrate import upgrade

from app import create_app
from app.extensions import db

VERSIONS = Path(__file__).resolve().parents[1] / "migrations" / "versions"
PATHS = sorted(VERSIONS.glob("*.py"))
IDEMPOTENT = {"0002", "0003", "0004", "0005", "0006", "0007", "0009", "0016", "0019", "0021",
              "0022", "0023", "0024", "0026", "0030", "0031", "0032", "0034", "0035", "0036", "0037"}


def load_migration(path):
    spec = importlib.util.spec_from_file_location("roundtrip_" + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def schema(connection):
    inspector = sa.inspect(connection)
    return {name: {
        "columns": sorted(column["name"] for column in inspector.get_columns(name)),
        "indexes": sorted(index["name"] for index in inspector.get_indexes(name)),
    } for name in inspector.get_table_names() if name != "alembic_version"}


@pytest.mark.parametrize("path", PATHS, ids=lambda path: path.stem)
def test_revision_downgrade_and_reupgrade_restore_target_schema(path):
    module = load_migration(path)
    app = create_app("development")
    app.config.update(TESTING=True)
    with app.app_context():
        try:
            upgrade(directory=str(VERSIONS.parent), revision=module.revision)
            with db.engine.begin() as connection:
                before = schema(connection)
                with Operations.context(MigrationContext.configure(connection)):
                    if module.revision[-4:] in IDEMPOTENT:
                        module.upgrade()
                        assert schema(connection) == before
                    try:
                        module.downgrade()
                    except RuntimeError as exc:
                        # Revisões cifradas/irreversíveis devem recusar sem alterar schema.
                        assert "downgrade" in str(exc).lower() or "backup" in str(exc).lower()
                        assert schema(connection) == before
                    else:
                        if module.revision[-4:] in IDEMPOTENT - {"0016", "0024", "0034", "0035"}:
                            module.downgrade()
                        module.upgrade()
                        assert schema(connection) == before
        finally:
            db.session.remove()
            db.engine.dispose()
