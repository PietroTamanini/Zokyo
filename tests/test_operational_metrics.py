import os
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from prometheus_client import REGISTRY
from sqlalchemy import event

from app import create_app
from app.extensions import db
from app.models import OperationalHeartbeat, Organization
from app.utils.operational_metrics import collect_operational_metrics


def test_coleta_metricas_de_runtime_fila_banco_e_heartbeat():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        db.session.add(Organization(id=1, nome="Teste", slug="teste"))
        db.session.add(OperationalHeartbeat(job_name="scheduler", consecutive_failures=0))
        db.session.commit()
        statements = []

        def record_statement(_conn, _cursor, statement, *_args):
            statements.append(statement)

        engine = db.engine
        event.listen(engine, "before_cursor_execute", record_statement)
        try:
            collect_operational_metrics()
        finally:
            event.remove(engine, "before_cursor_execute", record_statement)
        assert len(statements) == 3
        assert sum("GROUP BY" in statement for statement in statements) == 2


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="requires POSIX time zone switching")
def test_heartbeat_sem_fuso_e_interpretado_em_utc():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        last_success = datetime.now(timezone.utc) - timedelta(minutes=2)
        db.session.add(OperationalHeartbeat(job_name="utc-metrics", last_success_at=last_success))
        db.session.commit()
        try:
            with patch.dict(os.environ, {"TZ": "UTC-9"}):
                time.tzset()
                collect_operational_metrics()
        finally:
            time.tzset()
        age = REGISTRY.get_sample_value("zokyo_job_heartbeat_age_seconds", {"job": "utc-metrics"})
        assert 120 <= age < 130


def test_coleta_remove_series_de_jobs_excluidos():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        task = OperationalHeartbeat(job_name="removido", last_success_at=datetime.now(timezone.utc))
        db.session.add(task)
        db.session.commit()
        collect_operational_metrics()
        metric = "zokyo_job_heartbeat_age_seconds"
        assert REGISTRY.get_sample_value(metric, {"job": "removido"}) is not None
        db.session.delete(task)
        db.session.commit()
        collect_operational_metrics()
        assert REGISTRY.get_sample_value(metric, {"job": "removido"}) is None
