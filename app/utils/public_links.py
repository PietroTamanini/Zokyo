"""Origem confiável para links que carregam tokens."""

from urllib.parse import urlsplit

from flask import current_app, url_for


def public_token_url(endpoint, token, organization_id):
    path = url_for(endpoint, token=token)
    configured = current_app.config.get("PUBLIC_BASE_URL")
    if current_app.config.get("SESSION_COOKIE_SECURE") or configured:
        if organization_id:
            from app.extensions import db
            from app.models import Organization
            from app.services.tenant_provisioning import tenant_hostname

            organization = db.session.get(Organization, organization_id)
            if organization is None:
                raise ValueError("Empresa indisponível para gerar o link.")
            base = f"https://{tenant_hostname(organization.subdomain or organization.slug)}"
        else:
            parsed = urlsplit(configured or "")
            if (parsed.scheme != "https" or not parsed.hostname or parsed.port == 0
                    or parsed.username is not None or parsed.password is not None):
                raise ValueError("PUBLIC_BASE_URL HTTPS é obrigatória para links da plataforma.")
            base = f"https://{parsed.netloc}"
    else:
        local = urlsplit(url_for(endpoint, token=token, _external=True))
        base = f"http://{local.netloc}" if local.hostname in {"localhost", "127.0.0.1", "::1"} else "http://localhost:8000"
    return base + path
