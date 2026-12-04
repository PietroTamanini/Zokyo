import base64

from app.utils.production_readiness import check_production_readiness


def _valid_base64_32_bytes(fill: bytes = b"0") -> str:
    return base64.b64encode(fill * 32).decode("ascii")


def _valid_urlsafe_base64_32_bytes() -> str:
    return base64.urlsafe_b64encode(b"1" * 32).decode("ascii")


def _production_env() -> dict[str, str]:
    return {
        "FLASK_ENV": "production",
        "SECRET_KEY": "s" * 32,  # pragma: allowlist secret
        "DATABASE_URL": "mysql+pymysql://zokyo:" + "senha" + "@db:3306/zokyo",
        "ENCRYPTION_SALT": _valid_base64_32_bytes(),
        "BLIND_INDEX_KEY": _valid_urlsafe_base64_32_bytes(),
        "REQUIRE_ADMIN_2FA": "true",
        "PUBLIC_BASE_URL": "https://zokyo.example.com",
        "METRICS_TOKEN": "m" * 32,
        "BACKUP_ENCRYPTION_KEY": _valid_urlsafe_base64_32_bytes(),
        "REPORTS_UPLOAD_FOLDER": "/var/lib/zokyo/uploads/reports",
        "ALERT_EMAIL": "ops@example.com",
        "SMTP_HOST": "smtp.example.com",
        "MAIL_FROM": "no-reply@example.com",
        "WHATSAPP_CLOUD_API_TOKEN": "meta-token",
        "WHATSAPP_CLOUD_PHONE_NUMBER_ID": "1234567890",
        "WHATSAPP_CLOUD_API_VERSION": "v23.0",
        "WHATSAPP_APP_SECRET": "test-app-secret",  # pragma: allowlist secret — fixture, placeholder ou caminho sem segredo
        "WHATSAPP_WEBHOOK_VERIFY_TOKEN": "test-verify-token",
        "WHATSAPP_CLOUD_TEMPLATES": '{"os_status_pronto":{"name":"os_pronta"}}',
        "REDIS_URL": "redis://redis:6379/0",
    }


def test_production_readiness_reprova_pendencias_criticas():
    issues = check_production_readiness(
        {
            "FLASK_ENV": "development",
            "SECRET_KEY": "curta",  # pragma: allowlist secret
            "DATABASE_URL": "sqlite:///:memory:",
            "ENCRYPTION_SALT": "invalido",
            "BLIND_INDEX_KEY": "invalido",
        },
        strict_integrations=True,
    )

    errors = {issue.code for issue in issues if issue.severity == "error"}
    assert {"FLASK_ENV", "SECRET_KEY", "DATABASE_URL", "ENCRYPTION_SALT", "BLIND_INDEX_KEY"}.issubset(errors)


def test_production_readiness_aprova_env_completo_em_modo_estrito():
    issues = check_production_readiness(_production_env(), strict_integrations=True)

    assert issues == []


def test_production_readiness_rejeita_enderecos_smtp_invalidos():
    for field in ("MAIL_FROM", "ALERT_EMAIL"):
        for address in ("sem-dominio", "um@example.com, dois@example.com", "um@example.com\n"):
            issues = check_production_readiness({**_production_env(), field: address})
            assert any(issue.severity == "error" and issue.code == field for issue in issues)


def test_production_readiness_aceita_whatsapp_manual_com_versao_graph_sem_credenciais():
    env = _production_env()
    env.pop("WHATSAPP_CLOUD_API_TOKEN")
    env.pop("WHATSAPP_CLOUD_PHONE_NUMBER_ID")
    env["WHATSAPP_ALLOW_MANUAL_ONLY"] = "true"

    assert check_production_readiness(env, strict_integrations=True) == []

    env.pop("WHATSAPP_CLOUD_API_VERSION")
    assert check_production_readiness(env, strict_integrations=True) == []

    env["WHATSAPP_CLOUD_API_TOKEN"] = "meta-token"
    issues = check_production_readiness(env, strict_integrations=True)
    assert [issue.code for issue in issues] == ["WHATSAPP_CLOUD"]


def test_production_readiness_aceita_caminho_de_chave_root_only(monkeypatch):
    from app.utils import production_readiness

    monkeypatch.setattr(
        production_readiness,
        "_protected_backup_key_file",
        lambda path: path == "/etc/zokyo-secrets/backup.key",
    )
    env = _production_env()
    env.pop("BACKUP_ENCRYPTION_KEY")
    env["BACKUP_ENCRYPTION_KEY_FILE"] = "/etc/zokyo-secrets/backup.key"

    assert check_production_readiness(env, strict_integrations=True) == []


