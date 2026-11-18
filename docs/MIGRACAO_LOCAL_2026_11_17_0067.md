# Migration local 0067 — numeração concorrente de OS

Data: 17/11/2026

## Alteração

A migration `20261117_0067` adiciona `organizations.next_os_number` e inicializa o próximo número com base nas OS existentes de cada empresa. O código reserva o número com um `UPDATE` atômico. Gravações diretas e importações também avançam o contador sem reduzi-lo.

## Evidência local

- Criado o dump MariaDB `backups/validation-multitenant-20261117/database-before-0067.sql` antes da atualização; o arquivo tem permissão restrita.
- `flask db upgrade` aplicou `20261116_0066 -> 20261117_0067` no MariaDB do Compose.
- `flask db current` confirmou `20261117_0067 (head)`.
- App reconstruído/recriado com a migration e a correção de ordem dos locks de auditoria; Compose marcou `app` como healthy e `/healthz` e `/readyz` responderam 200.
- A base local tinha zero empresas e zero OS. O backfill com dados existentes foi verificado em fixture SQLite descartável: empresas independentes preservaram o maior número anterior e iniciaram no próximo.
- A carga MariaDB descartável com 5 empresas e 25 usuários simulados repetiu 1.425 requisições sem colisões, deadlocks ou erros.

## Limites e recuperação

O dump é local, não criptografado para armazenamento externo e não prova recuperação de desastre fora deste host. Mantenha-o restrito até validar e conservar a política de backups. A migration é reversível estruturalmente; a reversão remove a coluna de sequência e exige que o app volte junto à versão anterior.
