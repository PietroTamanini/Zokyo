"""Callback Meta autenticado; não armazena conteúdo recebido de clientes."""
import hashlib
import hmac
import os
from datetime import datetime, timezone

from flask import Blueprint, Response, jsonify, request

from app.extensions import db
from app.models import Notification, registrar

whatsapp_bp = Blueprint("whatsapp", __name__)


@whatsapp_bp.route("/api/whatsapp/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        expected = os.environ.get("WHATSAPP_WEBHOOK_VERIFY_TOKEN", "").strip()
        supplied = request.args.get("hub.verify_token", "")
        if (not expected or request.args.get("hub.mode") != "subscribe"
                or not hmac.compare_digest(expected.encode(), supplied.encode())):
            return jsonify(erro="Verificação recusada."), 403
        return Response(request.args.get("hub.challenge", ""), mimetype="text/plain")
    secret = os.environ.get("WHATSAPP_APP_SECRET", "").strip()
    if not secret:
        return jsonify(erro="Webhook não configurado."), 503
    if request.content_length and request.content_length > 1024 * 1024:
        return jsonify(erro="Payload excessivo."), 413
    raw = request.get_data()
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    supplied = request.headers.get("X-Hub-Signature-256", "")
    if not hmac.compare_digest(expected.encode(), supplied.encode()):
        return jsonify(erro="Assinatura inválida."), 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account":
        return jsonify(erro="Evento inválido."), 400
    entries = payload.get("entry", [])
    if not isinstance(entries, list):
        return jsonify(erro="Evento inválido."), 400
    ranks = {"accepted": 0, "sent": 1, "failed": 2, "delivered": 3, "read": 4}
    for entry in entries:
        changes = entry.get("changes", []) if isinstance(entry, dict) else []
        if not isinstance(changes, list):
            continue
        for change in changes:
            value = change.get("value", {}) if isinstance(change, dict) else {}
            if not isinstance(value, dict):
                continue
            metadata = value.get("metadata", {})
            phone_id = metadata.get("phone_number_id") if isinstance(metadata, dict) else None
            statuses = value.get("statuses", [])
            if not isinstance(phone_id, str) or not phone_id or not isinstance(statuses, list):
                continue
            for status in statuses:
                if not isinstance(status, dict):
                    continue
                message_id, state = status.get("id"), status.get("status")
                if (not isinstance(message_id, str) or not message_id
                        or not isinstance(state, str) or state not in ranks):
                    continue
                try:
                    occurred_at = datetime.fromtimestamp(int(status["timestamp"]), timezone.utc).replace(tzinfo=None)
                except (KeyError, ValueError, TypeError, OverflowError, OSError):
                    continue
                # O ID de envio e o remetente são persistidos na própria notificação.
                # Isso impede que callback de outro número altere registros do tenant.
                items = Notification.query.execution_options(include_all_tenants=True).filter_by(
                    channel="whatsapp", provider_message_id=message_id,
                    provider_phone_number_id=phone_id,
                ).with_for_update().all()
                for item in items:
                    if item.redacted_at or ranks.get(item.delivery_status, -1) >= ranks[state]:
                        continue
                    item.delivery_status = state
                    item.delivery_updated_at = occurred_at
                    errors = status.get("errors", [])
                    code = errors[0].get("code") if isinstance(errors, list) and errors and isinstance(errors[0], dict) else None
                    item.delivery_error_code = code if state == "failed" and isinstance(code, int) else None
                    registrar("whatsapp_delivery", "notifications", "Status WhatsApp atualizado",
                              f"notification_id={item.id};status={state}",
                              organization_id=item.organization_id)
    db.session.commit()
    return jsonify(ok=True)
