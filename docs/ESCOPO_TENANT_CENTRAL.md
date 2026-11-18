# Escopo central de empresa (tenant)

Atualizado em 2026-11-17.

## Correção

O registro do filtro central em `app/utils/tenancy.py` agora inclui todos os modelos ORM mapeados que possuem `organization_id`. Antes desta correção, estes modelos tinham esse campo, mas não estavam registrados no listener global:

- `BillingEvent`, `FeedbackAggregate`, `InventarioSessao`, `OrganizationSubscription` e `PrivacyIncident`;
- `PurchaseRequest`, `PurchaseRequestLine`, `ServiceExecution`, `TenantSite` e `UserSession`.

O listener aplica critérios de empresa nas consultas ORM e atribui/valida a empresa em gravações. Um teste inspeciona o registro de mappers e falha se algum modelo futuro com `organization_id` não for incluído. Outro confirma isolamento e atribuição de `ServiceExecution`.

Na API de OS, as rotas de desconto e serviços restringem a própria busca da OS à empresa ativa. O catálogo de serviços é consultado pela empresa da sessão, itens executados são criados com a empresa da OS e perfil somente leitura é recusado antes da consulta. O teste integral cobre as regressões associadas.

Este escopo cobre consultas pelo ORM e essas rotas revisadas. Código que execute SQL textual ou acesso externo ao ORM precisa de revisão própria; o registro central, por si só, não prova isolamento de todos os caminhos SQL.

## Revisão dos SQLs textuais

Revisei as consultas SQL textuais de estoque ligadas a OS em `app/routes/os.py`, suas rotas de formulário equivalentes em `app/routes/pages.py`, a serialização de peças, os relatórios de custo e o resumo de contagens do backup. Os `SELECT`, `UPDATE`, `INSERT ... SELECT` e `DELETE` de vínculo OS/peça passam o ID da empresa e verificam ambas as entidades. O endpoint de compras também confere empresa para OS, peça e cliente.

O teste `test_cross_tenant_os_part_link_is_rejected_without_stock_change` cria duas empresas e simula uma associação inconsistente entre uma OS e peça de empresas diferentes. O ABAC recusa a chamada com 404; o saldo da peça e a associação ficam inalterados.

As demais consultas SQL textuais encontradas têm outro escopo: `SELECT 1` de readiness; tabelas globais de rate limit; métricas e agregados de administração da plataforma; auditoria de criptografia invocada pelo CLI, que retorna somente contagens; e consultas a bancos externos de origem no importador. Elas não substituem consultas de dados operacionais tenant-scoped. Esta revisão é estática acompanhada pelo cenário HTTP descrito; não é uma prova formal de todas as consultas dinâmicas do produto.

## Verificação local

- Suíte: 1.647 testes Python, 10 subtestes aprovados e 3 avisos conhecidos.
- Cobertura combinada: 100% de linhas e branches em 224 arquivos (19.114 linhas, 4.912 branches), sem ausências ou parciais.
- Ruff, Bandit `-ll` e `git diff --check` passaram.
- Sem alteração de schema ou migration: banco permaneceu em `20261116_0066`.
- Imagem `zokyo-app:latest` reconstruída e ativa: `sha256:f03bd4a5e32fd1d538b7dd5b865aa6cefa00eee5560f54ec7487ac32d46d6b6b`. A imagem anterior foi preservada como `zokyo-app:before-tenant-scope-audit-20261116` (`sha256:798c8c4dc7a0616b3abceeebf8c3cd8952f17418a291fadcff41954aca6d5f74`).
- App, MariaDB, Redis e painel estão saudáveis. `/healthz` e `/readyz` retornaram 200; `/` redirecionou ao login (302), comportamento esperado. `flask db current` confirmou `20261116_0066 (head)`.

Evidências de teste em `backups/validation-tenant-scope-20261116-final/`. A correção aumenta a cobertura automatizada, mas não substitui homologação em uma assistência com usuários e dados reais.
