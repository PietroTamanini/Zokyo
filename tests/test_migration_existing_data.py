"""Backfills preservam dados legados e recusam evidência inconsistente."""
import importlib
from datetime import datetime

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.models import EventoLog


@pytest.mark.parametrize("existing", ["legacy", "valid", "invalid_hash", "invalid_previous"])
def test_audit_seal_backfills_or_refuses_existing_chain(existing):
    module = importlib.import_module("migrations.versions.20261106_0043_serial_audit_chain")
    engine = sa.create_engine("sqlite:///:memory:")
    metadata = sa.MetaData()
    events = sa.Table("eventos_log", metadata,
        *(sa.Column(column.name, column.type, primary_key=column.primary_key)
          for column in EventoLog.__table__.columns))
    metadata.create_all(engine)
    values = dict(id=1, organization_id=1, usuario_id=None, usuario_nome=None, tipo="sistema", modulo="teste",
        operacao="Legado", descricao="Evidência fictícia", criado_em=datetime(2026, 1, 1), previous_hash="GENESIS")
    digest = EventoLog(**values).calculate_integrity_hash()
    values["integrity_hash"] = None if existing == "legacy" else digest
    if existing == "invalid_hash":
        values["integrity_hash"] = "0" * 64
    if existing == "invalid_previous":
        values["previous_hash"] = "incorrect"
    try:
        with engine.begin() as connection:
            connection.execute(events.insert().values(**values))
            with Operations.context(MigrationContext.configure(connection)):
                if existing.startswith("invalid"):
                    with pytest.raises(RuntimeError, match="inconsistente"):
                        module.upgrade()
                    assert "audit_chain_head" not in sa.inspect(connection).get_table_names()
                else:
                    module.upgrade()
                    row = connection.execute(sa.select(events)).mappings().one()
                    assert row["integrity_hash"] == digest
                    assert row["descricao"] == "Evidência fictícia"
                    assert connection.execute(sa.text("SELECT last_hash FROM audit_chain_head")).scalar_one() == digest
    finally:
        engine.dispose()


@pytest.mark.parametrize("stem,parent,source_table,source_fields,target,id_key,actor", [
    ("20261106_0045_incident_revisions", "20261106_0044", "privacy_incidents", "_SNAPSHOT_FIELDS",
        "privacy_incident_revisions", "incident_id", "reported_by_id"),
    ("20261106_0046_subject_request_history", "20261106_0045", "data_subject_requests", "_FIELDS",
        "data_subject_request_revisions", "request_id", "solicitado_por_id"),
])
def test_privacy_revision_backfill_snapshots_existing_record(stem, parent, source_table, source_fields, target, id_key, actor):
    import json

    from flask_migrate import upgrade

    from app import create_app
    from app.extensions import db

    module = importlib.import_module("migrations.versions." + stem)
    app = create_app("development")
    with app.app_context():
        try:
            upgrade(revision=parent)
            with db.engine.begin() as connection:
                # Reconhece colunas obrigatórias pelo schema real da revisão anterior.
                table = sa.Table(source_table, sa.MetaData(), autoload_with=connection)
                values = {"id": 1, actor: None}
                for column in table.columns:
                    if column.name in values or column.nullable or column.server_default is not None:
                        continue
                    values[column.name] = (datetime(2026, 1, 1) if isinstance(column.type, sa.DateTime)
                        else False if isinstance(column.type, sa.Boolean)
                        else 0 if isinstance(column.type, sa.Integer) else "baseline-test")
                connection.execute(table.insert().values(**values))
                with Operations.context(MigrationContext.configure(connection)):
                    module.upgrade()
                revision = connection.execute(sa.text(f"SELECT * FROM {target}")).mappings().one()
                assert revision[id_key] == 1 and revision["action"] == "baseline"
                assert set(json.loads(revision["snapshot"])) == set(getattr(module, source_fields))
                with pytest.raises(sa.exc.IntegrityError, match="append-only"):
                    connection.execute(sa.text(f"UPDATE {target} SET action='modified'"))
        finally:
            db.session.remove()
            db.engine.dispose()


