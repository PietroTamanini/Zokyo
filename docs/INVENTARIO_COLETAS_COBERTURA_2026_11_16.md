# Inventário de cobertura — confirmações de coleta

Data da aceitação: 2026-11-16. A rodada final foi executada após todas as alterações deste lote.

| Indicador | Resultado |
| --- | ---: |
| Testes aprovados | 1.559 |
| Subtestes aprovados | 10 |
| Avisos conhecidos | 3 |
| Arquivos Python medidos | 211 |
| Linhas executáveis cobertas | 18.486 / 18.486 (100%) |
| Branches cobertos | 4.758 / 4.758 (100%) |
| Linhas ausentes | 0 |
| Branches parciais ou ausentes | 0 |
| Exclusões de medição | 3 imports de `TYPE_CHECKING` já documentados |

## Arquivos principais do lote

| Arquivo | Cobertura |
| --- | ---: |
| `app/services/collection_notifications.py` | 100% linhas e branches |
| `app/services/message_templates.py` | 100% na suíte completa |
| `app/services/notifications.py` | 100% na suíte completa |
| `app/routes/pages.py` | 100% na suíte completa |
| `app/routes/configuracoes.py` | 100% na suíte completa |
| `tests/test_collection_notifications.py` | 8 testes de contrato e regressão |
| `tests/mariadb_collection_notifications_acceptance.py` | concorrência MariaDB e fluxo integrado |

A lista detalhada por arquivo está em `backups/validation-collections-20261115/coverage-final.json`; a tabela legível completa está em `coverage-final.txt`. Esses artefatos estão fora do Git conforme `.gitignore`. O MariaDB descartável foi removido após a aceitação; os containers e volumes locais de operação foram preservados.

Comandos complementares aprovados: Ruff nos arquivos alterados, compilação Python e `git diff --check`. Bandit nos módulos alterados não apontou achados. A varredura ampla do repositório mantém alertas preexistentes em consultas dinâmicas da importação externa e auditoria de criptografia; nenhum está no código deste lote. A cobertura Python não comprova homologação com clientes/provedores nem cobertura JavaScript global.
