"""Tour preferences migrate cleanly for existing user rows."""
import importlib

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


def test_dashboard_tour_preferences_upgrade_and_downgrade():
    migration = importlib.import_module("migrations.versions.20261120_0069_dashboard_tour_preferences")
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(sa.text("CREATE TABLE usuarios (id INTEGER PRIMARY KEY, nome TEXT NOT NULL)"))
        connection.execute(sa.text("INSERT INTO usuarios VALUES (1, 'Pessoa existente')"))
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration.upgrade()
        columns = {column["name"] for column in sa.inspect(connection).get_columns("usuarios")}
        assert {"dashboard_tour_seen", "dashboard_tour_auto"} <= columns
        assert connection.execute(sa.text(
            "SELECT dashboard_tour_seen, dashboard_tour_auto FROM usuarios WHERE id=1"
        )).one() == (0, 0)
        with Operations.context(context):
            migration.downgrade()
        columns = {column["name"] for column in sa.inspect(connection).get_columns("usuarios")}
        assert "dashboard_tour_seen" not in columns
        assert "dashboard_tour_auto" not in columns
    engine.dispose()
