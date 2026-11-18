"""Validation of technician eligibility, equipment specialties and open-order capacity."""
from app.utils.sanitizers import sanitize_text

_TECHNICIAN_LEVELS = {"admin", "operacional"}
_MAX_SPECIALTIES = 20
_MAX_OPEN_ORDERS = 100


def _capacity(value):
    if isinstance(value, bool):
        raise ValueError("A capacidade deve ser um inteiro entre 1 e 100.")
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("A capacidade deve ser um inteiro entre 1 e 100.") from exc
    if str(value).strip() != str(parsed) or not 1 <= parsed <= _MAX_OPEN_ORDERS:
        raise ValueError("A capacidade deve ser um inteiro entre 1 e 100.")
    return parsed


def normalize_technician_profile(is_technician, specialties, max_open_orders, level):
    """Normalize profile inputs; an empty specialty list marks a generalist."""
    if not isinstance(is_technician, bool):
        raise ValueError("O indicador de técnico deve ser verdadeiro ou falso.")
    capacity = _capacity(max_open_orders)
    if is_technician and level not in _TECHNICIAN_LEVELS:
        raise ValueError("Somente usuários operacionais ou administradores podem ser técnicos.")
    if not isinstance(specialties, list) or len(specialties) > _MAX_SPECIALTIES:
        raise ValueError("Informe até 20 especialidades em uma lista.")
    normalized = []
    seen = set()
    for item in specialties:
        if not isinstance(item, str):
            raise ValueError("Cada especialidade deve ser texto.")
        name = sanitize_text(item, max_length=100).strip()
        key = name.casefold()
        if not name:
            continue
        if key not in seen:
            seen.add(key)
            normalized.append(name)
    return {
        "is_technician": is_technician,
        "technician_specialties": normalized if is_technician else [],
        "max_open_orders": capacity,
    }


def resolve_active_technician_id(organization_id, name):
    """Resolve a legacy name only when exactly one active technician matches."""
    name = sanitize_text(name or "", max_length=120).strip()
    if not name:
        return None
    from app.models import Usuario

    matches = (
        Usuario.query.filter_by(
            organization_id=organization_id, nome=name, ativo=True, is_technician=True,
        )
        .order_by(Usuario.id)
        .limit(2)
        .all()
    )
    return matches[0].id if len(matches) == 1 else None
