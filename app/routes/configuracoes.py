"""Configuracoes administrativas do sistema."""
import math
import re
import unicodedata
from functools import wraps
from urllib.parse import urlparse

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for

from app.admin.security import can_manage_platform
from app.extensions import db
from app.models import Configuracao, MessageTemplate, Notification, Organization, registrar
from app.services.company_logo import save_company_logo
from app.utils.auth import nivel_required, platform_controlled_api_required
from app.utils.permissions import has_permission
from app.utils.sanitizers import sanitize_cnpj, sanitize_email, sanitize_phone, sanitize_text
from app.utils.validators import validar_cnpj, validar_email, validar_telefone

cfg_bp = Blueprint("configuracoes", __name__)

PROTECTED_STATUS_KEYS = ("recepcao", "entregue", "cancelado")


def _configuration_entry():
    """Encaminha acessos fora do workspace da plataforma sem expor dados do tenant."""
    user = getattr(g, "current_user", None)
    if not user:
        return redirect(url_for("auth.login_page"))
    if can_manage_platform(user):
        flash("Selecione a assistência para editar as configurações.", "info")
        return redirect(url_for("platform.companies"))
    if user.organization_id:
        flash("As configurações da assistência são controladas pelo administrador da plataforma.", "error")
        return redirect(url_for("pages.dashboard"))
    abort(403)


def configuration_page_required(function):
    """Configuração de tenant somente no contexto autorizado pelo super admin."""
    @wraps(function)
    def decorated(*args, **kwargs):
        user = getattr(g, "current_user", None)
        if can_manage_platform(user) and getattr(g, "platform_settings_organization_id", None):
            return function(*args, **kwargs)
        return _configuration_entry()
    return decorated


def _can_manage_own_company():
    user = getattr(g, "current_user", None)
    return bool(
        user
        and user.organization_id
        and user.organization_id == getattr(g, "organization_id", None)
        and has_permission(user, "configuracoes.manage")
    )


def company_profile_required(function):
    platform_only = configuration_page_required(function)

    @wraps(function)
    def decorated(*args, **kwargs):
        if _can_manage_own_company():
            return function(*args, **kwargs)
        return platform_only(*args, **kwargs)

    return decorated


def _settings_redirect():
    organization_id = getattr(g, "platform_settings_organization_id", None)
    if organization_id:
        return redirect(url_for("platform.company_settings", organization_id=organization_id))
    return redirect(url_for("pages.zokyo_configurar"))


def _slug_option(value: str) -> str:
    text = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
    return text[:50]


def _parse_options(prefix: str, *, protected_keys=()):
    keys = request.form.getlist(f"{prefix}_key[]")
    labels = request.form.getlist(f"{prefix}_label[]")
    options = []
    seen = set()
    key_limit = {"status": 30, "priority": 20}.get(prefix, 50)
    for raw_key, raw_label in zip(keys, labels):
        label = sanitize_text(raw_label, max_length=80)
        key = (_slug_option(raw_key) or _slug_option(label))[:key_limit].rstrip("_")
        if not key or not label or key in seen:
            continue
        options.append({"key": key, "label": label})
        seen.add(key)
    for key in protected_keys:
        if key not in seen:
            current_label = {
                "recepcao": "Recepção",
                "entregue": "Entregue",
                "cancelado": "Cancelado",
            }.get(key, key.title())
            options.append({"key": key, "label": current_label})
            seen.add(key)
    return options


def _public_url(value: str | None) -> str | None:
    text = sanitize_text(value or "", max_length=300).strip()
    if not text:
        return None
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
        return None
    return text


@cfg_bp.route("/configuracoes")
def index():
    if _can_manage_own_company():
        return redirect(url_for("pages.zokyo_configurar"))
    return _configuration_entry()


@cfg_bp.route("/configuracoes/notificacoes")
@configuration_page_required
def notificacoes():
    status = (request.args.get("status") or "").strip()
    page = max(request.args.get("page", 1, type=int), 1)
    query = Notification.query.order_by(Notification.created_at.desc())
    organization_id = g.platform_settings_organization_id
    query = query.execution_options(include_all_tenants=True).filter_by(organization_id=organization_id)
    if status in {"pending", "retry", "processing", "sent", "manual_required", "failed", "superseded"}:
        query = query.filter_by(status=status)
    pagination = query.paginate(page=page, per_page=30, error_out=False)
    return render_template(
        "pages/notificacoes.html", active="notificacoes",
        notifications=pagination.items, pagination=pagination, selected_status=status,
        platform_org_id=organization_id,
    )


