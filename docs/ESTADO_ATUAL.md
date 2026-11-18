# Estado atual do Zokyo

Atualizado em **2026-11-17** após carga multiempresa e correção da numeração concorrente de OS. Esta página resume o estado verificado; registros anteriores estão nos documentos históricos ligados abaixo.

## Aplicação local

- MariaDB Compose no schema Alembic `20261117_0067`.
- App Flask, MariaDB, Redis e painel local executando com healthchecks saudáveis.
- Imagem `zokyo-app:latest`: `sha256:65869142bc76ba821a52624c70701197d0e293f92bbe456af3813afdd22b059a`.
- `/healthz` e `/readyz` retornaram HTTP 200; `/` redirecionou ao login (302), como esperado.
- `SCHEDULER_ENABLED=false` e `DISABLE_CREATE_ALL=true` foram conferidos no runtime.
- `flask db check`: `No new upgrade operations detected.`
- Migration `20261117_0067` adiciona reserva atômica de número de OS por empresa. Foi aplicado dump protegido antes da atualização; o MariaDB local não tinha empresas nem OS no momento, e a migração de dados existentes foi exercitada em SQLite descartável.
- `/relatorios/precos-fornecedores` e o fluxo `/compras-pecas` estão na imagem local atual. `/healthz` e `/readyz` retornaram 200; a raiz redireciona ao login (302), como esperado. MariaDB, Redis, app e painel estão healthy.
- Perfis de técnico definem até 20 especialidades e capacidade de OS abertas. A agenda mantém atribuição manual e distribui OS automaticamente por especialidade/carga/capacidade. O relatório `/relatorios/rentabilidade-servicos` registra serviços futuros como itens e estima a margem rateando os custos da OS; validar esse rateio com o financeiro e operadores. [Atribuição](ATRIBUICAO_OS.md), [rentabilidade](RENTABILIDADE_SERVICOS.md).
- A imagem local foi reconstruída com a correção de concorrência; healthchecks, `/healthz` e `/readyz` estão saudáveis. O app foi recriado sem reiniciar os demais serviços.

## Aceitação automatizada

- 1.651 testes Python, 10 subtestes e 3 avisos conhecidos; um teste adicional de configuração passou isoladamente.
- 19.160 linhas e 4.928 branches com 100% de cobertura; zero linhas ou branches ausentes. O script autônomo de benchmark multiempresa fica fora dessa métrica e foi exercitado contra MariaDB descartável.
- Carga local: 5 empresas, 25 usuários simulados, 12 concorrentes, 1.425 requisições e zero erros; isolamento cruzado passou. Latências e limites em [relatório do benchmark](BENCHMARK_MULTIEMPRESA_2026_11_17.md).
- Ruff e healthchecks passaram. Evidências em `backups/validation-multitenant-20261117/`, além de `backups/validation-tenant-raw-sql-20261117/`, `backups/validation-tenant-scope-20261116-final/` e `backups/validation-service-profitability-20261116/` (diretórios ignorados pelo Git; artefatos contêm um dump protegido).
- JavaScript: sintaxe de 18 arquivos aprovada; 13 validadores e 3 testes de localização de estoque passaram; cobertura V8 dos validadores completa. `npm` e Playwright não estão instalados nesta máquina, então a suíte de navegador não foi executada.

## Próximas validações

- Testar fluxos de OS, caixa, PDFs e portal com uma assistência, atendentes e clientes reais.
- Configurar destino externo criptografado e testar recuperação completa de banco, uploads e segredos.
- Configurar produção, HTTPS, DNS, SMTP, storage privado e monitoramento.
- Homologar pagamentos, emissão fiscal, WhatsApp, retenção e documentos jurídicos com os responsáveis adequados.

O fluxo de compras aceita um item por pedido e recebimento integral; não faz cotações, pagamentos nem pedido externo ao fornecedor. Testes locais e dados fictícios não equivalem à homologação operacional ou à liberação comercial. Nenhum serviço remoto foi publicado nesta atualização.

## Histórico

- [Estado em 2026-11-15 — estoque e migration 0062](MIGRACAO_LOCAL_2026_11_15.md).
- [Perfis técnicos e migration 0065](MIGRACAO_LOCAL_2026_11_16_0065.md).
- [Itens de serviço e migration 0066](MIGRACAO_LOCAL_2026_11_16_0066.md).
- [Numeração concorrente e migration 0067](MIGRACAO_LOCAL_2026_11_17_0067.md).
- [Carga multiempresa e tempos medidos](BENCHMARK_MULTIEMPRESA_2026_11_17.md).
- [Auditoria de isolamento central por empresa](ESCOPO_TENANT_CENTRAL.md).
- [Relatórios e migrations de 2026-11-14](MIGRACAO_LOCAL_2026_11_14.md).
- [Checklist geral e lacunas conhecidas](CHECKLIST_FUNCIONALIDADES.md).
- [Histórico de preços por fornecedor e limites](PRECOS_FORNECEDORES.md).
- [Cobertura e aceitação do relatório](INVENTARIO_PRECOS_FORNECEDORES_COBERTURA_2026_11_16.md).
- [Plano para concluir o produto](../oque_falta.md).
