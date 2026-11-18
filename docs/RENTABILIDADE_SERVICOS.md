# Itens de serviço e rentabilidade estimada

## Registro dos serviços

`POST /api/v1/os/<id>/servicos` agora mantém cada lançamento como item persistente com nome histórico, quantidade, preço unitário, usuário, OS, empresa e vínculo opcional ao catálogo. A soma continua atualizando `valor_servico` da OS, preservando compatibilidade com os demais relatórios. A OS e o serviço de catálogo são validados contra a empresa da sessão; lançamentos manuais continuam aceitos.

`GET /api/v1/os/<id>/servicos` devolve os itens gravados. OS anteriores à migration `20261116_0066` mantêm valor e observações; o sistema não tenta reconstruir itens a partir de texto livre.

## Ranking

`/relatorios/rentabilidade-servicos` usa OS com entrada no período, exclui canceladas e removidas, agrupa serviços do catálogo pelo ID estável e serviços manuais pelo nome normalizado. Ordena por lucro estimado, com desempate determinístico por nome/ID.

Para cada item, aplica sua participação no faturamento bruto da OS aos custos diretos disponíveis: peças, mão de obra registrada, comissões de recebimentos pagos e desconto. A fórmula é uma alocação gerencial; não atribui peças específicas a um serviço. Serviço sem preço ou período sem itens mostra margem zero/lista vazia.

## Compatibilidade, tenant e privacidade

Itens têm snapshot do nome para preservar o rótulo usado na execução mesmo se o catálogo mudar. Leituras e gravações conferem a empresa; permissões de relatório continuam `relatorios.view`. A exportação do titular inclui `servicos_executados` filtrados pelas OS e empresa correspondentes.

Não há backfill de OS antigas, cobrança/faturamento novo, remoção individual nem reescrita de histórico. O downgrade recusa quando há itens gravados, pois apagaria detalhe financeiro. O relatório é uma estimativa e precisa de validação de rateio com responsáveis financeiros antes de uso como indicador contábil.
