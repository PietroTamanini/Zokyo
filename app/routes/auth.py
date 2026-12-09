"""
routes/auth.py — Login, logout, primeiro acesso.

Fixes:
  C04 — IP real via request.remote_addr (ProxyFix já aplicado)
  M02 — Lock de mutex no primeiro acesso (anti race condition)
  V-01 — validar_senha_forte() agora é chamada no primeiro acesso
"""
import time

from flask import Blueprint, current_app, flash, g, jsonify, redirect, render_template, request, session, url_for
from sqlalchemy import null

from app.admin.security import can_manage_platform
from app.extensions import db
from app.models import Usuario, registrar
from app.services.password_reset import (
    consumir_token,
    criar_token,
    enviar_link,
    invalidate_reset_tokens,
    localizar_token,
)
from app.services.two_factor import (
    TRUSTED_BROWSER_COOKIE,
    browser_2fa_verified,
    consume_recovery_code,
    decrypt_secret,
    encrypt_secret,
    generate_recovery_codes,
    new_secret,
    provisioning_uri,
    qr_data_uri,
    remember_browser_2fa,
    verify_totp,
)
from app.utils.auth import (
    page_nivel_required,
    validar_senha_forte,  # V-01: importação necessária
)
from app.utils.rate_limit import hit_rate_limit, rate_limit_route
from app.utils.sanitizers import sanitize_email, sanitize_text
from app.utils.validators import validar_email

auth_bp = Blueprint("auth", __name__)
SENHA_MIN = 8
BEARER_SCHEME = "Bearer"


def _ip():
    """IP real — ProxyFix já processou X-Forwarded-For de forma segura."""
    return request.remote_addr or "unknown"


def _login_user(usuario, area="tenant"):
    area = session.get("_auth_area", area)
    # A sessão recém-criada define o tenant efetivo, mesmo que o login tenha
    # sido feito por um subdomínio diferente.
    g.organization_id = usuario.organization_id
    g.current_organization = usuario.organization
    session.clear()
    session.permanent = True
    session["usuario_id"] = usuario.id
    session["nivel"] = usuario.nivel
    session["perfil"] = usuario.nivel
    session["usuario_nome"] = usuario.nome
    session["security_version"] = usuario.security_version
    session["auth_area"] = area
    session["_last_active"] = time.time()
    from app.services.user_sessions import create_session_record
    create_session_record(usuario)
    registrar(
        "login", "sistema", f"Login: {usuario.nome}",
        usuario_id=usuario.id, usuario_nome=usuario.nome, organization_id=usuario.organization_id,
    )
    db.session.commit()
    if usuario.must_change_password:
        return redirect(url_for("auth.primeiro_login_senha"))
    if area == "platform":
        destination = "platform.index"
        return redirect(url_for(destination))
    else:
        destination = "pages.dashboard" if usuario.onboarding_completed else "pages.ajuda"
    return redirect(url_for(destination, onboarding=1))


# ── Rotas ──────────────────────────────────────────────────────────────────────

@auth_bp.route("/login", methods=["GET"])
def login_page():
    if "usuario_id" in session:
        return redirect(url_for("platform.index" if session.get("auth_area") == "platform" else "pages.dashboard"))
    return render_template("pages/login.html", login_area="tenant")


def _account_can_login(user):
    host_org = getattr(g, "host_organization_id", None)
    return bool(user and user.ativo and (
        (user.organization_id and user.organization and user.organization.ativo)
        or can_manage_platform(user)
    ) and (host_org is None or host_org == user.organization_id))


def _login_page(area="tenant", **context):
    if "usuario_id" in session:
        return redirect(url_for("platform.index" if session.get("auth_area") == "platform" else "pages.dashboard"))
    return render_template("pages/login.html", login_area=area, **context)


