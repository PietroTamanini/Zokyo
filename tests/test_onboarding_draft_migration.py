"""The draft migration roundtrips without changing existing configuration values."""
import importlib

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


def test_upgrade_and_downgrade_preserve_existing_configuration():
    migration = importlib.import_module("migrations.versions.20261108_0059_onboarding_draft")
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(sa.text("CREATE TABLE configuracoes (id INTEGER PRIMARY KEY, nome_empresa TEXT NOT NULL)"))
        connection.execute(sa.text("INSERT INTO configuracoes VALUES (1, 'Existing company')"))
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration.upgrade()
        assert "onboarding_data" in {column["name"] for column in sa.inspect(connection).get_columns("configuracoes")}
        assert connection.execute(sa.text("SELECT onboarding_data FROM configuracoes")).scalar_one() is None
        connection.execute(sa.text("UPDATE configuracoes SET onboarding_data=:value"), {"value": "ciphertext-fixture"})
        with Operations.context(context):
            migration.downgrade()
        assert "onboarding_data" not in {column["name"] for column in sa.inspect(connection).get_columns("configuracoes")}
        assert connection.execute(sa.text("SELECT nome_empresa FROM configuracoes")).scalar_one() == "Existing company"
    engine.dispose()
