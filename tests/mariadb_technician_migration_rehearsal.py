"""Restore rehearsal for migration 0065; refuses non-disposable databases."""
import hashlib
import json

from flask_migrate import check, upgrade
from sqlalchemy import inspect, text

from app import create_app
from app.extensions import db

_NEW_COLUMNS = {
    "usuarios": {"is_technician", "technician_specialties", "max_open_orders"},
    "ordens_servico": {"tecnico_id"},
}


def snapshot():
    result = {}
    inspector = inspect(db.engine)
    for table_name in inspector.get_table_names():
        if table_name == "alembic_version":
            continue
        columns = [column["name"] for column in inspector.get_columns(table_name)
                   if column["name"] not in _NEW_COLUMNS.get(table_name, set())]
        rows = db.session.execute(text(
            f"SELECT {', '.join(f'`{column}`' for column in columns)} FROM `{table_name}`"
        )).all()
        payloads = sorted(json.dumps(tuple(row), ensure_ascii=False, default=str) for row in rows)
        digest = hashlib.sha256("\n".join(payloads).encode("utf-8")).hexdigest()
        result[table_name] = {"count": len(rows), "sha256": digest}
    return result


def main():
    app = create_app("development")
    app.config.update(TESTING=True, SCHEDULER_ENABLED=False, DISABLE_CREATE_ALL=True)
    with app.app_context():
        assert db.engine.url.host == "db" and db.engine.url.database == "zokyo_validation"
        revision = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert revision == "20261116_0064", revision
        before = snapshot()
        legacy = db.session.execute(text(
            "SELECT id, organization_id, nome FROM usuarios"
        )).all()
        counts = {}
        for user_id, organization_id, name in legacy:
            counts[(organization_id, name)] = counts.get((organization_id, name), 0) + 1
        expected = {}
        for order_id, organization_id, name in db.session.execute(text(
            "SELECT id, organization_id, tecnico_nome FROM ordens_servico "
            "WHERE tecnico_nome IS NOT NULL"
        )).all():
            matches = [user_id for user_id, org_id, user_name in legacy
                       if org_id == organization_id and user_name == name]
            expected[order_id] = matches[0] if len(matches) == 1 and counts[(organization_id, name)] == 1 else None
        db.session.commit()
        upgrade()
        check()
        assert db.session.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "20261116_0065"
        after = snapshot()
        assert before == after, "Existing table data changed outside the intended new columns."
        profile_defaults = db.session.execute(text(
            "SELECT COUNT(*) FROM usuarios WHERE is_technician <> 0 "
            "OR max_open_orders <> 5 OR technician_specialties <> '[]'"
        )).scalar_one()
        assert profile_defaults == 0
        actual = dict(db.session.execute(text("SELECT id, tecnico_id FROM ordens_servico")).all())
        assert all(actual.get(order_id) == technician_id for order_id, technician_id in expected.items())
        print(
            f"Restore rehearsal passed: 0064 -> 0065, {len(before)} existing tables, "
            f"{sum(table['count'] for table in before.values())} rows retained by SHA-256, "
            f"{len(expected)} legacy technician names checked, defaults valid."
        )


if __name__ == "__main__":
    main()
