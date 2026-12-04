"""routes/usuarios.py — CRUD de usuários.

Segurança:
  - Sanitização de todos os inputs
  - Validação de e-mail (RFC robusta)
  - Política de senha forte (validar_senha_forte)
  - Mass Assignment: whitelist explícita
  - Impede remoção do próprio usuário
"""
from flask import Blueprint, current_app, flash, g, jsonify, redirect, render_template, request, session, url_for
from sqlalchemy.exc import IntegrityError

from app.admin.security import temporary_password
from app.extensions import db
from app.models import Organization, Usuario, registrar
from app.models.usuario import PERFIS
from app.services.billing import assert_limit, assert_write_allowed
from app.services.password_reset import invalidate_reset_tokens
from app.services.technician_profiles import normalize_technician_profile
from app.services.user_credentials import send_initial_credentials
from app.services.user_invites import claim_invite, create_invite, find_valid_invite, revoke_issuer_invites
from app.services.user_sessions import revoke_all
from app.utils.auth import api_login_required, nivel_required, page_nivel_required, validar_senha_forte
from app.utils.permissions import KNOWN_PERMISSIONS
from app.utils.public_links import public_token_url
from app.utils.rate_limit import hit_rate_limit, rate_limit_route
from app.utils.request_data import get_request_data
from app.utils.sanitizers import sanitize_email, sanitize_text
from app.utils.validators import validar_email

usuarios_bp = Blueprint("usuarios", __name__)


def _organization_id():
    if getattr(g, "organization_id", None):
        return g.organization_id
    # O guard global sempre popula g.current_user para sessões válidas; sem ele,
    # -1 mantém a consulta fechada em vez de confiar apenas no cookie.
    usuario = getattr(g, "current_user", None)
    return usuario.organization_id if usuario else -1


def _permission_list(value):
    if value is None:
        return None
    if not isinstance(value, list):
        raise ValueError("Permissões devem ser enviadas como lista.")
    values = sorted(set(value))
    invalid = [item for item in values if item not in KNOWN_PERMISSIONS]
    if invalid:
        raise ValueError("Permissões inválidas: " + ", ".join(invalid))
    return values


@usuarios_bp.route("/usuarios")
@page_nivel_required("admin")
def usuarios_page():
    lista = Usuario.query.filter_by(organization_id=_organization_id()).order_by(Usuario.nome).all()
    return render_template("pages/usuarios.html", active="usuarios",
                           usuarios=lista, perfis=PERFIS,
                           permissoes=sorted(KNOWN_PERMISSIONS))


@usuarios_bp.route("/api/permissoes", methods=["GET"])
@usuarios_bp.route("/api/v1/permissoes", methods=["GET"])
@nivel_required("admin")
def listar_permissoes():
    return jsonify(sorted(KNOWN_PERMISSIONS))


@usuarios_bp.route("/api/usuarios", methods=["GET"])
@usuarios_bp.route("/api/v1/usuarios", methods=["GET"])
@nivel_required("admin")
def listar():
    return jsonify([u.to_dict() for u in Usuario.query.filter_by(organization_id=_organization_id()).all()])


@usuarios_bp.route("/api/usuarios/<int:id>", methods=["GET"])
@usuarios_bp.route("/api/v1/usuarios/<int:id>", methods=["GET"])
@nivel_required("admin")
def obter(id):
    return jsonify(Usuario.query.filter_by(id=id, organization_id=_organization_id()).first_or_404().to_dict())