@cfg_bp.route("/configuracoes/notificacoes/<int:notification_id>/retry", methods=["POST"])
@configuration_page_required
def notificacao_retry(notification_id):
    from flask import g

    from app.services.notifications import retry_notification

    try:
        retry_notification(notification_id, g.organization_id)
    except LookupError:
        return ("", 404)
    except ValueError as exc:
        flash(str(exc), "warning")
    else:
        registrar("retry", "notifications", f"Reenvio solicitado para notificacao #{notification_id}.")
        db.session.commit()
        flash("Notificação colocada novamente na fila.", "success")
    return redirect(url_for("platform.company_notifications", organization_id=g.platform_settings_organization_id))


@cfg_bp.route("/configuracoes/salvar", methods=["POST"])
@company_profile_required
def salvar():
    cfg  = Configuracao.get(g.organization_id)
    data = request.form
    if data.get("logo_url"):
        flash("Envie a logo como arquivo de imagem.", "error")
        return _settings_redirect()

    nome_emp = sanitize_text(data.get("nome_empresa", ""), max_length=200)
    if not nome_emp:
        flash("Nome da empresa é obrigatório.", "error")
        return _settings_redirect()

    cnpj_raw = sanitize_cnpj(data.get("cnpj", ""))
    if cnpj_raw and not validar_cnpj(cnpj_raw):
        flash("CNPJ da empresa inválido.", "error")
        return _settings_redirect()

    email_emp = sanitize_email(data.get("email", ""))
    if email_emp and not validar_email(email_emp):
        flash("E-mail da empresa inválido.", "error")
        return _settings_redirect()

    tel_emp = sanitize_phone(data.get("telefone", ""))
    if tel_emp and not validar_telefone(tel_emp):
        flash("Telefone da empresa inválido.", "error")
        return _settings_redirect()

    try:
        dias_vencimento = int(data.get("dias_vencimento") or 30)
    except (ValueError, TypeError):
        flash("Dias para vencimento deve ser um numero inteiro.", "error")
        return _settings_redirect()
    if dias_vencimento < 1:
        flash("Dias para vencimento deve ser maior que zero.", "error")
        return _settings_redirect()

    cfg.nome_empresa    = nome_emp
    cfg.cnpj            = cnpj_raw or None
    cfg.email           = email_emp or None
    cfg.telefone        = tel_emp or None
    cfg.endereco        = sanitize_text(data.get("endereco", ""), max_length=300) or None
    cfg.cidade          = sanitize_text(data.get("cidade", ""), max_length=100) or None
    cfg.uf              = sanitize_text(data.get("uf", ""), max_length=2).upper() or None
    cfg.subtitulo_empresa = sanitize_text(data.get("subtitulo_empresa", ""), max_length=160) or None
    for field in ("site_url", "instagram_url"):
        value = _public_url(data.get(field))
        if data.get(field) and not value:
            flash("Informe links públicos válidos começando com http:// ou https://.", "error")
            return _settings_redirect()
        setattr(cfg, field, value)
    whatsapp_publico = sanitize_phone(data.get("whatsapp_publico", ""))
    if whatsapp_publico and not validar_telefone(whatsapp_publico):
        flash("WhatsApp público inválido.", "error")
        return _settings_redirect()
    cfg.whatsapp_publico = whatsapp_publico or None
    for field, default in (("primary_color", "#2563eb"), ("accent_color", "#6366f1")):
        value = (data.get(field) or default).strip().lower()
        if not re.fullmatch(r"#[0-9a-f]{6}", value):
            flash("Cor de identidade visual invalida.", "error")
            return _settings_redirect()
        setattr(cfg, field, value)
    cfg.dados_pagamento = sanitize_text(data.get("dados_pagamento", ""), max_length=2000) or None
    cfg.pix_chave       = sanitize_text(data.get("pix_chave", ""), max_length=200) or None
    cfg.dias_vencimento = dias_vencimento
    logo = request.files.get("logo")
    if logo and logo.filename:
        try:
            cfg.logo_url = save_company_logo(logo, g.organization_id)
        except ValueError as exc:
            flash(str(exc), "error")
            return _settings_redirect()
        except OSError:
            db.session.rollback()
            flash("Não foi possível salvar a logo. Tente novamente.", "error")
            return _settings_redirect()

    registrar("edicao", "configuracoes", "Configurações gerais salvas")
    db.session.commit()
    flash("Configurações salvas!", "success")
    return _settings_redirect()


