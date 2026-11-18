# Migration local 0064 — 2026-11-16

## Resultado

A migration `20261116_0064` criou tabelas para solicitação interna de compra, linhas, aprovação/recusa e vínculo do recebimento a lote de estoque. Foi aplicada ao MariaDB Compose local, e a aplicação reiniciou saudável. O banco passou de `20261116_0063` para `20261116_0064`.

## Procedimento e evidências

- Backup SQL fresco em `backups/migration-20261116-0064/before-upgrade.sql`, com permissões locais `0600`; diretório `0700`. A cópia permanece local, não criptografada e não foi enviada a serviço externo.
- Restauração do próprio dump em MariaDB 11 descartável; upgrade até `0064`, `flask db check` sem operações adicionais e tabelas novas vazias. O ensaio comparou os dados anteriores por hash.
- Snapshot antes/depois confirmou revisão `0063` → `0064` e os mesmos hashes nas 55 tabelas anteriores, com 36 linhas preservadas. A tabela `purchase_requests` e `purchase_request_lines` foram criadas vazias.
- App, banco, Redis e painel estão healthy. `/healthz` e `/readyz` responderam 200; `/` redirecionou ao login (302). A rota de compras e os endpoints POST de criar, aprovar, recusar e receber estão registrados.
- Imagem ativa `zokyo-app:latest`: `sha256:31652c0289594e23560c5eef84f51fa1f32f21404f45f17b9cf9a98223184467`. Imagem anterior preservada como `zokyo-app:before-purchase-requests-20261116`: `sha256:c14317d023eafc0329c88606b7e87327a7d84ae57b9b2c79dbbe668f416dc82e`.
- Detalhes do ensaio, logs, snapshots e checksums estão em `backups/migration-20261116-0064/`.

## Reversão e limites

A imagem anterior pode ser retomada por Compose se necessário. A migration recusa downgrade quando existirem solicitações, para evitar perder registros; antes de qualquer retorno de schema, pare o app, faça backup e avalie esses dados. Não remova tabelas manualmente. A ativação ocorreu somente no ambiente Compose local, sem publicação remota ou chamadas a provedores.
