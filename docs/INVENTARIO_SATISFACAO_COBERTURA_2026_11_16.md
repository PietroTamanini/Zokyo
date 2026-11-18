# Inventário de cobertura — 2026-11-16

## Resultado aceito

| Métrica | Resultado |
| --- | ---: |
| Testes Python | 1.580 aprovados |
| Subtestes | 10 aprovados |
| Avisos | 3 |
| Arquivos Python | 214 |
| Linhas executáveis | 18.587 / 18.587 (100%) |
| Branches | 4.788 / 4.788 (100%) |
| Linhas ausentes | 0 |
| Branches ausentes/parciais | 0 |

As três exclusões existentes são imports condicionais de `TYPE_CHECKING`. Nenhuma linha ou branch foi excluída para obter o resultado. Relatório: `backups/validation-feedback-20261116/coverage-accepted.txt` e `.json`; execução: `tests-accepted.log`. Não combine com `tests-final.log`, que pertence à primeira execução e falhou por uma expectativa antiga de revisão Alembic.

## Código novo desta entrega

| Arquivo | Linhas | Branches | Cobertura |
| --- | ---: | ---: | ---: |
| `app/models/feedback.py` | 11 / 11 | — | 100% |
| `app/services/customer_feedback.py` | 52 / 52 | 18 / 18 | 100% |
| `migrations/versions/20261116_0063_anonymous_customer_feedback.py` | 12 / 12 | 2 / 2 | 100% |

## Verificações complementares

- Ruff nos arquivos alterados, `compileall` de Python e Bandit `-ll` nos módulos novos: aprovados.
- `flask db check` no banco atualizado: sem operações pendentes.
- MariaDB 11 descartável: upgrade limpo, comparação de metadata, agregação atômica e duas submissões concorrentes do mesmo token: aprovados.
- Restauração de backup local e migration sobre as 55 tabelas existentes: hashes idênticos; tabela nova sem linhas.
- Runtime Compose local: app e painel saudáveis; endpoints selecionados responderam 200.

## Limites

Cobertura automatizada não equivale à homologação com uma assistência, atendentes ou clientes reais. Esta rodada não validou navegador/aparelhos reais, produção, backups externos ou integrações de terceiros. Os testes de MariaDB não substituem uma operação piloto acompanhada.