def _login_post(area="tenant"):
    from app.utils.rate_limit import check_lock, clear_fails, register_fail
    ip = _ip()
    bloqueado, remaining = check_lock(ip)
    if bloqueado:
        flash(f"Muitas tentativas. Aguarde {remaining}s.", "error")
        return _login_page(area), 429
    email = sanitize_email(request.form.get("email", ""))
    senha = request.form.get("senha", "")
    if not email or not validar_email(email):
        time.sleep(0.3)
        flash("E-mail ou senha incorretos.", "error")
        return _login_page(area)
    usuario = Usuario.query.execution_options(include_all_tenants=True).filter_by(email=email, ativo=True).first()
    if not _account_can_login(usuario) or not usuario.check_senha(senha):
        secs = register_fail(ip)
        flash(
            f"Conta bloqueada por {secs}s por excesso de tentativas." if secs else "E-mail ou senha incorretos.",
            "error",
        )
        time.sleep(0.3)
        return _login_page(area, email=email)
    is_platform_user = can_manage_platform(usuario) and not usuario.organization_id
    if area == "platform" and not is_platform_user:
        flash("Esta conta pertence a uma empresa. Use o acesso em /login.", "error")
        return _login_page(area, email=email)
    if area == "tenant" and is_platform_user:
        # Não revelar que o endereço pertence a um administrador da plataforma.
        flash("E-mail ou senha incorretos.", "error")
        time.sleep(0.3)
        return _login_page(area, email=email)
    clear_fails(ip)
    if usuario.nivel == "admin" and usuario.totp_enabled and not browser_2fa_verified(usuario):
        session.clear()
        session["2fa_user_id"] = usuario.id
        session["2fa_expires"] = time.time() + 300
        session["_auth_area"] = area
        return redirect(url_for("auth.two_factor_challenge"))
    return _login_user(usuario, area)


@auth_bp.route("/login", methods=["POST"])
def login_post():
    return _login_post("tenant")


@auth_bp.route("/platform/login", methods=["GET"])
def platform_login_page():
    return _login_page("platform")


@auth_bp.route("/platform/login", methods=["POST"])
def platform_login_post():
    return _login_post("platform")


def _api_login_payload(usuario):
    g.organization_id = usuario.organization_id
    g.current_organization = usuario.organization
    session.clear()
    session.permanent = True
    session["usuario_id"] = usuario.id
    session["nivel"] = usuario.nivel
    session["perfil"] = usuario.nivel
    session["usuario_nome"] = usuario.nome
    session["security_version"] = usuario.security_version
    session["_last_active"] = time.time()
    from app.services.user_sessions import create_session_record

    record = create_session_record(usuario)
    raw_token = session["session_token"]
    registrar(
        "login", "api", f"Login API: {usuario.nome}",
        usuario_id=usuario.id, usuario_nome=usuario.nome, organization_id=usuario.organization_id,
    )
    db.session.flush()
    return {
        "status": True,
        "message": "Login efetuado com sucesso",
        "token": raw_token,
        "token_type": BEARER_SCHEME,
        "expires_at": record.expires_at.isoformat(),
        "user": usuario.to_dict(),
    }


@auth_bp.route("/api/v1/login", methods=["POST"])
@rate_limit_route(max_hits=10, window_seconds=300)
def api_v1_login():
    data = request.get_json(silent=True) or {}
    raw_email = data.get("email")
    email = sanitize_email(raw_email) if isinstance(raw_email, str) else ""
    senha = data.get("password") or data.get("senha") or ""
    if not email or not validar_email(email) or not isinstance(senha, str) or not senha:
        time.sleep(0.3)
        return jsonify({"status": False, "message": "Os dados de acesso estao incorretos"}), 401
    usuario = Usuario.query.execution_options(include_all_tenants=True).filter_by(email=email, ativo=True).first()
    if (not _account_can_login(usuario) or not usuario.organization_id
            or not usuario.check_senha(senha)):
        time.sleep(0.3)
        return jsonify({"status": False, "message": "Os dados de acesso estao incorretos"}), 401
    if usuario.totp_enabled or (current_app.config.get("REQUIRE_ADMIN_2FA") and usuario.nivel == "admin"):
        return jsonify({"status": False, "message": "Segundo fator obrigatório para login via API"}), 403
    payload = _api_login_payload(usuario)
    db.session.commit()
    return jsonify(payload)


