import importlib

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


def test_percentage_migration_preserves_values_and_blocks_lossy_downgrade(monkeypatch):
    engine = sa.create_engine("sqlite:///:memory:")
    metadata = sa.MetaData()
    plans = sa.Table("plans", metadata, sa.Column("id", sa.Integer, primary_key=True),
                     sa.Column("hospedagem_percentual", sa.Numeric(5, 2), nullable=False, server_default="0"))
    parts = sa.Table("pecas", metadata, sa.Column("id", sa.Integer, primary_key=True),
                     sa.Column("margem", sa.Numeric(5, 2)))
    metadata.create_all(engine)
    migration = importlib.import_module("migrations.versions.20261108_0058_percentage_precision")
    with engine.begin() as connection:
        connection.execute(plans.insert().values(id=1, hospedagem_percentual=876.54))
        connection.execute(parts.insert().values(id=1, margem=999.99))
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(connection)))
        migration.upgrade()
        assert sa.inspect(connection).get_columns("plans")[1]["type"].precision == 6
        assert sa.inspect(connection).get_columns("pecas")[1]["type"].precision == 7
        assert float(connection.execute(sa.select(plans.c.hospedagem_percentual)).scalar_one()) == 876.54
        connection.execute(plans.update().values(hospedagem_percentual=1000))
        connection.execute(parts.update().values(margem=10000))
        with pytest.raises(RuntimeError, match="truncados"):
            migration.downgrade()
        assert sa.inspect(connection).get_columns("plans")[1]["type"].precision == 6
        connection.execute(plans.update().values(hospedagem_percentual=0))
        connection.execute(parts.update().values(margem=0))
        migration.downgrade()
        assert sa.inspect(connection).get_columns("plans")[1]["type"].precision == 5
    engine.dispose()
