"""Fluxo de configuração com progresso e rascunhos isolados por empresa."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.extensions import db
from app.models import Configuracao
from app.utils.auth import nivel_required, validar_senha_forte

onboarding_bp = Blueprint("onboarding", __name__, url_prefix="/onboarding")

ONBOARDING_STEPS = [
    "empresa_cadastro", "dados_comerciais", "assistencia_config",
    "funcionarios_cadastro", "servicos_config", "financeira_config",
    "estoque_cadastro", "site_personalizacao", "dominio_config", "primeira_os",
]
_STEP_FIELDS = {
    "empresa_cadastro": {"nome_empresa", "cnpj", "telefone", "email", "owner_name", "owner_email"},
    "dados_comerciais": {"nome_fantasia", "endereco", "cidade", "uf", "cep", "horario_atendimento"},
    "assistencia_config": {"assistencia_nome", "assistencia_tipo", "areas_atuacao", "horario_funcionamento"},
}


def _get_config(organization_id: int = None) -> Configuracao:
    return Configuracao.get(organization_id or g.organization_id)


def _is_onboarding_complete(org_id: int) -> bool:
    return bool(_get_config(org_id).onboarding_completed)


def _render_step(cfg, step_name, current_data=None):
    number = ONBOARDING_STEPS.index(step_name) + 1
    return render_template(
        "pages/onboarding.html", active="onboarding", step=number,
        total_steps=len(ONBOARDING_STEPS), step_name=step_name,
        step_names=ONBOARDING_STEPS, onboarding_completed=False,
        current_step_data=current_data if current_data is not None else (cfg.onboarding_data or {}).get(step_name, {}),
    )


@onboarding_bp.route("/")
@nivel_required("admin", "operacional")
def index():
    cfg = _get_config()
    if cfg.onboarding_completed:
        return redirect(url_for("pages.dashboard"))
    return _render_step(cfg, ONBOARDING_STEPS[max(1, min(cfg.onboarding_step, len(ONBOARDING_STEPS))) - 1])


@onboarding_bp.route(
    "/<any(empresa_cadastro,dados_comerciais,assistencia_config,funcionarios_cadastro,"
    "servicos_config,financeira_config,estoque_cadastro,site_personalizacao,"
    "dominio_config,primeira_os):step_name>", methods=["GET", "POST"],
)
@nivel_required("admin", "operacional")
def step(step_name):
    cfg = _get_config()
    if cfg.onboarding_completed:
        return redirect(url_for("pages.dashboard"))
    number = ONBOARDING_STEPS.index(step_name) + 1
    if number > cfg.onboarding_step:
        if request.method == "POST":
            abort(400)
        return redirect(url_for(".index"))
    if request.method == "POST":
        if step_name == "empresa_cadastro":
            errors = validar_senha_forte(request.form.get("owner_password", ""))
            if errors:
                for error in errors:
                    flash(error, "error")
                return _render_step(cfg, step_name, request.form)
        data = dict(cfg.onboarding_data or {})
        data[step_name] = {
            key: (request.form.getlist(key) if len(request.form.getlist(key)) > 1 else request.form[key])
            for key in _STEP_FIELDS.get(step_name, set()) if key in request.form
        }
        cfg.onboarding_data = data
        cfg.onboarding_step = max(cfg.onboarding_step, number + 1)
        cfg.onboarding_completed = number == len(ONBOARDING_STEPS)
        db.session.commit()
        if cfg.onboarding_completed:
            return redirect(url_for("pages.dashboard"))
        return redirect(url_for(".step", step_name=ONBOARDING_STEPS[cfg.onboarding_step - 1]))
    return _render_step(cfg, step_name)


@onboarding_bp.route("/pular/<step_name>", methods=["POST"])
@nivel_required("admin", "operacional")
def pular(step_name):
    cfg = _get_config()
    if cfg.onboarding_completed:
        return redirect(url_for("pages.dashboard"))
    if step_name not in ONBOARDING_STEPS:
        abort(404)
    number = ONBOARDING_STEPS.index(step_name) + 1
    if number != cfg.onboarding_step:
        abort(400)
    cfg.onboarding_step = number + 1
    cfg.onboarding_completed = number == len(ONBOARDING_STEPS)
    db.session.commit()
    return redirect(url_for("pages.dashboard" if cfg.onboarding_completed else ".index"))


@onboarding_bp.route("/concluir", methods=["POST"])
@nivel_required("admin", "operacional")
def concluir():
    cfg = _get_config()
    cfg.onboarding_completed = True
    cfg.onboarding_step = len(ONBOARDING_STEPS) + 1
    db.session.commit()
    return redirect(url_for("pages.dashboard"))


@onboarding_bp.route("/reset", methods=["POST"])
@nivel_required("admin", "operacional")
def reset():
    cfg = _get_config()
    cfg.onboarding_step = 1
    cfg.onboarding_completed = False
    cfg.onboarding_data = {}
    db.session.commit()
    return redirect(url_for(".index"))