@auth_bp.route("/api/v1/reGenToken", methods=["POST"])
def api_v1_regen_token():
    from app.services.user_sessions import current_session_record, revoke_record
    from app.utils.auth import authenticate_bearer_session

    usuario = authenticate_bearer_session()
    if not usuario:
        return jsonify({"status": False, "message": "Token inválido ou expirado"}), 401
    usuario = db.session.get(Usuario, usuario.id, with_for_update=True, populate_existing=True)
    old_record = current_session_record(usuario.id, lock=True) if usuario else None
    if (not _account_can_login(usuario) or not old_record or not old_record.is_active
            or old_record.security_version != usuario.security_version or usuario.must_change_password):
        session.clear()
        return jsonify({"status": False, "message": "Token inválido ou expirado"}), 401
    revoke_record(old_record, "token regenerado")
    payload = _api_login_payload(usuario)
    registrar(
        "seguranca",
        "sessoes",
        f"Token API regenerado para usuario #{usuario.id}",
        usuario_id=usuario.id,
        usuario_nome=usuario.nome,
        organization_id=usuario.organization_id,
    )
    db.session.commit()
    return jsonify(payload)


@auth_bp.route("/2fa", methods=["GET", "POST"])
@rate_limit_route(max_hits=10, window_seconds=300)
def two_factor_challenge():
    area = session.get("_auth_area", "tenant")
    user_id = session.get("2fa_user_id")
    if not user_id or session.get("2fa_expires", 0) < time.time():
        session.clear()
        return redirect(url_for("auth.platform_login_page" if area == "platform" else "auth.login_page"))
    usuario = db.session.get(
        Usuario, user_id, populate_existing=request.method == "POST",
        with_for_update=request.method == "POST", execution_options={"include_all_tenants": True},
    )
    secret = decrypt_secret(usuario.totp_secret_encrypted) if usuario else None
    if not _account_can_login(usuario) or not usuario.totp_enabled or not secret:
        session.clear()
        return redirect(url_for("auth.platform_login_page" if area == "platform" else "auth.login_page"))
    g.organization_id = usuario.organization_id
    g.current_organization = usuario.organization
    if request.method == "POST":
        code = request.form.get("codigo", "").strip().lower()
        if verify_totp(secret, code) or consume_recovery_code(usuario, code):
            registrar("login", "sistema", "Segundo fator validado.", usuario_id=usuario.id, usuario_nome=usuario.nome, organization_id=usuario.organization_id)
            db.session.commit()
            response = _login_user(usuario, area)
            remember_browser_2fa(response, usuario)
            return response
        registrar("falha_login", "sistema", "Segundo fator inválido.", usuario_id=usuario.id, usuario_nome=usuario.nome, organization_id=usuario.organization_id)
        db.session.commit()
        flash("Código inválido.", "error")
    return render_template("pages/two_factor_challenge.html")


@auth_bp.route("/seguranca/2fa", methods=["GET", "POST"])
@rate_limit_route(max_hits=10, window_seconds=300, methods={"POST"})
@page_nivel_required("admin")
def two_factor_setup():
    usuario = db.session.get(
        Usuario, session["usuario_id"], execution_options={"include_all_tenants": True}
    )
    if request.method == "POST":
        secret = decrypt_secret(usuario.totp_secret_encrypted)
        if not secret or not verify_totp(secret, request.form.get("codigo", "")):
            flash("Código TOTP inválido. Confira o horário do dispositivo.", "error")
            return redirect(url_for("auth.two_factor_setup"))
        codes, hashes = generate_recovery_codes()
        usuario.totp_enabled = True
        usuario.recovery_codes_hash = hashes
        registrar("seguranca", "usuarios", "2FA ativado.", usuario_id=usuario.id, usuario_nome=usuario.nome)
        db.session.commit()
        return render_template("pages/two_factor_recovery.html", recovery_codes=codes)
    if usuario.totp_enabled:
        return render_template("pages/two_factor_setup.html", enabled=True)
    secret = new_secret()
    usuario.totp_secret_encrypted = encrypt_secret(secret)
    db.session.commit()
    uri = provisioning_uri(secret, usuario.email)
    return render_template("pages/two_factor_setup.html", enabled=False, secret=secret, qr=qr_data_uri(uri))


