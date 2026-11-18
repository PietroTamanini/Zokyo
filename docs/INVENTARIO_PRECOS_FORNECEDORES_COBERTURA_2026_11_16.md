# Inventário de cobertura — preços por fornecedor, 2026-11-16

## Resultado

| Métrica | Resultado |
| --- | ---: |
| Testes Python | 1.581 aprovados |
| Subtestes | 10 aprovados |
| Avisos | 3 |
| Arquivos Python | 215 |
| Linhas executáveis | 18.609 / 18.609 (100%) |
| Branches | 4.790 / 4.790 (100%) |
| Linhas ausentes | 0 |
| Branches ausentes/parciais | 0 |

Relatórios da execução isolada em `backups/validation-supplier-prices-20261116-final/`: `tests.log`, `coverage.txt`, `coverage.json` e `mariadb.log`. A rodada preliminar `backups/validation-supplier-prices-20261116/` não faz parte desta aceitação: ela contou por engano um script auxiliar Python guardado no diretório de backup e reportou 99,86%; o script foi preservado como texto e a suíte completa foi repetida em diretório novo, sem alterar `.coveragerc`.

## Código novo

| Arquivo | Linhas | Branches | Cobertura |
| --- | ---: | ---: | ---: |
| `app/services/supplier_prices.py` | 13 / 13 | 2 / 2 | 100% |

## Validação complementar

- `tests/test_relatorios.py`: cinco testes aprovados, incluindo tenant, busca, permissão, linha mais recente e estado vazio.
- `tests/mariadb_supplier_prices_acceptance.py`: upgrade limpo até `20261116_0063`, metadata sem diff, função de janela e página Flask exercitados no MariaDB 11 com duas empresas fictícias; aprovado.
- Ruff, Bandit `-ll`, `compileall` e `git diff --check`: aprovados.
- O container e a rede de ensaio foram removidos sem tocar nos serviços locais.

O relatório usa custos de entradas anteriores e não substitui cotação vigente, compra ou validação de frete, impostos, prazo e disponibilidade. Ainda não houve homologação com fornecedores ou estoque real.
