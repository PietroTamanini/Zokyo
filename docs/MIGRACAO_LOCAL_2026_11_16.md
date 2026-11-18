# Migration local 0063 — 2026-11-16

## Resultado

A migration `20261116_0063` foi aplicada ao banco Compose local `zokyo` após restauração ensaiada, backup final e pausa temporária de `app` e `djtech`. A revisão operacional está em `20261116_0063`; a aplicação e o painel foram recriados e estão saudáveis.

## Evidências

- Backup SQL final: `backups/migration-20261116-0063/before-upgrade-final.sql`.
- Diretório de evidências com permissão `0700`; arquivos locais com `0600`. O dump SQL não é criptografado e não foi enviado para armazenamento externo.
- Restore do dump em MariaDB 11 descartável, migration e comparação: `restore-rehearsal.log`. As 55 tabelas existentes e 36 linhas mantiveram hashes idênticos; tabela nova vazia.
- Snapshot real anterior e posterior: `database-before.json` e `database-after.json`; revisão avançou de `20261114_0062` para `20261116_0063`, com hashes e contagens idênticos nas 55 tabelas/36 linhas anteriores.
- `alembic-check.log`: `No new upgrade operations detected.`
- `runtime.log`: revisão e rotas `/healthz`, `/readyz`, `/cliente`, asset de estoque e painel responderam 200.
- `pre-migration.log`, `upgrade.log`, `snapshot-*.log` e checksums locais registram as etapas. Diretório ignorado pelo Git.

## Imagem e execução

- Imagem ativada na etapa da migration: `zokyo-app:latest`, `sha256:4f2f068e3926e0d1786525b7b71917d2ea92b613381a0ef57f10e28d3fa72ce2`.
- Atualização local posterior para o relatório de preços: imagem atual `sha256:c14317d023eafc0329c88606b7e87327a7d84ae57b9b2c79dbbe668f416dc82e`; imagem anterior preservada como `zokyo-app:before-supplier-prices-20261116` (`sha256:4f2f068e3926e0d1786525b7b71917d2ea92b613381a0ef57f10e28d3fa72ce2`). Essa atualização não exigiu migration; schema permanece em `20261116_0063`.
- Imagem anterior ao ciclo de satisfação preservada como `zokyo-app:before-feedback-20261116`, `sha256:52942a426cf3096cd10c8e5989c9aa42b848620294d1a01001d63b756ea83fc4`.
- `SCHEDULER_ENABLED=false` e `DISABLE_CREATE_ALL=true` foram conferidos no runtime.
- O MariaDB de ensaio e sua rede foram removidos sem `down -v`; volumes operacionais foram preservados.

## Limites e reversão

Esta operação atualizou somente a instalação Compose local. Não configura produção, backup externo, HTTPS, DNS ou provedores. O dump local permite recuperação manual, mas não é cópia externa criptografada nem prova de restauração operacional completa.

A migration recusa downgrade se houver agregados de avaliação, para evitar perda desses dados. Antes de respostas serem coletadas, um operador pode pausar os serviços, executar `flask --app wsgi:app db downgrade 20261114_0062` com a imagem compatível e então voltar à imagem preservada. Depois que houver agregados, mantenha a versão atual ou exporte/proteja os dados antes de qualquer reversão; não apague a tabela manualmente.

Não usar os snapshots JSON como dados de restauração: contêm somente nomes de tabelas, quantidades e hashes. A restauração usa o dump SQL protegido.
