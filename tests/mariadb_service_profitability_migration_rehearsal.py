"""Restore rehearsal for migration 0066 against a disposable restored backup."""
import hashlib
import json

from flask_migrate import check, upgrade
from sqlalchemy import MetaData, Table, inspect, text

from app import create_app
from app.extensions import db


def snapshot():
    result = {}
    inspector = inspect(db.engine)
    for table_name in inspector.get_table_names():
        if table_name == "alembic_version":
            continue
        table = Table(table_name, MetaData(), autoload_with=db.engine)
        rows = db.session.execute(table.select()).all()
        serialized = sorted(json.dumps(tuple(row), ensure_ascii=False, default=str) for row in rows)
        result[table_name] = {
            "count": len(rows),
            "sha256": hashlib.sha256("\n".join(serialized).encode("utf-8")).hexdigest(),
        }
    return result


def main():
    app = create_app("development")
    app.config.update(TESTING=True, SCHEDULER_ENABLED=False, DISABLE_CREATE_ALL=True)
    with app.app_context():
        assert db.engine.url.host == "db" and db.engine.url.database == "zokyo_validation"
        revision = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert revision == "20261116_0065", revision
        before = snapshot()
        db.session.commit()
        upgrade()
        check()
        assert db.session.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "20261116_0066"
        assert "service_executions" not in before
        after = snapshot()
        after.pop("service_executions")
        assert before == after
        assert db.session.execute(text("SELECT COUNT(*) FROM service_executions")).scalar_one() == 0
        print(
            f"Restore rehearsal passed: 0065 -> 0066, {len(before)} existing tables and "
            f"{sum(table['count'] for table in before.values())} rows unchanged by SHA-256; "
            "new service history table empty."
        )


if __name__ == "__main__":
    main()
