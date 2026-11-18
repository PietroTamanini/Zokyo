"""SQL emitido para MariaDB e recusa de dialects sem suporte, sem banco externo."""
import importlib
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_completion_routes import env as env


def migration(stem):
    return importlib.import_module("migrations.versions." + stem)


TRIGGERS = ["20261106_0044_audit_append_only", "20261106_0045_incident_revisions",
            "20261106_0046_subject_request_history", "20261106_0048_consent_evidence"]


@pytest.mark.parametrize("stem", TRIGGERS)
@pytest.mark.parametrize("dialect", ["mysql", "mariadb", "unsupported"])
def test_append_only_trigger_sql_or_explicit_refusal(stem, dialect, monkeypatch):
    module = migration(stem)
    operations = MagicMock()
    connection = operations.get_bind.return_value
    connection.dialect.name = dialect
    connection.execute.return_value.mappings.return_value = []
    monkeypatch.setattr(module, "op", operations)
    if dialect == "unsupported":
        with pytest.raises(RuntimeError, match="Dialect unsupported"):
            module.upgrade()
        assert not operations.execute.called
    else:
        module.upgrade()
        sql = [str(call.args[0]) for call in operations.execute.call_args_list]
        assert len(sql) == 4
        assert sum("SIGNAL SQLSTATE '45000'" in statement for statement in sql) == 2
        assert any("BEFORE UPDATE" in statement for statement in sql)
        assert any("BEFORE DELETE" in statement for statement in sql)
        assert all("RAISE(ABORT" not in statement for statement in sql)


@pytest.mark.parametrize("found", [False, True])
def test_archive_foreign_key_reconciliation_uses_column_and_target(found, monkeypatch):
    module = migration("20260731_0008_reconcile_order_archive_schema")
    operations = MagicMock()
    operations.get_bind.return_value.dialect.name = "mysql"
    inspector = MagicMock()
    inspector.get_foreign_keys.return_value = [
        {"constrained_columns": ["other"], "referred_table": "usuarios", "name": "other"},
        {"constrained_columns": ["baixada_por_id"], "referred_table": "other", "name": "wrong"},
    ] + ([{"constrained_columns": ["baixada_por_id"], "referred_table": "usuarios", "name": "correct"}] if found else [])
    monkeypatch.setattr(module, "op", operations)
    monkeypatch.setattr(module.sa, "inspect", lambda _: inspector)
    module.upgrade()
    module.downgrade()
    assert operations.create_foreign_key.call_count == (0 if found else 1)
    assert operations.drop_constraint.call_count == (1 if found else 0)
    if found:
        assert operations.drop_constraint.call_args.args[:2] == ("correct", "ordens_servico")


@pytest.mark.parametrize("stem", ["20260907_0016_remove_whatsapp_gateway_config",
    "20260911_0022_add_tenant_domain_fields", "20261102_0037_reconcile_schema",
    "20261102_0038_align_runtime_schema"])
def test_mysql_specific_schema_operations(stem, monkeypatch):
    module = migration(stem)
    operations = MagicMock()
    operations.get_bind.return_value.dialect.name = "mysql"
    inspector = MagicMock()
    inspector.get_columns.return_value = [{"name": name} for name in
        ("wpp_server_url", "evolution_api_url", "evolution_api_key", "evolution_instance")]
    inspector.get_table_names.return_value = ["pecas_inventario"]
    inspector.get_unique_constraints.return_value = []
    monkeypatch.setattr(module, "op", operations)
    monkeypatch.setattr(module.sa, "inspect", lambda _: inspector)
    module.upgrade()
    if "0016" in stem:
        assert operations.drop_column.call_count == 4
    elif "0022" in stem:
        assert any("CONCAT" in str(call.args[0]) for call in operations.execute.call_args_list)
    else:
        assert operations.alter_column.call_count == 2
    if "0038" in stem:
        module.downgrade()
        assert operations.alter_column.call_count == 4


def test_migration_environment_offline_filters_objects(env, monkeypatch):
    import runpy

    from alembic import context
    from alembic.config import Config

    app, _, _ = env
    config = Config("migrations/alembic.ini")
    monkeypatch.setattr(context, "config", config, raising=False)
    configure = MagicMock()
    run = MagicMock()
    monkeypatch.setattr(context, "configure", configure)
    monkeypatch.setattr(context, "run_migrations", run)
    monkeypatch.setattr(context, "is_offline_mode", lambda: True)
    monkeypatch.setattr(context, "begin_transaction", nullcontext)
    with app.app_context():
        namespace = runpy.run_path("migrations/env.py")
    assert configure.call_args.kwargs["literal_binds"] is True
    run.assert_called_once()
    include = namespace["include_object"]
    monkeypatch.setenv("ALEMBIC_EXCLUDE_LAUDOS", "true")
    assert not include(None, "laudo_fotos", "table", False, None)
    assert not include(SimpleNamespace(table=SimpleNamespace(name="laudo_fotos")), "id", "column", False, None)
    assert include(None, "clientes", "table", False, None)
    assert include(None, "id", "column", False, None)
    monkeypatch.delenv("ALEMBIC_EXCLUDE_LAUDOS")
    assert include(None, "laudo_fotos", "table", False, None)