@cfg_bp.route("/configuracoes/dashboard", methods=["POST"])
@configuration_page_required
def salvar_dashboard():
    cfg  = Configuracao.get()
    data = request.form
    try:
        meta_receita_mensal = float(data.get("meta_receita_mensal") or 0)
        alerta_caixa_minimo = float(data.get("alerta_caixa_minimo") or 0)
        alerta_estoque_minimo = int(data.get("alerta_estoque_minimo") or 5)
        alerta_vencimento_dias = int(data.get("alerta_vencimento_dias") or 5)
    except (ValueError, TypeError):
        flash("Os indicadores do dashboard devem conter apenas numeros validos.", "error")
        return _settings_redirect()
    if (not all(math.isfinite(v) for v in (meta_receita_mensal, alerta_caixa_minimo))
            or min(meta_receita_mensal, alerta_caixa_minimo, alerta_estoque_minimo, alerta_vencimento_dias) < 0):
        flash("Os indicadores do dashboard nao podem ser negativos.", "error")
        return _settings_redirect()
    cfg.meta_receita_mensal = meta_receita_mensal
    cfg.alerta_caixa_minimo = alerta_caixa_minimo
    cfg.alerta_estoque_minimo = alerta_estoque_minimo
    cfg.alerta_vencimento_dias = alerta_vencimento_dias
    registrar("edicao", "configuracoes", "Configurações de dashboard salvas")
    db.session.commit()
    flash("Configurações de dashboard salvas!", "success")
    return _settings_redirect()


@cfg_bp.route("/configuracoes/os-opcoes", methods=["POST"])
@company_profile_required
def salvar_os_opcoes():
    cfg = Configuracao.get(g.organization_id)
    status_options = _parse_options("status", protected_keys=PROTECTED_STATUS_KEYS)
    priority_options = _parse_options("priority")
    attendance_options = _parse_options("attendance")
    checklist_options = _parse_options("entry_checklist")
    # status_options nunca fica vazio: os status protegidos são sempre reinseridos.
    if not priority_options:
        flash("Informe pelo menos uma prioridade.", "error")
        return _settings_redirect()
    if not attendance_options:
        flash("Informe pelo menos um tipo de atendimento.", "error")
        return _settings_redirect()
    cfg.set_os_status_options(status_options)
    cfg.set_os_priority_options(priority_options)
    cfg.set_attendance_type_options(attendance_options)
    if "entry_checklist_label[]" in request.form:
        cfg.set_entry_checklist_options(checklist_options)
    registrar("edicao", "configuracoes", "Opções de OS salvas")
    db.session.commit()
    flash("Opções de OS salvas.", "success")
    if getattr(g, "platform_settings_organization_id", None):
        return _settings_redirect()
    return redirect(url_for("pages.zokyo_configurar", _anchor="opcoes-da-os"))


@cfg_bp.route("/api/whatsapp/status")
@platform_controlled_api_required
def whatsapp_status():
    """Verifica se a Meta Cloud API esta configurada."""
    from app.utils.whatsapp import status_wpp
    return jsonify(status_wpp())


@cfg_bp.route("/api/whatsapp/conexao", methods=["POST"])
@platform_controlled_api_required
def whatsapp_connection():
    """Consulta o remetente na Meta sem enviar mensagem."""
    from app.utils.whatsapp import check_cloud_connection
    result = check_cloud_connection()
    return jsonify(result), 200 if result["ok"] else 422