@auth_bp.route("/seguranca/2fa/desativar", methods=["POST"])
@rate_limit_route(max_hits=10, window_seconds=300, methods={"POST"})
@page_nivel_required("admin")
def two_factor_disable():
    usuario = db.session.get(
        Usuario, session["usuario_id"], execution_options={"include_all_tenants": True}
    )
    secret = decrypt_secret(usuario.totp_secret_encrypted)
    if not usuario.check_senha(request.form.get("senha", "")) or not secret or not verify_totp(secret, request.form.get("codigo", "")):
        flash("Senha ou código TOTP inválido.", "error")
        return redirect(url_for("auth.two_factor_setup"))
    usuario.totp_enabled = False
    usuario.totp_secret_encrypted = None
    usuario.recovery_codes_hash = None
    registrar("seguranca", "usuarios", "2FA desativado.", usuario_id=usuario.id, usuario_nome=usuario.nome)
    db.session.commit()
    flash("2FA desativado.", "success")
    return redirect(url_for("auth.two_factor_setup"))


@auth_bp.route("/logout", methods=["POST"])
def logout():
    area = session.get("auth_area", "tenant")
    uid, uname = session.get("usuario_id"), session.get("usuario_nome", "—")
    if uid:
        from app.services.user_sessions import current_session_record, revoke_record
        usuario = db.session.get(Usuario, uid, execution_options={"include_all_tenants": True})
        record = current_session_record(uid)
        if record:
            revoke_record(record, "logout")
        registrar("logout", "sistema", f"Logout: {uname}",
                  usuario_id=uid, usuario_nome=uname,
                  organization_id=usuario.organization_id if usuario else None)
        db.session.commit()
    session.clear()
    response = redirect(url_for("auth.platform_login_page" if area == "platform" else "auth.login_page"))
    response.delete_cookie(
        TRUSTED_BROWSER_COOKIE, secure=current_app.config["SESSION_COOKIE_SECURE"],
        httponly=True, samesite=current_app.config["SESSION_COOKIE_SAMESITE"],
    )
    return response


@auth_bp.route("/primeiro-login/senha", methods=["GET", "POST"])
def primeiro_login_senha():
    """Exige a definição de senha própria após credenciais temporárias."""
    user_id = session.get("usuario_id")
    if not user_id:
        return redirect(url_for("auth.login_page"))
    changing_password = request.method == "POST"
    user = db.session.get(
        Usuario, user_id, execution_options={"include_all_tenants": True},
        with_for_update=changing_password, populate_existing=changing_password,
    )
    if not user or not user.ativo or not user.must_change_password:
        return redirect(url_for("platform.index" if session.get("auth_area") == "platform" else "pages.dashboard"))
    if request.method == "POST":
        password = request.form.get("senha", "")
        confirmation = request.form.get("confirmar_senha", "")
        if password != confirmation:
            flash("As senhas não coincidem.", "error")
            return render_template("pages/first_login_password.html")
        errors = validar_senha_forte(password)
        if errors:
            for error in errors:
                flash(error, "error")
            return render_template("pages/first_login_password.html")
        if user.check_senha(password):
            flash("Escolha uma senha diferente da temporária.", "error")
            return render_template("pages/first_login_password.html")
        user.set_senha(password)
        user.must_change_password = False
        user.security_version += 1
        invalidate_reset_tokens(user.id)
        from app.services.user_sessions import revoke_all

        revoked = revoke_all(user.id, "troca obrigatória da senha inicial")
        registrar(
            "seguranca", "usuarios", "Senha temporária substituída no primeiro acesso",
            f"sessoes_revogadas={revoked}", usuario_id=user.id,
            usuario_nome=user.nome, organization_id=user.organization_id,
        )
        db.session.commit()
        session.clear()
        flash("Senha atualizada. Entre novamente com sua nova senha.", "success")
        return redirect(url_for("auth.platform_login_page" if user.organization_id is None else "auth.login_page"))
    return render_template("pages/first_login_password.html")


@auth_bp.route("/seguranca/sessoes")
@page_nivel_required("admin")
def sessions_page():
    from app.models import UserSession
    usuario = db.session.get(
        Usuario, session["usuario_id"], execution_options={"include_all_tenants": True}
    )
    records = UserSession.query.filter_by(user_id=usuario.id).order_by(UserSession.last_seen_at.desc()).limit(100).all()
    current = session.get("session_token")
    from app.services.user_sessions import _hash
    current_hash = _hash(current) if current else None
    return render_template(
        "pages/security_sessions.html",
        active="security_sessions",
        records=records,
        current_hash=current_hash,
    )


