"""Checks executaveis de prontidao para producao."""
from __future__ import annotations

import base64
import json
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from app.utils.validators import validar_email

MYSQL_SCHEMES = {"mysql", "mysql+pymysql", "mysql+mysqldb", "mariadb", "mariadb+pymysql"}
TRUTHY = {"1", "true", "yes", "on"}
PLACEHOLDER_PREFIXES = ("SUBSTITUA", "GERE", "CONFIGURE")


@dataclass(frozen=True)
class ReadinessIssue:
    severity: str
    code: str
    message: str


def _get(env: dict[str, str], name: str) -> str:
    return (env.get(name) or "").strip()


def _valid_mail_address(value: str) -> bool:
    return validar_email(value) and "\r" not in value and "\n" not in value


def _parse_config_url(value: str):
    try:
        parsed = urlparse(value)
        if parsed.port != 0:
            return parsed
    except ValueError:
        pass
    return None


def _is_placeholder(value: str) -> bool:
    normalized = value.strip().upper()
    return not normalized or normalized.startswith(PLACEHOLDER_PREFIXES) or "SUBSTITUA" in normalized


def _base64_decodes_to_32_bytes(value: str, *, urlsafe: bool = False) -> bool:
    if not value or _is_placeholder(value):
        return False
    try:
        decoder = base64.urlsafe_b64decode if urlsafe else base64.b64decode
        return len(decoder(value.encode("ascii"))) == 32
    except Exception:
        return False


def _protected_backup_key_file(path_value: str) -> bool:
    if not path_value:
        return False
    try:
        info = Path(path_value).lstat()
    except OSError:
        return False
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == 0
        and stat.S_IMODE(info.st_mode) & 0o077 == 0
    )


def _is_truthy(value: str) -> bool:
    return value.strip().lower() in TRUTHY