def test_technician_assignment_migration_links_only_unique_legacy_names():
    module = importlib.import_module("migrations.versions.20261116_0065_technician_profiles_and_assignment")
    engine = sa.create_engine("sqlite:///:memory:")
    metadata = sa.MetaData()
    organizations = sa.Table("organizations", metadata, sa.Column("id", sa.Integer, primary_key=True))
    users = sa.Table(
        "usuarios", metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("nome", sa.String(120), nullable=False),
        sa.Column("ativo", sa.Boolean, nullable=False, server_default=sa.true()),
    )
    orders = sa.Table(
        "ordens_servico", metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("tecnico_nome", sa.String(120)),
        sa.Column("deletado_em", sa.DateTime),
        sa.Column("baixada_em", sa.DateTime),
    )
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(organizations.insert(), [{"id": 1}, {"id": 2}])
        connection.execute(users.insert(), [
            {"id": 1, "organization_id": 1, "nome": "Única", "ativo": True},
            {"id": 2, "organization_id": 1, "nome": "Duplicada", "ativo": True},
            {"id": 3, "organization_id": 1, "nome": "Duplicada", "ativo": True},
            {"id": 4, "organization_id": 2, "nome": "Única", "ativo": True},
        ])
        connection.execute(orders.insert(), [
            {"id": 1, "organization_id": 1, "tecnico_nome": "Única"},
            {"id": 2, "organization_id": 1, "tecnico_nome": "Duplicada"},
            {"id": 3, "organization_id": 1, "tecnico_nome": "Sem usuário"},
            {"id": 4, "organization_id": 2, "tecnico_nome": "Única"},
        ])
        with Operations.context(MigrationContext.configure(connection)):
            module.upgrade()
        assignments = connection.execute(sa.text(
            "SELECT id, tecnico_nome, tecnico_id FROM ordens_servico ORDER BY id"
        )).all()
        assert assignments == [
            (1, "Única", 1), (2, "Duplicada", None), (3, "Sem usuário", None), (4, "Única", 4),
        ]
        profiles = connection.execute(sa.text(
            "SELECT id, is_technician, max_open_orders, technician_specialties FROM usuarios ORDER BY id"
        )).all()
        assert all(not row.is_technician and row.max_open_orders == 5 for row in profiles)
        assert all(row.technician_specialties == "[]" for row in profiles)


def test_technician_assignment_downgrade_refuses_to_drop_profiles():
    module = importlib.import_module("migrations.versions.20261116_0065_technician_profiles_and_assignment")
    engine = sa.create_engine("sqlite:///:memory:")
    metadata = sa.MetaData()
    users = sa.Table(
        "usuarios", metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("is_technician", sa.Boolean, nullable=False),
    )
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(users.insert().values(id=1, is_technician=True))
        with Operations.context(MigrationContext.configure(connection)):
            with pytest.raises(RuntimeError, match="Downgrade recusado"):
                module.downgrade()
        assert connection.execute(sa.select(users.c.is_technician)).scalar_one()
    engine.dispose()


def test_service_execution_migration_downgrade_preserves_financial_history():
    module = importlib.import_module("migrations.versions.20261116_0066_service_execution_items")
    engine = sa.create_engine("sqlite:///:memory:")
    metadata = sa.MetaData()
    metadata.create_all(engine)
    with engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            module.upgrade()
        connection.execute(sa.text(
            "INSERT INTO service_executions "
            "(id, organization_id, order_id, service_name, quantity, unit_price, created_at) "
            "VALUES (1, 1, 1, 'Serviço histórico', 1, 25, '2026-11-01 00:00:00')"
        ))
        with Operations.context(MigrationContext.configure(connection)):
            with pytest.raises(RuntimeError, match="histórico financeiro"):
                module.downgrade()
        assert connection.execute(sa.text("SELECT service_name FROM service_executions")).scalar_one() == "Serviço histórico"
    engine.dispose()


def test_order_numbering_migration_backfills_each_company_from_existing_orders():
    module = importlib.import_module("migrations.versions.20261117_0067_concurrent_order_numbering")
    engine = sa.create_engine("sqlite:///:memory:")
    metadata = sa.MetaData()
    sa.Table("organizations", metadata, sa.Column("id", sa.Integer, primary_key=True))
    sa.Table(
        "ordens_servico", metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization_id", sa.Integer, nullable=False),
        sa.Column("numero", sa.Integer, nullable=False),
    )
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(sa.text("INSERT INTO organizations (id) VALUES (1), (2)"))
        connection.execute(sa.text(
            "INSERT INTO ordens_servico (id, organization_id, numero) VALUES "
            "(1, 1, 3), (2, 1, 8), (7, 2, 0)"
        ))
        with Operations.context(MigrationContext.configure(connection)):
            module.upgrade()
        sequences = connection.execute(sa.text(
            "SELECT id, next_os_number FROM organizations ORDER BY id"
        )).all()
        assert sequences == [(1, 9), (2, 8)]
    engine.dispose()
