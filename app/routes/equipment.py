"""Telas do cadastro de equipamentos e lembretes locais de manutenção."""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import Cliente, Equipamento, OrdemServico, registrar
from app.services.billing import assert_write_allowed
from app.services.equipment import complete_maintenance, link_order, maintenance_due, positive_integer, save_equipment
from app.utils.permissions import permission_required
from app.utils.sanitizers import sanitize_search_query

equipment_bp = Blueprint("equipment", __name__)


def _equipment(id):
    return Equipamento.query.filter_by(id=id, organization_id=g.organization_id).first_or_404()


def _form(equipment=None, data=None, error=None):
    customers = Cliente.query.filter_by(organization_id=g.organization_id, ativo=True).order_by(Cliente.nome).all()
    return render_template("pages/equipment_form.html", equipment=equipment, customers=customers,
        data=data or {}, error=error, active="equipamentos")


@equipment_bp.route("/equipamentos")
@permission_required("clientes.view", api=False)
def index():
    query = Equipamento.query.options(joinedload(Equipamento.cliente)).filter_by(organization_id=g.organization_id)
    search = sanitize_search_query(request.args.get("q", ""), max_length=100)
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.filter(db.or_(Equipamento.numero_serie.ilike(f"%{escaped}%"),
            Equipamento.modelo.ilike(f"%{escaped}%"), Equipamento.tipo_aparelho.ilike(f"%{escaped}%")))
    if request.args.get("cliente_id"):
        try:
            query = query.filter(Equipamento.cliente_id == positive_integer(request.args["cliente_id"]))
        except ValueError:
            return "Cliente inválido.", 400
    page = max(1, request.args.get("page", 1, type=int) or 1)
    equipment = query.order_by(Equipamento.id.desc()).paginate(page=page, per_page=30, error_out=False)
    due = maintenance_due(g.organization_id)
    return render_template("pages/equipment.html", equipment=equipment, search=search,
        due_count=due.count(), due=due.limit(20).all(), active="equipamentos")


@equipment_bp.route("/equipamentos/novo", methods=["GET", "POST"])
@permission_required("clientes.manage", api=False)
def create():
    if request.method == "POST":
        try:
            assert_write_allowed(g.organization_id)
            equipment = save_equipment(g.organization_id, request.form)
        except (ValueError, PermissionError) as exc:
            db.session.rollback()
            return _form(data=request.form, error=str(exc)), 400
        db.session.commit()
        return redirect(url_for("equipment.detail", id=equipment.id))
    return _form(data=request.args)


@equipment_bp.route("/equipamentos/<int:id>")
@permission_required("clientes.view", api=False)
def detail(id):
    equipment = _equipment(id)
    orders = OrdemServico.query.filter_by(organization_id=g.organization_id,
        equipamento_id=equipment.id, cliente_id=equipment.cliente_id).filter(
        OrdemServico.deletado_em.is_(None)).order_by(OrdemServico.data_entrada.desc()).all()
    return render_template("pages/equipment_detail.html", equipment=equipment, orders=orders, active="equipamentos")


@equipment_bp.route("/equipamentos/<int:id>/editar", methods=["GET", "POST"])
@permission_required("clientes.manage", api=False)
def edit(id):
    equipment = _equipment(id)
    if request.method == "POST":
        try:
            assert_write_allowed(g.organization_id)
            save_equipment(g.organization_id, request.form, equipment)
        except (ValueError, PermissionError) as exc:
            db.session.rollback()
            return _form(equipment, request.form, str(exc)), 400
        db.session.commit()
        return redirect(url_for("equipment.detail", id=id))
    return _form(equipment)


@equipment_bp.route("/equipamentos/<int:id>/<action>", methods=["POST"])
@permission_required("clientes.manage", api=False)
def action(id, action):
    equipment = _equipment(id)
    try:
        assert_write_allowed(g.organization_id)
        if action == "manutencao":
            complete_maintenance(equipment)
        elif action == "ativar" or action == "desativar":
            equipment.ativo = action == "ativar"
            registrar("edicao", "equipamentos", f"Equipamento id={equipment.id} ativo={equipment.ativo}",
                organization_id=g.organization_id)
        else:
            return "Ação inválida.", 400
    except (ValueError, PermissionError) as exc:
        db.session.rollback()
        flash(str(exc), "error")
        return redirect(url_for("equipment.detail", id=id))
    db.session.commit()
    return redirect(url_for("equipment.detail", id=id))


@equipment_bp.route("/equipamentos/<int:id>/vincular-os", methods=["POST"])
@permission_required("clientes.manage", api=False)
@permission_required("os.manage", api=False)
def attach(id):
    equipment = _equipment(id)
    try:
        assert_write_allowed(g.organization_id)
        link_order(equipment, request.form.get("os_id"))
    except (ValueError, PermissionError) as exc:
        db.session.rollback()
        flash(str(exc), "error")
        return redirect(url_for("equipment.detail", id=id))
    db.session.commit()
    return redirect(url_for("equipment.detail", id=id))


@equipment_bp.route("/equipamentos/<int:id>/nova-os")
@permission_required("os.manage", api=False)
@permission_required("clientes.view", api=False)
def new_order(id):
    from app.routes.pages import _os_form_context

    equipment = _equipment(id)
    if not equipment.ativo or not equipment.cliente.ativo:
        return "Equipamento ou cliente inativo.", 400
    data = {field: getattr(equipment, field) for field in ("cliente_id", "tipo_aparelho", "marca", "modelo", "numero_serie")}
    data["equipamento_id"] = equipment.id
    return render_template("pages/os_form.html", **_os_form_context(form_data=data))
