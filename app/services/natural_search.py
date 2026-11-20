"""Intentos determinísticos, locais e conservadores para a busca operacional."""
import re
import unicodedata


def order_search_intent(query: str) -> dict | None:
    """Reconhece frases conhecidas sobre OS; não interpreta nem executa SQL livre."""
    normalized = unicodedata.normalize("NFKD", query or "")
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized.lower()).strip()
    normalized = re.sub(r"^(?:por favor )?(?:mostre|mostrar|buscar|busque|listar|liste|encontrar|encontre) ", "", normalized)
    normalized = re.sub(r"^(?:as? )?(?:ordens? de servico|ordem de servico|ordens|ordem|os) ", "os ", normalized)
    normalized = re.sub(r"^(?:as? )?os ", "", normalized)
    aliases = {
        "atrasadas": {"status": None, "overdue": True, "label": "OS atrasadas"},
        "atrasada": {"status": None, "overdue": True, "label": "OS atrasadas"},
        "vencidas": {"status": None, "overdue": True, "label": "OS atrasadas"},
        "vencida": {"status": None, "overdue": True, "label": "OS atrasadas"},
        "prontas para retirada": {"status": "pronto", "overdue": False, "label": "OS prontas para retirada"},
        "pronta para retirada": {"status": "pronto", "overdue": False, "label": "OS prontas para retirada"},
        "prontas para retirar": {"status": "pronto", "overdue": False, "label": "OS prontas para retirada"},
        "em reparo": {"status": "em_reparo", "overdue": False, "label": "OS em reparo"},
        "aguardando aprovacao": {"status": "aguardando_aprovacao", "overdue": False, "label": "OS aguardando aprovação"},
        "em analise": {"status": "em_analise", "overdue": False, "label": "OS em análise"},
        "na recepcao": {"status": "recepcao", "overdue": False, "label": "OS na recepção"},
    }
    return aliases.get(normalized)