def check_production_readiness(
    env: dict[str, str],
    *,
    strict_integrations: bool = False,
) -> list[ReadinessIssue]:
    issues: list[ReadinessIssue] = []

    def add(severity: str, code: str, message: str) -> None:
        issues.append(ReadinessIssue(severity, code, message))

    def integration(code: str, message: str) -> None:
        add("error" if strict_integrations else "warning", code, message)

    if _get(env, "FLASK_ENV") != "production":
        add("error", "FLASK_ENV", "Defina FLASK_ENV=production.")

    secret = _get(env, "SECRET_KEY")
    if _is_placeholder(secret) or len(secret) < 32:
        add("error", "SECRET_KEY", "Defina SECRET_KEY real com pelo menos 32 caracteres.")

    database_url = _get(env, "DATABASE_URL")
    parsed_db = _parse_config_url(database_url)
    if _is_placeholder(database_url):
        add("error", "DATABASE_URL", "Defina DATABASE_URL real.")
    elif parsed_db is None or parsed_db.scheme not in MYSQL_SCHEMES:
        add("error", "DATABASE_URL", "Use MySQL/MariaDB em produção, não SQLite ou outro backend.")
    elif not parsed_db.username or not parsed_db.password or not parsed_db.hostname or not parsed_db.path.lstrip("/"):
        add("error", "DATABASE_URL", "DATABASE_URL deve conter usuario, senha, host e banco.")

    if not _base64_decodes_to_32_bytes(_get(env, "ENCRYPTION_SALT")):
        add("error", "ENCRYPTION_SALT", "Defina ENCRYPTION_SALT Base64 com exatamente 32 bytes.")

    if not _base64_decodes_to_32_bytes(_get(env, "BLIND_INDEX_KEY"), urlsafe=True):
        add("error", "BLIND_INDEX_KEY", "Defina BLIND_INDEX_KEY URL-safe Base64 com exatamente 32 bytes.")

    if not _is_truthy(_get(env, "REQUIRE_ADMIN_2FA") or "true"):
        add("error", "REQUIRE_ADMIN_2FA", "Mantenha REQUIRE_ADMIN_2FA=true em producao.")

    public_url = _get(env, "PUBLIC_BASE_URL") or _get(env, "HEALTHCHECK_URL")
    if not public_url:
        integration("PUBLIC_BASE_URL", "Defina PUBLIC_BASE_URL ou HEALTHCHECK_URL com a URL HTTPS publica.")
    else:
        parsed_public = _parse_config_url(public_url)
        if (not parsed_public or parsed_public.scheme != "https" or not parsed_public.hostname
                or "." not in parsed_public.hostname
                or parsed_public.username is not None or parsed_public.password is not None):
            integration("PUBLIC_BASE_URL", "A URL pública deve usar HTTPS e domínio real, sem credenciais.")

    metrics_token = _get(env, "METRICS_TOKEN")
    if _is_placeholder(metrics_token) or len(metrics_token) < 32:
        integration("METRICS_TOKEN", "Defina METRICS_TOKEN aleatorio com pelo menos 32 caracteres.")

    backup_key = _get(env, "BACKUP_ENCRYPTION_KEY")
    key_file = _get(env, "BACKUP_ENCRYPTION_KEY_FILE")
    if not _base64_decodes_to_32_bytes(backup_key, urlsafe=True) and not _protected_backup_key_file(key_file):
        integration(
            "BACKUP_ENCRYPTION_KEY",
            "Defina uma chave Base64 URL-safe de 32 bytes ou um arquivo root-owned sem permissões de grupo/outros.",
        )

    upload_folder = _get(env, "REPORTS_UPLOAD_FOLDER")
    if not upload_folder:
        integration("REPORTS_UPLOAD_FOLDER", "Defina REPORTS_UPLOAD_FOLDER em volume privado persistente.")
    else:
        normalized = Path(upload_folder).as_posix().lower()
        if "/static" in normalized or normalized.endswith("/static"):
            add("error", "REPORTS_UPLOAD_FOLDER", "Uploads sensíveis não podem ficar dentro de static.")

    alert_email = _get(env, "ALERT_EMAIL")
    alert_webhook = _get(env, "ALERT_WEBHOOK_URL")
    if not alert_email and not alert_webhook:
        integration("ALERT_CHANNEL", "Configure ALERT_EMAIL ou ALERT_WEBHOOK_URL para falhas operacionais.")
    if alert_email and not _valid_mail_address(env["ALERT_EMAIL"]):
        add("error", "ALERT_EMAIL", "Configure um único endereço de e-mail para alertas operacionais.")
    if alert_webhook:
        parsed_webhook = _parse_config_url(alert_webhook)
        webhook_valid = bool(
            parsed_webhook and parsed_webhook.scheme == "https" and parsed_webhook.hostname
            and parsed_webhook.username is None and parsed_webhook.password is None
            and not parsed_webhook.fragment
        )
        allowed_hosts = {
            item.strip().lower()
            for item in _get(env, "ALERT_WEBHOOK_ALLOWED_HOSTS").split(",")
            if item.strip()
        }
        if not webhook_valid:
            add("error", "ALERT_WEBHOOK_URL", "Webhook de alerta deve usar HTTPS, sem credenciais ou fragmento.")
        elif parsed_webhook.hostname.lower() not in allowed_hosts:
            add("error", "ALERT_WEBHOOK_ALLOWED_HOSTS", "Inclua o host do webhook em ALERT_WEBHOOK_ALLOWED_HOSTS.")

    smtp_host = _get(env, "SMTP_HOST")
    mail_from = _get(env, "MAIL_FROM")
    if not smtp_host or not mail_from:
        integration("SMTP", "Configure SMTP_HOST e MAIL_FROM para recuperação de senha por e-mail.")
    if mail_from and not _valid_mail_address(env["MAIL_FROM"]):
        add("error", "MAIL_FROM", "Configure um único endereço de e-mail como remetente SMTP.")
    if smtp_host and mail_from and _get(env, "SMTP_USERNAME") and not _is_truthy(env.get("SMTP_STARTTLS", "true")):
        add("error", "SMTP_STARTTLS", "A autenticação SMTP exige SMTP_STARTTLS habilitado.")

    meta_values = (
        _get(env, "WHATSAPP_CLOUD_API_TOKEN"),
        _get(env, "WHATSAPP_CLOUD_PHONE_NUMBER_ID"),
        _get(env, "WHATSAPP_CLOUD_API_VERSION"),
    )
    manual_only = _is_truthy(_get(env, "WHATSAPP_ALLOW_MANUAL_ONLY")) and not any(meta_values[:2])
    if any(meta_values) and not all(meta_values) and not manual_only:
        add("error", "WHATSAPP_CLOUD", "Preencha token, phone number id e versao da Meta Cloud API juntos.")
    if all(meta_values):
        if not meta_values[1].isdigit() or not re.fullmatch(r"v\d+\.\d+", meta_values[2]):
            add("error", "WHATSAPP_CLOUD", "Phone number ID ou versão Graph inválidos.")
        if not _get(env, "WHATSAPP_APP_SECRET") or not _get(env, "WHATSAPP_WEBHOOK_VERIFY_TOKEN"):
            integration("WHATSAPP_WEBHOOK", "Configure app secret e verify token para confirmar entregas via webhook.")
        try:
            mappings = json.loads(_get(env, "WHATSAPP_CLOUD_TEMPLATES") or "{}")
            valid = isinstance(mappings, dict) and bool(mappings)
            if valid:
                valid = all(isinstance(item, dict) and isinstance(item.get("name"), str)
                            and re.fullmatch(r"[a-z0-9_]{1,512}", item["name"])
                            for item in mappings.values())
        except ValueError:
            valid = False
        if not valid:
            integration("WHATSAPP_TEMPLATES", "Mapeie os templates Meta aprovados em WHATSAPP_CLOUD_TEMPLATES e execute whatsapp-check.")
    if not any(meta_values) and not manual_only:
        integration("WHATSAPP", "WhatsApp automatico nao configurado; o sistema ficara no fallback manual.")

    if _get(env, "ASAAS_API_KEY") and len(_get(env, "ASAAS_WEBHOOK_TOKEN")) < 32:
        add("error", "ASAAS_WEBHOOK_TOKEN", "Configure token de webhook Asaas com pelo menos 32 caracteres.")

    s3_values = (
        _get(env, "S3_BUCKET"), _get(env, "S3_ACCESS_KEY_ID"), _get(env, "S3_SECRET_ACCESS_KEY"),
    )
    if any(s3_values) and not all(s3_values):
        add("error", "S3_STORAGE", "Preencha bucket, access key e secret key do storage S3 juntos.")

    redis_url = _get(env, "REDIS_URL")
    if not redis_url:
        integration("REDIS_URL", "Configure Redis para sessões e rate limit distribuídos.")
    else:
        parsed_redis = _parse_config_url(redis_url)
        if not parsed_redis or parsed_redis.scheme not in {"redis", "rediss"} or not parsed_redis.hostname:
            add("error", "REDIS_URL", "REDIS_URL deve usar redis:// ou rediss:// com host válido.")

    return issues