@cfg_bp.route("/api/v1/emitente")
@nivel_required("admin", "operacional", "consulta")
def emitente_v1():
    cfg = Configuracao.get()
    return jsonify({
        "id": cfg.id,
        "nome": cfg.nome_empresa or "",
        "nome_empresa": cfg.nome_empresa or "",
        "cnpj": cfg.cnpj or "",
        "telefone": cfg.telefone or "",
        "email": cfg.email or "",
        "endereco": cfg.endereco or "",
        "cidade": cfg.cidade or "",
        "uf": cfg.uf or "",
        "subtitulo_empresa": cfg.subtitulo_empresa or "",
        "logo_url": cfg.logo_url or "",
        "site_url": cfg.site_url or "",
        "instagram_url": cfg.instagram_url or "",
        "whatsapp_publico": cfg.whatsapp_publico or "",
        "dados_pagamento": cfg.dados_pagamento or "",
        "pix_chave": cfg.pix_chave or "",
    })


@cfg_bp.route("/api/whatsapp/teste", methods=["POST"])
@platform_controlled_api_required
def whatsapp_teste():
    """Envia mensagem de teste para o número informado."""
    from app.utils.whatsapp import cloud_template, enviar_whatsapp
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("numero", ""), str):
        return jsonify({"erro": "Informe um objeto JSON com número válido."}), 400
    numero = data.get("numero", "").strip()
    if not numero:
        return jsonify({"erro": "número é obrigatório"}), 400
    try:
        template = cloud_template("connection_test", {})
    except (ValueError, TypeError):
        return jsonify({"erro": "Revise o template connection_test no ambiente."}), 400
    kwargs = {"template": template} if template else {}
    resultado = enviar_whatsapp(numero, "Teste Zokyo — WhatsApp funcionando!", **kwargs)
    return jsonify(resultado)


@cfg_bp.route("/api/message-templates", methods=["GET"])
@platform_controlled_api_required
def message_templates_list():
    organization_id = request.args.get("organization_id", type=int)
    if not organization_id or not db.session.get(Organization, organization_id):
        return jsonify({"erro": "Selecione uma empresa válida."}), 400
    items = MessageTemplate.query.execution_options(include_all_tenants=True).filter_by(organization_id=organization_id).order_by(
        MessageTemplate.event_type, MessageTemplate.channel, MessageTemplate.version.desc(),
    ).all()
    return jsonify([{
        "id": item.id, "event_type": item.event_type, "channel": item.channel,
        "version": item.version, "subject": item.subject, "body": item.body, "active": item.active,
    } for item in items])


@cfg_bp.route("/api/message-templates", methods=["POST"])
@platform_controlled_api_required
def message_templates_create():
    data = request.get_json(silent=True) or {}
    try:
        organization_id = int(data.get("organization_id", 0))
    except (ValueError, TypeError):
        organization_id = 0
    if not organization_id or not db.session.get(Organization, organization_id):
        return jsonify({"erro": "Selecione uma empresa válida."}), 400
    active = data.get("active", True)
    if not isinstance(active, bool):
        return jsonify({"erro": "active deve ser booleano."}), 400
    event_type = sanitize_text(data.get("event_type", ""), max_length=80)
    channel = sanitize_text(data.get("channel", ""), max_length=20)
    subject = sanitize_text(data.get("subject", ""), max_length=200) or None
    body = sanitize_text(data.get("body", ""), max_length=5000)
    if not event_type or channel not in {"email", "whatsapp"} or not body:
        return jsonify({"erro": "Evento, canal válido e mensagem são obrigatórios"}), 400
    query = MessageTemplate.query.execution_options(include_all_tenants=True).filter_by(organization_id=organization_id)
    previous = query.filter_by(event_type=event_type, channel=channel).order_by(
        MessageTemplate.version.desc(),
    ).first()
    for old in query.filter_by(event_type=event_type, channel=channel, active=True).all():
        old.active = False
    item = MessageTemplate(
        organization_id=organization_id,
        event_type=event_type, channel=channel, version=(previous.version + 1 if previous else 1),
        subject=subject, body=body, active=active,
    )
    db.session.add(item)
    registrar("criacao", "message_templates", f"Template {event_type}/{channel} v{item.version}", organization_id=organization_id)
    db.session.commit()
    return jsonify({"id": item.id, "version": item.version}), 201
