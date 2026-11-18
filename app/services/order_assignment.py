"""Atribuição em lote de ordens abertas a um usuário técnico ativo."""
from sqlalchemy import and_, or_

from app.extensions import db
from app.models import OrdemServico, Usuario

_MAX_BATCH_SIZE = 100
_ASSIGNABLE_LEVELS = ("admin", "operacional")
_CLOSED_STATUSES = ("entregue", "cancelado")


def _normalize_order_ids(values):
    if not values or len(values) > _MAX_BATCH_SIZE:
        raise ValueError("Selecione entre 1 e 100 ordens abertas.")
    result = []
    for value in values:
        if isinstance(value, bool):
            raise ValueError("Identificador de OS inválido.")
        try:
            order_id = int(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Identificador de OS inválido.") from exc
        if str(value).strip() != str(order_id) or order_id <= 0:
            raise ValueError("Identificador de OS inválido.")
        result.append(order_id)
    if len(set(result)) != len(result):
        raise ValueError("A lista contém ordens duplicadas.")
    return result


def assign_open_orders(organization_id, order_ids, technician_id):
    """Atribui atomicamente até 100 OS abertas da empresa a um usuário ativo."""
    ids = _normalize_order_ids(order_ids)
    if isinstance(technician_id, bool):
        raise ValueError("Técnico inválido.")
    raw_technician_id = technician_id
    try:
        technician_id = int(technician_id)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Técnico inválido.") from exc
    if str(raw_technician_id).strip() != str(technician_id) or technician_id <= 0:
        raise ValueError("Técnico inválido.")

    technician = (
        Usuario.query.filter_by(
            id=technician_id, organization_id=organization_id, ativo=True, is_technician=True,
        )
        .filter(Usuario.nivel.in_(_ASSIGNABLE_LEVELS))
        .with_for_update()
        .first()
    )
    if not technician:
        raise LookupError("Técnico não encontrado nesta empresa.")

    orders = (
        OrdemServico.query.filter(
            OrdemServico.id.in_(ids),
            OrdemServico.organization_id == organization_id,
            OrdemServico.deletado_em.is_(None),
            OrdemServico.baixada_em.is_(None),
            ~OrdemServico.status.in_(_CLOSED_STATUSES),
        )
        .order_by(OrdemServico.id)
        .with_for_update()
        .all()
    )
    if len(orders) != len(ids):
        raise LookupError("Uma ou mais ordens não estão abertas nesta empresa.")
    for order in orders:
        order.tecnico_nome = technician.nome
        order.tecnico_id = technician.id
    db.session.flush()
    return orders, technician


def _specialty_keys(technician):
    specialties = technician.technician_specialties or []
    return {item.strip().casefold() for item in specialties if isinstance(item, str) and item.strip()}


def auto_assign_open_orders(organization_id, order_ids):
    """Distribute selected open orders by specialty then lowest load within capacity."""
    ids = _normalize_order_ids(order_ids)
    orders = (
        OrdemServico.query.filter(
            OrdemServico.id.in_(ids),
            OrdemServico.organization_id == organization_id,
            OrdemServico.deletado_em.is_(None),
            OrdemServico.baixada_em.is_(None),
            ~OrdemServico.status.in_(_CLOSED_STATUSES),
        )
        .order_by(OrdemServico.data_prev.is_(None), OrdemServico.data_prev, OrdemServico.id)
        .with_for_update()
        .all()
    )
    if len(orders) != len(ids):
        raise LookupError("Uma ou mais ordens não estão abertas nesta empresa.")

    technicians = (
        Usuario.query.filter_by(organization_id=organization_id, ativo=True, is_technician=True)
        .filter(Usuario.nivel.in_(_ASSIGNABLE_LEVELS))
        .order_by(Usuario.id)
        .with_for_update()
        .all()
    )
    if not technicians:
        raise ValueError("Cadastre e ative ao menos um técnico antes da distribuição automática.")

    technician_ids = {item.id for item in technicians}
    name_counts = {}
    for technician in technicians:
        name_counts[technician.nome] = name_counts.get(technician.nome, 0) + 1
    unique_names = {name for name, count in name_counts.items() if count == 1}
    name_to_id = {item.nome: item.id for item in technicians if item.nome in unique_names}
    workload = {item.id: 0 for item in technicians}
    assigned = OrdemServico.query.filter(
        OrdemServico.organization_id == organization_id,
        OrdemServico.deletado_em.is_(None),
        OrdemServico.baixada_em.is_(None),
        ~OrdemServico.status.in_(_CLOSED_STATUSES),
        or_(
            OrdemServico.tecnico_id.in_(technician_ids),
            and_(OrdemServico.tecnico_id.is_(None), OrdemServico.tecnico_nome.in_(unique_names)),
        ),
    ).all()
    for order in assigned:
        assigned_technician_id = order.tecnico_id or name_to_id.get(order.tecnico_nome)
        workload[assigned_technician_id] += 1
    for order in orders:
        assigned_technician_id = order.tecnico_id or name_to_id.get(order.tecnico_nome)
        if assigned_technician_id in workload:
            workload[assigned_technician_id] = max(0, workload[assigned_technician_id] - 1)

    plan = []
    for order in orders:
        specialty = (order.tipo_aparelho or "").strip().casefold()
        matching_specialists = []
        generalists = []
        for technician in technicians:
            skills = _specialty_keys(technician)
            if workload[technician.id] >= technician.max_open_orders:
                continue
            if skills and specialty in skills:
                matching_specialists.append(technician)
            elif not skills:
                generalists.append(technician)
        eligible = matching_specialists or generalists
        if not eligible:
            category = order.tipo_aparelho or "tipo não informado"
            raise ValueError(f"Não há técnico com capacidade e especialidade para a OS #{order.id} ({category}).")
        technician = min(eligible, key=lambda item: (workload[item.id], item.id))
        plan.append((order, technician))
        workload[technician.id] += 1

    for order, technician in plan:
        order.tecnico_id = technician.id
        order.tecnico_nome = technician.nome
    db.session.flush()
    return plan
