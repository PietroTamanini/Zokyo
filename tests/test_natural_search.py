import pytest

from app.services.natural_search import order_search_intent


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