@usuarios_bp.route("/api/usuarios", methods=["POST"])
@usuarios_bp.route("/api/v1/usuarios", methods=["POST"])
@nivel_required("admin")
@rate_limit_route(max_hits=20, window_seconds=3600, methods={"POST"})
def criar():
    data, _ = get_request_data()
    organization_id = _organization_id()
    try:
        assert_write_allowed(organization_id)
        assert_limit(organization_id, "max_users", Usuario.query.filter_by(organization_id=organization_id).count())
    except PermissionError as exc:
        return jsonify({"success": False, "erro": str(exc)}), 403

    # Campos obrigatórios
    for c in ("nome", "email", "nivel"):
        if not data.get(c):
            return jsonify({"success": False, "erro": f"{c} é obrigatório"}), 400

    # Sanitização
    nome  = sanitize_text(data["nome"], max_length=120)
    email = sanitize_email(data["email"])
    nivel = sanitize_text(data.get("nivel", ""), max_length=20)

    if len(nome) < 2:
        return jsonify({"success": False, "erro": "Nome deve ter pelo menos 2 caracteres"}), 400

    if not validar_email(email):
        return jsonify({"success": False, "erro": "E-mail inválido"}), 400

    if nivel not in PERFIS:
        return jsonify({"success": False,
                        "erro": f"Perfil inválido. Válidos: {', '.join(PERFIS)}"}), 400

    # Unicidade do e-mail
    if Usuario.query.filter_by(email=email).first():
        return jsonify({
            "success": False,
            "erro": "Não foi possível cadastrar esta conta com os dados informados.",
        }), 409

    # Se o responsável não informar senha, gere uma temporária e envie por e-mail.
    senha_informada = bool(data.get("senha"))
    senha = data.get("senha") or temporary_password()
    erros_senha = validar_senha_forte(senha)
    if erros_senha:
        return jsonify({"success": False, "erro": erros_senha[0], "errors": erros_senha}), 400

    u = Usuario(nome=nome, email=email, nivel=nivel, organization_id=organization_id)
    try:
        u.permissoes_extra = _permission_list(data.get("permissoes_extra"))
        u.permissoes_negadas = _permission_list(data.get("permissoes_negadas"))
        technician_profile = normalize_technician_profile(
            data.get("is_technician", False), data.get("technician_specialties", []),
            data.get("max_open_orders", 5), nivel,
        )
    except ValueError as exc:
        return jsonify({"success": False, "erro": str(exc)}), 400
    for field, value in technician_profile.items():
        setattr(u, field, value)
    u.set_senha(senha)
    u.must_change_password = not senha_informada
    db.session.add(u)
    registrar("criacao", "usuarios", f"Usuário criado: {nome}")
    db.session.commit()
    organization = db.session.get(Organization, organization_id)
    delivery = send_initial_credentials(u, organization.nome if organization else "sua assistência", senha)
    return jsonify({
        **u.to_dict(),
        "mensagem": "Usuário criado. As credenciais iniciais foram enviadas por e-mail.",
        "delivery": delivery,
    }), 201


@usuarios_bp.route("/api/usuarios/convites", methods=["POST"])
@nivel_required("admin")
@rate_limit_route(max_hits=20, window_seconds=3600, methods={"POST"})
def criar_convite():
    data, _ = get_request_data()
    email = sanitize_email(data.get("email", ""))
    role = sanitize_text(data.get("nivel", ""), max_length=20)
    if not validar_email(email) or role not in PERFIS:
        return jsonify({"erro": "E-mail ou perfil inválido"}), 400
    if Usuario.query.execution_options(include_all_tenants=True).filter_by(email=email).first():
        return jsonify({
            "erro": "Não foi possível criar o convite com os dados informados.",
        }), 409
    organization_id = _organization_id()
    try:
        assert_write_allowed(organization_id)
        assert_limit(organization_id, "max_users", Usuario.query.filter_by(organization_id=organization_id).count())
    except PermissionError as exc:
        return jsonify({"erro": str(exc)}), 403
    issuer = Usuario.query.filter_by(
        id=session["usuario_id"], organization_id=organization_id, ativo=True, nivel="admin",
    ).with_for_update().populate_existing().first()
    if issuer is None:
        return jsonify({"erro": "Acesso negado"}), 403
    invite, raw_token = create_invite(organization_id, email, role, issuer.id)
    try:
        link = public_token_url("usuarios.aceitar_convite", raw_token, organization_id)
    except ValueError:
        db.session.rollback()
        return jsonify({"erro": "Não foi possível gerar o link de convite."}), 503
    db.session.flush()
    invite_id = invite.id
    registrar("convite", "usuarios", f"Convite #{invite_id} criado", f"perfil={role}")
    db.session.commit()
    from app.utils.email_delivery import send_email

    try:
        delivery = send_email(
            email, "Convite para acessar o Zokyo",
            f"Você foi convidado para acessar o sistema. O link expira em 48 horas e pode ser usado uma vez.\n\n{link}",
        )
    except Exception as exc:
        current_app.logger.warning("Falha no envio de convite: %s", type(exc).__name__)
        delivery = {"sucesso": False, "modo": "fallback", "erro": "Falha temporária de e-mail"}
    return jsonify({"id": invite_id, "link": link, "delivery": delivery}), 201