@auth_bp.route("/seguranca/sessoes/<int:record_id>/revogar", methods=["POST"])
@page_nivel_required("admin")
def session_revoke(record_id):
    from app.models import UserSession
    from app.services.user_sessions import current_session_record, revoke_record
    record = UserSession.query.filter_by(id=record_id, user_id=session["usuario_id"]).first_or_404()
    current_record = current_session_record(session["usuario_id"])
    revoke_record(record, "revogacao pelo usuario")
    registrar("seguranca", "sessoes", f"Sessão #{record.id} revogada.")
    db.session.commit()
    if current_record and current_record.id == record.id:
        session.clear()
        return redirect(url_for("auth.login_page"))
    flash("Sessao encerrada.", "success")
    return redirect(url_for("auth.sessions_page"))


@auth_bp.route("/seguranca/sessoes/revogar-outras", methods=["POST"])
@page_nivel_required("admin")
def sessions_revoke_others():
    from app.services.user_sessions import current_session_record, revoke_all
    current_record = current_session_record(session["usuario_id"])
    count = revoke_all(
        session["usuario_id"],
        "revogação de outras sessões",
        except_id=current_record.id if current_record else None,
    )
    registrar("seguranca", "sessoes", f"{count} outra(s) sessão(ões) revogada(s).")
    db.session.commit()
    flash(f"{count} outra(s) sessão(ões) encerrada(s).", "success")
    return redirect(url_for("auth.sessions_page"))


@auth_bp.route("/recuperar-senha", methods=["GET", "POST"])
@rate_limit_route(max_hits=5, window_seconds=3600, methods={"POST"})
def recuperar_senha():
    if request.method == "POST":
        email = sanitize_email(request.form.get("email", ""))
        candidates = Usuario.query.execution_options(include_all_tenants=True).filter_by(email=email, ativo=True)
        host_org = getattr(g, "host_organization_id", None)
        if host_org is not None:
            candidates = candidates.filter_by(organization_id=host_org)
        usuario = candidates.first() if validar_email(email) else None
        if usuario:
            g.organization_id = usuario.organization_id
            g.current_organization = usuario.organization
            try:
                retry_after = hit_rate_limit(f"user:{usuario.id}", "password_recovery", max_hits=3, window_seconds=3600)
                if not retry_after:
                    _token, raw_token = criar_token(usuario, _ip())
                    db.session.commit()
                    enviar_link(usuario, raw_token)
            except Exception as exc:
                db.session.rollback()
                current_app.logger.error("Falha na recuperação de senha: %s", type(exc).__name__)
        time.sleep(0.3)
        flash("Se o e-mail estiver cadastrado, enviaremos as instruções de recuperação.", "success")
        return redirect(url_for("auth.login_page"))
    return render_template("pages/password_forgot.html")


@auth_bp.route("/redefinir-senha/<token>", methods=["GET", "POST"])
def redefinir_senha(token):
    reset_token = localizar_token(token, host_organization_id=getattr(g, "host_organization_id", None))
    if not reset_token:
        flash("Link inválido ou expirado. Solicite uma nova recuperação.", "error")
        return redirect(url_for("auth.recuperar_senha"))
    if request.method == "POST":
        senha = request.form.get("senha", "")
        if senha != request.form.get("confirmar_senha", ""):
            flash("As senhas não coincidem.", "error")
            return render_template("pages/password_reset.html", token=token)
        erros = validar_senha_forte(senha)
        if erros:
            for erro in erros:
                flash(erro, "error")
            return render_template("pages/password_reset.html", token=token)
        try:
            consumir_token(reset_token, senha)
        except ValueError:
            db.session.rollback()
            flash("Link inválido ou expirado. Solicite uma nova recuperação.", "error")
            return redirect(url_for("auth.recuperar_senha"))
        db.session.commit()
        session.clear()
        flash("Senha redefinida. Entre com sua nova senha.", "success")
        return redirect(url_for("auth.login_page"))
    return render_template("pages/password_reset.html", token=token)


