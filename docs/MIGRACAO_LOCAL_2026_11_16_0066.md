# Migration local 0066 — itens de serviços executados

Em 2026-11-16, o MariaDB Compose local foi atualizado de `20261116_0065` para `20261116_0066`, com autorização prévia do proprietário.

## Backup e ensaio

- App e painel foram pausados antes do dump para impedir gravações concorrentes.
- Backup final `backups/migration-20261116-0066/before-upgrade.sql`: 122.780 bytes, SHA-256 `65965e4a2795cc001100041351b74ff680d26345ff6091fcc1f7ba42434a6636`.
- O dump foi restaurado em MariaDB 11 descartável sobre tmpfs. Upgrade `0065 → 0066` e `flask db check` passaram. Hashes das 58 tabelas preexistentes e 36 linhas permaneceram idênticos; a tabela nova `service_executions` ficou vazia.
- O projeto descartável foi removido. O dump SQL não é criptografado; diretório `0700`, arquivos `0600`. Não cobre uploads, segredos nem substitui backup externo.

## Aplicação local

Migration executada com `SCHEDULER_ENABLED=false` e `DISABLE_CREATE_ALL=true`. `flask db current` confirmou `20261116_0066 (head)` e `flask db check` retornou `No new upgrade operations detected.`

Após a verificação final do escopo de empresa nas rotas de serviços, a imagem ativa `zokyo-app:latest` foi reconstruída: `sha256:798c8c4dc7a0616b3abceeebf8c3cd8952f17418a291fadcff41954aca6d5f74`. A imagem 0066 anterior está preservada como `zokyo-app:before-service-scope-hardening-20261116`: `sha256:d79bcc28a6c29ebae1f4c6f848f2eeb0fac217d2bb104e9534995882f92d5d49`; a imagem 0065 permanece como `zokyo-app:before-service-profitability-20261116`: `sha256:4f1df1592bbe1b554057344ee32183a8a23b6203a9e58fbeeb213ca40a415431`.

App, MariaDB, Redis e painel voltaram saudáveis; `/healthz`, `/readyz` e `/` do painel responderam 200. Nenhum serviço externo foi chamado.

## Aceitação e limites

1.645 testes Python, 10 subtestes e 3 avisos; 100% de linhas e branches em 224 arquivos (19.112 linhas, 4.912 branches). Foram aprovados 22 testes focados, MariaDB 11 descartável, Ruff, Bandit `-ll`, compilação e `git diff --check`.

O relatório estima rentabilidade alocando custos diretos da OS pelo faturamento dos itens registrados. Não infere serviços de OS antigas e não constitui apuração contábil; validar o rateio com responsável financeiro e assistência antes de usá-lo como indicador de decisão.