@usuarios_bp.route("/convite/<token>", methods=["GET", "POST"])
def aceitar_convite(token):
    invite = find_valid_invite(token)
    host_org = getattr(g, "host_organization_id", None)
    if not invite or (host_org is not None and host_org != invite.organization_id):
        return render_template("pages/invite_accept.html", invalid=True), 410
    organization = db.session.execute(
        db.select(Organization).where(
            Organization.id == invite.organization_id, Organization.ativo.is_(True),
        ).execution_options(include_all_tenants=True)
    ).scalar_one_or_none()
    if organization is None:
        return render_template("pages/invite_accept.html", invalid=True), 410
    if request.method == "POST":
        nome = sanitize_text(request.form.get("nome", ""), max_length=120)
        password = request.form.get("senha", "")
        errors = validar_senha_forte(password)
        if len(nome) < 2 or errors:
            for error in errors or ["Nome deve ter pelo menos 2 caracteres."]:
                flash(error, "error")
            return render_template("pages/invite_accept.html", invite=invite, organization=organization)
        if Usuario.query.execution_options(include_all_tenants=True).filter_by(email=invite.email).first():
            return render_template("pages/invite_accept.html", invalid=True), 409
        user = Usuario(
            organization_id=invite.organization_id, nome=nome, email=invite.email,
            nivel=invite.role, ativo=True, onboarding_completed=False,
        )
        user.set_senha(password)
        if not claim_invite(invite):
            db.session.rollback()
            return render_template("pages/invite_accept.html", invalid=True), 410
        email = invite.email
        db.session.add(user)
        try:
            db.session.flush()
        except IntegrityError:
            db.session.rollback()
            if Usuario.query.execution_options(include_all_tenants=True).filter_by(email=email).first():
                return render_template("pages/invite_accept.html", invalid=True), 409
            raise
        registrar(
            "convite",
            "usuarios",
            f"Convite #{invite.id} aceito por usuario #{user.id}",
            f"perfil={invite.role}",
            usuario_id=user.id,
            usuario_nome=user.nome,
            organization_id=invite.organization_id,
        )
        db.session.commit()
        flash("Conta criada. Entre com sua senha.", "success")
        return redirect(url_for("auth.login_page"))
    return render_template("pages/invite_accept.html", invite=invite, organization=organization)


@usuarios_bp.route("/api/usuarios/<int:id>", methods=["PUT"])
@usuarios_bp.route("/api/v1/usuarios/<int:id>", methods=["PUT"])
@nivel_required("admin")
def atualizar(id):
    u = Usuario.query.filter_by(
        id=id, organization_id=_organization_id(),
    ).with_for_update().populate_existing().first_or_404()
    was_active_admin = u.ativo and u.nivel == "admin"
    was_active = u.ativo
    previous_role = u.nivel
    previous_email = u.email
    data, _ = get_request_data()

    if "nome" in data:
        nome = sanitize_text(data["nome"], max_length=120)
        if len(nome) < 2:
            return jsonify({"success": False, "erro": "Nome deve ter pelo menos 2 caracteres"}), 400
        u.nome = nome

    if "email" in data:
        email = sanitize_email(data["email"])
        if not validar_email(email):
            return jsonify({"success": False, "erro": "E-mail inválido"}), 400
        # Verifica duplicidade (exceto o próprio usuário)
        existente = Usuario.query.filter_by(email=email).first()
        if existente and existente.id != u.id:
            return jsonify({"success": False, "erro": "E-mail já em uso"}), 409
        u.email = email

    if "nivel" in data:
        nivel = sanitize_text(data["nivel"], max_length=20)
        if nivel not in PERFIS:
            return jsonify({"success": False,
                            "erro": f"Perfil inválido. Válidos: {', '.join(PERFIS)}"}), 400
        u.nivel = nivel

    if "ativo" in data:
        val = data["ativo"]
        u.ativo = val if isinstance(val, bool) else str(val).lower() not in ("0", "false")

    if data.get("senha"):
        erros_senha = validar_senha_forte(data["senha"])
        if erros_senha:
            return jsonify({"success": False,
                            "erro": erros_senha[0], "errors": erros_senha}), 400
        u.set_senha(data["senha"])
        u.must_change_password = True

    try:
        if "permissoes_extra" in data:
            u.permissoes_extra = _permission_list(data["permissoes_extra"])
        if "permissoes_negadas" in data:
            u.permissoes_negadas = _permission_list(data["permissoes_negadas"])
        profile_fields = {"is_technician", "technician_specialties", "max_open_orders"}
        if profile_fields.intersection(data) or ("nivel" in data and u.is_technician):
            technician_profile = normalize_technician_profile(
                data.get("is_technician", u.is_technician),
                data.get("technician_specialties", u.technician_specialties or []),
                data.get("max_open_orders", u.max_open_orders),
                u.nivel,
            )
            for field, value in technician_profile.items():
                setattr(u, field, value)
    except ValueError as exc:
        return jsonify({"success": False, "erro": str(exc)}), 400

    if was_active_admin and (not u.ativo or u.nivel != "admin"):
        revoke_issuer_invites(u.organization_id, u.id)
    credentials_changed = u.email != previous_email or bool(data.get("senha"))
    access_changed = (was_active and not u.ativo) or u.nivel != previous_role
    if access_changed or credentials_changed:
        u.security_version += 1
        reason = "conta desativada" if not u.ativo else "dados de acesso alterados"
        revoke_all(u.id, reason)
    if not u.ativo or credentials_changed:
        invalidate_reset_tokens(u.id)
    registrar("edicao", "usuarios", f"Usuário #{u.id} editado")
    db.session.commit()
    return jsonify(u.to_dict())


