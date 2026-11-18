# Benchmark local multiempresa — 17/11/2026

## Ambiente e escopo

- MariaDB 11.4 descartável em container local, dados em `tmpfs`.
- 5 empresas, 5 usuários por empresa (25 usuários sintéticos), até 12 requisições simultâneas.
- 3 ciclos por usuário: 1.425 requisições HTTP no total, 75 amostras por operação.
- Testou páginas de clientes, OS, estoque e financeiro; listagem/isolamento de clientes e peças; criação e consulta de cliente/OS; edição de OS; serviços e peças na OS; e tentativa de consulta cruzada entre empresas.
- Provedores externos e scheduler desativados. Os registros e schemas do teste foram removidos ao final.

As medições usam o cliente HTTP interno do Flask conectado a MariaDB local. Não representam navegador, rede externa, envio de mensagens, usuários humanos ou capacidade de produção. Latências são tempo de resposta observado sob esta carga, incluindo consultas e renderização.

## Resultado final

Todas as 1.425 requisições passaram; 0 erros. As tentativas de acessar cliente e OS de outra empresa retornaram 404 em todas as amostras, e as listagens não continham nomes de empresas vizinhas.

| Operação | Média (ms) | p95 (ms) | Amostras |
|---|---:|---:|---:|
| Cadastro de cliente | 297 | 450 | 75 |
| Listagem de clientes | 118 | 209 | 75 |
| Criação de OS | 553 | 751 | 75 |
| Detalhe de OS | 161 | 217 | 75 |
| Listagem de OS | 141 | 212 | 75 |
| Edição de OS | 303 | 422 | 75 |
| Adicionar serviço à OS | 327 | 441 | 75 |
| Listar serviços da OS | 123 | 189 | 75 |
| Adicionar peça à OS | 404 | 593 | 75 |
| Remover peça da OS | 380 | 584 | 75 |
| Listagem de peças | 126 | 182 | 75 |
| Página de clientes | 306 | 890 | 75 |
| Página de OS | 350 | 808 | 75 |
| Página de estoque | 292 | 529 | 75 |
| Página financeira | 284 | 445 | 75 |
| Consulta cruzada de cliente (404) | 115 | 184 | 75 |
| Consulta cruzada de OS (404) | 120 | 187 | 75 |

Os valores completos por operação, inclusive p50 e máximo, estão em `backups/validation-multitenant-20261117/load-run3/operations.csv` e `results.json`.

## Falhas encontradas e correções

A primeira carga concorrente identificou uma colisão em `MAX(numero) + 1`: dois atendentes da mesma empresa podiam receber o mesmo número de OS. A numeração agora reserva atomicamente o próximo valor na linha da empresa; a migration `20261117_0067` inicializa o contador para os dados existentes.

A repetição intermediária encontrou deadlocks entre a reserva da sequência e a cadeia de auditoria global. O bloqueio compartilhado da empresa agora é adquirido antes da cabeça da cadeia, alinhando a ordem de locks. A carga final repetida passou sem deadlocks.

## Artefatos e limitações

Os artefatos da execução estão em `backups/validation-multitenant-20261117/`. O dump `database-before-0067.sql` é uma cópia local de segurança anterior à migration; mantenha os arquivos desse diretório com permissões restritas.

Este benchmark valida fluxos representativos, isolamento e latência local. Ainda faltam navegador real, celulares, SMTP, WhatsApp oficial, gateway bancário, usuários de assistência técnica e medição de produção com infraestrutura dimensionada.
