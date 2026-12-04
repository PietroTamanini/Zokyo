"""Intentos determinísticos, locais e conservadores para a busca operacional."""
import re
import unicodedata


def _normalized_query(query: str) -> str:
    normalized = unicodedata.normalize("NFKD", query or "")
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", normalized.lower()).strip()


def customer_city(query: str) -> str | None:
    match = re.fullmatch(r"clientes\s+na\s+cidade\s+de\s+(\S.*)", query, re.IGNORECASE)
    return match[1].strip() if match else None


def search_module(query: str) -> tuple[str | None, str]:
    """Separa um prefixo explícito de módulo do texto a pesquisar."""
    prefix, _, term = query.partition(":")
    permission = {
        "cliente": "clientes.view",
        "peça": "estoque.view",
        "peca": "estoque.view",
        "financeiro": "financeiro.view",
    }.get(prefix.strip().casefold())
    if permission and term.strip():
        return permission, term.strip()
    return None, query


def search_intent(query: str) -> dict | None:
    """Reconhece frases operacionais explícitas, sem interpretar nem executar SQL livre."""
    normalized = _normalized_query(query)
    normalized = re.sub(r"^(?:por favor )?(?:mostre|mostrar|buscar|busque|listar|liste|encontrar|encontre) ", "", normalized)
    normalized = re.sub(r"^(?:o|a|os|as|um|uma) ", "", normalized)
    normalized = re.sub(r"^(?:ordens? de servico|ordem de servico|ordens|ordem|os) ", "", normalized)
    aliases = {
        "atrasadas": {"kind": "orders", "status": None, "overdue": True, "label": "OS atrasadas"},
        "atrasada": {"kind": "orders", "status": None, "overdue": True, "label": "OS atrasadas"},
        "vencidas": {"kind": "orders", "status": None, "overdue": True, "label": "OS atrasadas"},
        "vencida": {"kind": "orders", "status": None, "overdue": True, "label": "OS atrasadas"},
        "prontas para retirada": {"kind": "orders", "status": "pronto", "overdue": False, "label": "OS prontas para retirada"},
        "pronta para retirada": {"kind": "orders", "status": "pronto", "overdue": False, "label": "OS prontas para retirada"},
        "prontas para retirar": {"kind": "orders", "status": "pronto", "overdue": False, "label": "OS prontas para retirada"},
        "em reparo": {"kind": "orders", "status": "em_reparo", "overdue": False, "label": "OS em reparo"},
        "aguardando aprovacao": {"kind": "orders", "status": "aguardando_aprovacao", "overdue": False, "label": "OS aguardando aprovação"},
        "em analise": {"kind": "orders", "status": "em_analise", "overdue": False, "label": "OS em análise"},
        "na recepcao": {"kind": "orders", "status": "recepcao", "overdue": False, "label": "OS na recepção"},
        "estoque critico": {"kind": "stock_minimum", "label": "Peças no estoque mínimo ou abaixo"},
        "estoque baixo": {"kind": "stock_minimum", "label": "Peças no estoque mínimo ou abaixo"},
        "estoque abaixo do minimo": {"kind": "stock_minimum", "label": "Peças no estoque mínimo ou abaixo"},
        "pecas abaixo do minimo": {"kind": "stock_minimum", "label": "Peças no estoque mínimo ou abaixo"},
        "pecas com estoque baixo": {"kind": "stock_minimum", "label": "Peças no estoque mínimo ou abaixo"},
        "pecas com estoque critico": {"kind": "stock_minimum", "label": "Peças no estoque mínimo ou abaixo"},
        "contas a receber vencidas": {"kind": "receivables_overdue", "label": "Contas a receber vencidas"},
        "conta a receber vencida": {"kind": "receivables_overdue", "label": "Contas a receber vencidas"},
        "recebimentos vencidos": {"kind": "receivables_overdue", "label": "Contas a receber vencidas"},
        "cobrancas vencidas": {"kind": "receivables_overdue", "label": "Contas a receber vencidas"},
        "contas a pagar vencidas": {"kind": "payables_overdue", "label": "Contas a pagar vencidas"},
        "conta a pagar vencida": {"kind": "payables_overdue", "label": "Contas a pagar vencidas"},
        "pagamentos vencidos": {"kind": "payables_overdue", "label": "Contas a pagar vencidas"},
        "despesas vencidas": {"kind": "payables_overdue", "label": "Contas a pagar vencidas"},
    }
    return aliases.get(normalized)


def order_search_intent(query: str) -> dict | None:
    """Compatibilidade para consumidores que precisam somente de intenções de OS."""
    intent = search_intent(query)
    return intent if intent and intent["kind"] == "orders" else None
