"""Endereço físico opcional de uma peça, separado do texto legado."""
from app.models import Peca
from app.utils.sanitizers import sanitize_text

LOCATION_FIELDS = ("corredor", "prateleira", "posicao")


def location_values(data):
    """Retorna somente campos enviados; vazio/null limpa e ausente preserva."""
    result = {}
    for name in LOCATION_FIELDS:
        if name in data:
            value = data[name]
            if value is not None and not isinstance(value, str):
                raise ValueError("Corredor, prateleira e posição devem ser textos.")
            value = " ".join(sanitize_text(value or "").split()).upper()
            if len(value) > 50:
                raise ValueError("Cada campo de localização aceita no máximo 50 caracteres.")
            result[name] = value or None
    return result


def filter_location(query, data):
    for name, value in location_values(data).items():
        if value:
            query = query.filter(getattr(Peca, name) == value)
    return query
