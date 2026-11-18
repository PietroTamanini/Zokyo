"""Contratos de timezone, backfill cifrado e schemas parciais."""
import importlib
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from test_completion_routes import env as env

from app.utils import rate_limit
from app.utils.field_crypto import decrypt_value, encrypt_value, is_encrypted
from app.utils.rate_limit import ApiRateLimit


def test_aware_rate_limit_rows_are_supported(env, monkeypatch):
    app, _, _ = env
    app.config["RATE_LIMIT_ENABLED"] = True
    monkeypatch.setattr(rate_limit, "_now", lambda: datetime(2026, 1, 1, tzinfo=timezone.utc))
    with app.test_request_context("/synthetic"):
        assert rate_limit.hit_rate_limit("192.0.2.1", "aware", 10, 60) == 0
        record = ApiRateLimit.query.filter_by(endpoint="aware").one()
        record.janela_inicio = datetime(2026, 1, 1, tzinfo=timezone.utc)
        assert rate_limit.hit_rate_limit("192.0.2.1", "aware", 10, 60) == 0
        wrapped = rate_limit.rate_limit_route()(lambda: "ok")
        assert wrapped() == "ok"
        record = ApiRateLimit.query.filter(ApiRateLimit.endpoint != "aware").one()
        record.janela_inicio = datetime(2026, 1, 1, tzinfo=timezone.utc)
        assert wrapped() == "ok"
        assert record.hits == 2


@pytest.mark.parametrize("stem", ["20260926_0030_add_tenant_site_content_fields",
    "20260927_0031_add_tenant_site_diferencias", "20261102_0036_add_inventory_schema"])
def test_optional_table_guards_on_empty_database(stem):
    module = importlib.import_module("migrations.versions." + stem)
    engine = sa.create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
            module.downgrade()
            if "0036" not in stem:
                module.upgrade()
            assert sa.inspect(connection).get_table_names() == []
    finally:
        engine.dispose()


def test_tenant_site_reflection_helpers_read_actual_schema():
    module = importlib.import_module("migrations.versions.20260925_0026_add_tenant_sites")
    engine = sa.create_engine("sqlite:///:memory:")
    metadata = sa.MetaData()
    table = sa.Table("sample", metadata, sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("domain", sa.String(50)), sa.UniqueConstraint("domain", name="uq_sample_domain"))
    sa.Index("ix_sample_domain", table.c.domain)
    metadata.create_all(engine)
    try:
        with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
            assert module._columns("sample") == {"id", "domain"}
            assert module._indexes("sample") == {"ix_sample_domain"}
            assert module._unique_constraints("sample") == {"uq_sample_domain"}
    finally:
        engine.dispose()


@pytest.mark.parametrize("kind", ["dict", "encrypted", "invalid"])
def test_notification_backfill_handles_driver_dict_and_existing_ciphertext(env, monkeypatch, kind):
    app, _, _ = env
    module = importlib.import_module("migrations.versions.20261107_0052_encrypt_notifications")
    operations = MagicMock()
    with app.app_context():
        recipient = encrypt_value("47999999999")
        payload = {"message": "Teste"} if kind == "dict" else (
            encrypt_value('{"message":"Teste"}') if kind == "encrypted" else "[]")
        operations.get_bind.return_value.execute.return_value.mappings.return_value = [
            {"id": 1, "recipient": recipient, "payload": payload, "last_error": None}]
        monkeypatch.setattr(module, "op", operations)
        if kind == "invalid":
            with pytest.raises(ValueError, match="não é objeto"):
                module.upgrade()
        else:
            module.upgrade()
            values = operations.get_bind.return_value.execute.call_args.args[1]
            assert values["recipient"] == recipient
            assert is_encrypted(values["payload"])
            assert "Teste" in decrypt_value(values["payload"])