def test_production_readiness_rejeita_arquivo_de_chave_ausente():
    env = _production_env()
    env.pop("BACKUP_ENCRYPTION_KEY")
    env["BACKUP_ENCRYPTION_KEY_FILE"] = "/arquivo-inexistente/zokyo-backup.key"

    issues = check_production_readiness(env, strict_integrations=True)

    assert "BACKUP_ENCRYPTION_KEY" in {issue.code for issue in issues}


def test_production_readiness_relata_urls_malformadas_na_mesma_execucao():
    env = {**_production_env(), "DATABASE_URL": "mysql://[invalido",
           "PUBLIC_BASE_URL": "https://example.com:invalida", "REDIS_URL": "redis://[invalido"}
    issues = check_production_readiness(env, strict_integrations=True)
    errors = {issue.code for issue in issues if issue.severity == "error"}
    assert {"DATABASE_URL", "PUBLIC_BASE_URL", "REDIS_URL"} <= errors


def test_production_readiness_rejeita_credenciais_na_url_publica():
    env = {**_production_env(), "PUBLIC_BASE_URL": "https://usuario@example.com"}
    issues = check_production_readiness(env, strict_integrations=True)
    assert any(issue.code == "PUBLIC_BASE_URL" and issue.severity == "error" for issue in issues)


def test_production_readiness_rejeita_webhook_malformado():
    for url in ("https://[malformado", "https://alerts.example.com:invalida", "https://alerts.example.com:0"):
        env = {**_production_env(), "ALERT_WEBHOOK_URL": url}
        assert any(issue.code == "ALERT_WEBHOOK_URL" for issue in check_production_readiness(env))


def test_production_readiness_aceita_webhook_https_em_host_allowlisted():
    env = _production_env()
    env["ALERT_EMAIL"] = ""
    env["ALERT_WEBHOOK_URL"] = "https://alerts.example.com/hook"
    env["ALERT_WEBHOOK_ALLOWED_HOSTS"] = " alerts.example.com , other.example.com "

    issues = check_production_readiness(env, strict_integrations=True)

    assert "ALERT_WEBHOOK_ALLOWED_HOSTS" not in {issue.code for issue in issues}


def test_production_readiness_cobre_configuracoes_inseguras_especificas():
    env = _production_env()
    env.update(
        {
            "DATABASE_URL": "mysql+pymysql://zokyo@db/zokyo",
            "ENCRYPTION_SALT": "nao-ascii-\u2603",
            "BLIND_INDEX_KEY": "curta",
            "REQUIRE_ADMIN_2FA": "false",
            "PUBLIC_BASE_URL": "http://localhost:8000",
            "REPORTS_UPLOAD_FOLDER": "/srv/app/static/reports",
            "ALERT_WEBHOOK_URL": "http://alerts.example.com/hook",
            "ALERT_WEBHOOK_ALLOWED_HOSTS": "",
            "WHATSAPP_CLOUD_API_TOKEN": "token",
            "WHATSAPP_CLOUD_PHONE_NUMBER_ID": "",
            "WHATSAPP_CLOUD_API_VERSION": "v23.0",
        }
    )

    codes = {issue.code for issue in check_production_readiness(env, strict_integrations=True)}

    assert {
        "DATABASE_URL",
        "ENCRYPTION_SALT",
        "BLIND_INDEX_KEY",
        "REQUIRE_ADMIN_2FA",
        "PUBLIC_BASE_URL",
        "REPORTS_UPLOAD_FOLDER",
        "ALERT_WEBHOOK_URL",
        "WHATSAPP_CLOUD",
    }.issubset(codes)


def test_production_readiness_reprova_webhook_fora_da_allowlist_e_placeholder():
    env = _production_env()
    env.update(
        {
            "DATABASE_URL": "SUBSTITUA",
            "ALERT_EMAIL": "",
            "ALERT_WEBHOOK_URL": "https://alerts.example.com/hook",
            "ALERT_WEBHOOK_ALLOWED_HOSTS": "outro.example.com",
        }
    )

    codes = {issue.code for issue in check_production_readiness(env)}

    assert "DATABASE_URL" in codes
    assert "ALERT_WEBHOOK_ALLOWED_HOSTS" in codes
