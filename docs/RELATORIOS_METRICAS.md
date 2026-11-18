# Critérios dos indicadores gerenciais

Em `/relatorios`, o período seleciona as OS pela data de entrada. A lista e a contagem de OS continuam exibindo também canceladas; a projeção financeira exclui canceladas e excluídas. OS arquivadas válidas continuam no histórico e na projeção.

## Resultado projetado das OS

O cartão **Lucro projetado das OS** usa o mesmo cálculo do detalhe financeiro e da visão executiva:

`valor dos serviços + valor das peças - desconto - custo das peças - mão de obra - comissões pagas`

- Peças usam quantidade vezes custo unitário histórico da associação à OS. Quando o histórico não existe, utiliza-se o custo atual da peça.
- Mão de obra usa horas registradas vezes custo por hora.
- Comissões somam somente as comissões de receitas pagas da mesma empresa e das OS selecionadas. Receitas pendentes/canceladas e transações de despesa não geram dedução de comissão nesse cálculo.
- A margem percentual divide o lucro projetado pelo faturamento projetado após desconto. Se o faturamento não é positivo, a margem exibida é zero; o valor negativo de lucro continua sendo mostrado.
- A data de pagamento não altera a seleção das OS. A projeção considera o estado atual dos custos e recebimentos das OS com entrada no período; não é um fechamento contábil histórico imutável.

O relatório anterior subtraía somente peças, omitindo mão de obra e comissões, e incluía valores de OS canceladas na margem. Agora a tela e os resumos Excel/PDF discriminam faturamento, peças, mão de obra, comissões, lucro projetado e margem. A chave interna `margem_estimada` foi preservada por compatibilidade, mas seu valor agora corresponde ao lucro projetado completo.

Esse indicador não representa lucro líquido contábil, saldo bancário ou dinheiro já recebido. Não deduz despesas gerais, impostos ou comissões futuras. Receitas, despesas e saldo dos lançamentos continuam separados e incluem pagos/pendentes, sem cancelados; não foram substituídos pela projeção das OS.

## Tempo médio

O tempo médio de reparo considera somente OS entregues com entrada e saída efetivas, desconsiderando datas ausentes ou saída anterior à entrada. A tela e as exportações informam o tamanho da amostra. Não utiliza prazo previsto nem data de arquivamento como saída. A duração inclui esperas, fins de semana e tempo externo à bancada: não mede exclusivamente horas trabalhadas.

As consultas de OS, lançamentos e clientes do relatório agora também explicitam o filtro da empresa, além do escopo central de tenant. Permissões existentes `relatorios.view` e `relatorios.export` foram preservadas.

## Validação e operação

As regressões reproduzem custos históricos diferentes do preço atual, desconto, mão de obra, comissões de vários estados/tipos, lançamentos associados por outra empresa, canceladas, excluídas, fronteira do período, durações negativas/ausentes e ausência de dados. Ver `tests/test_report_metric_integrity.py`.

`tests/mariadb_report_metrics_acceptance.py` aprovado em MariaDB 11 descartável: upgrade limpo, comparação de metadata, fluxos de equipamentos/portal/laudos anteriores e cálculo de R$ 200 - R$ 30 - R$ 20 - R$ 15 = R$ 135, margem 67,5% e duração efetiva de seis horas, com HTML/Excel/PDF reais. Container e rede exclusivos foram removidos. Não é a suíte inteira em MariaDB, nem homologação contábil ou com operadores.

Não há migration nova para esta correção dos relatórios. O banco local recebeu a `0061` nesta continuação com autorização expressa: [procedimento e backup](MIGRACAO_LOCAL_2026_11_14.md). Na etapa original as imagens não foram reconstruídas. Em 2026-11-15, os relatórios passaram a estar na imagem local ativa: [registro da atualização](MIGRACAO_LOCAL_2026_11_15.md).

## Aceitação final

Aceitação exclusiva: **1546 testes, 10 subtestes, 3 avisos conhecidos, 433,05 s; 100% de linhas (18344/18344) e branches (4704/4704) em 208 arquivos Python**, zero ausências/parciais e nenhuma exclusão nova. Modelos/serviços: 5158 linhas/1310 branches, 100%. Dados `/tmp/zokyo-report-integrity-accepted-20261114`, relatórios `-coverage.json`/`-coverage.txt`, testes `-tests.log`; somente os subprocessos dessa execução foram combinados. [Inventário](INVENTARIO_RELATORIOS_COBERTURA_2026_11_14.md). Ruff, compilação Python/121 Jinja, Bandit HIGH, sintaxe de 18 arquivos JS e trava V8 dos 13 testes de validadores passaram. Cobertura JS global/navegador e CI remoto continuam pendentes.
