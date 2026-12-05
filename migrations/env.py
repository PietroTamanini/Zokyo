import os
from logging.config import fileConfig

from alembic import context
from flask import current_app

from config import validate_database_backend

config = context.config
fileConfig(config.config_file_name, disable_existing_loggers=False)

target_db = current_app.extensions["migrate"].db
target_metadata = target_db.metadata
LAUDO_TABLES = {"laudo_counters", "laudos_tecnicos", "laudo_fotos", "laudo_eventos"}


def include_object(obj, name, type_, reflected, compare_to):
    if os.environ.get("ALEMBIC_EXCLUDE_LAUDOS", "").lower() in {"1", "true", "yes"}:
        table_name = name if type_ == "table" else getattr(getattr(obj, "table", None), "name", None)
        if table_name in LAUDO_TABLES:
            return False
    return True


def get_engine():
    return target_db.engine


def get_url():
    return str(get_engine().url).replace("%", "%%")


config.set_main_option("sqlalchemy.url", get_url())
validate_database_backend(
    get_url(), allow_test_sqlite=os.environ.get("ZOKYO_TEST_MODE") == "1",
)


def run_migrations_offline():
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = get_engine()
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, include_object=include_object)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
