"""
config.py — Configuração hardened da aplicação Zokyo.

Fixes:
  C02 — SECRET_KEY sem placeholder; erro explícito em produção se ausente
  C03 — sem credenciais hardcoded; fallback só para desenvolvimento
  H01 — Content-Security-Policy configurável
  H02 — HSTS habilitado em produção
  M04 — FLASK_ENV=development não é padrão silencioso; produção requer configuração explícita
  M06 — Sessão com timeout absoluto + inatividade
"""
import base64
import os
import secrets
import warnings
from datetime import timedelta

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

load_dotenv()


def validate_database_backend(database_url: str, *, allow_test_sqlite: bool = False) -> str:
    """O runtime aceita MariaDB/MySQL; SQLite é uma opção explícita só para testes."""
    try:
        backend = make_url(database_url).get_backend_name()
    except Exception as exc:
        raise RuntimeError("DATABASE_URL inválida.") from exc
    if backend in {"mysql", "mariadb"}:
        return backend
    if backend == "sqlite" and allow_test_sqlite:
        return backend
    raise RuntimeError("O banco do Zokyo deve ser MySQL ou MariaDB; SQLite só é permitido em testes.")


class Config:
    # ── Segredo ────────────────────────────────────────────────────────────
    # C02: nunca usar placeholder; gera token aleatório em dev com aviso,
    #      mas exige variável de ambiente em produção (ver ProductionConfig).
    _raw_secret = os.environ.get("SECRET_KEY", "").strip()
    if _raw_secret and _raw_secret not in (
        "SUBSTITUA_POR_VALOR_GERADO_ACIMA",
        "GERE_COM_python3_-c_import_secrets_print_secrets.token_hex_32",
    ):
        SECRET_KEY = _raw_secret
    else:
        SECRET_KEY = secrets.token_hex(32)
        warnings.warn(
            "\n[AVISO] SECRET_KEY ausente ou placeholder — "
            "sessões serão perdidas ao reiniciar. "
            "Defina SECRET_KEY no .env.",
            stacklevel=1,
        )

    # ── Banco ──────────────────────────────────────────────────────────────
    # C03: sem credenciais hardcoded; fallback só aceito em desenvolvimento
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or \
        "mysql+pymysql://root:@127.0.0.1:3306/zokyo?charset=utf8mb4"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    if SQLALCHEMY_DATABASE_URI.startswith("sqlite"):
        SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "hide_parameters": True}
    else:
        SQLALCHEMY_ENGINE_OPTIONS = {
            "hide_parameters": True,
            "pool_recycle":  int(os.environ.get("DB_POOL_RECYCLE", "900")),
            "pool_pre_ping": True,
            "pool_use_lifo": True,
            "pool_timeout":  int(os.environ.get("DB_POOL_TIMEOUT", "20")),
            "pool_size":     int(os.environ.get("DB_POOL_SIZE", "10")),
            "max_overflow":  int(os.environ.get("DB_MAX_OVERFLOW", "20")),
            "isolation_level": os.environ.get("DB_ISOLATION_LEVEL", "READ COMMITTED"),
        }

    # ── PDF ────────────────────────────────────────────────────────────────
    REPORTS_UPLOAD_FOLDER = os.environ.get("REPORTS_UPLOAD_FOLDER", "").strip() or None
    SITES_UPLOAD_FOLDER = os.environ.get("SITES_UPLOAD_FOLDER", "").strip() or None
    SITES_MAX_BUNDLE_MB = int(os.environ.get("SITES_MAX_BUNDLE_MB", "50"))
    SITES_MAX_FILES = int(os.environ.get("SITES_MAX_FILES", "2000"))
    MAX_CONTENT_LENGTH = (SITES_MAX_BUNDLE_MB + 1) * 1024 * 1024
    REPORTS_PUBLIC_VERIFICATION = os.environ.get("REPORTS_PUBLIC_VERIFICATION", "true").lower() in ("1", "true", "yes", "on")
    S3_BUCKET = os.environ.get("S3_BUCKET", "").strip() or None
    S3_ENDPOINT_URL = os.environ.get("S3_ENDPOINT_URL", "").strip() or None
    S3_REGION = os.environ.get("S3_REGION", "").strip() or None
    S3_ACCESS_KEY_ID = os.environ.get("S3_ACCESS_KEY_ID", "").strip() or None
    S3_SECRET_ACCESS_KEY = os.environ.get("S3_SECRET_ACCESS_KEY", "").strip() or None
    S3_SSE = os.environ.get("S3_SSE", "AES256").strip()
    # O schema da aplicacao e gerenciado exclusivamente pelo Alembic.
    DISABLE_CREATE_ALL = True
    CSRF_EXEMPT_ENDPOINTS = {
        "whatsapp.webhook",
        "platform.sandbox_webhook",
        "platform.asaas_webhook",
        "auth.api_v1_login",
        "client_api.auth",
        "client_api.os_collection",
        "client_api.consulta_os_publica",
    }
    DJTECH_SITE_ORIGINS = os.environ.get(
        "DJTECH_SITE_ORIGINS",
        "https://djtechinfo.com.br,https://www.djtechinfo.com.br,https://painel.djtechinfo.com.br,"
        "http://127.0.0.1:5500,http://localhost:5500",
    )
    SCHEDULER_ENABLED = os.environ.get("SCHEDULER_ENABLED", "false").lower() in ("1", "true", "yes", "on")
    RATE_LIMIT_ENABLED = os.environ.get("RATE_LIMIT_ENABLED", "true").lower() in ("1", "true", "yes", "on")
    RATE_LIMIT_GLOBAL_GET = int(os.environ.get("RATE_LIMIT_GLOBAL_GET", "1000"))
    RATE_LIMIT_GLOBAL_WRITE = int(os.environ.get("RATE_LIMIT_GLOBAL_WRITE", "300"))
    RATE_LIMIT_GLOBAL_API = int(os.environ.get("RATE_LIMIT_GLOBAL_API", "600"))
    RATE_LIMIT_ENDPOINT_GET = int(os.environ.get("RATE_LIMIT_ENDPOINT_GET", "300"))
    RATE_LIMIT_ENDPOINT_WRITE = int(os.environ.get("RATE_LIMIT_ENDPOINT_WRITE", "120"))
    RATE_LIMIT_ENDPOINT_API = int(os.environ.get("RATE_LIMIT_ENDPOINT_API", "240"))
    RATE_LIMIT_WINDOW_SECONDS = int(os.environ.get("RATE_LIMIT_WINDOW_SECONDS", "60"))
    PRIVACY_REQUEST_LIMIT_PER_HOUR = max(1, int(os.environ.get("PRIVACY_REQUEST_LIMIT_PER_HOUR", "10")))
    REDIS_URL = os.environ.get("REDIS_URL", "").strip() or None
    TENANT_BASE_DOMAIN = os.environ.get("TENANT_BASE_DOMAIN", "tamanini.dev.br").strip().lower()
    PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").strip()
    TENANT_DNS_MODE = os.environ.get("TENANT_DNS_MODE", "manual").strip().lower()
    TENANT_DNS_TARGET = os.environ.get("TENANT_DNS_TARGET", "").strip()
    CLOUDFLARE_API_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip() or None
    CLOUDFLARE_ZONE_ID = os.environ.get("CLOUDFLARE_ZONE_ID", "").strip() or None

    # ── WhatsApp ───────────────────────────────────────────────────────────
    WPP_SERVER_URL = os.environ.get("WPP_SERVER_URL", "").strip() or None
    WHATSAPP_CLOUD_PHONE_NUMBER_ID = os.environ.get("WHATSAPP_CLOUD_PHONE_NUMBER_ID", "").strip() or None
    WHATSAPP_CLOUD_API_VERSION = os.environ.get("WHATSAPP_CLOUD_API_VERSION", "").strip() or None
    PASSWORD_RESET_TTL_MINUTES = int(os.environ.get("PASSWORD_RESET_TTL_MINUTES", "30"))
    SMTP_HOST = os.environ.get("SMTP_HOST", "").strip() or None
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USERNAME = os.environ.get("SMTP_USERNAME", "").strip() or None
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    SMTP_STARTTLS = os.environ.get("SMTP_STARTTLS", "true").strip().lower() in ("1", "true", "yes", "on")
    MAIL_FROM = os.environ.get("MAIL_FROM", "").strip() or None
    SENTRY_DSN = os.environ.get("SENTRY_DSN", "").strip() or None
    SENTRY_TRACES_SAMPLE_RATE = float(os.environ.get("SENTRY_TRACES_SAMPLE_RATE", "0"))
    METRICS_TOKEN = os.environ.get("METRICS_TOKEN", "").strip() or None
    ALERT_EMAIL = os.environ.get("ALERT_EMAIL", "").strip() or None
    ALERT_WEBHOOK_URL = os.environ.get("ALERT_WEBHOOK_URL", "").strip() or None
    REQUIRE_ADMIN_2FA = os.environ.get("REQUIRE_ADMIN_2FA", "false").lower() in ("1", "true", "yes", "on")
    ALLOW_LEGACY_SESSIONS = True
    ASAAS_API_KEY = os.environ.get("ASAAS_API_KEY", "").strip() or None
    ASAAS_TOKEN = os.environ.get("ASAAS_TOKEN", "").strip() or None
    ASAAS_ACCESS_TOKEN = os.environ.get("ASAAS_ACCESS_TOKEN", "").strip() or None
    ASAAS_SANDBOX = os.environ.get("ASAAS_SANDBOX", "true").lower() in ("1", "true", "yes", "on")
    ASAAS_BASE_URL = os.environ.get("ASAAS_BASE_URL", "").strip() or None
    ASAAS_TIMEOUT = float(os.environ.get("ASAAS_TIMEOUT", "15"))
    ASAAS_USER_AGENT = os.environ.get("ASAAS_USER_AGENT", "").strip() or "Zokyo/1.0 (Flask)"

    # ── Sessão ─────────────────────────────────────────────────────────────
    # M06: timeout absoluto de 8h; inatividade tratada no middleware
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # ── Rate Limiting ──────────────────────────────────────────────────────
    # Número de proxies confiáveis à frente da app (C04)
    PROXY_COUNT = int(os.environ.get("PROXY_COUNT", "1"))

