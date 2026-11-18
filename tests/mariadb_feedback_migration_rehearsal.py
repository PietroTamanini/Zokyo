"""Restore rehearsal for migration 0063; refuses any database except disposable validation DB."""
import hashlib
import json
import sys

from flask_migrate import check, upgrade
from sqlalchemy import inspect, text

from app import create_app
from app.extensions import db


def snapshot_existing_tables():
    inspector = inspect(db.engine)
    result = {}
    for name in inspector.get_table_names():
        if name in {"alembic_version", "feedback_aggregates"}:
            continue
        table = db.metadata.tables.get(name)
        if table is None:
            continue
        rows = [json.dumps(tuple(row), ensure_ascii=False, default=repr, sort_keys=True)
                for row in db.session.execute(table.select()).all()]
        digest = hashlib.sha256()
        for row in sorted(rows):
            digest.update(row.encode("utf-8"))
            digest.update(b"\n")
        result[name] = {"count": len(rows), "sha256": digest.hexdigest()}
    return result


def main():
    app = create_app("development")
    app.config.update(TESTING=True, SCHEDULER_ENABLED=False, DISABLE_CREATE_ALL=True)
    with app.app_context():
        assert db.engine.url.host == "db" and db.engine.url.database == "zokyo_validation"
        revision = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        if len(sys.argv) > 1 and sys.argv[1] == "snapshot":
            assert revision in {"20261114_0062", "20261116_0063"}
            print(json.dumps({"revision": revision, "tables": snapshot_existing_tables()}, sort_keys=True))
            return
        assert revision == "20261114_0062"
        before = snapshot_existing_tables()
        upgrade()
        check()
        after = snapshot_existing_tables()
        assert set(after) == set(before)
        assert before == after
        assert db.session.execute(text("SELECT COUNT(*) FROM feedback_aggregates")).scalar_one() == 0
        assert db.session.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "20261116_0063"
        print(f"Restored backup upgrade passed: {len(before)} prior tables, {sum(row['count'] for row in before.values())} rows, all SHA-256 snapshots unchanged; new aggregate table empty.")


if __name__ == "__main__":
    main()
