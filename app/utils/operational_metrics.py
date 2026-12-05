"""Metricas operacionais coletadas sob demanda sem agente privilegiado."""
import os
import shutil
import time
from datetime import timezone
from pathlib import Path

from flask import current_app
from prometheus_client import REGISTRY, Gauge
from prometheus_client.core import GaugeMetricFamily

from app.extensions import db
from app.models import Notification, OperationalAlert, OperationalHeartbeat

DISK_FREE = Gauge("zokyo_disk_free_bytes", "Espaco livre no filesystem da instancia.")
DISK_TOTAL = Gauge("zokyo_disk_total_bytes", "Espaco total no filesystem da instancia.")
LOAD_AVERAGE = Gauge("zokyo_system_load_average", "Load average do host.", ("period",))
NETWORK_BYTES = Gauge("zokyo_network_bytes_total", "Bytes de rede observados no host.", ("direction",))
DB_POOL = Gauge("zokyo_db_pool_connections", "Conexoes do pool SQLAlchemy.", ("state",))
NOTIFICATION_QUEUE = Gauge("zokyo_notification_queue", "Notificacoes por situacao.", ("status",))
ALERT_COUNT = Gauge("zokyo_alerts_open", "Alertas abertos por severidade.", ("severity",))


class HeartbeatAgeCollector:
    def __init__(self):
        self.samples = {}

    def collect(self):
        metric = GaugeMetricFamily(
            "zokyo_job_heartbeat_age_seconds", "Idade do ultimo sucesso da tarefa.", labels=["job"],
        )
        for job_name, age in self.samples.items():
            metric.add_metric([job_name], age)
        yield metric


HEARTBEAT_AGE = HeartbeatAgeCollector()
REGISTRY.register(HEARTBEAT_AGE)


def _network_totals():
    path = Path("/proc/net/dev")
    if not path.exists():
        return 0, 0
    received = sent = 0
    for line in path.read_text(encoding="utf-8").splitlines()[2:]:
        if ":" not in line:
            continue
        fields = line.split(":", 1)[1].split()
        if len(fields) >= 9:
            received += int(fields[0])
            sent += int(fields[8])
    return received, sent


def _existing_path_for_disk_usage(path):
    candidate = Path(path)
    while not candidate.exists() and candidate != candidate.parent:
        candidate = candidate.parent
    return candidate


def collect_operational_metrics():
    usage = shutil.disk_usage(_existing_path_for_disk_usage(current_app.instance_path))
    DISK_FREE.set(usage.free)
    DISK_TOTAL.set(usage.total)
    try:
        one, five, fifteen = os.getloadavg()
        for label, value in (("1m", one), ("5m", five), ("15m", fifteen)):
            LOAD_AVERAGE.labels(label).set(value)
    except (AttributeError, OSError):
        pass
    received, sent = _network_totals()
    NETWORK_BYTES.labels("received").set(received)
    NETWORK_BYTES.labels("sent").set(sent)
    pool = db.engine.pool
    for state, attribute in (("checked_out", "checkedout"), ("checked_in", "checkedin"), ("overflow", "overflow")):
        method = getattr(pool, attribute, None)
        if callable(method):
            DB_POOL.labels(state).set(method())
    statuses = ("pending", "retry", "sent", "manual_required", "failed")
    queue_counts = dict(db.session.execute(
        db.select(Notification.status, db.func.count(Notification.id))
        .where(Notification.status.in_(statuses))
        .group_by(Notification.status)
        .execution_options(include_all_tenants=True)
    ).all())
    for status in statuses:
        NOTIFICATION_QUEUE.labels(status).set(queue_counts.get(status, 0))
    now = time.time()
    heartbeats = db.session.execute(db.select(
        OperationalHeartbeat.job_name, OperationalHeartbeat.last_success_at,
    ).where(OperationalHeartbeat.last_success_at.is_not(None))).all()
    ages = {}
    for job_name, last_success in heartbeats:
        if last_success.tzinfo is None:
            last_success = last_success.replace(tzinfo=timezone.utc)
        ages[job_name] = max(0, now - last_success.timestamp())
    severities = ("info", "warning", "critical")
    alert_counts = dict(db.session.execute(
        db.select(OperationalAlert.severity, db.func.count(OperationalAlert.id))
        .where(OperationalAlert.resolved_at.is_(None), OperationalAlert.severity.in_(severities))
        .group_by(OperationalAlert.severity)
    ).all())
    for severity in severities:
        ALERT_COUNT.labels(severity).set(alert_counts.get(severity, 0))
    HEARTBEAT_AGE.samples = ages