@auth_bp.route("/primeiro-acesso", methods=["GET"])
def primeiro_acesso_page():
    if Usuario.query.execution_options(include_all_tenants=True).first():
        return redirect(url_for("auth.login_page"))
    return render_template("pages/register.html")


@auth_bp.route("/primeiro-acesso", methods=["POST"])
def primeiro_acesso_post():
    """
    M02: usa lock de processo para evitar race condition.
    Se duas requisições chegarem simultaneamente, apenas uma cria o admin.
    """
    lock = getattr(current_app, "_primeiro_acesso_lock", None)

    def _processar():
        # O primeiro acesso cria o administrador da plataforma, nunca um
        # usuário de tenant. Ignora qualquer contexto de subdomínio herdado.
        g.organization_id = None
        g.current_organization = None

        # Verifica dentro do lock
        if Usuario.query.execution_options(include_all_tenants=True).first():
            return redirect(url_for("auth.login_page"))

        data = request.form
        for campo in ("nome", "email", "senha", "confirmar_senha"):
            if not data.get(campo):
                flash(f"Campo obrigatório: {campo.replace('_', ' ')}.", "error")
                return render_template("pages/register.html",
                    nome=data.get("nome"), email=data.get("email"))

        if data["senha"] != data["confirmar_senha"]:
            flash("As senhas não coincidem.", "error")
            return render_template("pages/register.html",
                nome=data.get("nome"), email=data.get("email"))

        # ── V-01 FIX: aplica política de senha forte ──────────────────────
        erros = validar_senha_forte(data["senha"])
        if erros:
            for erro in erros:
                flash(erro, "error")
            return render_template("pages/register.html")
        # ─────────────────────────────────────────────────────────────────

        email = sanitize_email(data.get("email", ""))
        if not validar_email(email):
            flash("E-mail inválido.", "error")
            return render_template("pages/register.html")
        nome_admin = sanitize_text(data.get("nome", ""), max_length=120)
        if not nome_admin or len(nome_admin) < 2:
            flash("Nome deve ter pelo menos 2 caracteres.", "error")
            return render_template("pages/register.html")
        admin = Usuario(
            nome=nome_admin, email=email, nivel="admin",
            organization_id=null(), onboarding_completed=True,
            is_platform_admin=True,
        )
        admin.set_senha(data["senha"])
        db.session.add(admin)

        registrar("criacao", "sistema",
                  f"Primeiro acesso — admin criado: {nome_admin}",
                  usuario_nome=nome_admin, organization_id=None)
        db.session.commit()
        flash("Conta criada! Faça login.", "success")
        return redirect(url_for("auth.platform_login_page"))

    if lock:
        with lock:
            return _processar()
    return _processar()


@auth_bp.route("/register", methods=["GET", "POST"])
@rate_limit_route(max_hits=5, window_seconds=3600, methods={"POST"})
def register_page():
    if not Usuario.query.execution_options(include_all_tenants=True).first():
        return redirect(url_for("auth.primeiro_acesso_page"))
    if request.method == "POST":
        from app.services.tenant_provisioning import TenantProvisioningError, provision_tenant

        if request.form.get("owner_password", "") != request.form.get("confirm_owner_password", ""):
            flash("As senhas não coincidem.", "error")
            return render_template("pages/company_register.html", form=request.form)

        try:
            organization, _owner = provision_tenant(
                name=request.form.get("name", ""),
                slug=request.form.get("slug", ""),
                owner_name=request.form.get("owner_name", ""),
                owner_email=request.form.get("owner_email", ""),
                owner_password=request.form.get("owner_password", ""),
                custom_domain=request.form.get("custom_domain", ""),
                provision_dns=False,
            )
            db.session.commit()
        except TenantProvisioningError as exc:
            db.session.rollback()
            flash(str(exc), "error")
            return render_template("pages/company_register.html", form=request.form)
        flash(f"Empresa criada. Acesse {organization.subdomain} pelo login da empresa.", "success")
        return redirect(url_for("auth.login_page"))
    return render_template("pages/company_register.html")
