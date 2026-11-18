# Migration local 0065 — técnicos e atribuição de OS

Em 2026-11-16, o MariaDB Compose local foi atualizado de `20261116_0064` para `20261116_0065`, com autorização prévia do proprietário.

## Backup e ensaio

- App e painel foram pausados para impedir gravações concorrentes.
- Backup final: `backups/migration-20261116-0065/before-upgrade-final.sql`, 122.074 bytes, SHA-256 `8b96b712a949b5519e488fe005bdbf33b1ea71f5ab5d697d1e90fc0920f97ff0`.
- O dump foi restaurado em MariaDB 11 descartável sobre tmpfs. O upgrade `0064 → 0065`, `flask db check` e comparação de hashes foram aprovados: 58 tabelas preexistentes e 36 linhas preservaram o mesmo conteúdo; perfis ficaram nos padrões; não havia vínculos legados de técnico a resolver.
- O ambiente descartável foi removido ao final. O backup é SQL local não criptografado, sob diretório `0700` e arquivos `0600`; não substitui backup externo nem cobre uploads/segredos.

## Aplicação local

Migration aplicada com `SCHEDULER_ENABLED=false` e `DISABLE_CREATE_ALL=true`. `flask db current` confirmou `20261116_0065 (head)` e `flask db check` retornou `No new upgrade operations detected.`

Imagem ativa `zokyo-app:latest`: `sha256:4f1df1592bbe1b554057344ee32183a8a23b6203a9e58fbeeb213ca40a415431`. Imagem anterior preservada como `zokyo-app:before-technician-profiles-20261116`: `sha256:5a1f1ebf27eb2a8702802c123acae0d1cf8d7cce83b3c8fe28962e5c6fc65520`.

App, MariaDB, Redis e painel voltaram saudáveis. Verificações internas: `/healthz` 200, `/readyz` 200 e painel `/` 200. Scheduler permaneceu desligado e nenhum provedor externo foi chamado.

## Limite da validação

Suíte: 1.636 testes Python, 10 subtestes e 3 avisos conhecidos; mais 34 testes focados aprovados. Cobertura de linhas e branches: 100% em 221 arquivos (19.027 linhas e 4.898 branches). Ruff, Bandit `-ll`, compilação e aceitação em MariaDB descartável passaram. Isso não substitui homologação do balanceamento por técnicos reais nem libera o produto para produção comercial.