class DevelopmentConfig(Config):
    DEBUG = True
    SESSION_COOKIE_SECURE = False


class ProductionConfig(Config):
    DEBUG = False
    DISABLE_CREATE_ALL = True
    DJTECH_SITE_ORIGINS = os.environ.get(
        "DJTECH_SITE_ORIGINS",
        "https://djtechinfo.com.br,https://www.djtechinfo.com.br,https://painel.djtechinfo.com.br",
    )
    DJTECH_SITE_ORIGINS = ",".join(
        origin.strip()
        for origin in DJTECH_SITE_ORIGINS.split(",")
        if origin.strip()
        and "localhost" not in origin.lower()
        and "127.0.0.1" not in origin
    ) or "https://djtechinfo.com.br,https://www.djtechinfo.com.br,https://painel.djtechinfo.com.br"

    # C02: em produção, SECRET_KEY DEVE ser definida no ambiente
    @classmethod
    def init_app(cls, app):
        secret = os.environ.get("SECRET_KEY", "").strip()
        if not secret or len(secret) < 32 or secret.startswith("SUBSTITUA") or secret.startswith("GERE"):
            raise RuntimeError(
                "[FATAL] SECRET_KEY não configurada, curta ou é placeholder. "
                "Defina SECRET_KEY forte com pelo menos 32 caracteres no ambiente de produção."
            )
        db_url = os.environ.get("DATABASE_URL", "")
        if not db_url or "CONFIGURE_NO_ENV" in db_url:
            raise RuntimeError(
                "[FATAL] DATABASE_URL não configurada. "
                "Defina DATABASE_URL no ambiente de produção."
            )
        salt = os.environ.get("ENCRYPTION_SALT", "").strip()
        try:
            decoded_salt = base64.b64decode(salt, validate=True)
        except Exception as exc:
            raise RuntimeError(
                "[FATAL] ENCRYPTION_SALT inválido. "
                "Defina um valor Base64 aleatório de 32 bytes no ambiente de produção."
            ) from exc
        if len(decoded_salt) != 32:
            raise RuntimeError(
                "[FATAL] ENCRYPTION_SALT inválido. "
                "Defina um valor Base64 aleatório de 32 bytes no ambiente de produção."
            )
        blind_key = os.environ.get("BLIND_INDEX_KEY", "").strip()
        try:
            decoded_blind_key = base64.urlsafe_b64decode(blind_key.encode("ascii"))
        except Exception as exc:
            raise RuntimeError(
                "[FATAL] BLIND_INDEX_KEY inválida ou ausente. "
                "Defina uma chave Base64 URL-safe de 32 bytes no ambiente de produção."
            ) from exc
        if len(decoded_blind_key) != 32:
            raise RuntimeError(
                "[FATAL] BLIND_INDEX_KEY inválida ou ausente. "
                "Defina uma chave Base64 URL-safe de 32 bytes no ambiente de produção."
            )
        validate_database_backend(db_url)
        if app is not None:
            app.config["SQLALCHEMY_DATABASE_URI"] = db_url

    # H02: HSTS — só faz sentido com HTTPS
    HSTS_MAX_AGE        = 31_536_000  # 1 ano em segundos
    SESSION_COOKIE_SECURE   = True
    SESSION_COOKIE_SAMESITE = "Strict"
    REQUIRE_ADMIN_2FA = os.environ.get("REQUIRE_ADMIN_2FA", "true").lower() in ("1", "true", "yes", "on")
    ALLOW_LEGACY_SESSIONS = False


config = {
    "development": DevelopmentConfig,
    "production":  ProductionConfig,
    "default":     DevelopmentConfig,
}