@usuarios_bp.route("/api/usuarios/<int:id>/revogar-sessoes", methods=["POST"])
@nivel_required("admin")
def revogar_sessoes(id):
    u = Usuario.query.filter_by(
        id=id, organization_id=_organization_id(),
    ).with_for_update().populate_existing().first_or_404()
    revoke_all(u.id, "revogacao administrativa")
    u.security_version += 1
    registrar("seguranca", "usuarios", f"Sessões do usuário #{u.id} revogadas")
    db.session.commit()
    if u.id == session["usuario_id"]:
        session.clear()
    return jsonify({"success": True, "mensagem": "Todas as sessoes foram encerradas"})


@usuarios_bp.route("/api/usuarios/<int:id>", methods=["DELETE"])
@usuarios_bp.route("/api/v1/usuarios/<int:id>", methods=["DELETE"])
@nivel_required("admin")
def deletar(id):
    u = Usuario.query.filter_by(id=id, organization_id=_organization_id()).first_or_404()
    if u.id == session["usuario_id"]:
        return jsonify({"success": False,
                        "erro": "Não é possível remover seu próprio usuário"}), 400
    registrar("exclusao", "usuarios", f"Usuário #{u.id} removido")
    db.session.delete(u)
    db.session.commit()
    return jsonify({"success": True, "mensagem": "Usuário removido"})


@usuarios_bp.route("/api/usuarios/alterar-senha", methods=["POST"])
@usuarios_bp.route("/api/v1/usuarios/alterar-senha", methods=["POST"])
@api_login_required
def alterar_senha():
    data, _ = get_request_data()
    senha_atual = data.get("senha_atual", "")
    nova_senha = data.get("nova_senha", "")
    if not isinstance(senha_atual, str) or not isinstance(nova_senha, str):
        return jsonify({"success": False, "erro": "As senhas devem ser textos."}), 400
    user_id = session["usuario_id"]
    retry_after = hit_rate_limit(f"user:{user_id}", "password_change", max_hits=8, window_seconds=300)
    if retry_after:
        return jsonify({"success": False, "erro": "Aguarde antes de tentar novamente."}), 429, {
            "Retry-After": str(retry_after),
        }
    u = db.session.get(Usuario, user_id, with_for_update=True, populate_existing=True)
    if not u or not u.ativo:
        return jsonify({"success": False, "erro": "Acesso negado"}), 403

    if not u.check_senha(senha_atual):
        return jsonify({"success": False, "erro": "Senha atual incorreta"}), 401

    erros_senha = validar_senha_forte(nova_senha)
    if erros_senha:
        return jsonify({"success": False,
                        "erro": erros_senha[0], "errors": erros_senha}), 400

    # Garante que a nova senha é diferente da atual
    if u.check_senha(nova_senha):
        return jsonify({"success": False,
                        "erro": "A nova senha deve ser diferente da senha atual"}), 400

    u.set_senha(nova_senha)
    u.must_change_password = False
    u.security_version += 1
    invalidate_reset_tokens(u.id)
    revoke_all(u.id, "troca de senha")
    registrar("senha", "usuarios", f"Senha alterada pelo usuario #{u.id}")
    db.session.commit()
    session.clear()
    return jsonify({"success": True, "mensagem": "Senha alterada; entre novamente"})


@usuarios_bp.route("/api/v1/conta", methods=["GET"])
@api_login_required
def conta_v1():
    usuario = db.session.get(Usuario, session["usuario_id"])
    if not usuario:
        return jsonify({"erro": "Usuário não encontrado"}), 404
    return jsonify(usuario.to_dict())
