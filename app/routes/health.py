"""Healthchecks e metricas para deploy e observabilidade."""
import secrets

from flask import Blueprint, Response, current_app, g, jsonify, request, session
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from app.admin.security import can_manage_platform
from app.extensions import db
from app.models import Notification, OperationalAlert, OperationalHeartbeat
from app.utils.auth import nivel_required

health_bp = Blueprint("health", __name__)


@health_bp.after_request
def prevent_probe_caching(response):
    if request.endpoint in {"health.healthz", "health.readyz", "health.metrics"}:
        response.headers["Cache-Control"] = "no-store, private"
    return response


@health_bp.route("/healthz")
def healthz():
    return jsonify({"status": "ok"}), 200


@health_bp.route("/api/v1")
@nivel_required("admin", "operacional", "consulta")
def api_v1_index():
    return jsonify({
        "status": True,
        "name": "Zokyo API",
        "version": "v1",
        "resources": [
            "clientes", "produtos", "servicos", "usuarios", "os",
            "emitente", "audit", "calendario",
        ],
    })


@health_bp.route("/readyz")
def readyz():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "ready", "database": "ok"}), 200
    except Exception as exc:
        db.session.rollback()
        current_app.logger.warning("Readiness falhou: %s", type(exc).__name__)
        return jsonify({"status": "not_ready", "database": "error"}), 503


@health_bp.route("/metrics")
def metrics():
    configured = current_app.config.get("METRICS_TOKEN")
    scheme, _, credentials = request.headers.get("Authorization", "").partition(" ")
    supplied = credentials.strip()
    token_ok = bool(
        configured and scheme.lower() == "bearer" and supplied
        and secrets.compare_digest(configured.encode(), supplied.encode())
    )
    platform_session = session.get("nivel") == "admin" and can_manage_platform(getattr(g, "current_user", None))
    if not token_ok and not platform_session:
        return jsonify({"erro": "Acesso negado"}), 403
    from app.utils.operational_metrics import collect_operational_metrics
    try:
        collect_operational_metrics()
        payload = generate_latest()
    except Exception as exc:
        db.session.rollback()
        current_app.logger.warning("Coleta de métricas falhou: %s", type(exc).__name__)
        return jsonify({"erro": "Métricas indisponíveis."}), 503
    return Response(payload, mimetype=CONTENT_TYPE_LATEST)


@health_bp.route("/api/operations/status")
@nivel_required("admin")
def operations_status():
    platform = can_manage_platform(getattr(g, "current_user", None))
    notifications = Notification.query.filter_by(status="failed")
    if platform:
        heartbeats = OperationalHeartbeat.query.order_by(OperationalHeartbeat.job_name).all()
        alerts = OperationalAlert.query.filter_by(resolved_at=None).order_by(OperationalAlert.last_seen_at.desc()).limit(100).all()
        notifications = notifications.execution_options(include_all_tenants=True)
    else:
        heartbeats, alerts = [], []
        notifications = notifications.filter_by(organization_id=g.organization_id)
    failed_notifications = notifications.count()
    return jsonify({
        "heartbeats": [{
            "job": item.job_name,
            "last_success_at": item.last_success_at.isoformat() if item.last_success_at else None,
            "last_failure_at": item.last_failure_at.isoformat() if item.last_failure_at else None,
            "duration_ms": item.last_duration_ms,
            "consecutive_failures": item.consecutive_failures,
            "last_error": item.last_error,
        } for item in heartbeats],
        "alerts": [{
            "id": item.id, "severity": item.severity, "source": item.source,
            "message": item.message, "occurrences": item.occurrences,
            "last_seen_at": item.last_seen_at.isoformat(),
        } for item in alerts],
        "failed_notifications": failed_notifications,
    })
