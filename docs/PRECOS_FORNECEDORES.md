# Histórico de preços por fornecedor

## Comportamento

`/relatorios/precos-fornecedores` mostra o custo unitário da entrada de lote mais recente para cada combinação de peça e fornecedor. A tela permite buscar por nome/código da peça ou nome do fornecedor e pagina resultados.

A consulta escolhe a última entrada por `received_at`, usando o ID do lote para desempatar registros com o mesmo horário. Exibe custo, data, código do lote e quantidade inicial recebida. Somente fornecedores informados no recebimento aparecem.

## Escopo e limites

Todas as tabelas são filtradas por empresa. A rota exige `relatorios.view`; a consulta também valida que lote, peça e fornecedor pertencem à empresa da sessão. Peças removidas logicamente não aparecem. Histórico de fornecedores inativos permanece visível para comparação.

Os valores são históricos, não cotações vigentes. Não considera frete, impostos, prazo, disponibilidade, descontos, pagamento, nem cria solicitação/aprovação de compra. Use o dado como referência para pesquisa manual. O relatório não altera custos ou estoque.

## Testes

`tests/test_relatorios.py` verifica última entrada, concorrência de fornecedores para a mesma peça, busca, resultado vazio, permissão e isolamento entre duas empresas.
