import pytest

from app.services.natural_search import order_search_intent, search_intent


@pytest.mark.parametrize("query,expected", [
    ("OS atrasadas", (None, True)),
    ("Mostre as ordens de serviço vencidas", (None, True)),
    ("OS prontas para retirada", ("pronto", False)),
    ("buscar ordens em reparo", ("em_reparo", False)),
    ("OS aguardando aprovação", ("aguardando_aprovacao", False)),
    ("OS na recepção", ("recepcao", False)),
])
def test_intencoes_de_os_sao_normalizadas_sem_dependencia_externa(query, expected):
    intent = order_search_intent(query)
    assert intent is not None
    assert (intent["status"], intent["overdue"]) == expected


@pytest.mark.parametrize("query", [
    "cliente com mais compras", "peças mais lucrativas", "OS 1234", "",
])
def test_consultas_nao_suportadas_nao_viram_filtros_por_palpite(query):
    assert order_search_intent(query) is None


@pytest.mark.parametrize("query,kind,label", [
    ("Mostre as peças abaixo do mínimo", "stock_minimum", "Peças no estoque mínimo ou abaixo"),
    ("estoque crítico", "stock_minimum", "Peças no estoque mínimo ou abaixo"),
    ("contas a receber vencidas", "receivables_overdue", "Contas a receber vencidas"),
    ("Buscar cobranças vencidas", "receivables_overdue", "Contas a receber vencidas"),
    ("Mostre contas a pagar vencidas", "payables_overdue", "Contas a pagar vencidas"),
    ("despesas vencidas", "payables_overdue", "Contas a pagar vencidas"),
])
def test_intencoes_operacionais_explicitam_modulo_e_filtro_sem_ia(query, kind, label):
    intent = search_intent(query)
    assert intent["kind"] == kind
    assert intent["label"] == label


@pytest.mark.parametrize("query", [
    "estoque bom", "contas que talvez vencam", "clientes com mais compras", "peças mais lucrativas",
])
def test_frases_ambiguas_continuam_busca_textual(query):
    assert search_intent(query) is None
