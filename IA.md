# Memória técnica do Zokyo para IAs

## Repositório privado, branches e pull de produção — 2026-11-20

- Repositório `PietroTamanini/Zokyo` agora é privado. Branches ativas: `develop` (padrão/desenvolvimento) e `prod` (produção). `prod` deriva do release ativo `4b94b78`; `e06252d` atualiza somente o workflow CI para os nomes novos. `main` foi removida.
- A branch `prod` exige pull request e checks `python`, `node`, `container-security`; exige resolução de comentários, bloqueia pushes diretos, force-push e exclusão. A branch de desenvolvimento continua com CI em pushes e pull requests.
- O antigo `deploy.yml` de Docker foi retirado de `develop`: não correspondia ao Raspberry, que executa release nativo via systemd.
- Instalados no Pi `pull-prod.sh`, unidade/timer systemd, chave de deploy SSH read-only para o repositório privado e regra sudo limitada a iniciar o backup cifrado e reiniciar `zokyo.service`. O timer de um minuto está ativo. Após o merge do PR #13, o marcador de produção avançou para `a12ec87e7b5d3695a52ef0e04f8d82fce84526f6`; o release continua `20261120_4b94b78_rootfallback`, pois a alteração contém apenas testes.
- Evidências no Pi: `zokyo-pull-prod.timer` ativo; execução systemd com `Result=success`; deploy key `170599212`, `read_only=true`; `/healthz` e `/readyz` retornaram `{"status":"ok"}` e `{"database":"ok","status":"ready"}`. O hash de `/usr/local/lib/zokyo/pull-prod.sh` confere com o repositório.
- Testes locais do atualizador: `develop` ignorada, `prod` detectada, deploy simulado passou backup/migration/restart/readyz, e healthcheck falho restaurou o symlink anterior, manteve o SHA e removeu o release incompleto. `bash -n`, `systemd-analyze verify`, `detect-secrets-hook` e `git diff --check` passaram. Não foi executado deploy com mudança de aplicação nem migration real; o timer atual só fez no-op.
- O atualizador agora reconhece mudanças somente em testes/documentação/CI e avança atomicamente o marcador sem restart; uma mudança em arquivos de runtime continua iniciando o deploy. Teste local confirmou que `develop` é ignorada, um commit somente de teste em `prod` não reinicia o app e alteração de runtime em `prod` agenda deploy.
- O PR #13 adicionou somente dois casos de teste para corrigir a cobertura de `prod`. Os três checks (`python`, `node`, `container-security`) passaram; o CI do merge `a12ec87` também passou. CI do `develop` até `beed701` passou. O avanço de SHA no Pi foi observado sem restart: `NRestarts=0`, `/healthz` e `/readyz` saudáveis.

## Atalhos da barra de progresso da OS — 2026-11-21

- Os atalhos de Cliente, Equipamento, Defeito e Valor já possuíam handler de navegação; o ajuste preserva essa ação e melhora a acessibilidade, anunciando o passo atual e quais passos estão concluídos.
- A navegação agora exclui campos ocultos ao escolher o foco, respeita `prefers-reduced-motion` e posiciona cada seção abaixo da barra fixa via `scroll-margin-top`.
- Três testes Node isolados cobrem rolagem suave/reduzida, foco e ausência de destino. Os testes Node relevantes, checagem de sintaxe JavaScript e `git diff --check` passaram. Auditoria visual autenticada não foi executada: este checkout não tem `npm`, browser Playwright nem credenciais E2E.

## Tour guiado e acabamento visual da dashboard — 2026-11-20

- A dashboard organiza primeiro os alertas, atalhos de início e prioridades, deixando indicadores executivos depois dessas ações. O CSS do grupo Atendimento ganhou estados de foco/abertura mais claros e indicadores de expansão sem o caractere textual antigo.
- Adicionado tour acessível de até sete etapas pelos módulos, atalhos, prioridades, visão executiva e ajuda. Ele aparece na primeira visita ao Início, pode ser revisto por `?tour=1` ou na central de ajuda, e a opção de exibição automática fica salva por usuário.
- A preferência usa as colunas `usuarios.dashboard_tour_seen` e `usuarios.dashboard_tour_auto`, adicionadas pela migration `20261120_0069`; migration aplicada em produção no Raspberry Pi, banco confirmado em `20261120_0069` e `flask db check` sem divergências.
- Configurações globais exibe a opção do tour no painel “Dashboard e alertas”; a rota `platform.company_tour` abre a dashboard da assistência selecionada para revisão pelo admin global, e usuários da assistência podem rever o tour pela central de ajuda.
- Auditoria visual Playwright local: desktop 33 aprovados e um caso mobile-only ignorado; compacto/celular/tablet/desktop largo totalizaram 132 aprovados e quatro casos de viewport ignorados. Foram percorridas 25 páginas com checagem de runtime, respostas 5xx, overflow horizontal e axe. Teste adicional validou a acessibilidade do modal do tour. Suíte completa: 1.737 testes e 13 subtestes passaram; cobertura geral 100% (19.543 instruções / 5.034 branches) e modelos/serviços 100% (5.658 / 1.474).

## Filtro de estoque em telas pequenas — 2026-11-20

- Busca e filtros de corredor, prateleira e posição agora ocupam toda a largura útil em celular; os três campos de localização mantêm rótulo e entrada alinhados. A versão do CSS foi atualizada para renovar o cache do navegador.
- Revisão Playwright com o shell CSS real em 320, 390, 768 e 1366 px: sem overflow horizontal. Em 320 e 390 px, busca e filtros de localização ocupam a coluna do formulário. Captura visual em `/tmp/zokyo-stock-filter-mobile-final.png`.
- Esta validação isolou o layout em HTML sintético porque não há credenciais E2E autenticadas configuradas nesta sessão; não foi possível abrir a rota de estoque autenticada. Nenhum teste funcional de estoque foi declarado.

## Formulário de OS em tablets — 2026-11-20

- Entre 601 e 900 px, campos agrupados da ordem de serviço agora usam duas colunas; até 600 px permanecem empilhados para facilitar o toque, e acima de 900 px mantêm a grade original.
- Revisão Playwright do formulário sintético com o CSS real em 390, 600, 768, 900 e 1024 px: respectivamente 1, 1, 2, 2 e 4 colunas, sem overflow horizontal. Captura em `/tmp/zokyo-os-form-tablet.png`.
- A revisão visual autenticada da rota real continua pendente por falta de credenciais E2E nesta sessão.

## Ações de tabela coerentes entre temas — 2026-11-20

- Ações legadas de edição e PDF deixaram o fundo âmbar/roxo sólido e passaram a usar estilo neutro; arquivar/excluir agora usa vermelho suave e marcar como pago/atualizar usa verde suave. As cores de texto acompanham os tokens de cada tema, inclusive no hover, melhorando legibilidade no claro e no escuro.
- Revisão Playwright com os tokens e CSS reais em tema claro e escuro: cinco ações renderizadas, sem overflow; captura em `/tmp/zokyo-row-actions-light.png` e `/tmp/zokyo-row-actions-dark.png`.
- O HTML usado foi sintético; não valida ações funcionais nem substitui a revisão autenticada das tabelas reais.

## Raiz dos subdomínios de empresas sem site publicado — 2026-11-20

- Corrigido o fallback de `djtech.tamanini.dev.br/` e `respawntech.tamanini.dev.br/`: quando o tenant não tem bundle ZIP publicado (modo `builder`, `upload` sem versão ou site desabilitado), usuários anônimos vão ao login e usuários autenticados da própria empresa chegam à dashboard. A checagem central de tenant continua impedindo abrir a raiz de outra empresa com uma sessão alheia.
- Teste com dois tenants e sessões independentes validou redirecionamento anônimo, dashboard do tenant correspondente e bloqueio de acesso cruzado. `tests/test_tenant_sites.py` e `tests/test_small_route_completion.py`: 29 testes e 3 subtestes aprovados localmente; o cenário `builder` sem bundle que reproduziu os dados de produção foi acrescentado após a primeira publicação e aguarda nova CI/deploy.

## Dashboard, desempenho e ajuda contextual — 2026-11-19

- A dashboard passou a consultar somente os quatro campos usados no indicador de tempo médio, sem carregar entidades completas de OS nem clientes associados. O ranking de peças por período agora agrega diretamente no banco e filtra tenant e intervalo semiaberto; a contagem de estoque crítico deixou de executar duas vezes.
- Adicionado menu expansível “Como usar o Zokyo” na dashboard, com atalhos para guias de clientes/equipamentos, OS, estoque, financeiro, agenda e relatórios. A central de ajuda ganhou guias curtos para rotinas de atendimento, equipe, relatórios e portal/notificações, com ajustes de hierarquia visual e layout responsivo.
- Benchmark local com banco sintético isolado (SQLite de teste; 500 clientes, 2.000 OS, 300 peças e 4.000 transações; 20 respostas por rodada): dashboard mediu 94/104 ms na revisão anterior e 69/59 ms na atual. A mediana das médias caiu de ~99 ms para ~64 ms (aprox. 36%), mas a variação por execução é material; isto não representa MariaDB nem carga de produção.
- Validação local: suíte integral **1.734 testes aprovados, 13 subtestes, 3 avisos**; cobertura geral e de modelos/serviços em **100%**; Ruff, `compileall`, Bandit e `git diff --check` aprovados. `pip-audit` está em execução neste momento. Não há Chromium nem credenciais E2E configuradas neste checkout, então não foi possível executar inspeção visual autenticada em navegador. A alteração ainda não foi publicada em produção.

## Busca operacional local e revisão de permissões — 2026-11-19

A busca global `/pesquisar` ganhou interpretação determinística para frases comuns sobre status de OS: atrasadas/vencidas, prontas para retirada, em reparo, aguardando aprovação, em análise e na recepção. A normalização ignora acentos, caixa e alguns prefixos como “mostre”, “buscar” e “listar”; frases não suportadas continuam busca textual comum. Não há chamada a modelo nem promessa de compreensão geral. Testes cobrem sinônimos, recusa de palpites, resultado por status e perfis sem permissão de financeiro, OS e pesquisa.

Durante a revisão, identifiquei que a busca textual global montava resultados financeiros independentemente de `financeiro.view`. Agora cada categoria só consulta e serializa resultados quando o usuário possui a permissão do módulo; a permissão `pesquisa.view` já é aplicada pelo controle central de rotas. Sem alteração de schema. Aceitação final: **1.732 testes, 13 subtestes, 3 avisos; 19.496 instruções e 5.028 branches com 100%**, com modelos/serviços também em 100% (**5.653 instruções, 1.474 branches**). Os 51 testes de `tests/test_natural_search.py` e `tests/test_pages_smoke.py` passaram; Ruff, Bandit HIGH e pip-audit também passaram. CI `44657797567` terminou verde em todos os jobs.

Publicado no Raspberry Pi em `/home/tamanini/sites/Zokyo/releases/20261119_1a64bdd_opssearch`; serviço ativo e `/healthz`, `/readyz`, logins DJTech/Respawn Tech retornaram 200. `flask db current` permaneceu em `20261118_0068 (head)` e `flask db check` não encontrou operações pendentes. Os hashes de `app/routes/pages.py` e `app/services/natural_search.py` no Pi correspondem ao commit. Não houve teste com sessão real autenticada ou inspeção visual da área privada após esta alteração.

O checklist também foi sincronizado com funcionalidade previamente existente: painel global `/platform/operations` e API admin `/api/operations/status`. Esse painel é interno e não equivale a uma página pública de status ou monitor externo.

## Validação contínua e correções locais — 2026-11-19

Suíte completa aprovada no runtime de produção Python 3.13, imagem `zokyo-app:latest`, com workspace gravável: **1.687 testes, 13 subtestes, 3 avisos, 531,70 s** (antes dos testes de cobertura adicionais). A suíte integral em Python 3.14.10, antes dos três casos adicionais do proxy: **1.717 testes, 13 subtestes, 3 avisos, 486,22 s**. Cobertura combinada com retestes direcionados: **100% de 19.475 instruções e 5.018 branches**. Corrigi quatro falhas iniciais: dois testes precisavam de workspace gravável, um mock de `Path.stat` era incompatível com Python 3.13, e migration `20261102_0036` usava `ALTER COLUMN` não suportado pelo SQLite. A migration usa `op.batch_alter_table`; o mock intercepta somente o arquivo simulado como removido. A CI de `5afb772` apontou 99,44%; testes adicionais cobrem branches de senha temporária, resolução de tenant, chave de backup protegida, entrypoints de backup/restore e proxy HTTP standalone do Respawn. **79 testes focados passaram na imagem Python 3.13** após os ajustes finais. CI Python 3.11 do commit `66a7faa` confirmou o total integral: 1.721 testes e cobertura 100% em 19.475 instruções e 5.018 branches.

Importador externo SQLite/MySQL usa SQLAlchemy Core e identificadores refletidos (sem interpolação de nomes em SQL); os testes cobrem limites de linhas e nomes hostis. O benchmark multiempresa usa CSRF aleatório por worker e segredo Flask efêmero, e limpa variáveis de integração antes de criar a aplicação. O proxy Respawn agora valida que `PANEL_API` usa somente HTTP/HTTPS e tem hostname antes de chamar urllib; os testes negam `file://`, host vazio e URL malformada. A consulta sintética encontrou limite de OS divergente entre front e API; limite alinhado para 10 dígitos no servidor, HTML e JavaScript, com 26 testes focados aprovados e publicação `20261119T185222Z_oslimit`. Bandit rodado também em `respawn-tech/` passou sem findings. O benchmark de carga real segue apenas local e usa schema descartável.

Validações após as alterações: Ruff, `compileall`, Bandit (sem findings), pip-audit (nenhuma vulnerabilidade conhecida), `git diff --check`; Node verificou sintaxe em 18 arquivos, 13 testes de validadores e 3 testes de localização de estoque. Não rodar `ruff check .` com `.verify-pytest-deps/` presente: esse diretório temporário foi removido após a suíte. A tentativa inicial Python 3.13 em volume somente leitura não é resultado válido; usar a rodada gravável descrita acima.

CI de 2026-11-19 encontrou `CVE-2026-85091` (HIGH) no `zlib1g` da base Debian. `Dockerfile` passou a executar `apt-get upgrade` antes de instalar dependências. Build local atualizou para `1:1.3.dfsg+really1.3.1-1+deb13u1`; Trivy 0.69.3 e CI do commit `f121256` (job container-security) examinaram a imagem com a política de HIGH/CRITICAL e `ignore-unfixed`, sem findings. A execução Python CI `f121256` foi cancelada enquanto cobria o commit ainda sem os testes adicionais; aguardar o novo workflow após o push. SSH via LAN não alcança o Pi nesta rede; o alias `zokyo-pi` pelo Cloudflare Tunnel conecta, embora tenha apresentado intermitência.

Deploy via tunnel concluído: release `/home/tamanini/sites/Zokyo/releases/20261119_f121256`, sem migration de banco. `.venv` aponta para instalação compartilhada, `.env` aponta para a configuração preservada do release anterior e `instance` para storage persistente. Preservei `20261118_1540_sqlhardening` para rollback. O primeiro teste rápido fez rollback por não aguardar startup; repeti com espera de até 30 segundos e o deploy final passou. Gunicorn active; `/healthz` e `/readyz` locais 200; MariaDB continua em `20261118_0068` e `flask db check` sem operações. Backups automáticos MariaDB/storage do dia 19 terminaram com sucesso antes do deploy. O proxy standalone Respawn também foi atualizado em `/opt/respawn-tech/public/releases/20261119T184500Z_bf30691`, com release anterior preservado; depois, a correção do limite da consulta foi publicada em `/opt/respawn-tech/public/releases/20261119T185222Z_oslimit`, também mantendo o release anterior. A validação de configuração `PANEL_API` recusa esquemas que não sejam HTTP(S); `respawn-public.service`, `/`, `/os/` e os endpoints públicos retornaram sucesso após reinício.

## CI: comando de migration — 2026-11-19

A execução Python 3.11 do workflow `bf30691` passou testes e cobertura em 100%, mas falhou no passo `Validate migrations command`: a etapa iniciava a aplicação dev com SQLite sem `ZOKYO_TEST_MODE=1`, e a guarda de backend corretamente recusou. O workflow agora define esse modo somente nessa validação de migration. Reproduzi localmente `db current` e `db upgrade` numa base SQLite temporária de teste; a cadeia inteira terminou em `20261118_0068`. A CI do workflow corrigido está pendente.

## CI e falsos positivos do scanner — 2026-11-19

No commit `19934d5`, o CI passou **1.721 testes, 13 subtestes e 3 avisos**, cobertura integral de 100%, validação das migrations, readiness, upgrade limpo em MariaDB, concorrência, carga e templates. A carga de smoke fechou 200/200 respostas, zero erros, média 52,0 ms e p95 97,6 ms. O único passo reprovado foi `detect-secrets`: 11 candidatos em documentação e exemplos/credenciais sintéticas. Revisei os novos registros, classifiquei os seis falsos positivos não cobertos por pragmas como `is_secret=false` no baseline, adicionei pragmas às strings sintéticas e rodei o hook localmente com sucesso. O workflow `44630218456`, no commit `66a7faa`, confirmou o baseline e terminou com todos os jobs verdes; nenhum valor real de produção foi inserido no baseline nesta revisão. O smoke MariaDB nesse commit mediu média de 64,1 ms e p95 de 121,6 ms.

## Inspeção pública em Chrome headless — 2026-11-19

Chrome 157 abriu seis páginas públicas (login Zokyo, DJTech, Respawn Tech, site Respawn, consulta OS e site Tamanini Dev) em 390×844, 768×1024 e 1366×900: 18/18 carregadas, sem overflow horizontal, erros JS/console, falhas de rede ou respostas 4xx/5xx. Após rolagem, as imagens `loading=lazy` carregaram; menu Respawn alternou `aria-expanded` e input de OS com 11 dígitos apresentou aviso client-side. Nenhum dado de cliente foi usado. Capturas e relatório: `/home/pietro/Backups/Zokyo/ui-audit-20261119/`. `tests/e2e/public_pages.spec.js` passou 20/20 com Chrome e dependências temporárias verificadas pelo lockfile; Axe não reportou impacto sério/crítico WCAG 2 A/AA. Também executei auditoria Axe em Respawn home/OS e Tamanini: 9/9 viewports aprovados. Corrigi o teste para aplicar `X-Forwarded-For` somente same-origin. Limite: autenticação/páginas internas não foram testadas. Impressão de PDF, dark mode página a página e pesquisa com usuários seguem pendentes.

## E2E público e CI final — 2026-11-19

O Playwright público, executado em Chrome e dependências temporárias verificadas pelo lockfile, passou **20/20 casos em cinco viewports**. O primeiro run mostrou que o teste espalhava `X-Forwarded-For` para o beacon cross-origin; restringi o cabeçalho ao mesmo origin. O teste corrigido passou e os CIs `44639526136` (`40bbc07`) e `44639916197` (`4a6cdfb`) concluíram verdes. Axe também passou 9/9 páginas/viewports de Respawn home/OS e Tamanini sem violações sérias/críticas WCAG 2 A/AA.

## Recuperação de senha revisada — 2026-11-18

Suíte focada aprovada: 11 testes entre `test_password_reset.py`, `test_auth_config_whatsapp_edges.py` e `test_services_models_contracts.py`. O fluxo gera token aleatório de uso único, grava só SHA-256, valida TTL/usuário ativo, exige senha forte, incrementa `security_version`, revoga sessões e consome todos os tokens pendentes; respostas de pedido não enumeram e-mails. Os endpoints públicos da produção `/recuperar-senha` e `/redefinir-senha/token-invalido` responderam 200 e 302 de volta à solicitação, respectivamente. SMTP de teste já havia sido aceito, mas não foi enviado reset de conta real nem verificado recebimento em caixa de entrada nesta etapa; manter esse item como pendência de piloto.

## MariaDB local restrito a loopback — 2026-11-18

O listener da MariaDB da estação de desenvolvimento foi alterado de `0.0.0.0`/`::` para apenas `127.0.0.1:3306`. A alteração em `/etc/my.cnf.d/server.cnf` foi só `bind-address=127.0.0.1` dentro de `[mysqld]`; backup original em `/etc/my.cnf.d/server.cnf.before-loopback-20261118`. `my_print_defaults mysqld` confirmou a opção resolvida, `systemctl is-active mariadb` retornou `active`, `ss` mostrou apenas loopback e `mariadb --protocol=socket -N -e 'SELECT 1'` retornou `1`. Nenhum dado ou schema foi alterado. O diretório de release/produção não foi afetado.

## Continuação de auditoria — acesso, contas e MariaDB local, 2026-11-18

Após login no Cloudflare Access, SSH voltou a funcionar. Produção: Zokyo, Nginx, MariaDB, Redis e cloudflared ativos; MariaDB escuta apenas em `127.0.0.1:3306`. Conferi sem expor credenciais que existem quatro contas admin ativas: os dois donos exigem troca de senha; as contas de Pietro via aliases Gmail estão separadas por empresa e têm TOTP ativo. No momento da inspeção inicial, a estação de desenvolvimento escutava em todas as interfaces e não tinha containers Docker nem clientes TCP conectados; o listener foi então restrito conforme o bloco acima. `npm` não está instalado, mas os equivalentes locais foram executados diretamente: 18 arquivos JS sem erro de sintaxe, 13 testes de validadores e cobertura V8 integral dos dois módulos, além de 3 testes de localização de estoque, todos aprovados. `production-check --strict-integrations` segue bloqueado somente por credenciais Meta ausentes.

## Hardening de SQL publicado em produção — 2026-11-18

Release atual `/home/tamanini/sites/Zokyo/releases/20261118_1540_sqlhardening`, criado como cópia com hard links do release anterior, com substituição atômica de apenas os dois arquivos alterados: `app/services/external_database_importer.py` e `app/services/privacy_encryption_audit.py`. Os backups originais têm modo 0600 em `/home/tamanini/backups/zokyo-deploy-20261118/`; releases `20261118_1529_enumfix` e `20261118_0068` permanecem para rollback. Nenhuma migration foi necessária (`flask db check`: sem operações novas). Após restart, `zokyo.service` ficou ativo; `/healthz`, `/readyz`, DJTech, Respawn Tech e `respawn.tec.br` responderam 200 com HTTPS verificado. A auditoria real de privacidade no MariaDB mostrou 0 campos legados em claro e 0 ciphertexts ilegíveis. Suíte local focada final: 78 testes passaram; Ruff, compilação e `git diff --check` passaram. A suíte completa pré-deploy foi 1.659 testes/13 subtestes/3 avisos. `production-check --strict-integrations` continua apontando só as configurações/credenciais ausentes da WhatsApp Cloud API.

## Correção de enumeração de e-mails — produção, 2026-11-18

Os endpoints autenticados de criação de usuário e convite agora usam mensagens genéricas para conflito de unicidade e limite de 20 operações por hora/IP, preservando a unicidade global. Testes: 11 aprovados em `test_route_edges.py` e `test_operational_utils_contracts.py`; Ruff, `compileall` e `git diff --check` passaram. O patch foi publicado primeiro em `/home/tamanini/sites/Zokyo/releases/20261118_1529_enumfix` e mantido no release atual `20261118_1540_sqlhardening`; o release base `20261118_0068` permanece intacto para rollback, e o arquivo original está preservado com modo 0600 em `/home/tamanini/backups/zokyo-deploy-20261118/usuarios.py.before-enumfix`. Sem migrations: `flask db check` não detectou operações. Serviço `zokyo` ativo; `/healthz`, `/readyz` e logins dos dois tenants retornaram HTTP 200 após restart. `production-check --strict-integrations` continua reprovando somente pela ausência das três credenciais/configurações da WhatsApp Cloud API. A rota foi comparada com a produção antes do deploy; a alteração aplicada foi limitada a este arquivo.

## Publicação do site Respawn e estado do navegador — 2026-11-18

O site novo da pasta `respawn-tech/` foi publicado no domínio próprio `https://respawn.tec.br/` pelo serviço isolado `respawn-public.service`, no Raspberry Pi. Versão atual `/opt/respawn-tech/public/releases/20261118T015140Z`; a seção de contato exibe o botão “Chamar no WhatsApp” sem mostrar o telefone e sem ação de ligação. O serviço antigo `respawn-tech.service` permanece ativo e atende `/admin`, `/api/` e `/uploads/`; Nginx encaminha a consulta pública de OS ao proxy Python, que informa `PANEL_ORGANIZATION=respawntech`. Backup da configuração Nginx anterior está em `/etc/nginx/sites-available/respawn.tec.br.bak-20261118T010732Z`.

Smoke externo em 2026-11-18: HTTPS válido e HTTP 200 para `/`, `/os/`, `/admin`, CSS, JS, imagem WebP e `www.respawn.tec.br`; Chrome headless isolado abriu a página atual. A consulta encaminhou ao backend e rejeitou dados sintéticos inexistentes (400 esperado); nenhum pedido real foi consultado. Serviços Python, Node, Nginx, Cloudflared e Zokyo ativos.

## Subdomínios de tenant temporários — 2026-11-18

Para contornar o certificado dos domínios profundos, o domínio base da plataforma e o fallback `TENANT_BASE_DOMAIN` foram alterados para `tamanini.dev.br`. `djtech.tamanini.dev.br` e `respawntech.tamanini.dev.br` têm DNS/certificado Cloudflare válidos; os domínios das organizações foram atualizados para esses hosts. Alterações globais e por empresa foram registradas na cadeia de auditoria. Em 2026-11-18, removi da zona Cloudflare o wildcard DNS `*.zokyo.tamanini.dev.br`, pois nenhuma empresa ativa usava esse namespace; os hosts antigos agora retornam NXDOMAIN. O wildcard foi removido do DNS, do Nginx e do ingress Cloudflare Tunnel; os dois hosts citados também têm bloqueio exato HTTP 410 no Nginx. Backups das configurações estão em `/home/tamanini/backups/zokyo-audit-20261118/`. O wildcard `*.tamanini.dev.br`, os domínios atuais e `zokyo.tamanini.dev.br` foram preservados. O Universal SSL Free não cobre profundidades maiores que um nível ([limitação oficial](https://developers.cloudflare.com/ssl/edge-certificates/universal-ssl/limitations/)). Registro para rollback DNS: `/home/tamanini/backups/zokyo-audit-20261118/dns-wildcard-zokyo-before-removal.txt`.

Verificação final: `get_base_domain()` retorna `tamanini.dev.br`; resolução central associa os dois hosts exatamente a DJ-Tech e Respawn Tech. Os três domínios HTTPS atuais responderam 200 com certificado verificado. A variável de ambiente no disco também foi atualizada; não houve restart porque o valor persistido no banco já é lido dinamicamente e a resolução foi conferida em produção. Para voltar ao domínio `zokyo.com.br`, será necessário atualizar o domínio base e os registros/certificados depois de adquirir e configurar a zona.

## Troca de senha obrigatória no primeiro acesso — 2026-11-18

Campo `usuarios.must_change_password`, migration `20261118_0068`, tela `/primeiro-login/senha` e bloqueio geral de rotas web/API enquanto a senha temporária não for trocada. Login com 2FA conclui o desafio antes de aplicar a exigência. A troca valida a política forte, encerra sessões existentes e exige novo login. Contas criadas sem senha manual e redefinições administrativas usam a flag; alteração administrativa de senha também exige troca. Recuperação por token e alteração autenticada limpa a flag.

Implantado no Raspberry Pi como release `/home/tamanini/sites/Zokyo/releases/20261118_0068`; migration aplicada e `flask db check` sem divergências. Backup MariaDB restrito: `/home/tamanini/backups/zokyo-deploy-20261118/database-before-0068.sql.gz` (SHA-256 `f5445a81ba08d4e1046ac69b53e47932fefeed20c197960e16242a56fc511f35`), `.env` guardado em arquivo 0600 separado. Após restart, `/healthz` e `/readyz` retornaram 200. Testes focados: 40 passaram (`test_auth`, ações de administração e `test_route_edges`); Ruff e `git diff --check` passaram. Conferência de produção em 2026-11-18: quatro contas administrativas ativas existem (donos com troca obrigatória de senha; duas contas Pietro via aliases, cada uma vinculada a uma empresa, já com TOTP). Não copiar senhas ou endereços completos para esta memória.

## Carga concorrente multiempresa e migration 0067 — concluído, 2026-11-17

Benchmark local descartável MariaDB: 5 empresas, 25 usuários sintéticos, 12 concorrentes, 3 ciclos e 1.425 requisições. A primeira carga achou colisão em `MAX(numero)+1`; uma repetição encontrou ciclo de locks entre reserva de sequência e auditoria. A sequência agora é reservada por update atômico da linha da empresa, gravações diretas/importações avançam o contador, e o log trava a organização antes da cabeça global da cadeia. Repetição final: zero erros/deadlocks, listagens isoladas e consulta cruzada negada. [Medições completas e limites](docs/BENCHMARK_MULTIEMPRESA_2026_11_17.md).

Migration `20261117_0067` adiciona/backfill `organizations.next_os_number`; foi aplicada ao MariaDB local após dump protegido. O app local foi reconstruído/recriado, `/healthz` e `/readyz` responderam 200, `flask db check` não encontrou divergências. A base operacional local estava vazia (zero empresas/OS); o backfill com números existentes foi coberto por fixture SQLite descartável. [Evidência da migration](docs/MIGRACAO_LOCAL_2026_11_17_0067.md).

Aceitação: suíte completa **1.651 testes, 10 subtestes, 3 avisos, 508,21 s**, mais testes focados de configuração e migration aprovados. Cobertura combinada **100% (19.160 linhas, 4.928 branches)**; o harness de carga isolado é excluído da métrica e foi executado diretamente em MariaDB. Ruff, `git diff --check`, sintaxe JS (18 arquivos), 13 testes de validadores, 3 testes de localização e cobertura V8 passaram. npm/Playwright não estão instalados; não houve teste de navegador real.

## Auditoria dos SQLs textuais multiempresa — concluída, 2026-11-17

Revisei SQL textual de estoque/peças da OS, relatórios de custo e backup. Vínculos operacionais verificam explicitamente a empresa da OS e da peça; compras também confere cliente. Um teste com relação inconsistente entre duas empresas recebe 404 e confirma que saldo e associação não mudam. Exceções globais (rate limit, readiness, métricas/admin e auditoria de criptografia pelo CLI) foram identificadas e descritas. [Escopo e limites](docs/ESCOPO_TENANT_CENTRAL.md).

Suíte integral: **1.647 testes, 10 subtestes, 3 avisos; cobertura combinada 100% em 224 arquivos (19.114 linhas, 4.912 branches)**. Ruff, Bandit `-ll` e `git diff --check` passaram. Alteração apenas em teste; não houve rebuild, mudança de schema ou migration. Imagem ativa segue `sha256:f03bd4a5e32fd1d538b7dd5b865aa6cefa00eee5560f54ec7487ac32d46d6b6b`. Evidências em `backups/validation-tenant-raw-sql-20261117/`.

## Auditoria do escopo multiempresa — concluída localmente, 2026-11-17

O listener central agora registra todos os modelos ORM com `organization_id`; foram adicionados dez modelos que antes escapavam do critério global. As rotas de serviços e desconto da OS também restringem a busca à empresa ativa, o catálogo de serviço é tenant-scoped e perfil consulta é recusado antes da consulta de escrita. Teste estrutural compara os mappers para evitar novas omissões. [Detalhes, limites e evidências](docs/ESCOPO_TENANT_CENTRAL.md).

Aceitação naquele checkpoint: **1.646 testes, 10 subtestes, 3 avisos; 100% de cobertura em 224 arquivos (19.114 linhas e 4.912 branches)**. A revisão textual de SQL acima elevou a suíte para 1.647 testes, mantendo a cobertura. Ruff, Bandit `-ll`, `git diff --check` e healthchecks locais passaram. Imagem ativa `sha256:f03bd4a5e32fd1d538b7dd5b865aa6cefa00eee5560f54ec7487ac32d46d6b6b`; imagem anterior preservada como `zokyo-app:before-tenant-scope-audit-20261116`. Banco permaneceu em `20261116_0066`; sem migration.

## Itens de serviço e ranking de rentabilidade — concluído localmente, 2026-11-16

A API de serviços da OS persiste itens individualizados; `/relatorios/rentabilidade-servicos` apresenta lucro/margem estimados com rateio de custos diretos por participação no faturamento da OS. OS antigas permanecem sem itens inferidos. A exportação LGPD inclui as linhas. Migration `20261116_0066` aplicada localmente após backup/restore ensaiado; 58 tabelas e 36 linhas preexistentes mantiveram os hashes. `db check` e serviços locais saudáveis. [Procedimento](docs/MIGRACAO_LOCAL_2026_11_16_0066.md), [contrato e limites](docs/RENTABILIDADE_SERVICOS.md).

Aceitação naquele checkpoint: **1.645 testes Python, 10 subtestes e 3 avisos; cobertura 100% de linhas e branches em 224 arquivos (19.112 linhas e 4.912 branches)**. A auditoria multiempresa posterior acima elevou a suíte a 1.646 testes e 19.114 linhas cobertas. Testes focados, MariaDB 11 descartável, Ruff, Bandit `-ll`, compilação e `git diff --check` passaram. Relatórios em `backups/validation-service-profitability-20261116/`. A estimativa de rentabilidade requer homologação dos critérios com o financeiro.

## Perfis e distribuição de OS por especialidade — implementação e testes, 2026-11-16

`/usuarios` cadastra especialidades e limite de OS abertas por técnico; `/agenda` aceita atribuição manual em lote ou automática. A automática prioriza especialistas pelo tipo de equipamento, usa generalistas como fallback, equilibra menor carga e respeita o limite. IDs estáveis ligam OS a usuários; nomes legados ambíguos ficam sem vínculo. [Contrato e limites](docs/ATRIBUICAO_OS.md).

Aceitação: **1.636 testes Python, 10 subtestes e 3 avisos; cobertura integral combinada 100% de linhas e branches em 221 arquivos (19.027 linhas e 4.898 branches)**. Trinta e quatro testes focados, Ruff, Bandit `-ll`, compilação e MariaDB descartável passaram. Evidências em `backups/validation-technicians-20261116-final-current/` e `backups/migration-20261116-0065/`. Migration local aplicada e documentada em [MIGRACAO_LOCAL_2026_11_16_0065](docs/MIGRACAO_LOCAL_2026_11_16_0065.md). Homologação com assistência real permanece pendente.

## Solicitação e recebimento interno de compras — concluído localmente, 2026-11-16

`/compras-pecas` agora registra uma peça por solicitação, exige aprovação administrativa e permite recebimento integral. A operação cria lote ligado ao fornecedor, movimentação auditável e atualiza saldo/custo médio em uma transação. Tenant, status e papel são verificados; pedidos não são enviados nem pagos pelo Zokyo. Sem cotação formal, múltiplos itens ou recebimento parcial. [Contrato](docs/COMPRAS_PECAS.md).

Migration `20261116_0064` aplicada ao banco local após backup e ensaio MariaDB restaurado. Snapshot confirmou 55 tabelas/36 linhas antigas com hashes idênticos; schema sem diff; app, DB, Redis e painel healthy. [Evidências](docs/MIGRACAO_LOCAL_2026_11_16_0064.md). Aceitação: 1.601 testes integrais e 19 focados; cobertura combinada 100% em 18.814 linhas/4.820 branches, 218 arquivos.

## Histórico de preços por fornecedor — concluído localmente, 2026-11-16

Relatório `/relatorios/precos-fornecedores` mostra o custo unitário do lote recebido mais recentemente para cada par peça/fornecedor, com busca e paginação. A escolha desempata por ID. Lote, peça e fornecedor precisam pertencer à mesma empresa; acesso exige `relatorios.view`. Valores são referências históricas e não cotações vigentes; nenhuma compra, quantidade ou custo é alterado. [Contrato e limites](docs/PRECOS_FORNECEDORES.md).

Aceitação final após essa mudança: **1.581 testes Python, 10 subtestes, 3 avisos; 18.609 linhas e 4.790 branches em 215 arquivos, 100%, sem linhas/branches ausentes ou parciais**. O serviço novo ficou em 13/13 linhas e 2/2 branches. Ruff, Bandit `-ll`, compilação e MariaDB 11 descartável passaram. Relatórios exclusivos em `backups/validation-supplier-prices-20261116-final/` (ignorados pelo Git). O projeto de ensaio foi removido sem tocar volumes locais.

Imagem local atualizada e ativa com o relatório: `sha256:c14317d023eafc0329c88606b7e87327a7d84ae57b9b2c79dbbe668f416dc82e`. Imagem anterior preservada como `zokyo-app:before-supplier-prices-20261116` (`sha256:4f2f068e3926e0d1786525b7b71917d2ea92b613381a0ef57f10e28d3fa72ce2`). Sem migration; schema permaneceu em `20261116_0063`. App local healthy, rota presente, `/healthz` e `/readyz` 200; o banco local não tinha usuário de assistência ativo para testar a página autenticada. A rota autenticada foi coberta com duas empresas fictícias no MariaDB descartável.

## Satisfação, migration e aceitação daquele checkpoint — 2026-11-16

Link público manual de avaliação após entrega, uso único e expiração/revogação conforme o portal. Só guarda totais mensais por empresa; sem nota individual, comentário ou ligação entre resposta e OS; os indicadores ficam ocultos abaixo de cinco respostas. Não envia mensagens. [Contrato](docs/SATISFACAO_CLIENTE.md).

Migration `20261116_0063` aplicada ao MariaDB local. Backup final protegido em `backups/migration-20261116-0063/`; restore de MariaDB 11 ensaiado antes, upgrade e `flask db check` aprovados. Snapshot antes/depois confirmou as mesmas 55 tabelas antigas e 36 linhas com hashes SHA-256 idênticos. Container e rede descartáveis removidos sem tocar volumes operacionais. App e painel locais saudáveis; revisão `20261116_0063`; `/healthz`, `/readyz`, `/cliente`, JS de estoque e `/` do painel responderam 200. Scheduler e `create_all` continuam desativados.

Imagem ativa `sha256:4f2f068e3926e0d1786525b7b71917d2ea92b613381a0ef57f10e28d3fa72ce2`; imagem anterior preservada como `zokyo-app:before-feedback-20261116` (`sha256:52942a426cf3096cd10c8e5989c9aa42b848620294d1a01001d63b756ea83fc4`). Sem publicação remota, provedor externo ou envio real. Backup local é SQL não criptografado, protegido por permissões locais; backup externo criptografado e teste de recuperação externa continuam pendentes.

Naquele checkpoint foram 1.580 testes Python e cobertura de 18.587 linhas/4.788 branches em 214 arquivos, todos a 100%. A aceitação foi ampliada na etapa de preços por fornecedor acima. [Inventário do checkpoint](docs/INVENTARIO_SATISFACAO_COBERTURA_2026_11_16.md), [procedimento local](docs/MIGRACAO_LOCAL_2026_11_16.md).

## Confirmações de coleta — concluído localmente, 2026-11-16

Eventos `coleta_agendada`, `coleta_cancelada`, `coleta_concluida` preparam confirmações de e-mail/WhatsApp na transação da coleta, sem commit próprio ou I/O externo. Contatos e vínculos são validados; templates/contexto não incluem endereço nem observações. Cancelar/concluir usam bloqueio de linha no MariaDB e evitam duplicar uma ação já realizada. Confirmações de agendamento pendentes ficam `superseded` após cancelar/concluir; UI e backend recusam reenvio. Registros enviados/em processamento são preservados. [Contrato](docs/CONFIRMACOES_COLETA.md).

Templates têm fallback sem seed. A versão mais recente inativa bloqueia novas confirmações daquele canal. A API administrativa aceita `active` booleano (padrão `true`; texto como `"false"` é recusado). Essa desativação é aplicada a novas confirmações de coleta; eventos legados de OS conservam a política anterior. A conclusão também mantém o evento existente de abertura da OS. Não é módulo de entrega física nem lembrete recorrente. Na entrega dessa mudança o schema estava em `20261114_0062`; a migration posterior de satisfação avançou para `20261116_0063`.

Aceitação final limpa: **1.559 testes e 10 subtestes aprovados, 3 avisos conhecidos; 18.486 linhas e 4.758 branches em 211 arquivos Python, 100%, sem linhas ou branches ausentes/parciais.** Relatórios: `backups/validation-collections-20261115/tests-final.log`, `.coverage-python-final`, `coverage-final.txt` e `coverage-final.json`. O teste MariaDB 11 descartável executou os fluxos anteriores e concorrência: dois cancelamentos geraram uma confirmação por canal; duas conclusões criaram uma OS e uma confirmação por canal; controle de canal pela API passou. O ambiente de ensaio foi removido sem apagar volumes operacionais.

Imagem local `52942a426cf3` ativada e saudável. Revisão operacional confirmada em `20261114_0062`; `/healthz`, `/readyz`, `/cliente` e asset JS responderam 200. Scheduler e criação automática de schema continuam desativados. A imagem anterior `03a5183d05f9` foi preservada como `zokyo-app:before-collections-20261115`. Nenhum provedor, envio real ou banco de cliente foi usado. Evidências adicionais e limites em [confirmações](docs/CONFIRMACOES_COLETA.md) e nos logs em `backups/validation-collections-20261115/` (ignorados pelo Git).

## Localização física e painel local atualizado — 2026-11-15

Lote concluído sem provedor externo: endereço principal de peças por corredor/prateleira/posição, campos opcionais normalizados (50 caracteres), localização livre preservada, edição parcial/limpeza, filtros combinados em tela/API, paginação, detalhe/mobile e CSV. Não controla saldos por endereço/unidade serializada. [Contrato](docs/LOCALIZACAO_ESTOQUE.md). Auditoria da API corrigida: edição ocorre na atualização, não na criação. Três testes JS dos modais adicionados a `npm run test:unit`.

**Banco local agora em `0062` e imagem atual do painel ativada**, com autorização existente. Backup final protegido, upgrade `0061` → `0062` e conferência de hashes/quantidades nas 55 tabelas anteriores, campos novos nulos e metadata sem diff. App/site/banco/Redis saudáveis; healthz/readyz/cliente/JS 200, fonte da imagem corresponde ao repositório. Scheduler/create_all desativados. [Procedimento](docs/MIGRACAO_LOCAL_2026_11_15.md). Isso substitui os registros históricos abaixo que dizem que imagens atuais não foram publicadas ou migration não foi aplicada. Não houve implantação remota.

**Aceitação exclusiva: 1551 testes, 10 subtestes, 3 avisos conhecidos, 448,28s; 18426/18426 linhas e 4730/4730 branches em 210 arquivos, 100%, zero ausências/parciais/exclusões novas. Domínio: 5185 linhas/1322 branches, 100%.** Dados persistentes `backups/validation-stock-20261115/`, `.coverage-python`, `coverage.json`, `coverage.txt`, `tests.log`, versões/logs e manifesto; ignorado pelo Git, 0700/0600. [Inventário](docs/INVENTARIO_ESTOQUE_COBERTURA_2026_11_15.md). Não combinar primeira rodada falha ou rodadas /tmp interrompidas. Ruff, compilação Python/121 Jinja, Bandit HIGH, sintaxe de 18 JS e 16 testes JS (trava V8 só nos 2 validadores) aprovados. Sem cobertura JS global, navegador ou CI remoto.

Reinicialização durante execução apagou /tmp/venv e parou containers. Ambiente refeito; imagem preliminar não iniciou e foi reconstruída sem cache; imagem ativa `03a5183d05f9`. A antiga `eedc9c2e9716` não estava disponível para tag; não afirmar rollback por essa imagem. Nova imagem exclui diretórios privados/instance/.env/backups; ausência conferida. Artefatos finais persistidos no projeto. Backup local é SQL não criptografado, sem destino externo. Banco/rede descartáveis removidos. Teste antigo de produtividade estabilizado com relógio fixo, aprovado em UTC/São Paulo; não alterou política de fuso do produto. Cobertura não substitui homologação comercial/estoque real.

## Migration local autorizada e relatórios — continuação 2026-11-14

O proprietário autorizou explicitamente a migration. **Banco Compose local `zokyo` agora em `20261114_0061`**, atualizado de `0058` passando por `0059` e `0060`. Backup SQL consistente, restore ensaiado em MariaDB isolado, upgrade e metadata sem diff; depois pausa de app/site, novo backup final, migration operacional e conferência de hashes/quantidades nas 54 tabelas anteriores. Registros preservados, campos novos nulos, equipamentos vazio. App/site reiniciados e saudáveis, healthz 200. [Procedimento e limites](docs/MIGRACAO_LOCAL_2026_11_14.md). Esse registro substitui as afirmações históricas abaixo de que a migration não foi aplicada.

Evidências privadas em `backups/migration-20261114-0061/` (ignorado pelo Git), diretório 0700/arquivos 0600, manifesto SHA-256. Backup local SQL sem criptografia, sem cópia externa; não é recuperação integral. Restore exigiu administrador temporário para preservar definidores de triggers. Banco/rede do ensaio removidos. O script de conferência arquivado exige origem 0058 e **não deve ser repetido** no banco atualizado. Imagens dos serviços existentes não foram reconstruídas: publicação do código continua separada da atualização de schema.

Correção subsequente de relatórios no repositório: lucro projetado usa a mesma regra financeira de custos históricos, mão de obra e comissões pagas, sem canceladas/excluídas; composição/margem em HTML/XLSX/PDF. Tempo médio considera apenas entregues com datas efetivas válidas e informa amostra. Consultas explicitam tenant. [Regras](docs/RELATORIOS_METRICAS.md). Dois testes novos; dez direcionados passaram. Aceitação MariaDB isolada dos relatórios (R$ 135, margem 67,5%, 6h), com fluxos anteriores, aprovada; container/rede removidos. **Aceitação final: 1546 testes, 10 subtestes, 3 avisos conhecidos, 433,05 s; 18344/18344 linhas e 4704/4704 branches, 208 arquivos, 100%, sem ausências/parciais/exclusões novas. Domínio 5158 linhas/1310 branches, 100%.** Dados exclusivos `/tmp/zokyo-report-integrity-accepted-20261114`, sufixos `-coverage.json`/`-coverage.txt`/`-tests.log`. [Inventário](docs/INVENTARIO_RELATORIOS_COBERTURA_2026_11_14.md). Ruff, compilação Python/121 Jinja, Bandit HIGH, sintaxe JS e trava V8 (13 testes) aprovados. Sem navegador/CI remoto ou cobertura JS global. Não misturar rodadas anteriores. Sem migration nova nesta correção, sem publicação de imagem ou provedor externo.

## Modelos de laudo classificados — 2026-11-14

Continuação sem provedor externo: categorias opcionais de equipamento/serviço nos modelos versionados, seleção automática por especificidade, validação de compatibilidade, fotos obrigatórias por perfil e indicação real de pendências no editor. Novos perfis exigem ao menos uma foto; listas vazias legadas continuam com cinco fotos padrão. Troca de equipamento após rascunho impede finalização incompatível. Snapshot final inclui categorias/política, revisões copiam serviço e exportação do titular inclui o campo. Não gera conteúdo técnico automaticamente. [Contrato e evidências](docs/MODELOS_LAUDO.md), [inventário](docs/INVENTARIO_MODELOS_COBERTURA_2026_11_14.md).

**Migration `20261114_0061` obrigatória antes de atualizar banco existente**, sucede `0060`, campos opcionais, sem reescrever snapshots/fotos legados. Downgrade recusa perda de classificações. Não aplicada no banco operacional.

Aceitação exclusiva: **1544 testes, 10 subtestes, 3 avisos conhecidos, 411,34 s; 100% de linhas (18342/18342) e branches (4704/4704), 208 arquivos**, nenhuma ausência/parcial/exclusão nova. Dados `/tmp/zokyo-template-accepted-20261114`, sufixos `-coverage.json`/`-coverage.txt`/`-tests.log`. Não combinar com rodadas anteriores. Ruff, compilação Python/Jinja, Bandit HIGH, sintaxe JS e trava V8 (13 testes) passaram. Cobertura JS global/navegador continuam pendentes.

MariaDB 11 descartável em tmpfs: `tests/mariadb_laudo_categories_acceptance.py` aprovado com upgrade limpo `0061`, schema sem diff, equipamentos/portal/API e fluxo real de laudo com JPEG/PDF, duas empresas e negativas. Container/rede removidos. Não é suíte inteira em MariaDB nem homologação com técnicos/impressoras. Ambiente operacional, scheduler e provedores externos não alterados. O checklist inteiro continua aberto; homologações reais não podem ser declaradas concluídas por cobertura.

## Área web do cliente — 2026-11-14

Continuação sem provedor externo: área independente em `/cliente` com histórico, cobranças, resumo público da OS em PDF e solicitação de atendimento. [Contrato e evidências](docs/AREA_CLIENTE.md), [inventário](docs/INVENTARIO_PORTAL_COBERTURA_2026_11_14.md). A concessão é de finalidade `client`; **API `/api/v1/client/*` também exige essa finalidade agora**. Links `tracking`/`budget` continuam no portal de uma OS e não abrem histórico completo. Integrações antigas precisam de nova chave própria, sem conversão automática de escopo. Fixtures da API passaram a emitir `client`; testes recusam links antigos nas mesmas APIs.

Sessão de 30 minutos com IDs/prazo, sem copiar segredo bruto, revalidação de empresa/cliente/emissor ativos, host, revogação e expiração a cada request. Entrada por confirmação POST/CSRF; sessão de funcionário não vira privilégio de cliente nem vice-versa. Histórico/finanças usam consultas compartilhadas explicitamente delimitadas. Criação de solicitação web/API agora tem numeração, limites de assinatura e auditoria sem texto livre; valores/identidade/status enviados pelo navegador não são aceitos como autoridade. Referrer mais restritivo das rotas passou a ser preservado; páginas e API recebem no-store/no-referrer/noindex inclusive em erros. Service worker bloqueia cliente/portal e entrou na checagem JS (18 arquivos).

Aceitação exclusiva: **1536 testes, 10 subtestes, 3 avisos, 439,03 s; 100% de linhas (18291/18291) e branches (4692/4692) em 207 arquivos**, sem ausências/parciais/exclusões novas. Domínio: 5135 linhas/1304 branches, 100%. `/tmp/zokyo-client-scope-accepted-20261114`, sufixos `-coverage.json`/`-coverage.txt`/`-tests.log`; não combinar rodadas anteriores. Ruff, compilação, 121 Jinja, Bandit HIGH, sintaxe JS e trava V8 passaram. npm indisponível; scripts via Node. Sem navegador/CI remoto nesta etapa.

MariaDB descartável em tmpfs: schema sem diff em `0060`, páginas/API/PDF, duas empresas, finalidade explícita, solicitação e revogação aprovados por `tests/mariadb_client_portal_acceptance.py`. Container/rede removidos. Não é suíte inteira em MariaDB nem Redis real. Sem migration nova nesta etapa; **a `0060` anterior permanece obrigatória antes de atualizar banco existente** e não foi aplicada ao banco operacional. Nenhum envio externo, scheduler ou aplicação em uso foi alterado. A chave inicial é reutilizável enquanto válida; Sair encerra a sessão, não revoga o link, e a UI orienta evitar aparelhos compartilhados.

## Recursos internos sem provedor — 2026-11-14

Orientação atual do proprietário: **continuar com tudo que possa ser feito sem provedor externo**, mantendo 100% a cada lote. Entregues cadastro independente de equipamentos, vínculo/histórico de OS (incluindo garantia), programação/lembretes locais de manutenção, alertas de validade, ranking de peças por unidades, tempo médio por técnico com datas efetivas e comparativo de períodos em HTML/Excel/PDF. Ver [regras de equipamentos](docs/EQUIPAMENTOS_MANUTENCAO.md), [evidências](docs/RECURSOS_INTERNOS_2026_11_14.md) e [checklist revisado](docs/CHECKLIST_FUNCIONALIDADES.md). O checklist inteiro não está concluído; as próximas lacunas internas estão ao fim das evidências.

**Migration nova `20261114_0060` obrigatória antes de executar esta versão contra banco existente.** Acrescenta equipamentos, manutenção e FK de OS, sem unir históricos legados automaticamente. Vínculo antigo é explícito; dados da entrada são preservados. Downgrade recusa cadastros existentes. O modelo entrou no escopo central de tenant, a exportação do titular inclui equipamentos/programação e o reset demonstrativo respeita a nova FK preservando outra empresa. Operações financeiras da produtividade respeitam permissão real.

Aceitação final exclusiva: **1491 testes, 10 subtestes, 3 avisos conhecidos, 422,96 s; 100% de linhas (18111/18111) e branches (4660/4660), zero ausências/parciais em 205 arquivos**. Modelos/serviços: 5068 linhas/1280 branches, 100%. Nenhuma exclusão nova. Dados `/tmp/zokyo-internal-accepted-20261114`, relatórios `-coverage.json`/`-coverage.txt`, pytest `-tests.log`; não combinar com `internal-candidate` ou `internal-final`, anteriores às últimas alterações. [Inventário persistente](docs/INVENTARIO_COBERTURA_2026_11_14.md). Ruff, compilação, Bandit HIGH, sintaxe JS e trava V8 dos 13 testes de validação passaram. npm indisponível; scripts via Node. JS global/Playwright continuam pendentes.

MariaDB real, projeto Compose separado e tmpfs: upgrade limpo até `0060`, schema sem diff, FKs, duas empresas, vínculos/snapshots, manutenção/validade, páginas e exportações, API de OS e negativa cross-tenant aprovados. Regressão de última manutenção vazia no ORM recém-inserido foi reproduzida em SQLite e corrigida com refresh após UPDATE condicional. Teste manual persistente em `tests/mariadb_internal_acceptance.py`, somente para banco descartável `zokyo_validation` no host `db`. O banco/container/rede temporários foram removidos. Isso não é a suíte inteira em MariaDB nem corrida real de operadores.

Nenhum banco operacional recebeu migration, nenhuma aplicação em uso foi atualizada, nenhum envio externo/scheduler/retenção foi ativado. Lembretes de manutenção e validade são locais, calculados ao consultar o painel. Preservar todas as alterações anteriores e não anunciar homologação comercial/jurídica.

## Checklist funcional e dashboard executivo — 2026-11-14

Pedido atual do proprietário: corrigir/adicionar as lacunas do checklist geral das 13 áreas e manter 100% de cobertura a cada lote. [Checklist reconciliado](docs/CHECKLIST_FUNCIONALIDADES.md) e [evidências desta continuação](docs/CONTINUACAO_FUNCIONALIDADES_2026_11_14.md). Não declarar todo o checklist concluído: cadastro independente de equipamentos, lembretes recorrentes, área web completa do cliente e demais módulos permanecem abertos. Alguns itens originais já existiam (importação CSV/XLSX, checklists por categoria, produtividade básica, API do cliente, operação/alertas); remoção cadastral não é anonimização integral. Definição de documentos/provedor fiscal foi solicitada e permanece pendente de resposta.

Implementada visão executiva no dashboard: lucro/margem projetados das OS com entrada no período, inadimplência atual, peças críticas e ordens abertas sem atualização há sete dias, com amostras limitadas e contagens completas. Novos serviços filtram empresa explicitamente. Resumo, alertas e valores financeiros respeitam `financeiro.view`, inclusive concessões/revogações individuais. Corrigidos filtro Hoje que incluía parte de amanhã e total A pagar omitido pelo serviço. Sem migration nova.

Aceitação final limpa: **1441 testes aprovados, 10 subtestes, 3 avisos conhecidos, 330,19 s; 100% de linhas (17827/17827) e branches (4592/4592) em 201 arquivos Python**, sem ausências/parciais/novas exclusões. Domínio: 4951 linhas/1244 branches, 100%. Ruff, compilação, Bandit HIGH e sintaxe JS passaram. Dados exclusivos `/tmp/zokyo-checklist-final-20261114`, relatório/JSON com sufixos `-coverage.txt`/`-coverage.json`, testes `-tests.log`. Não combinar com a primeira execução `/tmp/zokyo-executive-20261114`, anterior à correção A pagar.

JavaScript: 13 testes e 100% de linhas/branches/funções em `validators.js` e `password-policy.js`. `npm test` inclui trava de execução de todas as funções/ranges V8 desses dois arquivos, sem novas dependências; os demais módulos JS permanecem pendentes. npm indisponível localmente: scripts executados via Node direto. DOM simulado; sem navegador/CI remoto nesta etapa.

Docker estava disponível nesta sessão. MariaDB real em projeto separado, credenciais fictícias e tmpfs: upgrade limpo até `0059`, schema sem diff e smoke de duas empresas para custos históricos, mão de obra, comissões, margem, inadimplência, prioridades e A pagar aprovados. Dados fictícios receberam rollback e o container/rede temporários foram removidos. Não é a suíte completa em MariaDB nem homologação de base legada/concorrência. Nenhum banco operacional, integração real, envio, retenção ou produção foi alterado. Preservar todas as alterações anteriores.

## Continuação JavaScript — 2026-11-14

Iniciada a pendência de testes comportamentais JavaScript: nove testes Node sem dependências adicionais exercitam CPF/CNPJ, e-mail, telefone, CEP, senha, limites, confirmação e validação/foco do formulário. O teste reproduziu que campos com apenas `required` eram ignorados na validação completa; os seletores do formulário e de blur agora incluem `[required]`. `npm test` passa a executar esses testes após a checagem de sintaxe; o CI já chama esse comando.

Validação local: `node scripts/check-js.js` (17 arquivos), `node tests/js/validators.test.js` (9 aprovados) e `git diff --check`. O executável npm não está disponível nesta sessão; os dois scripts foram executados diretamente com Node. Não foi medida cobertura JS nem executado navegador nesta etapa; a pendência global continua aberta. Nenhum banco operacional, migration ou integração real foi alterado.

## Fechamento da cobertura Python — concluído, 2026-11-13

Pedido “continue até acabar” concluído: **100% de linhas (17806/17806) e 100% de branches (4594/4594)**, com zero ausências e zero branches parciais em **200 arquivos Python**. Execução completa limpa: **1430 testes aprovados, 3 avisos conhecidos, 10 subtestes, 366,52 s**. `coverage report --fail-under=100`, Ruff, compilação Python, Bandit HIGH, sintaxe dos 17 arquivos JavaScript e `git diff --check` passaram. CI agora limpa os dados anteriores e exige 100% geral e no domínio. O workflow remoto não foi executado nesta sessão. As únicas exclusões continuam sendo os três imports TYPE_CHECKING em `app/models/inventario.py:31–33`.

Dados finais exclusivos: `/tmp/zokyo-acceptance100`, JSON `/tmp/zokyo-acceptance-report.json`, testes `/tmp/zokyo-acceptance-results.log`, relatório `/tmp/zokyo-acceptance-report.txt`. Esse conjunto contém somente a execução completa final e seus subprocessos. Não combinar lotes intermediários ou dados de código anterior; `/tmp/zokyo-candidate100` foi sobrescrito durante consolidação incremental e não serve como aceitação. Evidências persistentes em [fechamento](docs/FECHAMENTO_COBERTURA_2026_11_13.md) e [inventário dos 200 arquivos](docs/INVENTARIO_COBERTURA_2026_11_13.md). Os checkpoints abaixo são históricos; a meta de cobertura Python está encerrada, não a homologação comercial nem a cobertura JS.

Defeitos reproduzidos e corrigidos nesta continuação: restore ignorava `BrokenPipeError` quando o cliente retornava zero (teste de pipe fora do bloco após `raise`); downgrade `0003` falhava no SQLite ao remover coluna com FK (usa batch); migration `0036` comparava a primeira letra dos nomes de tabela em vez dos nomes completos; duração de abertura com Infinity gerava exceção; API de serviços/desconto de OS aceitava valores não finitos; detecção de cliente duplicado por endereço comparava ciphertext com SQL lower (agora compara valores decifrados depois de filtrar tenant/nome). Garantia deixa de entregar OS não paga ou contornar confirmação de prejuízo; nunca cria recebimento implícito. `migrations/env.py` usa a API atual `db.engine`, e Alembic define `path_separator=os`. Foram simplificadas decisões redundantes e um guard duplicado após retorno; nenhum caminho executável foi excluído da medição.

Novos testes de roundtrip de 56 revisões usam SQLite descartável, com downgrade recusado quando explicitamente inseguro; casos MySQL/MariaDB são contratos de SQL com fakes, não homologação do backend. Há novos testes de área de login, guards locais, contexto, Redis sem conexão, fila futura, corrida de symlink em ZIP, falha de flush após rename, dados legados, manifestos e limpeza de arquivos. Nenhuma migration no banco operacional, rede real, envio, scheduler ou expurgo foi executado. Preservar todas as alterações das rodadas anteriores.

## Importação financeira — terceira continuação de 2026-11-13

Validação final: **1184 testes aprovados, 2 avisos conhecidos, 10 subtestes, 272,46 s**. Cobertura em 200 arquivos: **96,57% de linhas (17191/17801), 91,48% de branches (4197/4588)**; combinada **95,53%**, domínio **99,40% combinado**. Restam **610 linhas e 391 branches**. Ruff, compilação Python, links locais dos documentos alterados e `git diff --check` passaram. [Inventário persistente atualizado](docs/INVENTARIO_COBERTURA_2026_11_13.md). Dados finais `/tmp/zokyo-round3-final`, JSON `/tmp/zokyo-round3-report.json`, saída `/tmp/zokyo-round3-results.log`; não combinar com rodadas anteriores.

Reproduzida classificação incorreta de `contas_pagar` sem coluna de tipo como receita. O importador genérico agora infere despesa pelo nome normalizado dessa tabela; `contas_receber`/origem genérica sem tipo mantêm receita como padrão. Tipo explícito reconhecido prevalece sobre o nome. Tipos desconhecidos (inclusive zero/booleano/objeto) geram `ExternalImportError` para revisão antes de qualquer gravação, sem incluir o valor bruto na mensagem. Testes usam SQLite descartável e comprovam prévia sem mutação, commit, repetição sem duplicar, preservação de outra empresa, contagens completas/amostra limitada e rejeição de valores não positivos. Falta de PyMySQL/openpyxl é simulada sem conexão real. Nenhuma migration, integração real ou alteração operacional foi executada; meta global de 100% continua aberta.

## API do portal — segunda continuação de 2026-11-13

Validação final: **1158 testes aprovados, 2 avisos conhecidos, 10 subtestes, 286,33 s**. Cobertura em 200 arquivos: **96,52% de linhas (17172/17792), 91,29% de branches (4183/4582)**; combinada **95,45%**, domínio **99,11% combinado**. Restam **620 linhas e 399 branches**. Ruff, compilação e `git diff --check` passaram. Inventário persistente atualizado em [docs/INVENTARIO_COBERTURA_2026_11_13.md](docs/INVENTARIO_COBERTURA_2026_11_13.md). Dados finais `/tmp/zokyo-round2-final`, JSON `/tmp/zokyo-round2-report.json`, testes `/tmp/zokyo-round2-results.log`; não combinar com rodadas anteriores. Meta global de 100% aberta.

Três falhas reproduzidas com testes novos: o resumo autenticado do cliente expunha despesas internas da OS, e compras/cobranças incluíam receitas de OS excluídas. A consulta financeira compartilhada agora exige receita e OS não excluída, mantendo filtros explícitos de empresa/cliente. Nenhum registro é apagado. Novos testes exercitam listas/detalhes por ID, outro cliente/tenant, vínculos inconsistentes, tokens expirados/revogados, ausência de OS/cliente e criação negada sem efeito. Também foram cobertos o payload JSON de permissão negada e a conferência de auditoria com diretório de âncora explícito sem gravação de evento/arquivo. Sem migrations, integrações reais ou alteração operacional.

## Continuação da cobertura — 2026-11-13

Validação final completa após corrigir quatro fixtures/expectativas antigas de `test_coverage_batch2_routes.py`: **1133 testes aprovados, 2 avisos, 10 subtestes, 264,77 s**. Cobertura em 200 arquivos: **96,43% de linhas (17156/17792), 91,01% de branches (4170/4582)**; combinada **95,32%**, domínio **99,09% combinado**. Restam **636 linhas e 412 branches**. Ruff, compilação Python e `git diff --check` passaram. Dados finais `/tmp/zokyo-continuacao-final-20261113`, JSON `/tmp/zokyo-coverage-report-20261113.json`, saída `/tmp/zokyo-test-results-20261113.log`. Não combinar com a reprodução inicial que teve falhas. Relatório em `docs/PROGRESSO_COBERTURA_100.md`.

Retomada pelo webhook de WhatsApp: 12 novos casos cobrem configuração ausente, limite de corpo, envelope inválido e estruturas/timestamps malformados em callbacks assinados. Os testes verificam que entradas ignoradas preservam o estado da notificação e não geram eventos de entrega. Execução focada: **21 testes aprovados**, `app/routes/whatsapp.py` com **100% de linhas e branches**. Ambiente virtual descartável em `/tmp/zokyo-validation-venv`; banco SQLite de teste e nenhuma chamada real à Meta. A meta global de 100% permanece aberta; os números globais de 2026-11-08 abaixo são históricos.

## Retomada de cobertura — 2026-11-08

Última suíte completa: **1093 testes, 2 avisos, 244.57 s**. Cobertura: **94.48% de linhas / 85.93% de branches**, em 200 arquivos; domínio **96,07% combinado**. Faltam 983 linhas e 647 branches. `app/routes/privacy.py` e `app/routes/inventario_fisico.py` estão em 100% de linhas e branches. Auditoria antiga encaminha para `/logs`; o menu global usa `/platform/audit`. Ver [inventário atual](docs/PROGRESSO_COBERTURA_100.md). **A meta global de 100% continua aberta.**

Correções desta retomada: intervalos financeiros de dia/trimestre/virada do ano; escopo explícito dos totais financeiros; leitura SQLite com SELECT; importação fora do request preserva tenant nos duplicados/registros/log; fechamento de workbook; proxy DJ Tech com OPTIONS 405, validação/limite de Content-Length e falha upstream 502; Asaas recusa respostas malformadas e assinatura sem identificador; benchmark autentica a sessão atual e recusa produção. Integrações foram simuladas, bancos de teste descartáveis, sem envio real ou scheduler ativado.

## Administração e PDF — continuação

Ver [docs/ADMIN_PDF_COBERTURA_2026_11_08.md](docs/ADMIN_PDF_COBERTURA_2026_11_08.md). Administração preserva senha exata, rejeita plano inativo/ID inválido e audita reset de tenant sem senha, com revogação de sessões. IDs fora de INTEGER são recusados antes de consultas. PDF usa a empresa da própria OS e fecha respostas de logos remotos em todos os caminhos; logs de falha não incluem detalhes da URL. Execução final: **1.054 testes, 2 avisos, 240,05 s**; dados `/tmp/zokyo-coverage100/snapshot5.json` e prefixo coverage `round5accepted`. Não combinar conjuntos antigos ou interrompidos. Nenhuma migration adicional, mensagem real ou alteração em produção nesta rodada.

## Importação externa — continuação autorizada durante o trabalho

Ver [docs/IMPORTACAO_COBERTURA_2026_11_08.md](docs/IMPORTACAO_COBERTURA_2026_11_08.md). Foram corrigidas despesas duplicadas como receitas, datas ISO descartadas, confirmação por string truthy, tipos de conexão inválidos, bind decimal de itens, quantidades/valores fora de limites, garantia zero e flags com espaços. Falha na consulta de itens agora interrompe a importação. Leitores genéricos rejeitam excesso de linhas/tamanho e ZIP ambíguo; CSV dentro de ZIP preserva campos multilinha via streaming. Logs exclusivos usam UUID e modos 0700/0600. Há novos testes de rollback e preservação da outra empresa. Execução final: **1.011 testes aprovados, 2 avisos, 222,55 s**. Dados consolidados em `/tmp/zokyo-coverage100/snapshot4.json`, sem combinar execuções parciais/interrompidas. Faltam 1.444 linhas e 840 branches. Nenhuma migration adicional ou operação em produção nesta rodada.

## Autenticação, privacidade e cobrança — 2026-11-08

Ver [docs/SEGURANCA_COBERTURA_2026_11_08.md](docs/SEGURANCA_COBERTURA_2026_11_08.md). Cobranças/assinaturas Asaas recusam redirecionamentos e formatos inválidos; timeouts são positivos e finitos. Login e 2FA recusam empresa inativa antes de criar sessão; primeiro acesso aponta para login da plataforma e o helper privado obsoleto sem referências foi removido. Cadastro de domínio rejeita componentes de URL; serviços armazenam hostname canônico e preservam validação em edição equivalente. Privacidade valida datas extremas e quantidades no limite INTEGER. Leituras por ID usam API atual e eliminaram 15 avisos legados. CLI WhatsApp rejeita template nulo. Nenhuma migration adicional, envio real ou alteração de produção nesta rodada. A meta geral de 100% continua aberta.

## Continuação após “pode continuar” — 2026-11-08

Ver [docs/CONTINUACAO_COBERTURA_2026_11_08.md](docs/CONTINUACAO_COBERTURA_2026_11_08.md). Foram corrigidos onboarding (prefixo, templates, persistência cifrada e validação de avanço), administração global do site com URLs por empresa e reset demonstrativo com chaves estrangeiras. O comando operacional de laudos usa empresa/contador descartáveis e não apaga contadores existentes. Foram removidos os `pragma: no cover` defensivos de PDF e manifesto, agora testados. Restam somente três linhas de `TYPE_CHECKING` excluídas.

**Migration nova `20261108_0059`: aplicar antes de executar esta versão contra banco existente.** Upgrade limpo e upgrade/downgrade específico validados em SQLite descartável; não aplicados ao banco em uso nesta rodada. Docker indisponível: MariaDB e concorrência real permanecem para revalidação no CI. Nenhum envio real, site real, DNS remoto, scheduler ou expurgo foi executado.

## Varredura concluída — 2026-11-08

- Relatório atual: [docs/VARREDURA_2026_11_08.md](docs/VARREDURA_2026_11_08.md). As 26 falhas anteriores foram tratadas: 424 testes Python aprovados. Cobertura: 87% geral e 87% em modelos/serviços, acima dos limites do CI. Ruff, compilação, JavaScript e auditorias de dependências passaram.
- Navegador: 213 cenários aplicáveis aprovados nos cinco viewports, com 7 skips condicionais de gaveta; outras 24 verificações administrativas passaram em 320/1366 px. Casos de contraste, CSP e overflow foram corrigidos e repetidos. Dados de navegador são fictícios em banco isolado `/tmp`, com integrações desligadas.
- Super admin agora acessa a segurança da própria conta, inclusive ativação obrigatória de 2FA, sessões e APIs próprias. O critério `can_manage_platform` é consistente entre middleware, ABAC e auditoria; nunca conceder acesso global a conta vinculada a assistência por allowlist. Eventos globais não caem mais na empresa 1. O segundo fator preserva escopo explícito.
- Edição/exclusão de planos permitidas ao super admin; permissões de usuários disponíveis por empresa em `/platform/companies/<id>/settings/permissions`, com atualização que recusa usuário externo. Templates exigem empresa explícita na API e não desativam versões de outro tenant.
- JSON de tipo indevido e CSRF não textual retornam 400; preços/estoque/indicadores rejeitam não finitos e estouros. `seed-demo` é proibido em produção. `TenantSiteError` passou a ser importado corretamente no administrador de organizações.
- Migration `20261108_0058`: hospedagem `NUMERIC(6,2)` e margem de peças `NUMERIC(7,2)` suportam os limites existentes de 1000%/10000%. Aplicada no MariaDB local com `db check` limpo; valores máximos exercitados e registros descartáveis removidos. Downgrade recusa truncamento.
- Assets de sites ZIP são públicos somente no site publicado/resolvido por host; fallback preserva 404/405 da aplicação. ZIP rejeita caminhos absolutos/duplicados/extensos, raízes ambíguas e mantém limpeza após erro; entrypoint com maiúsculas funciona. Sites de desenvolvimento/teste recebem `X-Robots-Tag` de não indexação.
- Wrappers de tabela têm contexto de posicionamento para conter descendentes; contraste de status/datas usa texto por tema. Progresso é nativo; eventos/estilos de retenção, tracking e operações respeitam CSP sem `unsafe-inline`. Área global ganhou links de segurança/sessões.
- CI/release usam o lock de produção, contratos fictícios completos de WhatsApp/Redis e SQLite em caminho absoluto no diretório temporário. A validação local não significa que um workflow remoto foi executado.
- Permanecem externos: Meta/SMTP/HTTPS reais, backup offsite, operação de scheduler e homologação de produção/jurídica. Não enviar mensagens reais, ativar retenção ou publicar políticas para satisfazer testes.

## WhatsApp e prontidão — 2026-11-08

- Ver configuração e limites em [docs/WHATSAPP.md](docs/WHATSAPP.md). O modelo atual é um remetente por implantação via ambiente; múltiplos números por assistência ainda precisam de onboarding/configuração própria. Não enviar mensagens reais sem destinatário de homologação definido.
- O Compose agora fornece token/phone ID/versão/templates ao scheduler de produção e ao app. `WHATSAPP_CLOUD_TEMPLATES` liga eventos a templates Meta BODY de texto posicionais. Contexto de OS é persistido no payload cifrado. Templates locais de texto não representam aprovação Meta.
- Migration `20261108_0057` adiciona ID do envio/remetente e estado/horário/código de entrega. Callback público `/api/whatsapp/webhook` valida GET por verify token e POST com HMAC-SHA256/App Secret, sem guardar conteúdo recebido. Aceitação de envio permanece em `status=sent`; confirmação efetiva fica em `delivery_status`. Retenção remove IDs do provedor junto ao conteúdo pessoal.
- A fila faz claim atômico para `processing` antes de I/O. Uma disputa real entre dois consumidores no MariaDB local produziu uma única chamada simulada e uma tentativa; registros fictícios foram removidos. Falha de transporte exige conferência manual; claim abandonado há mais de 15 min é separado para revisão na rodada seguinte, sem reenvio automático. Não prometer exactly-once externo.
- CLI `whatsapp-check [--online]` valida configuração/consulta de metadados sem enviar. `notifications-process --limit N` processa uma rodada e pode enviar; não executar com destinatários reais sem autorização. A implantação local segue sem scheduler automático.
- Super admin consegue consultar status, validar credencial e testar envio no painel da empresa; `connection_test` configura template de teste. Fila por assistência em `/platform/companies/<id>/settings/notifications` verifica empresa também no retry. A ação WhatsApp na OS usa fila/contexto do status atual, sem anunciar retirada indevidamente.
- `0057` aplicada no MariaDB local; `db check` sem diferenças e app healthy. Scanner de criptografia: zero claros/ilegíveis nas colunas cobertas. Auditoria local atual vazia (GENESIS): isso não comprova recuperação da cadeia histórica de outro ambiente. Ambiente sem credenciais Meta; nenhuma entrega real foi homologada.
- Asaas agora valida parâmetros de checkout e preço antes de chamar `ensure_customer`. A suíte geral ainda possui falhas de contratos/fixtures anteriores; consultar [relatório de prontidão](docs/PRONTIDAO_2026_11_08.md), sem declarar sistema comercial liberado.
- Verificação geral desta etapa: 372 testes aprovados e 26 falhas. Verificação focada de WhatsApp/fila/CLI/OS/LGPD/migrations/prontidão: 67 aprovados; checkout/CLI/WhatsApp após a correção: 21 aprovados. Os 111 templates compilaram e os 17 arquivos JavaScript passaram. `/healthz` e `/readyz` HTTP 200. As falhas gerais restantes estão agrupadas no relatório de prontidão; não enfraquecer segregação de super admin nem restaurar landing automática apenas para satisfazer fixtures antigas.

## Continuidade LGPD — 2026-11-08

- Retenção de tokens usa expiração/uso (recuperação) ou expiração/revogação (portal), em vez de criação. Tokens válidos, encerrados recentemente e exatamente no limite são preservados; contagem e aplicação mantêm filtro explícito por assistência. A consulta de recuperação dispensa escopo implícito para funcionar também na administração global.
- `privacy.platform_retention` foi incluído nos endpoints globais permitidos: o POST existente era bloqueado antes da rota, mesmo para super admin. A política independente `PlatformRetentionPolicy` e a migration `20261107_0056` já existiam no código; referências anteriores a ausência dessa implementação estão superadas. Aprovação real e validação atual do banco continuam pendentes.
- Validação desta revisão: 30 testes de retenção, workflows de privacidade, recuperação de senha e portal aprovados em SQLite isolado. Nenhuma política foi ativada, nenhuma eliminação no banco operacional foi executada e nenhuma migration/deploy foi realizada. Prazos e documentos jurídicos continuam pendentes de aprovação. A suíte geral não foi reexecutada.

Este é o documento de continuidade do projeto. Toda IA que trabalhar neste repositório deve lê-lo antes de alterar código, banco, infraestrutura ou documentação. Ele não substitui os documentos especializados em `docs/`; serve como mapa, histórico curto e conjunto de invariantes para evitar retrabalho e regressões.

Última atualização: 2026-11-02.

## Objetivo do produto

O Zokyo é uma plataforma multiempresa para assistências técnicas. Centraliza clientes, ordens de serviço, bancada, estoque, financeiro, laudos, coleta/entrega, portal do cliente, relatórios, comunicação e operação SaaS.

O objetivo atual não é acumular módulos. A prioridade é transformar a implementação existente em um produto simples, confiável e seguro para uso diário, primeiro em piloto controlado e depois em produção comercial.

## Estado resumido

- Aplicação Flask, MariaDB, Redis e site público executam em Docker local com healthchecks saudáveis.
- Schema local gerenciado por Alembic até a migration `20261108_0058`; estados anteriores abaixo são históricos.
- O isolamento multiempresa usa escopo ORM, bloqueio de mutacoes cruzadas, filtros explicitos em SQL manual e integridade referencial; MariaDB nao possui RLS nativo.
- 200 cenários Playwright executados em compact, mobile, tablet, desktop e wide.
- Auditoria visual cobre overflow, runtime, HTTP 500 e violações WCAG sérias.
- Teste local de 150 requisições simultâneas passou após correção do rate limit persistente.
- Em 2026-11-02, 334 testes Python passaram; compilação Python e validação JavaScript também passaram.
- Auditorias de dependências passaram na revisão anterior.
- O código está apto para piloto controlado, mas o ambiente comercial ainda não foi homologado.
- Em 2026-09-23, `production-check --strict-integrations` foi executado no Compose local e reprovou somente por configuração externa ausente: `FLASK_ENV=production`, URL HTTPS pública, métricas, chave de backup, alertas, SMTP e WhatsApp automático. Redis, `SECRET_KEY`, `ENCRYPTION_SALT` e `BLIND_INDEX_KEY` locais já estão configurados com valores dev-only válidos; segredos reais de produção ainda precisam ser provisionados fora do Git.
- Em 2026-09-23, o Compose de desenvolvimento passou a subir Redis (`redis://redis:6379/0`) para exercitar sessões e rate limit distribuído localmente.
- Em 2026-09-23, o Compose de desenvolvimento passou a definir `SECRET_KEY`, `ENCRYPTION_SALT` e `BLIND_INDEX_KEY` dev-only válidos; sem isso, `create-organization` e fluxos que calculam índice cego falhavam no Gunicorn local.
- Em 2026-11-02, a cadeia Alembic foi aplicada até `20261102_0038`, incluindo configurações da plataforma, onboarding, caixa, inventário físico e alinhamento de defaults do schema.
- Ao final da sessão de 2026-09-24, app, MariaDB, Redis e site público estavam saudáveis no Compose; `/healthz`, `/readyz`, o site público e `redis-cli ping` responderam com sucesso em `http://127.0.0.1:8000` e `http://127.0.0.1:5500`.

Consulte [docs/ESTADO_ATUAL.md](docs/ESTADO_ATUAL.md), [oque_falta.md](oque_falta.md) para o checklist atual e [CHANGELOG.md](CHANGELOG.md) para a evolução versionada.

## Tecnologias

### Backend

- Python 3.13 no Docker e 3.11 no CI; a varredura local de 2026-11-08 usou Python 3.14.
- Flask 3, Flask-SQLAlchemy e SQLAlchemy 2.
- Flask-Migrate/Alembic para schema.
- MariaDB 11 em desenvolvimento integrado e produção.
- Redis 7 em Docker local e produção para sessões e rate limit distribuído, com fallback seguro para MariaDB no rate limit.
- SQLite em memória apenas nos testes unitários apropriados.
- Gunicorn com workers síncronos em produção.
- ReportLab para PDFs.
- APScheduler em processo dedicado.
- Cryptography para campos e backups sensíveis.

### Frontend

- HTML/Jinja, CSS e JavaScript sem framework SPA.
- Interface responsiva e PWA.
- Playwright e axe-core para E2E, responsividade e acessibilidade.
- Site institucional separado em `dj-tech/`, servido localmente na porta 5500.

### Operação

- Docker Compose para desenvolvimento e produção.
- Nginx no Compose de produção.
- GitHub Actions para CI, release, imagem, staging e produção.
- Prometheus e Grafana em `monitoring/`.
- Sentry opcional.
- Scripts próprios de backup, criptografia, envio externo, restore e carga.

## Estrutura do repositório

- `app/models/`: entidades, relacionamentos, constraints e auditoria.
- `app/routes/`: páginas HTML e APIs organizadas por blueprint.
- `app/services/`: regras reutilizáveis, integrações, laudos, notificações e importação.
- `app/templates/`: telas Jinja.
- `app/static/`: CSS, JavaScript, imagens e PWA.
- `migrations/`: única fonte válida para evolução do schema real.
- `tests/`: testes unitários, integração, contratos e Playwright.
- `scripts/`: backup, restore, carga e verificações operacionais.
- `monitoring/`: Prometheus, alertas e Grafana.
- `dj-tech/`: site público e consulta de OS.
- `docs/`: documentação especializada.

## Módulos implementados

- Autenticação, recuperação de senha, sessões revogáveis e 2FA TOTP.
- Organizações, assinaturas, planos, limites e isolamento multiempresa.
- Usuários, cargos, permissões RBAC/ABAC e convites.
- Clientes, fornecedores, produtos/peças e serviços.
- Ordens de serviço, kanban, bancada, checklist, fotos e assinatura simples.
- Orçamento, aprovação pelo cliente, pagamentos parciais, baixa e garantia.
- Laudos com templates, rascunho, revisão, finalização, PDF, hash e storage privado.
- Estoque, lotes, movimentações, mínimos, fornecedores e compras sugeridas.
- Financeiro, caixa, receitas, despesas, cobranças, conciliação e relatórios.
- Agenda, coleta, entrega, múltiplos pontos, rota e comprovantes.
- Portal do cliente e consulta pública integrada ao site.
- Notificações, templates versionados, retry e fallback `wa.me`.
- Histórico das mensagens de cada OS e reenvio contextual preservando as tentativas anteriores.
- Logs de auditoria, métricas, healthchecks, alertas e retenção LGPD.
- Importação de bancos externos, incluindo legado Firebird.

## Regras que não podem ser quebradas

1. Nunca usar `db.create_all()` em instalação ou produção. O schema real evolui somente por Alembic.
2. Toda consulta e mutação de dado empresarial deve respeitar `organization_id` e o tenant da sessão.
3. SQL manual (`text()`) nao recebe o escopo automatico do ORM e deve filtrar `organization_id` explicitamente.
4. Perfis sem permissão não podem obter dados sensíveis nem por API nem por página HTML.
5. Técnico não recebe acesso financeiro sensível por padrão; atendente não altera configuração crítica.
6. OS não pode ser finalizada/entregue sem pagamento integral conforme a regra atual.
   A edição da OS também deve bloquear a entrega; nunca criar recebimento implícito apenas pela mudança de status.
7. Arquivamento deve preservar histórico; não transformar exclusão lógica em remoção destrutiva acidental.
8. Produto ou serviço inativo não pode entrar em nova OS.
9. Movimentação de peça usada na OS deve manter estoque e histórico consistentes.
10. Observação interna não pode vazar para o portal do cliente.
11. PDFs, uploads, fotos, assinaturas e laudos privados exigem autorização e isolamento do tenant.
12. Tokens, documentos, e-mails e segredos não devem aparecer integralmente em logs.
13. A assinatura atual é simples e não deve ser apresentada como certificação ICP-Brasil.
14. Rate limits persistentes precisam continuar seguros com múltiplos workers. No MariaDB, o contador global usa upsert atômico e retry limitado para erros transitórios 1020, 1205 e 1213.
15. O scheduler deve rodar em processo dedicado, nunca duplicado em cada worker Gunicorn.
16. Segredos reais, bancos, uploads, dumps e arquivos `.env` não entram no Git.

## Decisões técnicas importantes

- MariaDB é o banco de produção; compatibilidade SQLite existe para acelerar testes, não para definir comportamento de produção.
- O Compose de desenvolvimento usa credenciais deliberadamente locais e não reutilizáveis em produção.
- O site público chama a API do painel; origens permitidas precisam ser explícitas.
- PDFs de OS e laudos usam ReportLab; não reintroduzir wkhtmltopdf/pdfkit sem necessidade comprovada.
- O WhatsApp automático deve usar apenas a Meta WhatsApp Cloud API oficial; fallback manual por `wa.me` permanece seguro.
- Backups devem sair do host, ser criptografados e ter restore comprovado.
- Imagens de produção devem ser imutáveis e identificadas pelo commit/tag.
- Aliases de rotas legadas permanecem por compatibilidade; remover apenas com plano de migração e testes.

## Correção recente que merece atenção

Em 2026-08-27, a auditoria E2E concorrente revelou HTTP 500 no MariaDB: workers atualizavam o mesmo registro de `api_rate_limits`. A solução em `app/utils/rate_limit.py` usa `INSERT ... ON DUPLICATE KEY UPDATE` e retry curto somente para conflitos transitórios reconhecidos. Há cobertura em `tests/test_operational_utils_contracts.py`.

Ao alterar rate limit, middleware global, pool de conexões ou configuração Gunicorn, repetir teste real concorrente; testes SQLite isolados não são suficientes para essa área.

Em 2026-09-03, a consolidação financeira por OS foi coberta por testes dedicados. O lucro usa faturamento da OS menos custo histórico das peças, custo de mão de obra (`horas_trabalho * custo_hora`) e comissões pagas de receitas. Cobranças pendentes vencidas aceitam datas do banco sem fuso e horário atual UTC sem gerar erro de comparação. O resumo da tela acompanha o intervalo selecionado, não necessariamente o mês corrente.

Eventos de OS são enfileirados por `app/services/order_notifications.py`. Criação pelo painel/API/coleta, mudança de status, aprovação de orçamento, faturamento pendente e retorno em garantia usam chaves idempotentes. Em rotas públicas, templates e configurações devem ser buscados pelo `organization_id` explícito da OS; nunca depender de tenant de sessão inexistente.

Desde a migration `20260924_0025`, notificações originadas por eventos de OS carregam `os_id`. A tela da OS lista as 20 mensagens mais recentes e o reenvio contextual cria uma nova entrada na fila, sem sobrescrever a tentativa anterior. Toda busca e todo reenvio validam simultaneamente `organization_id` e `os_id`.

O detalhe da OS reutiliza o mesmo cálculo financeiro consolidado da tela financeira para alertar lucro projetado negativo. A entrega com prejuízo exige confirmação explícita tanto no painel quanto na API (`confirm_loss_risk`), e essa confirmação é registrada de forma resumida no `EventoLog`. O alerta não substitui a regra de pagamento integral; ambas as validações permanecem obrigatórias.

Em 2026-09-03, o CI falhava antes de testar o produto por dois erros de infraestrutura: importação do script concorrente fora da raiz e tag inexistente do Trivy. O workflow executa o script como módulo e fixa `trivy-action` por SHA. Ao atualizar Actions, confirmar a referência publicada e preferir SHA imutável para ferramentas de segurança.

O scan seguinte expôs vulnerabilidades HIGH nas bibliotecas vendorizadas das ferramentas de build da imagem base. O `Dockerfile` atualiza essas ferramentas, instala o lock e remove `pip`, `setuptools` e `wheel` da imagem final, pois não são necessários em runtime. Não reduzir a severidade nem ignorar CVEs apenas para deixar o workflow verde; remover ou atualizar a camada vulnerável e confirmar no Trivy.

O CI Python precisa instalar `requirements-prod.lock` e `requirements-dev.txt`: a suíte usa ferramentas de desenvolvimento, enquanto o smoke de carga valida o servidor Gunicorn real. A etapa confirma `/healthz` antes de iniciar carga e deve falhar cedo se o processo não subir.

O `gunicorn.conf.py` aceita `GUNICORN_ACCESSLOG`, `GUNICORN_ERRORLOG` e `GUNICORN_PIDFILE`. A imagem usa diretórios persistentes preparados pelo Dockerfile; o CI usa stdout/stderr e `/tmp`.

Em 2026-09-15, o CRUD financeiro da API passou a registrar `EventoLog` em criacao, edicao e exclusao. Os eventos usam o tenant autenticado e descrevem somente ids, tipo/status e operacao; nao copiar `Transacao.descricao` nem outros campos livres para evitar vazamento de documentos, tokens ou segredos digitados pelo usuario.

Na mesma revisao, os fluxos centrais da API de OS passaram a espelhar eventos gerais em `EventoLog`: criacao, edicao, exclusao logica, vinculo/remocao de pecas e criacao/cancelamento de reservas. Manter os detalhes operacionais em `OSHistorico`, `InventoryMovement` e `StockReservation`; o log geral deve permanecer resumido e sem `defeito_alegado`, `observacoes` ou textos livres de servicos.

A API de estoque tambem espelha `EventoLog` para edicao, exclusao direta, ajuste e recebimento de lote. Justificativas de inventario/compra continuam em `InventoryMovement`; no evento geral registrar apenas ids e quantidades para reduzir risco de dados sensiveis em auditoria ampla.

Privacidade e relatorios salvos tambem foram cobertos em 2026-09-15. `ConsentRecord` e `DataSubjectRequest` seguem como trilhas de dominio, com espelho resumido em `EventoLog`; nao registrar nome, CPF/CNPJ, e-mail, nome livre de relatorio nem destinatario. Relatorios salvos registram apenas id e frequencia.

Billing/plataforma tambem ganhou espelho administrativo em `EventoLog`: criacao de plano, atribuicao manual de assinatura, checkout/cancelamento Asaas e webhooks sandbox/Asaas processados. `BillingEvent.payload` permanece a trilha detalhada; `EventoLog` deve conter somente tipo, status, plan_id, event_id interno do evento e tenant afetado, sem documento do assinante, tokens, payload completo, checkout URL ou external_id de gateway.

As lacunas automatizaveis da matriz central de auditoria foram fechadas em 2026-09-15. Recuperacao/reset de senha, aceite de convite, troca de senha pela API e regeneracao de token possuem eventos seguros; nao registrar e-mail, token bruto, senha, codigo de recuperacao ou nome livre nesses fluxos. As pendencias restantes da matriz sao homologacoes externas ou decisoes fora do repositorio.

O portal publico registra evento de seguranca para decisao de orcamento negada quando o token e valido mas a acao nao pode ser aplicada. Nao registrar token bruto nem detalhes internos da OS; token inexistente/expirado continua retornando 404 sem evento por nao haver tenant confiavel.

## Como executar

### Docker local

```bash
docker compose up -d --build
docker compose run --rm app flask --app wsgi:app db upgrade
docker compose run --rm app flask --app wsgi:app seed-system
```

- Painel: `http://127.0.0.1:8000`
- Site: `http://127.0.0.1:5500`
- Saúde: `http://127.0.0.1:8000/healthz`
- Prontidão: `http://127.0.0.1:8000/readyz`

Para desligar sem apagar banco/uploads:

```bash
docker compose down
```

Não use `docker compose down -v` sem autorização explícita, pois remove os volumes.

### Qualidade e testes

```bash
pytest -q
ruff check app tests scripts
python -m compileall -q app tests scripts
npm test
```

Auditoria autenticada:

```bash
set E2E_EMAIL=admin@empresa.com
set E2E_PASSWORD=senha-de-teste
npm run test:e2e
```

Use somente organização, usuários e mensagens fictícios em testes.

### Produção

```bash
docker compose -f docker-compose.prod.yml up -d --build
flask --app wsgi:app production-check --strict-integrations
```

O production check precisa passar sem erro. Consulte [CONFIGURACAO.md](docs/CONFIGURACAO.md), [DEPLOY.md](docs/DEPLOY.md) e [GO_LIVE.md](docs/GO_LIVE.md).

## Pendências prioritárias

1. Configurar staging/produção com segredos, domínio, HTTPS e 2FA administrativo.
2. Configurar SMTP, alertas e WhatsApp real.
3. Agendar backup externo criptografado e comprovar restore.
4. Homologar abertura de OS, busca de cliente, financeiro e PDFs com usuários reais.
5. Aprovar templates de mensagens para cada evento de OS.
6. Completar matriz formal de auditoria das mutações.
7. Revisar português, dark mode e formulários longos em aparelhos reais.
8. Definir licença, preços, gateway, SLA, LGPD e assinatura jurídica.
9. Executar piloto controlado antes de venda ampla.

## Documentos de referência

- [README](README.md): instalação e visão geral.
- [Pendências](oque_falta.md): checklist atualizado de conclusão.
- [Arquitetura](docs/ARQUITETURA.md): camadas e decisões estruturais.
- [API](docs/API.md) e [Rotas](docs/ROTAS.md): interfaces disponíveis.
- [Permissões](docs/PERMISSOES.md) e [Segurança](docs/SEGURANCA.md): controles de acesso.
- [Matriz de auditoria](docs/AUDITORIA_MUTACOES.md): cobertura de mutações, trilhas especializadas e lacunas priorizadas.
- [SaaS](docs/SAAS.md): multiempresa, planos e LGPD.
- [Laudos](docs/LAUDOS.md): domínio técnico e storage.
- [Backup e restore](docs/BACKUP_RESTORE.md) e [recuperação de desastre](docs/DISASTER_RECOVERY.md).
- [Observabilidade](docs/OBSERVABILIDADE.md).
- [Checklist de go-live](docs/GO_LIVE.md).
- [Homologação e evidências](docs/HOMOLOGACAO_EVIDENCIAS.md).
- [Suporte e operação](docs/SUPORTE_OPERACAO.md).
- [Decisões externas](docs/DECISOES_EXTERNAS.md).

## Protocolo para a próxima IA

1. Ler este arquivo, `README.md`, `oque_falta.md` e os documentos ligados à tarefa.
2. Verificar `git status` antes de agir e preservar alterações do usuário.
3. Rodar o sistema ou testes proporcionais antes de assumir que algo funciona.
4. Corrigir causa raiz e adicionar regressão quando encontrar defeito reproduzível.
5. Não marcar pendência externa como concluída sem evidência real.
6. Atualizar este arquivo quando mudar arquitetura, stack, regra crítica, estado verificado ou prioridade.
7. Atualizar `CHANGELOG.md` para mudanças relevantes ao produto.
8. Atualizar `oque_falta.md` quando uma pendência for concluída ou reclassificada.
9. Validar links Markdown e executar `git diff --check` antes de entregar documentação.
10. Relatar claramente o que foi alterado, testado, não testado e o que depende do proprietário.

## Limites de autonomia

Não escolher automaticamente licença, preços, provedor de cobrança, política jurídica, SLA, controlador LGPD, retenção definitiva ou natureza legal da assinatura. Essas decisões pertencem ao proprietário e aos responsáveis comercial/jurídico/operacional.

Não publicar, apagar volumes, restaurar dados, alterar produção ou usar credenciais reais sem pedido explícito.

## Atualização posterior

A criação de empresas aceita domínio próprio opcional (`custom_domain`) e preserva o subdomínio gerenciado (`subdomain.<TENANT_BASE_DOMAIN>`) como fallback. O DNS do domínio próprio continua sendo responsabilidade do provedor da empresa.

O acesso administrativo global é separado do acesso das empresas: administradores globais entram por `/platform/login`, enquanto usuários de tenant entram por `/login`. O painel possui aliases `/platform/dashboard`, `/platform/companies`, `/platform/subscriptions` e `/platform/audit`.

O administrador da assistência edita os dados da própria empresa em **Administração → Dados da empresa** (`/configuracoes`). Essa tela reúne os dados do emitente, a identidade visual e as informações de pagamento. No detalhe de uma empresa, o super admin usa **Configurações** (`/platform/companies/<organization_id>/settings`) para gerenciar os dados, as opções de OS e os alertas do dashboard. A configuração de site continua no painel da plataforma.

Credenciais iniciais: `app/services/user_credentials.py` envia o e-mail de acesso com o endereço de login, o e-mail do usuário e a senha inicial/temporária. O super admin usa isso ao criar administrador, ao criar empresa e ao redefinir senha; o dono usa isso ao criar funcionário via `/api/usuarios`. Se o campo de senha ficar vazio, o backend gera a senha. A senha não deve ser registrada em `EventoLog`; SMTP precisa estar configurado para entrega real.

Áreas administrativas controladas pelo super admin: permissões, dados da empresa, site, mensagens administrativas, auditoria, privacidade e importação não aparecem no menu de usuários tenant e são bloqueadas também nas rotas/API por `platform_controlled_page_required` e `platform_controlled_api_required`. O usuário tenant ainda pode usar a área de usuários para cadastrar funcionários; isso é separado dessas configurações globais.

## Atualização posterior — 2026-11-05

### Vendas e navegação

- `/vendas/index` → **Nova venda** agora usa o formulário específico de vendas em `app/templates/pages/vendas_form.html`, com cliente/descrição, categoria, valor, vencimento/recebimento, status, forma de pagamento, parcelas, recorrência e comissão.
- O formulário genérico de transações financeiras continua em `/financeiro/adicionar`; o alias não deve renderizar o formulário de vendas.
- A correção foi feita em `app/routes/pages.py`: `vendas_adicionar_alias()` e `vendas_editar_alias()` renderizam `vendas_form.html`, enquanto `financeiro_adicionar_alias()` renderiza `zokyo_transacao_form.html`.
- A tela de vendas possui resumo lateral atualizado em tempo real e estilos compatíveis com o tema escuro.

### Senhas e criação de usuários

- A política central está em `app/utils/auth.py`: mínimo de 8 caracteres, uma letra maiúscula, uma minúscula, um número, um caractere especial e rejeição de senhas comuns.
- A política é aplicada no primeiro acesso do administrador da plataforma, cadastro de empresa, usuários, convites, redefinição/troca de senha, onboarding, provisionamento de tenant e criação de administrador pela plataforma.
- O cadastro de empresa exige confirmação da senha. O onboarding não persiste `owner_password`, `senha` ou `confirmar_senha` em `onboarding_data`.
- O componente `app/templates/partials/_password_requirements.html` exibe uma caixa visual interativa: cada requisito muda de estado enquanto o usuário digita e mostra a pontuação de requisitos atendidos. Ele é carregado por `app/static/js/password-policy.js` e estilizado em `app/static/css/components/forms.css`.
- Os campos de senha relevantes usam `data-password-input`; ao adicionar um novo formulário com senha, reutilizar esse atributo e o partial em vez de criar outra validação visual.

### Plataforma e planos

- A plataforma possui criação, edição e exclusão de planos em `app/admin/plans.py`, `app/routes/platform.py` e `app/templates/admin/partials/_plans.html`.
- A exclusão física é bloqueada quando o plano está vinculado a assinaturas/empresas. A interface mostra quantas empresas usam cada plano e orienta desativá-lo para impedir novas assinaturas.
- `platform.index` calcula `plan_subscription_counts` e o painel mostra total de planos e quantidade de planos ativos.

### Ícones, aparência e limpeza

- Emojis foram removidos da aplicação, do site de exemplo e das mensagens WhatsApp. A interface usa o sprite SVG existente ou SVG inline quando a página é independente.
- Foi adicionado o bloqueio visual de sublinhado azul nos itens do pipeline em `app/static/css/components/pipeline.css`.
- `app/static/css/unslop.css` continua carregado por último para consolidar o acabamento visual da aplicação.
- Após auditoria de referências, foram removidos somente os artefatos JSON históricos sem uso `producao_homologacao_etapa_16.json` e `relatorio_homologacao_etapa_15.json`. Migrações, testes, documentação, backups e arquivos operacionais não devem ser removidos sem confirmar suas referências.

### Validações recentes

- `python -m compileall -q app migrations`
- Compilação Jinja dos 97 templates existentes
- `node --check app/static/js/password-policy.js`
- `node --check app/static/js/validators.js`
- `git diff --check`
- `docker compose up -d --build app`; o serviço ficou saudável.

O detector visual usado na revisão não encontrou erro funcional; os avisos restantes são recomendações de design em páginas de autenticação independentes e não devem ser tratados como falha de execução.

## Atualização posterior — 2026-11-06 — Páginas de erro

- As páginas HTML de erro não usam `base.html`, sidebar, topbar ou menu da aplicação. O layout independente fica em `app/templates/errors/base.html` e é estilizado por `app/static/css/errors.css`.
- Existem páginas específicas para 400, 401, 403, 404, 405, 408, 500, 502, 503 e 504, com título, explicação e orientação de recuperação próprios. A página genérica `errors/error.html` continua atendendo códigos não mapeados.
- Os handlers globais agora cobrem 408, 502 e 504, além dos códigos já existentes. Respostas JSON de `/api/` continuam retornando JSON e não usam as páginas HTML.
- A interface de erro é responsiva, tem alternância de tema, foco visível, SVGs inline sem emojis, referência de suporte para erros 5xx e ações para tentar novamente ou acessar o sistema.

### Tela de criação de empresa

- `/platform?view=new-company` usa uma coluna única, com um formulário central de largura controlada e superfície única; não usar resumo lateral ou card auxiliar nessa tela sem nova validação visual.
- Os campos permanecem divididos em Dados da empresa, Responsável e Assinatura e acesso. O domínio/subdomínio e a hospedagem continuam com atualização dinâmica pelo `app/static/js/admin.js`.
- O acabamento usa as superfícies, bordas e tokens do admin em `app/static/css/components/admin.css`, com espaçamento reduzido no mobile.

### Sidebar do super admin

- O endpoint `platform.operations` precisava estar no conjunto de endpoints que ativa `platform_workspace`; sem isso, em alguns contextos o layout podia ser tratado como tenant e os links da sidebar ficavam inconsistentes.
- Os links **Operação e gargalos** e **Auditoria global** em `app/templates/admin/partials/_module_nav.html` agora têm estado ativo, `aria-current="page"` e o grupo usa o mesmo atributo de ação dos demais módulos.
- Correção adicional: o fallback de `admin_view` na navegação não pode ser `overview` quando a variável está ausente. Em `/platform/audit` e `/platform/operations`, usar string vazia para evitar marcar **Visão geral** indevidamente.

## Atualização posterior — 2026-11-06

### Hospedagem opcional de site por assinatura

- O painel `/platform?view=plans` permite definir, por plano, o percentual adicional cobrado pela hospedagem do site no servidor do Zokyo (`plans.hospedagem_percentual`). O percentual aceita de 0 a 1000; zero significa que a opção não acrescenta valor.
- Na criação de uma empresa e na tela de gerenciamento da empresa, o super admin pode marcar **Hospedar o site desta empresa no servidor do Zokyo**. A escolha é salva na assinatura (`organization_subscriptions.site_hospedado`), não no plano, porque empresas diferentes podem fazer escolhas diferentes usando o mesmo plano.
- O total mensal é calculado como preço base do plano mais o percentual de hospedagem. A função central é `Plan.preco_com_hospedagem()` e a assinatura expõe `preco_mensal_cobrado`; o checkout Asaas usa esse total ajustado.
- A tela mostra o percentual configurado e atualiza o resumo do preço imediatamente quando o plano ou a opção de hospedagem muda. A API `/platform/subscription` também retorna `site_hospedado` e `preco_mensal` já calculado.
- A migration correspondente é `20261106_0040_add_site_hosting_pricing.py`; aplicar com `flask --app wsgi:app db upgrade` antes de usar a funcionalidade.
- A tela de planos permite editar todos os campos do modelo, incluindo o ciclo de cobrança (`MONTHLY`, `QUARTERLY`, `SEMIANNUALLY` e `YEARLY`). O backend valida os ciclos antes de salvar e mantém compatibilidade com formulários antigos sem hospedagem/ciclo.

### Importação de dados externos — 2026-11-06

- `app/services/external_database_importer.py` mantém o importador Firebird legado e adiciona `GenericExternalImporter` para SQLite, MySQL, MariaDB, CSV, XLSX e ZIP com CSVs.
- A tela `/importacao/bancos` deixou de exibir fontes “em preparação”. Ela oferece perfil automático ou por entidade (clientes, produtos, ordens de serviço e financeiro), separador CSV, aba XLSX, conexão de rede e envio de arquivo pelo navegador.
- O adaptador usa aliases de colunas comuns (`clientes`, `customers`, `produtos`, `products`, `os`, `orders`, `lancamentos` etc.) e sempre preserva o fluxo de analisar schema, mapear, gerar prévia, revisar duplicidades e confirmar. Colunas sem alias são informadas como ignoradas.
- Uploads ficam temporariamente em `instance/import_uploads`; a senha da origem não vai para sessão, banco ou log. Os logs registram apenas tipo da origem, contagens, inválidos e duplicidades.
- A importação continua protegida por `platform_controlled_*`, portanto está disponível somente ao super admin conforme a regra de segurança já documentada. Sistemas proprietários sem exportação compatível devem ser exportados para CSV/XLSX e revisados no mapeamento antes da confirmação.
- Validações executadas nesta alteração: `python -m compileall -q app` e `node --check app/static/js/pages/importacao_bancos.js`. O host não possui `pytest` instalado.

### Sidebar de configurações — 2026-11-06

- Usuários vinculados a uma empresa, inclusive o dono/admin da assistência, não devem ver `Dados da empresa` nem `Meu Site` na sidebar.
- A condição anterior estava invertida e mostrava esses itens para tenants quando `can_manage_platform` era falso. A correção está em `app/templates/partials/_sidebar.html`, usando `current_user.organization_id` para ocultar os itens e também o módulo administrativo vazio.
- As rotas continuam protegidas por `configuration_page_required`; portanto esconder o link não é a única barreira de acesso.
- A rota do super admin `/platform/companies/<organization_id>/settings` também passa explicitamente `platform_workspace=True` e `current_platform_view="organizations"` ao template, evitando que a página seja renderizada como tenant quando aberta diretamente pela URL.
- Correção adicional: os endpoints `platform.company_settings`, `platform.company_settings_save`, `platform.company_settings_dashboard` e `platform.company_settings_os_options` foram incluídos em `GLOBAL_PLATFORM_ENDPOINTS`. Sem isso, o ABAC negava o acesso cross-tenant legítimo do super admin antes da rota executar.
- As páginas de erro usavam o endpoint inexistente `auth.login`; os links foram ajustados para `auth.login_page`, evitando que uma resposta 404/403 se transformasse em 500.

### Importação por empresa no painel global — 2026-11-06

- A importação não fica mais como módulo da assistência. O acesso principal está em `platform.company_settings_importacao`, em `/platform/companies/<organization_id>/settings/importacao`, dentro das configurações de cada empresa.
- `app/templates/pages/configuracoes.html` mostra o atalho **Importar dados** apenas no modo super admin. Donos e usuários tenant continuam sem esse link e sem acesso às APIs.
- O `organization_id` da empresa selecionada acompanha upload, teste, schema, mapeamento, prévia, logs e commit. A sessão compara esse destino novamente antes da gravação para evitar importação no tenant errado.
- `/importacao/bancos` virou compatibilidade: redireciona para a lista de empresas; com `organization_id`, encaminha para as configurações de importação da empresa.

### Auditoria LGPD — 2026-11-06

- O projeto foi classificado como cenário **C — híbrido**: base legada em produção/desenvolvimento contínuo e novas funcionalidades.
- O diagnóstico inicial está em `.lgpd/discovery.md` e o plano priorizado em `.lgpd/gaps.md`. O estado e o checkpoint estão em `.lgpd/STATUS.md`.
- A auditoria parou obrigatoriamente no checkpoint L1 antes do data mapping. Não implementar política jurídica, ROPA final, RIPD ou comunicação externa sem revisão/aprovação humana.
- Após o usuário pedir continuidade, foram concluídos os rascunhos técnicos L2–L8: `.lgpd/data-map.md`, `.lgpd/legal-basis.md`, `.lgpd/lia/`, `.lgpd/vendors/`, `.lgpd/transfers/`, `.lgpd/retention.md`, `.lgpd/anonymization.md`, `.lgpd/dsar/workflow.md` e `.lgpd/incidents/`. A política de privacidade L9 ainda não foi gerada por causa do checkpoint jurídico obrigatório.
- O usuário esclareceu o contexto: a Zokyo aluga o sistema para as assistências; cada assistência é, em regra, controladora dos dados de sua operação, enquanto a Zokyo é principalmente operadora e controladora independente apenas para os dados próprios do SaaS (contratação, cobrança, segurança, suporte e obrigações legais).
- A infraestrutura principal será um servidor local na residência do responsável, no Brasil. Isso reduz a hipótese de transferência internacional no servidor principal, mas não resolve automaticamente SMTP, Asaas, Meta, Cloudflare, S3, Sentry ou outros serviços externos eventualmente ativados.
- O sistema pode ser acessado por menores. Foi criado `.lgpd/eca-digital.md` com avaliação preventiva e plano para idade, responsável legal, controles parentais, antiperfilização e RIPD. A implementação ainda está pendente; não afirmar conformidade.
- As perguntas que ficaram pendentes foram explicadas assim: retenção significa por quanto tempo cada tipo de dado permanece guardado; provedores significa serviços externos usados além do servidor local. A política de privacidade L9 continua bloqueada até novo checkpoint explícito.
- Após o usuário escolher continuar no checkpoint, foi criado o rascunho `.lgpd/policies/privacy-policy-v1.0-draft.md` usando a skill de política de privacidade. Ele não foi publicado e não deve ser tratado como política vigente até preencher os campos pendentes e obter revisão jurídica explícita.
- A pedido de implementar o que faltava, foi criada a migration `20261106_0041_add_privacy_controls.py`: hash encadeado nos novos eventos de auditoria, campos de rastreabilidade para solicitações de titulares e tabela de incidentes.
- Foi implementado canal público `/privacidade/solicitacao` (também por slug de assistência), triagem super admin em `/privacidade/solicitacoes`, registro de incidentes em `/privacidade/incidentes` e o ROPA técnico `.lgpd/ROPA.md`.
- A migration foi aplicada no banco Docker com `docker compose exec -T app flask --app wsgi:app db upgrade` e o banco está em `20261106_0041 (head)`. O GET e POST do canal público foram testados com sucesso; o registro de teste foi removido. Os testes pytest não rodaram neste ambiente porque o módulo `pytest` não está instalado; `python -m compileall -q app migrations` passou.
- A governança configurável do super admin foi adicionada em `/privacidade/configuracao`, usando `PlatformSetting` para controlador, encarregado, canal, política e residência de dados. Não publica a política automaticamente.
- A auditoria ganhou `app/services/audit_integrity.py`, os comandos `flask --app wsgi:app audit-verify` e `audit-backfill --confirm`. A verificação encontrou e corrigiu a normalização de timezone, microssegundos e `organization_id`; o self-test retorna `hash_ok True`. O backfill foi executado no banco Docker e os 26 eventos históricos agora estão hash-encadeados; `audit-verify` retorna `checked=26`, `legacy=0`, `errors=[]`.
- Foi criado o RIPD técnico `.lgpd/RIPD/ripd-portal-laudos-menores.md` e o índice `.lgpd/RIPD/INDEX.md`, com metodologia de alto risco da Resolução CD/ANPD nº 2/2022, ISO 31000/ISO 27005, riscos, salvaguardas e decisão pendente. Ele não está aprovado.
- A exportação de titular em `app/services/privacy.py` agora inclui manifesto e arquivos disponíveis de fotos de laudos/OS, com validação de caminhos e hidratação pelo storage existente; arquivos ausentes continuam registrados no manifesto.
- A tela de retenção foi corrigida para o contexto multiempresa: o super admin seleciona a assistência, as políticas são consultadas/salvas com `organization_id` correto e nenhuma política é ativada sem aprovação explícita.
- O painel global de operações passou a exibir contadores agregados de solicitações LGPD abertas/vencidas e incidentes abertos/críticos, sem mostrar dados pessoais ou conteúdo dos pedidos.
- O workflow de incidentes agora permite ao super admin alterar status (aberto, investigando, contido ou encerrado), severidade, decisão de comunicação e ações corretivas em `POST /privacidade/incidentes/<id>`, com auditoria da atualização.
- A rota pública `/privacidade/politica` foi criada, mas permanece indisponível até o super admin preencher os dados institucionais e confirmar revisão jurídica em `/privacidade/configuracao`; o rascunho nunca é publicado automaticamente.
- Validação final desta etapa: `docker compose ps` mostra app, banco, Redis e servidor de site saudáveis; banco em `20261106_0041 (head)`; `audit-verify` conferiu 26/26 eventos, com `legacy=0` e `errors=[]`; `/privacidade/solicitacao` respondeu HTTP 200 e `/privacidade/politica` respondeu HTTP 503 enquanto não publicada. `compileall` e `git diff --check` passaram; pytest não está instalado neste ambiente.
- Correção posterior nos fluxos administrativos LGPD: formulários de solicitações/incidentes passaram a apontar para `POST /privacidade/solicitacoes/<id>` e `POST /privacidade/incidentes/<id>`. Pedidos concluídos exigem identidade validada e resposta; recusas exigem motivo; encerramento de incidente exige decisão de comunicação e ações corretivas. `python -m unittest discover -s tests -p test_privacy_workflows.py -v` verifica quatro cenários em SQLite, inclusive acesso negado ao administrador tenant.
- A migration `20261106_0042_incident_timeline.py` e o formulário de incidentes registram quando o controlador soube da afetação, quando comunicou ANPD/titulares e o protocolo. Horários exigem ISO 8601 com fuso e não podem estar no futuro nem preceder o conhecimento. A validação operacional de prazos úteis e a comunicação externa continuam manuais. A suíte `test_privacy_workflows.py` cobre também essa cronologia.
- Após o rebuild e `docker compose exec -T app flask --app wsgi:app db upgrade`, o banco local ficou em `20261106_0042 (head)`. O app retornou healthy; `audit-verify` manteve 26/26 eventos sem erros; o GET `/privacidade/solicitacao` retornou HTTP 200; os quatro testes de integração SQLite, `compileall` e `git diff --check` passaram.
- O formulário público de solicitações agora oferece explicitamente confirmação, bloqueio, informações sobre compartilhamento, consequências de não consentir, revogação de consentimento e revisão de decisão automatizada; os tipos são validados por um catálogo único em `app/services/privacy.py`. O texto da página deixa claro que o pedido é registrado no recebimento, sem deslocar o marco do prazo pela validação de identidade. O quinto teste cobre aceitação de tipos novos e rejeição de tipo desconhecido; atendimento imediato e execução de todos os direitos ainda dependem de fluxo operacional.
- Última validação local: rebuild do app concluído, Docker healthy, migração `20261106_0042 (head)`, auditoria `checked=26`, `legacy=0`, `errors=[]`, formulário público HTTP 200 com o novo catálogo, e cinco testes de integração SQLite aprovados.
- A avaliação ECA Digital foi refinada com inventário de seis fluxos: site de assistência, consulta pública de OS, portal de orçamento, API de cliente, pedidos de privacidade e painel interno. O acesso possível por menores justifica triagem, mas não prova automaticamente o enquadramento de cada fluxo. O Art. 9º, §1º, sobre verificação a cada acesso foi restringido corretamente a conteúdo/produto/serviço impróprio, inadequado ou proibido para menores; decisão sobre contas de menores e conteúdo 18+ dos sites depende do responsável pelo produto.
- A cadeia de auditoria agora usa a migration `20261106_0043_serial_audit_chain.py` para criar `audit_chain_head`, cuja linha é bloqueada transacionalmente por `SELECT ... FOR UPDATE` na criação de cada evento. Isso serializa a escrita entre workers e permite que `audit-verify` detecte exclusão da ponta da cadeia. A migração valida/backfilla eventos legados e se recusa a prosseguir se houver hash existente inconsistente. O sexto teste isolado verifica encadeamento e detecção de perda do último evento; UPDATE/DELETE físico e alerta agendado ainda faltam.
- `0043` foi aplicada com o app local parado e reiniciado em seguida: `db current` mostra `20261106_0043 (head)`, Docker healthy, `audit-verify` mostra `total=26`, `checked=26`, `legacy=0`, `errors=[]`, e o canal público respondeu HTTP 200. Os seis testes de integração SQLite, `compileall` e `git diff --check` passaram.
- A migration `20261106_0044_audit_append_only.py` instala triggers MariaDB/SQLite que bloqueiam UPDATE e DELETE diretos em `eventos_log`. Listeners ORM rejeitam a mesma mutação na aplicação; `audit-backfill` agora não altera cadeia selada e sinaliza evento legado inesperado para investigação. A suíte isolada cobre tentativa de update/delete ORM; usuários com privilégio DDL ainda conseguem remover triggers, por isso segregação de permissões e alertas permanecem necessários.
- `0044` foi aplicada no MariaDB local com o app parado: `db current` = `20261106_0044 (head)`, app healthy, `audit-verify` = `checked=26`, `legacy=0`, `errors=[]`; consulta a `information_schema.TRIGGERS` confirmou os triggers de bloqueio de UPDATE e DELETE.
- O processo dedicado de scheduler recebeu o job diário `verificar_auditoria`: a checagem completa sinaliza erro para o heartbeat/alerta operacional existente se encontrar hash inconsistente ou evento legado. O comando `audit-verify` também retorna falha em ambos os casos. Este job não está ativo no Docker local porque `SCHEDULER_ENABLED` é falso no serviço web e não há serviço de scheduler no compose; não habilitar no web sem isolar os outros jobs de notificação/retenção.
- O histórico de incidentes ganhou a migration `20261106_0045_incident_revisions.py`, tabela append-only com baseline de registros antigos e snapshot de cada criação/atualização nova, além de triggers MariaDB/SQLite contra UPDATE/DELETE. O super admin pode expandir o histórico de cada incidente. A migração foi aplicada no MariaDB local: `db current` = `0045 (head)`, app healthy, `audit-verify` = 26/26, legacy=0, errors=[]; `information_schema.TRIGGERS` confirmou quatro triggers (dois de eventos, dois de versões). Os sete testes de privacidade, `compileall` e `git diff --check` passaram.
- O scheduler dedicado também agenda `monitorar_prazos_privacidade` a cada 24h: pedidos de titulares vencidos ou a vencer em até 2 dias e incidentes com afetação conhecida há mais de 24h sem decisão de comunicação geram alertas estáveis sem PII. A listagem de pedidos destaca vencidos e permite filtrá-los pelo prazo mais antigo; Operação e gargalos mostra incidentes sem decisão. O job não roda no Docker de desenvolvimento enquanto não existir processo dedicado. Oito testes isolados passaram.
- A migration `20261106_0046_subject_request_history.py` acrescenta `response_channel`, `delivered_at`, `delivery_reference` e a tabela append-only `data_subject_request_revisions`, com baseline e triggers MariaDB/SQLite. Os eventos ORM gravam versões de toda criação/atualização; a atualização pelo super admin exige dados de entrega para estados finais, além de identidade para conclusão. O histórico aparece na listagem. Registros finais legados sem entrega permanecem identificáveis e exigem revisão; o sistema registra declaração/protocolo, sem comprovar recebimento externo. Oito testes do workflow e dois testes legados de privacidade passaram em SQLite isolado.
- `0046` foi aplicada no MariaDB local: `db current` = `20261106_0046 (head)`, app healthy, canal público HTTP 200, auditoria 26/26 sem erro e seis triggers confirmados. A base local tinha zero pedidos de titulares, portanto o backfill de baseline em base populada não foi observado em runtime. O teste legado só passa com `DATABASE_URL=sqlite:///:memory:` no processo de teste; o `.env` Windows aponta para MySQL local não exposto pelo Docker.
- `tests/test_subject_request_migration.py` exercita `0046` em SQLite descartável com um pedido antigo: confirma baseline, preservação da resposta e rejeição de UPDATE pelo trigger. Esse teste passou; não há pedido real na base MariaDB local para comparar o backfill nela.
- `docker-compose.prod.yml` passou a usar `APP_DB_USER`/`APP_DB_PASSWORD` para app/scheduler e `MYSQL_USER`/`MYSQL_PASSWORD` para migrate; serviço `db-access` com root executa `scripts/provision_runtime_db.py` após migrations, revoga privilégios antigos e concede apenas DML. O script valida identificadores, diferencia usuário runtime do migrador e verifica concessões finais. O Compose foi validado com variáveis fictícias; um usuário temporário no MariaDB local foi criado, leu os 26 eventos e foi removido. O Docker de desenvolvimento permanece com usuário único; a separação de produção ainda exige implantação real e proteção da conta root/host.
- `restore_database.py` ganhou guard: para restaurar exige `RESTORE_DATABASE_URL` para destino descartável ou `--confirm-in-place` para uso explícito de `DATABASE_URL`/mesmo nome de banco; `BrokenPipeError` agora revela stderr do cliente. `tests/test_restore_guard.py` tem dois testes. Um backup real do MariaDB local foi criado e restaurado em `zokyo_lgpd_restore_check` com URL de destino explícita; auditoria no banco restaurado = 26/26, legacy=0, errors=[], seis triggers presentes. O teste inicial falhou por `URL.__str__` mascarar a senha, corrigido no comando de teste com `render_as_string(hide_password=False)`; fonte não foi tocada. Banco de teste e dump temporário foram removidos. Backup externo e restore com dados de produção ainda não comprovados; o dump atual é inicialmente plaintext e exige criptografia/cópia operacional.
- `scripts/backup_secure.py` agora gera dump em `TemporaryDirectory` privado, cifra com `BACKUP_ENCRYPTION_KEY`, verifica decriptando/checando SHA-256 e publica apenas `.sql.gz.enc` com `.enc.json`. `restore_database.py` decripta `.enc` em temporário privado e confirma hashes antes do restore. `tests/test_secure_backup.py` valida ida/volta e detecção de alteração. Teste real no MariaDB local: backup cifrado criado, `--verify-only` passou, CLI restaurou em `zokyo_lgpd_encrypted_check`, auditoria 26/26 e seis triggers; banco, arquivos e chave de teste removidos. Produção ainda precisa de agendamento, cópia externa, retenção e restore periódico comprovado. O comando legado `backup_database.py` continua gerando plaintext e deve ficar restrito a diagnóstico/compatibilidade.
- `docker-compose.prod.yml` tem serviço `backup` opcional em profile `maintenance`, com conta de migração e volume `backups_data`; o Dockerfile cria `/app/backups` com dono `zokyo`. `docker compose ... --profile maintenance config --format json` com variáveis fictícias confirmou a separação app/runtime e backup/migration, perfil e volume. O serviço não agenda por si; agendamento/cópia offsite e backup cifrado dos uploads ainda faltam. `backup_secure.py` e `restore_database.py` aceitam `BACKUP_ENCRYPTION_KEY` via `--env-file` para uso local.
- `scripts/secure_storage.py` cria e restaura backups cifrados dos uploads locais; o `backup-storage` do Compose de produção monta `uploads_data` somente leitura e publica os artefatos no volume `backups_data`. Restore confere SHA-256, AES-GCM, manifesto e conteúdo antes da extração, e protege uploads ativos/destinos não vazios. S3, offsite, agendamento e evidência de produção continuam pendentes.
- `backup_offsite.py` aceita `--require-kind database-backup --require-kind private-storage-backup` para exigir os dois pares recentes/íntegros antes do rclone; filtro de cópia só inclui `.enc` e `.enc.json`. `docs/DISASTER_RECOVERY.md` foi atualizado para os comandos cifrados. Nenhum remoto/agenda real foi configurado.
- A área temporária em claro do backup de banco e de uploads foi movida para o diretório temporário do contêiner; o volume persistente de backups recebe somente arquivo cifrado/metadata. Testes de ida e volta, adulteração, destino ativo, manifesto extra e par offsite passaram. O volume local de uploads estava vazio no ensaio Docker; o teste de arquivos reais foi em diretório descartável. A imagem foi reconstruída e a configuração de produção validada; nenhum restore de produção foi realizado.
- No Compose de produção, `BACKUP_ENCRYPTION_KEY` está apenas em `backup` e `backup-storage`, fora de `app`, `scheduler` e `migrate`; `docs/DEPLOY.md` explica a injeção temporária da chave para `production-check --strict-integrations`. A configuração expandida confirmou essa segregação. Proteção do disco temporário e das chaves reais ainda depende da infraestrutura.
- Importações externas: `app/utils/import_files.py` limita a limpeza ao diretório e ao padrão UUID do endpoint. Arquivo temporário é apagado após commit bem-sucedido; abandonados há mais de 24 horas são limpos no próximo upload e pelo job diário `limpar_importacoes_temporarias` do scheduler dedicado. O prazo é operacional para upload temporário, não política aprovada de dados definitivos. Teste isolado de limpeza passou.
- Rebuild local após a limpeza de importações: app Docker healthy, `audit-verify` 26/26 (`legacy=0`, `errors=[]`), `compileall` passou. Scheduler de desenvolvimento permanece desligado, então observar o primeiro ciclo real do job em produção.
- `app/routes/platform.py` registra leitura bem-sucedida de páginas do super admin (`platform_access`, tipo `acesso`) com usuário e escopo/empresa, sem query string. `app/templates/pages/logs.html` permite filtrar o novo tipo. Teste isolado em `tests/test_privacy_workflows.py` confirmou duas leituras, cadeia íntegra e ausência de evento para tenant negado. Revisão periódica/motivo individual de suporte ainda são pendências LGPD-18.
- Rebuild local do registro de acessos: app Docker healthy, `audit-verify` 27/27 (`legacy=0`, `errors=[]`), nove testes de workflow de privacidade passaram.
- A ação antiga de "anonimizar cliente" só removia campos da tabela `clientes`, mas logs e outros dados permaneciam. Agora a UI a chama de "Remover dados cadastrais", o serviço bloqueia também coletas vinculadas, não gera solicitação de titular `completed` sem entrega, e a mensagem avisa sobre histórico/auditoria/backups. Três cenários do teste `tests/test_privacy.py` passaram por execução direta; anonimização integral continua pendente.
- As operações novas de auditoria de cliente, usuário, coleta, cobrança e incidente foram alteradas para registrar IDs sem repetir nome/e-mail/título; eventos antigos permanecem imutáveis. É necessário revisar outros logs livres, inclusive `usuario_nome` desnormalizado, antes de afirmar minimização completa.
- Após essas mudanças, três cenários diretos de privacidade e nove testes de workflow passaram, `compileall` passou, app Docker healthy e auditoria 27/27 sem erro. Ainda não há homologação dos fluxos de cliente/cobrança em produção.
- `app/utils/field_crypto.py` não devolve mais `None` quando a chave/salt está errado; lança `FieldDecryptionError` para impedir sobrescrita silenciosa. Teste de falha com salt errado/recuperação com salt correto passou. `docs/KEY_MANAGEMENT.md` descreve chaves, custódia e recuperação; rotação segura de campos/índices e cofre real ainda faltam.
- Em `FLASK_ENV=production`, `field_crypto` e `blind_index` recusam respectivamente `ENCRYPTION_SALT` legado e chave de índice implícita; dois testes novos e dois existentes passaram. O fallback continua disponível somente em desenvolvimento/legado para leitura controlada.
- Rebuild local da imagem após a mudança de chaves: app Docker healthy e auditoria 27/27 sem erros. Produção real não foi validada.
- Configurações da empresa no painel global ganharam “Privacidade dos clientes”, com lista/busca, ficha, exportação e remoção cadastral por `organization_id` + `client_id`, sempre super admin. Os links antigos das páginas de cliente tenant foram retirados. `can_manage_platform` agora exige `organization_id=None`, inclusive quando o e-mail consta em `PLATFORM_ADMIN_EMAILS`. Exportação administrativa é auditada sem registrar DSAR `completed`; concessão manual de consentimento não é oferecida na nova tela por falta de evidência de coleta. Dez testes de workflow passaram, incluindo duas empresas e tenant negado.
- Rebuild local dessa integração: app Docker healthy, auditoria 27/27 sem erro, `compileall`, três testes diretos de privacidade e dez testes de workflow aprovados. Produção real ainda não foi homologada.
- Migration `20261106_0047_subject_identity_evidence.py` acrescenta método, protocolo e horário da conferência de identidade de pedidos de titulares; o formulário exige método/protocolo ao marcar a validação e o histórico append-only preserva os valores. Dados legados ficam nulos. Testes de workflow e migração SQLite passaram; `db current` no MariaDB local = `0047 (head)`, app Docker healthy, `audit-verify` 27/27. Não há verificação externa automática da identidade.
- Contexto confirmado pelo usuário: Zokyo é **um projeto de teste para avaliar se vale continuar a ideia**, sem razão social/CNPJ/endereço/canal institucional/encarregado definidos. Não inventar esses dados nem publicar política jurídica como vigente. A infraestrutura local no Brasil é plano futuro; fluxos de menores e conteúdo 18+ ainda não foram esclarecidos. Continuar controles técnicos no protótipo e manter pendências institucionais explícitas.
- Migration `20261106_0048_consent_evidence.py`: consentimentos agora têm versão do aviso e referência da evidência; triggers MariaDB/SQLite bloqueiam UPDATE/DELETE. Concessão manual foi removida da ficha, e o serviço exige origem de coleta direta e metadados para concessão. Registros antigos ficam com evidência desconhecida. No MariaDB local: `0048 (head)`, triggers confirmados, app healthy, auditoria 27/27. Ainda faltam formulário de coleta real, aviso aprovado/publicado e checagem do consentimento nos tratamentos opcionais; ver `.lgpd/consent.md`.
- `/privacidade/politica` não gera mais uma política genérica com afirmações não verificadas. Ela só redireciona para a URL HTTPS de um documento aprovado, mediante dados institucionais e confirmação de revisão na configuração. Sem documento configurado, retorna 503. Teste de workflow cobre ausência, URL inválida e configuração válida; o protótipo permanece sem política vigente.
- Exportação de cliente em `/platform/companies/<id>/settings/privacy/clients/<id>/export` agora exige POST, CSRF e motivo controlado, registrado no evento de auditoria sem texto livre. O formulário na ficha permite escolher pedido do titular, suporte solicitado ou investigação de incidente. O motivo ainda é autodeclarado; não há vínculo automático com ticket/protocolo. Teste integrado cobre motivo inválido/ausente, isolamento entre empresas e ZIP válido.
- Remoção cadastral na mesma ficha também exige motivo controlado no POST (pedido do titular, cadastro duplicado ou minimização aprovada). Sem motivo, responde 400 antes da mutação; o evento registra o código. Teste confirmou que o cadastro permanece intacto quando a justificativa falta.
- A triagem de DSAR ganhou associação manual de empresa e cliente após identidade validada com método/protocolo. O servidor verifica o par, impede troca de vínculo já gravado e inclui IDs nas novas revisões append-only. Na ficha do cliente, exportação por pedido do titular exige esse vínculo e auditoria com ID do pedido; remoção exige pedido em andamento de eliminação/anonimização; investigação exige incidente da empresa. Pedidos de outra empresa e incidentes de outra empresa são rejeitados. A verificação da identidade ainda é declaração do operador; suporte/duplicidade/minimização não têm comprovante externo automático.
- Migration `20261106_0049_encrypt_privacy_fields.py`: novos pedidos de titulares e incidentes cifram identificadores, descrições, notas e snapshots via `EncryptedText`; colunas curtas viraram `TEXT` e o índice de e-mail em claro dos pedidos foi removido. O MariaDB local tinha zero pedidos/incidentes antes da migration; `0049 (head)`, app healthy, auditoria 27/27. Teste de fluxo confere ciphertext no SQL bruto e leitura ORM; teste SQLite confirma que legado permanece legível. A migration não recriptografa dados antigos nem backups; downgrade bloqueado para evitar truncamento. Ver `docs/KEY_MANAGEMENT.md`.
- Novo comando `flask --app wsgi:app privacy-encryption-audit --strict` conta, sem imprimir PII, campos de pedidos/incidentes e revisões ainda sem prefixo de criptografia. Reprova valor legado ou banco/schema indisponível. No MariaDB local após rebuild: zero valores, app healthy, `0049 (head)`, auditoria 27/27. Teste isolado cobre detecção, saída sem PII, resultado limpo e falha fechada. O comando não lê backups; está no checklist de go-live.
- `privacy-encryption-audit` agora também autentica/decripta cada ciphertext das colunas cobertas com a chave atual; token ilegível reprova até sem `--strict`. Prefixo com maiúsculas diferentes conta como legado em claro, evitando falso zero com `LIKE` case-insensitive. Teste isolado cobre corrupção, prefixo falso e saída sem PII. MariaDB local após rebuild: zero legados e zero ciphertexts ilegíveis, app healthy, auditoria 27/27. Continua sem ler backups ou colunas não inventariadas.
- Exportação administrativa do cliente passou a incluir e-mail, coletas, solicitações vinculadas e mais campos técnicos dos laudos. Consultas de todas as entidades do ZIP agora filtram empresa explicitamente. OS e transações usam whitelists para excluir custos internos, comissões, dados de técnico e payloads do gateway. O ZIP orienta revisão de texto/imagens e não conclui DSAR. Novo `tests/test_subject_export.py` cobriu dados de duas empresas, inclusive vínculos inconsistentes, e confirmou isolamento/cobertura. Ainda faltam portabilidade homologada e revisão humana de conteúdo livre antes da entrega.
- Cada ZIP de exportação administrativa agora recebe SHA-256 dos bytes finais, registrado no evento append-only e no cabeçalho `X-Export-SHA256`. Testes de workflow e exportação compararam digest do corpo, cabeçalho e evento. Isso permite conferir artefato preservado, mas não prova envio ou recebimento pelo titular; ver `.lgpd/dsar/workflow.md`.
- `20261107_0050_subject_export_evidence.py` acrescenta SHA-256 e horário do último ZIP preparado ao pedido de titular vinculado. A rota de exportação grava ambos na mesma transação do evento auditado e a revisão append-only; a listagem exibe o hash. Não altera o status nem registra entrega. Pedidos antigos mantêm os campos vazios, e o arquivo não fica guardado no servidor. O usuário confirmou que Zokyo é somente protótipo nesta fase: manter dados institucionais e aprovação jurídica pendentes, sem pedir CNPJ/encarregado como bloqueio para continuar controles técnicos.
- Após `0050`, Docker app healthy, `db current` = `0050 (head)`, `db check` sem mudanças, auditoria 27/27 íntegra, inspeção de criptografia sem claro/ilegível. Doze testes de workflow e teste de migration passaram. Pendem evidência externa de entrega, homologação de portabilidade e revisão operacional de dados de terceiros antes de entregar exportações reais.
- A área global de privacidade por cliente passou a exigir campo `protocol` para exportação por suporte e remoção cadastral por duplicidade/minimização. Só aceita 4–40 caracteres ASCII em maiúsculas/números/hífens, registra `protocolo=<código>` no evento e recusa ausência/formato inválido com HTTP 400. Não verifica se o atendimento externo existe; a validação ainda é operacional. Testes de workflow cobrem os três casos.
- `20261107_0051_notification_redaction.py` adiciona `Notification.redacted_at`. A política aprovada de retenção da categoria `notifications` passa a limpar somente mensagens enviadas antigas, removendo destinatário, payload, `os_id` e erro, mas conservando ID/chave de idempotência/horários para evitar reenvio acidental. Falhas e envios manuais pendentes ficam para tratamento. A limpeza registra evento agregado sem PII. Dois testes de retenção e o teste isolado da migration passaram; `.lgpd/retention.md` descreve limites.
- `0051` aplicada no MariaDB local: app healthy, `db current` = `0051 (head)`, `db check` sem diff, auditoria 27/27 e inspeção de criptografia sem claros/ilegíveis. A política não foi ativada. Testes: 3 de retenção/migration, 12 de notificações e 7 de contratos de serviços/modelos.
- O job `verificar_auditoria` passou a chamar `assert_event_chain(record_success=True)` e registrar evento imutável com quantidade conferida, último ID e hash da ponta anterior somente após verificação íntegra. `audit-verify` expõe esses dois valores no JSON. `app/admin/operations.py` agora calcula atraso de heartbeat conforme frequência real de cada tarefa e sinaliza ausência de verificação da auditoria; antes todos os jobs eram considerados atrasados após 1 h. Testes: 6 operacionais e 13 de workflow. A prova permanece interna até configurar cópia externa independente.
- Rebuild local após a mudança de auditoria: app healthy, banco `0051 (head)`, `audit-verify` 27/27 íntegro com hash da ponta no JSON, auditoria de criptografia sem valores em claro/ilegíveis, diff sem whitespace inválido. Scheduler local segue desligado; o registro automático foi exercitado apenas em teste isolado.
- O fluxo de auditoria pode gerar `*.audit-anchor.json` sem PII em `AUDIT_ANCHOR_DIR` após verificação íntegra e conferir a âncora anterior contra a cadeia atual. `docker-compose.prod.yml` monta `backups_data` no scheduler e define `/app/backups` como diretório de âncoras; `backup_offsite.py` inclui o padrão e aceita `--require-audit-anchor`. `audit-verify --anchor-dir` compara manualmente. Testes de operação/backup cobrem escrita, divergência e ausência de âncora. Sem remoto externo configurado no protótipo, não declarar âncora externa operante.
- Validação dessa etapa: 30 testes combinados passaram; o restaurador de uploads agora relata arquivo do manifesto ausente com erro específico (um teste existente estava falhando). Compose de produção passou `config --quiet` com variáveis falsas de validação, sem configurar produção. Docker local healthy, `0051 (head)`, verificação de auditoria 27/27 com `--anchor-dir` vazio e criptografia zero/zero. Nenhuma cópia remota nem scheduler foram ativados.
- `20261107_0052_encrypt_notifications.py` amplia `notifications.recipient` e converte `payload` JSON para texto cifrado, cifra `last_error` e migra linhas legadas usando chave/salt atuais. `EncryptedJSON` mantém `dict` no ORM e falha fechado em ciphertext/JSON inválido. `privacy-encryption-audit --strict` inclui as três colunas. Testes dedicados verificaram SQL bruto sem PII, leitura, corrupção e legado; testes de notificações/OS/retenção passaram. Aplicação no MariaDB local ainda pendente nesta etapa.
- `0052` aplicada no MariaDB local: app healthy, `db current` = `0052 (head)`, `db check` sem mudanças, scanner de criptografia zero/zero, auditoria 27/27. Teste de inserção no MariaDB confirmou ciphertext em `recipient` e `payload`, com rollback. A base local tinha zero notificações antes da migração; o backfill de linhas legadas só foi exercitado em SQLite. Backups antigos ainda podem conter notificações em claro.
- Suíte completa Python após `0052`: 341 passaram, 1 ignorado, 34 falharam. O teste de migration esperava a revision antiga `0038`; foi atualizado para `0052` e passou isoladamente. As demais falhas observadas concentram-se em expectativas de permissões/rotas/landing anteriores; não declarar suíte completa verde nem atribuir todas as falhas à criptografia. Testes focados de notificação, OS, retenção, scanner e migração passaram.
- O canal público de DSAR ganhou limite adicional configurável `PRIVACY_REQUEST_LIMIT_PER_HOUR` (padrão 10 POSTs/hora por IP), compartilhado entre `/privacidade/solicitacao` e `/privacidade/solicitacao/<slug>`. Resposta 429 tem `Retry-After`, não grava pedido nem repete e-mail; formulário, erro e confirmação usam `Cache-Control: no-store, private`. Texto livre orienta minimização. O bucket dedicado usa HMAC do IP com finalidade separada; os limites globais/API também gravam pseudônimos HMAC de 43 caracteres (inclusive no fallback MariaDB). Vinte e dois testes de workflow/rate limit passaram; 10 testes de autenticação passaram e um teste de configurações preexistente continuou falhando com 302 esperado como 200. Após o primeiro rebuild Docker, GET retornou 200 sem cache, DB `0052 (head)`, auditoria 27/27 e scanner de criptografia zero/zero.
- Migration `20261107_0053_clear_legacy_rate_keys.py` apaga contadores temporários de `api_rate_limits` anteriores, que poderiam guardar IP em claro; isso reinicia uma vez os limites globais/API no deploy. Bloqueios de login são preservados. Vinte e nove testes focados de workflow/rate limit/migrations passaram. Após rebuild, app Docker healthy, `db current` = `0053 (head)`, `db check` sem operações pendentes, auditoria 27/27 íntegra e scanner de criptografia zero legados/ilegíveis.
- Migration `20261107_0054_pseudonymize_login_attempts.py` converte chaves antigas de login para pseudônimos HMAC, mantendo tentativas e bloqueios ativos; runtime usa mesma derivação. O banco local tinha 1 registro e depois do upgrade ficou com 0 IPs em claro em `login_attempts`; 23 testes focados de rate limit/autenticação/migração passaram. Ainda verificar logs HTTP/proxy e backups anteriores; HMAC não é anonimização. A limpeza de registros vencidos depende do scheduler, não está garantida no protótipo local.
- Validação combinada de DSAR público, rate limit, autenticação e migrations: 39 testes aprovados. Docker app healthy, banco `0054 (head)`, `db check` sem alterações, auditoria 27/27 íntegra e scanner de criptografia zero/zero. A suíte geral continua com falhas anteriores; não afirmar validação total do sistema.
- Logs de acesso novos: Gunicorn e Nginx registram somente horário, método, status, tamanho e duração, sem IP, URL, query, referer ou user agent. O filtro/formatador Flask mascara também tracebacks e argumentos de log em dicionário. Teste real detectou inicialmente que Nginx escrevia dois logs (um herdado com URL completa); após pôr `access_log` no `server`, requisição com marcador na query retornou 200 e só gerou uma linha mínima, sem marcador/IP. Gunicorn também retornou 200 sem marcador/IP nos logs. `nginx -t`, `gunicorn --check-config` e 22 testes focados passaram. Logs históricos/erro do proxy, Docker/journald, serviços externos e backups continuam pendentes de revisão e retenção operacional.
- O logger Flask agora não propaga para root e preserva o handler rotativo; `app.*` herda o handler, Werkzeug/SQLAlchemy usam handlers filtrados. Teste de arquivo confirmou `[EMAIL]` sem endereço original. Após rebuild da correção, app Docker healthy e 22 testes focados aprovados.
- Migration `20261107_0055_encrypt_session_signature_metadata.py`: `UserSession.ip_address/user_agent` e `OrderSignature.signer_name/ip_address` usam `EncryptedText`; scanner de criptografia inclui as quatro colunas. No MariaDB local havia 17 sessões e zero assinaturas; upgrade `0055 (head)`/`db check`/scanner zero claro e zero ilegível/app healthy. Backfill de assinaturas testado em SQLite, não em MariaDB com dados reais. Teste da tela de sessões confirma IP legível no HTML enquanto o banco guarda ciphertext. Backups anteriores à migration permanecem fora da inspeção. Oito testes de migration/novos, 18 de auth/assinatura/scanner/modelos e 17 após reforçar teste da tela passaram.
- `app/services/retention.py` agora oferece `user_sessions` como categoria de política por assistência, desativada por padrão e dependente de aprovação explícita. O job elimina somente sessões expiradas ou revogadas há mais tempo que o prazo aprovado, preserva sessões ativas e de outras empresas e grava evento agregado. O painel mostra a categoria; teste de rota rejeitou ativação sem aprovação. 19 testes de retenção/workflow passaram. Sessões de super admin (`organization_id=NULL`) e prazo final ainda pendem; scheduler local desligado.
# Registro de continuação — 2026-11-18

- Operações: reteste de `tests/test_operational_alerts.py`, `tests/test_production_readiness.py` e `tests/test_health_errors.py`: 20 aprovados. O painel `/platform/operations`, a API agregada e métricas já estavam implementados; isso verifica sua cobertura, não substitui inspeção autenticada no navegador.
- Raspberry Pi: `.env` de produção estava com modo `0600`; segredos requeridos passaram validação de presença/comprimento sem imprimir valores. Ajustei o drop-in `zokyo.service` com `UnsetEnvironment=BACKUP_ENCRYPTION_KEY`, instalei a unidade `zokyo-scheduler.service` com a mesma remoção de variável e confirmei via `/proc/<pid>/environ` (leitura privilegiada) que a chave não está no ambiente do Gunicorn. Naquele checkpoint a chave ainda estava no `.env`; a separação root-only e os comandos compatíveis foram concluídos depois, na seção “Chave de backup fora do deploy” abaixo.
- Scheduler segue `disabled/inactive` intencionalmente: os jobs processam notificações/e-mails e aplicam retenção. Unidade validada com `systemd-analyze verify`; nenhum job automático foi iniciado.
- Depois do restart do serviço web, `systemctl` reportou Zokyo ativo; Nginx, MariaDB, Redis e Cloudflare Tunnel ativos; `nginx -t` passou. No próprio Pi, por Nginx local com Host correto, `/healthz`, `/readyz`, login DJTech e login Respawn Tech retornaram 200. A tentativa nesta sessão pelos endereços públicos retornou 403 do Cloudflare Access sem sessão, portanto não é evidência de indisponibilidade nem validação pública concluída.
- `oque_falta.md` agora reflete o MariaDB local em loopback, verificação dos segredos, painel operacional e estado instalado/desativado do scheduler. Permanecem externos: backup remoto e restauração completa, homologação de envio automático/retenção, acesso público autenticado, piloto real e integração Meta.

## Continuação — backup e prontidão, 2026-11-18

- Reexecutei os testes controlados de `backup_crypto`, `backup_offsite`, `restore_database`, `secure_storage`, `secure_backup` e validação de conjuntos: **22 aprovados**. Não acessaram serviço externo nem produziram cópia dos dados reais de produção.
- Executei `flask --app wsgi:app production-check --strict-integrations` no Raspberry Pi. Única falha reportada: `WHATSAPP_CLOUD` sem token, phone number ID e versão da API Meta. O comando retorna reprovação até configurar a integração ou decidir formalmente operar sem ela.
- Backup externo e agendamento continuam pendentes por dependerem de escolha de destino, região, retenção, credenciais e responsável. Não há remoto `rclone` homologado, e um backup no próprio Pi não atende recuperação fora do host.
- Em read-only no host: serviço Zokyo, Nginx, MariaDB, Redis e cloudflared ativos; MariaDB, Redis e Gunicorn em loopback. SSH escuta na porta 22 em todas as interfaces; UFW não está instalado e o ruleset nftables está vazio. Não alterei acesso remoto/firewall sem conhecer o encaminhamento do roteador e validar regra de administração. `apt list --upgradable` retornou 151 pacotes, inclusive versões nos repositórios `stable-security`; nenhuma atualização foi aplicada sem janela de manutenção.
- `flask db check` retornou “No new upgrade operations detected”; `privacy-encryption-audit --strict` retornou 0 valores legados em claro e 0 ciphertexts ilegíveis. No ambiente público, os hosts devolveram 403 pelo Cloudflare Access sem sessão; não é falha de origem, mas impede marcar o teste externo como concluído nesta sessão.

## Chave de backup fora do deploy — 2026-11-18

- Separada a chave ativa em `/etc/zokyo-secrets/backup.key`, `root:root`, modo `0600`, dentro do diretório `root:root` modo `0711`. O `.env` passou a guardar somente o caminho `BACKUP_ENCRYPTION_KEY_FILE`; a variável com o valor foi removida do `.env` central, dos quatro `.env` dos releases e de quatro snapshots de configuração. Os nove arquivos mantêm modo `0600`; nenhuma cópia com a chave inline permaneceu na varredura root. Havia uma única chave distinta, preservada no arquivo protegido.
- `backup_crypto.key_from_env()` agora aceita arquivo protegido, recusa symlink/arquivo não regular e qualquer permissão de grupo/outros, e valida formato e tamanho da chave. Scripts de backup de banco, uploads e restore propagam o caminho separado. `production-check` aceita o caminho quando verifica arquivo regular root-owned sem permissões de grupo/outros, sem ler o conteúdo.
- Testes: Ruff aprovado e 28 testes focados de chave, prontidão, CLI, backup, storage, restore, offsite e geração de ambiente aprovados. Na instalação do Pi, o leitor privilegiado validou 32 bytes; cifragem e decifragem de conteúdo sintético passaram. Nenhum backup real foi criado.
- Após a remoção e reinício, Gunicorn permaneceu ativo e `/healthz`, `/readyz` e login dos dois tenants retornaram 200 por Nginx local. A inspeção privilegiada do ambiente do Gunicorn confirmou que `BACKUP_ENCRYPTION_KEY` está ausente. `production-check --strict-integrations` continua reportando somente WhatsApp Cloud sem credenciais Meta. Scheduler segue desligado.
- Falta manter cópia segura da chave em cofre externo antes de depender de backups criptografados; sem isso, perda do Pi pode tornar os backups irrecuperáveis. Nenhum timer ou backup externo foi ativado.

## Baseline do detector de segredos — 2026-11-21

- O CI de `1c6925d` passou nos testes, cobertura, migrações, Node e segurança da imagem; o job Python falhou somente porque `detect-secrets-hook` atualizou a linha de uma ocorrência histórica já marcada como falso positivo neste arquivo.
- O baseline mudou apenas a linha dessa ocorrência (`820` para `826`) e `generated_at`; a varredura integral repetida com detect-secrets 1.5.0 passou. Nenhum segredo novo foi encontrado.

## Contraste dos botões por tema — 2026-11-21

- Cores de botões primários, de sucesso e perigo e do cabeçalho azul agora usam tokens compartilhados do tema.
- Texto branco sobre sucesso/perigo em tema escuro tinha contraste de 1,86:1 e 3,76:1. Os tokens passaram a usar texto escuro no tema escuro; razões medidas: 10,45:1 (verde), 5,17:1 (vermelho), 7,13:1 (verde claro) e 4,83:1 (vermelho claro).
- Testes Node confirmam o uso dos tokens e o mínimo 4,5:1 nos dois temas; checagem de sintaxe JavaScript passou. Auditoria visual em navegador continua indisponível neste checkout.

## Microcopy das sugestões de defeitos — 2026-11-21

- Corrigidas sugestões de defeito da OS e o rótulo acessível: acentos em “não”, “rápido”, “áudio”, “vídeo”, “conexão” e “impressão”, além de substituir “Touch falhando” por “Toque não responde”.
- Teste Node impede a regressão desses termos. Isso cobre a tela de abertura de OS; a revisão humana de português das demais telas continua pendente.

## Tokens dos badges de status — 2026-11-21

- Cores de texto e fundo dos badges vermelho, azul-claro, índigo e cinza foram movidas para tokens do tema. Removidas exceções de cor embutidas no CSS dos componentes.
- Teste Node verifica tokenização e contraste WCAG AA (mínimo 4,5:1) nos temas claro e escuro, compondo fundos translúcidos sobre a superfície real do tema.

## Contraste do indicador de força de senha — 2026-11-21

- Os cinco níveis do indicador deixaram as cores literais e agora usam tokens por tema. No claro, as cores antigas chegavam a cerca de 2,3:1 em texto normal; os novos tokens ficam entre 4,92:1 e 7,13:1. No escuro, ficam entre 6,38:1 e 11,52:1.
- Testes Node conferem cada nível em ambos os temas contra a superfície do formulário. A checagem de sintaxe JavaScript também passou; revisão em navegador continua pendente por falta de ambiente E2E local.
- Validei no Pi os entrypoints completos com dados sintéticos: `backup_secure.py` usou um `mysqldump` falso, publicou dump cifrado e `restore_database.py --verify-only` verificou metadata, hash e decifragem; `secure_storage.py create` publicou um tar cifrado de um arquivo sintético e `restore --verify-only` confirmou seu manifesto. Os dois conjuntos temporários foram removidos. Não houve conexão ao MariaDB de produção, inclusão de uploads reais ou gravação de backup real.
- Preparei `/home/tamanini/backups/zokyo` como diretório privado `root:root`, modo `0700`. Ele está no mesmo host; permanece sem agendamento, retenção e cópia externa.
- Testei também como usuário `tamanini` (mesma identidade do Gunicorn): leitura de `/etc/zokyo-secrets/backup.key` falhou como esperado. A checagem de prontidão continua capaz de verificar dono/permissões sem ler a chave. O diretório `instance` de produção tinha 1 arquivo regular, 0 symlinks e ocupava 44 KiB; não fiz cópia desses dados. O procedimento nativo agora orienta arquivar toda a pasta `instance`, cobrindo `reports` e futuros `uploads`, em vez de presumir que só existe `instance/uploads`.

## Continuação — hardening e backup automatizado local, 2026-11-19

- Executei restore real do fluxo de MariaDB em schema temporário descartável, com dump sintético e uma linha artificial; conferi o conteúdo e removi o schema. Nenhum dado de produção foi restaurado no exercício.
- No Pi, `nftables` foi ativado com entrada bloqueada por padrão e SSH/HTTP permitidos somente da LAN `192.168.100.0/24`. SSH por senha, autenticação keyboard-interactive e login root foram desativados. `sshd -t`, configuração efetiva, nova sessão por chave pública através do túnel Cloudflare e rejeição de autenticação por senha passaram. Nginx, `/healthz`, `/readyz` e logins dos tenants responderam 200 após a mudança. Configurações correspondentes em `deploy/raspberry-pi/`.
- Instalei timers systemd locais: MariaDB às 02:15, arquivo persistente `instance` às 02:35 e freshness watchdog às 04:00, com até cinco minutos de atraso aleatório nos backups e retenção local de 14 dias. Testei unidades com `systemd-analyze verify`, execução manual e estado de sucesso. Artefatos reais foram cifrados no Pi e passaram `restore_database.py --verify-only` e `secure_storage.py restore --verify-only`; não restaurei o banco real.
- O watchdog valida presença, idade, metadados, tipo e tamanho dos dois backups. Falhas ou backups vencidos acionam serviço de alerta SMTP com conteúdo mínimo. Testes direcionados de backup/restore e CLI: **43 aprovados**; Ruff aprovado. Os testes próprios de `check_backup_freshness.py` e `notify_backup_failure.py` atingiram **100% de statement e branch coverage**. Um e-mail marcado como teste foi aceito pelo servidor SMTP configurado; isso não prova entrega na caixa. Nenhuma falha real foi provocada.
- A cópia permanece no mesmo Raspberry Pi e não há cópia externa nem da chave em cofre externo; portanto não está protegida contra perda do host. O scheduler geral da aplicação continua desativado. A auditoria do roteador/port-forward não foi feita. Permanecem 151 pacotes de sistema atualizáveis, inclusive de segurança, aguardando janela de manutenção.
- Atualizei `oque_falta.md`, `docs/DEPLOY_RASPBERRY_PI.md`, `docs/DISASTER_RECOVERY.md` e `docs/GO_LIVE.md` para descrever estado, evidências e limites atuais.

## Continuação — manutenção do host, 2026-11-18

- Com autorização do proprietário, executei `apt-get upgrade -y` (sem `full-upgrade`): **140 pacotes atualizados, zero instalados, zero removidos e 11 retidos** por dependências, incluindo kernel e componentes de câmera. Não houve reinicialização. Não há marcador `/var/run/reboot-required`; pacotes de kernel permanecem pendentes e o kernel ativo não foi trocado.
- Pós-upgrade: `dpkg --audit` vazio; `systemctl --failed` vazio; Zokyo, Nginx, MariaDB, Redis, nftables, SSH e Cloudflare Tunnel ativos; `nginx -t` passou. `/healthz`, `/readyz`, login DJTech e login Respawn Tech retornaram HTTP 200 localmente. Timers de backup permanecem ativos.
- Revisão limitada do roteador: `upnpc -l` não encontrou gateway IGD; TCP 80/443 no gateway responderam e 7547/8080 não responderam. Isso não revela regras NAT/port-forward; sem acesso administrativo ao roteador, a revisão externa permanece pendente.
- Fiz uma réplica manual dos quatro conjuntos cifrados existentes (oito arquivos incluindo JSON) para `/home/pietro/Backups/Zokyo/pi-20261118-2207`, fora do repositório; SHA-256 de cada arquivo bateu com o Pi, diretório `0700` e arquivos `0600`. A cópia não é off-site, não tem atualização automática e não inclui a chave. Nenhum restore foi feito a partir dela.
- Em 2026-11-19, a simulação sem alterações de `apt-get -s full-upgrade` explicou os 11 retidos: planeja 10 upgrades, 11 instalações, 1 remoção (substitui `libcamera0.7` por `libcamera0.8`) e inclui kernel `6.18.60`. Não executei porque exige reboot remoto do Pi headless sem canal físico de recuperação. Revalidação posterior: serviços principais ativos, sem unidades failed, health/readiness e os dois logins HTTP 200; 11 pacotes ainda aparecem atualizáveis.
- Verificação pública desta continuação: `https://zokyo.tamanini.dev.br/healthz`, logins DJTech e Respawn Tech e `https://respawn.tec.br/` responderam HTTP 200, com tempos entre 0,39s e 1,93s nessa rodada. É uma amostra pontual, não medição de carga.
- Atualizei o status da manutenção e do roteador em `oque_falta.md` e `docs/GO_LIVE.md`.

## Continuação — smoke test público e JavaScript, 2026-11-19

- A verificação pública de Zokyo `/healthz`, login DJTech, login Respawn Tech e home de `respawn.tec.br` retornou 200 (0,39–1,93 s, rodada pontual).
- No checkout atual, `node scripts/check-js.js` passou para 18 arquivos; `node scripts/check-validator-coverage.js` passou e executou 13 casos; `node tests/js/stock-location.test.js` passou 3 casos. Total: **16 testes JavaScript aprovados** e validação de sintaxe.
- Nesta estação não há `pytest`, `ruff` ou `npm`, e a imagem Docker de produção não contém `pytest`; não repeti a suíte Python nesta rodada. A suíte Python focada (41 casos) havia passado na rodada anterior; não instalei ferramentas/dependências nesta continuação.

## Continuação — incidente de produção, segurança de inicialização e auditoria DJTech, 2026-11-24

- Após a queda do sistema, os logs identificaram a causa: a configuração de produção não possuía `BLIND_INDEX_KEY`; a primeira requisição dinâmica falhava em runtime e as rotas de saúde continuavam respondendo. No Pi, configurei uma chave explícita derivada de forma compatível com a `SECRET_KEY` existente, preservando os índices cegos antigos; corrigi o symlink `.env` do release para o arquivo estável. Não houve alteração de banco nem de registros de clientes. `/login`, `/healthz` e `/readyz` retornaram 200 nos domínios do Zokyo e das duas empresas; os serviços principais ficaram ativos, sem unidades failed e sem novos erros no journal na verificação posterior.
- `ProductionConfig` agora valida na inicialização a presença, decodificação e tamanho de 32 bytes da `BLIND_INDEX_KEY`, evitando que essa falha só apareça no tráfego. Foram adicionados testes para chave ausente/curta e fixtures de produção atualizadas.
- No ambiente local isolado, a migration mais recente `20261120_0069` foi aplicada ao MariaDB 13 descartável e `flask db check` não apontou drift. O teste concorrente de emissão de laudos gerou 24 números únicos. Testes de carga de fumaça no Gunicorn local: 200 `/healthz` (concorrência 20), zero falhas, p95 209,7 ms; 80 `/login` (concorrência 10), zero falhas, p95 76,3 ms. São medições locais, não teste de estresse de produção.
- Suíte Python completa após as alterações: **1.763 testes e 13 subtestes aprovados**, cobertura **100% de 5.931 linhas e 1.604 branches** (Python 3.14; 501,80 s). Foram emitidos três avisos não bloqueantes: opção `use_signer` depreciada, aviso intencional de `SECRET_KEY` ausente num teste e ZIP duplicado criado por fixture de rejeição.
- Ruff, compileall, Bandit (`-lll`) e pip-audit passaram; o pip-audit não encontrou vulnerabilidades conhecidas. JavaScript: sintaxe em 19 arquivos, 13 casos de validação e três de localização de estoque aprovados (16 testes). O wrapper local de npm falha ao localizar sua instalação; os mesmos scripts declarados no `package.json` foram executados diretamente com Node e passaram.
- DJTech (`djtechinfo.com.br`): removidos erro JavaScript por referência a `handleNavbarScroll` inexistente, marcação sem landmark `<main>`, hierarquia de headings inadequada, comentários CSS corrompidos e contrastes reprovados. Ajustados foco visível, contraste e overflow de animação. Em produção, as URLs dos assets mantinham cache de sete dias no Cloudflare; os HTML receberam query de versão para invalidar o cache antigo. Backup dos quatro arquivos anteriores salvo em `/home/tamanini/backups/djtechinfo-20261124-214327`, antes da publicação dos arquivos corrigidos.
- Reteste real no Chrome contra o domínio público: home e consulta de OS em 320, 390, 768 e 1366 px, sem overflow horizontal do documento; axe WCAG 2.1 AA sem violações em ambas as páginas; sem exceções JavaScript. A consulta com OS e CPF sintéticos válidos respondeu 404 genérico esperado, exibiu “OS não encontrada” e reabilitou o botão. Nenhuma OS ou dado de cliente foi alterado.
- Os domínios `zokyo.tamanini.dev.br`, `djtech.tamanini.dev.br`, `respawntech.tamanini.dev.br`, `djtechinfo.com.br`, `respawn.tec.br` e `tamanini.dev.br` responderam 200 na rodada pública; consultas de OS de DJTech e Respawn também foram validadas com identificadores sintéticos.
- Limites desta rodada: não foram exercitados fluxos autenticados de CRUD com usuários reais nem operações que alterem registros de clientes; o teste de carga foi fumaça local e não em produção. Não foram testados dispositivos físicos. As alterações de código permanecem sujeitas ao CI/merge da branch `prod`; o site estático DJTech foi publicado separadamente com backup reversível.

## Carga concorrente multiempresa e tratamento de deadlock — 2026-11-24

- Rodei `scripts/benchmark_multitenant.py` em MariaDB 13 isolado, schema `zokyo_bench_*`, 3 empresas sintéticas, 2 usuários por empresa, 6 requisições simultâneas e 3 ciclos por usuário. O roteiro exercitou páginas de clientes/OS/estoque/financeiro, listagens e criações/edições, aplicação/remoção de peça e tentativas de leitura cruzada. Não houve chamada a provedor externo e o script removeu as tabelas apenas do schema descartável.
- A primeira rodada retornou 340 amostras e encontrou dois deadlocks InnoDB em `api_order_part_add`, durante a disputa da cabeça global da cadeia de auditoria. As tentativas de acesso cruzado a clientes/OS retornaram 404 e as listagens não misturaram os registros sintéticos de empresas diferentes.
- Adicionei `retry_mysql_deadlock` limitado a três tentativas, aplicável apenas ao handler de adicionar peça (sem efeitos externos antes do commit). Em deadlock/lock timeout, a transação é revertida e o handler refaz suas leituras e gravações; outros erros não são repetidos. Se o limite se esgotar, o erro continua visível. Seis testes unitários cobrem retry, rollback, erro não repetível e limite.
- Repeti o mesmo cenário: 342 amostras, 0 erros, incluindo 18/18 adições de peça; p95 de 291,2 ms para adicionar peça, 488,0 ms para criar OS, 136,2 ms para listar OS; as consultas de objeto de outra empresa seguiram com 404. Os tempos são do banco/local de teste e não representam a latência do Pi em produção.
- O primeiro resultado com deadlocks foi preservado em `/tmp/zokyo-multitenant-bench-20261124/results.json`; o reteste sem erros em `/tmp/zokyo-multitenant-bench-20261124-retry/results.json`. A alteração de retry precisa passar pelo CI antes de entrar na branch `prod`.
- Otimizei `.github/workflows/ci.yml`: o pipeline repetia a suíte Python integral em `Test` e em `Coverage`; agora executa uma vez com cobertura obrigatória e os mesmos limites de 100%, removendo execução duplicada sem reduzir os casos verificados.


## Fechamento da recuperação de 2026-11-25

- PR [#16](https://github.com/PietroTamanini/Zokyo/pull/16) passou no CI final (Python + cobertura 100%, Node, segurança do container, migrações e carga smoke MariaDB) e foi mesclado em `prod`. A duplicação das execuções Python em CI foi removida; a suíte é executada uma vez sob cobertura obrigatória.
- O timer `zokyo-pull-prod.timer` puxou `prod` e atualizou o Raspberry Pi para `/home/tamanini/sites/Zokyo/releases/fbd092d3ac2f09c7bdd6f4270db644db72a787ad`; o serviço de deploy reportou `readyz` com sucesso e concluiu. Zokyo, timer, Nginx, MariaDB, Redis e Cloudflared ficaram ativos; `zokyo.service` sem reinicializações posteriores (NRestarts=0); endpoints `/healthz`, `/readyz`, logins das empresas e domínios públicos responderam 200. O schema não apresentou migration pendente. Nenhuma linha de cliente foi alterada.
- Uma rodada inicial de URL com User-Agent automatizado recebeu 403 do edge; repetição com User-Agent normal retornou 200 em saúde/readiness/login e sites públicos. Não concluir indisponibilidade com base no 403 isolado.
- O inventário revelou itens fora da lista autorizada: Nani Empório (`nani.tamanini.dev.br`, vhost ativo + unit `nani-emporio.service` ativo, proxy 8070) e site estático `pietro.tamanini.dev.br`. O Nani Empório usa usuário/diretório próprios e sua configuração aponta para SQLite em `/var/lib/nani-emporio/db.sqlite3`, separado do MariaDB do Zokyo; nenhum registro foi aberto. Separadamente, `nani.service` (Nani ERP, JAR em `/opt/nani/nani.jar`, porta 8069) está disabled/failed após saída 143 e sem listener; `/var/lib/nani` contém `conta.properties` (119 bytes, modo 0600), cujo conteúdo não foi lido. Não removi nenhum recurso. Remoção e preservação dos dados precisam de decisão do proprietário.
- Pendências da auditoria continuam: carga no hardware real do Pi (sem estressar produção), CRUD autenticado com usuários de teste, inspeção em aparelhos físicos e decisão autorizada sobre os sites/serviços extras.

## Nani ERP retirado, Nani Empório preservado — 2026-11-27

- Conforme autorização do proprietário, desativei e retirei do caminho ativo somente o serviço legado `nani.service` (Nani ERP). Os arquivos `/etc/systemd/system/nani.service`, `/opt/nani` e `/var/lib/nani` foram movidos, sem abrir o arquivo privado `conta.properties`, para `/home/tamanini/backups/nani-erp-retired-20261126T001000Z`, diretório `tamanini:tamanini` com modo `0700`. A ação é reversível; nada foi apagado permanentemente.
- Preservei `nani.tamanini.dev.br`, seu vhost/proxy, o serviço `nani-emporio.service`, `/opt/nani-emporio` e seu banco SQLite. Após a operação, o serviço Nani Empório e `zokyo.service` estavam ativos; o banco continuava presente com proprietário `nani:nani`, modo `0600` e 172.032 bytes. Não consultei nem alterei registros.
- Verificação no Pi: `nani.service` inativo e sem unit file ativo; Nani Empório e Zokyo ativos; `systemctl --failed` sem unidades. Verificação HTTP pública: Nani, Zokyo, DJTech e Respawn responderam 200.
- O site estático `pietro.tamanini.dev.br` continua intocado e aguarda decisão separada. O checklist `oque_falta.md` foi corrigido para refletir a autorização e a execução.
- Não houve alteração de código ou banco do Zokyo, portanto não rodei suíte de testes de aplicação. A validação desta operação foi de estado dos serviços, presença/permissões do banco preservado e respostas HTTP.

## Busca operacional expandida e validação — 2026-11-27

- A busca global agora reconhece frases estritas para estoque no mínimo/baixo, contas a receber vencidas e contas a pagar vencidas, além das intenções existentes de OS. Não há modelo/serviço externo; sinônimos só são tratados quando mapeados explicitamente e frases ambíguas ficam como busca textual comum.
- Estoque filtra apenas peças ativas com quantidade `<= estoque_minimo`; financeiro separa receita/despesa e considera somente transações `pendente` com vencimento definido no passado. Resultados têm limite de 50 e links diretos. As consultas de estoque e financeiro só são executadas para usuários com `estoque.view` ou `financeiro.view`; um teste de regressão verifica perfil sem essas permissões.
- Testes focados passaram: 23. Suíte Python integral em Python 3.14.10: **1.780 testes e 13 subtestes aprovados**, sem falhas; cobertura combinada de **100% em 5.934 instruções e 1.604 branches**, e modelos/serviços em 100%. Foram emitidos três avisos conhecidos (Flask-Session `use_signer` depreciado, `SECRET_KEY` ausente num teste deliberado e ZIP duplicado de uma fixture de rejeição).
- Ruff, `compileall`, Bandit HIGH, `pip-audit` (nenhuma vulnerabilidade conhecida) e `detect-secrets` passaram. JavaScript: sintaxe em 19 arquivos, 13 casos de validação e três de localização de estoque aprovados.
- E2E Playwright público no domínio de produção passou **20/20** em compact, mobile, tablet, desktop e wide: login, recuperação de senha, convite inválido, navegação de teclado e controle mostrar/ocultar senha; sem overflow horizontal, erros de runtime ou violações Axe WCAG 2 A/AA sérias/críticas. Capturas manuais do login em 390×844 e 1366×900 não mostraram problemas visuais evidentes.
- Não testei páginas autenticadas da produção nesta rodada porque não há credencial E2E disponível. O código ainda aguarda CI e publicação; nenhuma alteração de produção foi feita.
# Continuação da auditoria Zokyo — 2026-11-27

- Auditoria E2E autenticada local, com banco SQLite descartável e dados sintéticos: 165 aprovados, 5 skips condicionais de viewport, zero falhas, em 25 páginas e cinco viewports. Foram verificados overflow horizontal, erros de console/página, HTTP 5xx e violações Axe sérias/críticas, além de interações de tour, menu, drawer, tema, modal e permissões. Capturas e relatório foram preservados fora do repositório em `/home/pietro/Backups/Zokyo/ui-auth-audit-20261127` (29 MB). Nenhum dado de produção foi usado ou alterado.
- A tentativa paralela inicial encontrou colisão no primeiro registro simultâneo do rate limit SQLite. Corrigi o fallback SQLite com upsert atômico `ON CONFLICT DO UPDATE`, incluindo reinício da janela expirada, e acrescentei testes determinísticos de incremento e expiração executando o upsert real. MariaDB mantém seu caminho de upsert próprio; SQLite continua restrito a testes descartáveis.
- Um harness de seis threads passou isoladamente, mas causou segfault no runtime Python/SQLAlchemy da suíte completa; removi esse harness instável. Não trato isso como aprovação de concorrência multithread SQLite. O teste serializado do contrato SQL é estável; a carga concorrente de produção usa MariaDB e precisa ser coberta pelo CI/benchmark correspondente.
- A auditoria serial autenticada não reproduziu defeitos visuais ou de runtime. A serialização foi necessária para evitar que o mesmo usuário de teste disputasse a cadeia de eventos de auditoria SQLite; não representa uma limitação de produção MariaDB.
- Resultado final local: **1.783 testes e 13 subtestes aprovados**, cobertura **100% de 19.879 instruções e 5.184 branches**, modelos/serviços também em 100%. Ruff, compileall e Bandit (`-lll`) passaram; o scanner de segredos passou após atualizar a posição de um segredo de teste já inventariado no baseline; `pip-audit` não encontrou vulnerabilidades conhecidas. Permaneceram três avisos não bloqueantes conhecidos: `use_signer` depreciado, `SECRET_KEY` ausente em teste intencional e ZIP duplicado em fixture de rejeição.
- PR #21 foi mesclado em `prod` como commit `cc3f686358f2c8640ec92035ad43fb5b4fc27185`; CI Python, Node e segurança de container passaram. O timer automático `zokyo-pull-prod` verificou `prod` em `3fd3488` e concluiu com sucesso; o Pi está no release `/home/tamanini/sites/Zokyo/releases/cc3f686358f2c8640ec92035ad43fb5b4fc27185`. O SHA-256 remoto de `app/utils/rate_limit.py` confere com o arquivo de `prod`. Serviço e timer ativos; `/healthz` e `/readyz` responderam 200 (0,17s e 0,12s). Não houve migration nem alteração de dados. A aplicação em produção continua no MariaDB; a mudança SQLite só afeta testes.

## Manutenção das GitHub Actions — 2026-11-27

- Atualizei `actions/checkout` de v4 para v5 e `actions/setup-node` de v4 para v6 em CI, release e deploy. Checkout v5 e setup-node v6 executam em Node 24; fixei também o runtime de validação JavaScript em Node 24.
- Checks locais: YAML válido nos três workflows; 19 arquivos JavaScript sem erros de sintaxe, cobertura dos validadores aprovada, 13 casos de formulário e três casos de localização de estoque aprovados. O wrapper `npm` não está instalado nesta estação; os scripts declarados no package foram executados diretamente com Node.
- PR #23 passou em Python, Node e segurança de container; os passos `actions/checkout@v5` e `actions/setup-node@v6` terminaram com sucesso. A CI não mostrou os avisos anteriores de runtime Node 20. Referências oficiais: [checkout v5](https://github.com/actions/checkout/releases/tag/v5.0.0) e [setup-node v6](https://github.com/actions/setup-node/releases/tag/v6.0.0).

## Tokens visuais para componentes azuis — 2026-11-27

- `theme.css` agora define tons semânticos para azul principal/hover e sombras em dark/light. Botões primários e cabeçalhos azuis de cartão usam esses tokens em `zokyo.css`, `zokyo-extensions.css`, `components/buttons.css` e `components/cards.css`.
- Chromium headless validou o CSS calculado nos dois temas: os gradientes continuam `#2563eb → #1d4ed8`, hover/borda `#1e40af` e as sombras preservam os valores anteriores. O teste também confirmou que os tokens estão definidos nos dois temas. Nenhuma regra visual de páginas públicas, status ou impressão foi alterada.
- `git diff --check` passou. A consolidação geral continua parcial: cores semânticas específicas precisam ser revisadas por componente para não alterar contraste ou impressão.

## Tour guiado da dashboard — 2026-11-28

- O diálogo modal escurecia toda a página por cima da seção destacada, escondendo o foco de cada etapa. Substituí o backdrop uniforme por quatro painéis de sombra que deixam visível a área ativa e acompanham rolagem/redimensionamento; o elemento real mantém seu posicionamento CSS. A barra de progresso agora calcula a fração pelo número de etapas realmente disponíveis, inclusive para perfis com módulos ocultos.
- No mobile e com a barra lateral recolhida no desktop, as etapas de navegação destacam o botão de menu, que é o controle visível nesses estados. O estilo dinâmico do recorte usa o nonce CSP da página e a URL do JS foi versionada para invalidar cache.
- Chromium headless com CSP ativa: spotlight, contorno e backdrop corretos em 320×568, 390×844, 1366×768 e desktop com sidebar recolhida; sem erros de console. `node --check` dos arquivos JS e `git diff --check` passaram. O teste E2E autenticado está atualizado, mas não foi executado localmente porque não há servidor ou credenciais E2E configuradas; aguarda a CI do PR.

## Consolidação de tokens CSS, contraste, CSP, segurança frontend e testes JS — 2026-11-29

- Consolidados tokens semânticos de cor em `app/static/css/settings/theme.css` (`--green-text`, `--green-border`, `--red-border`, `--amber-text`, `--amber-border`, `--status-online`, `--btn-light-bg`, `--topbar-bg`, `--backdrop`, `--paper-bg`) e removidos hex literais avulsos das regras CSS em `misc.css`, `forms.css`, `badges.css`, `buttons.css`, `cards.css`, `modal.css`, `sidebar.css`, `shell.css`, `tables.css`, `privacy-incidents.css`, `service-order.css`, `auth.css`, `pwa-install.css`, `reports.css`, `pipeline.css`, `stats.css`, `admin.css`, `settings.css`, `helpers.css`, `zokyo.css`, `unslop.css` e `zokyo-extensions.css` (mantendo definições de tokens em `theme.css`, `errors.css`, `public.css`/`client-portal.css` e `.a4-preview`).
- Corrigidos problemas de contraste WCAG AA em tema claro/escuro: alertas, toasts, erros de formulário, células `.td-blue`, pipeline, estatísticas, links de `privacy-incidents.css` e `zokyo-extensions.css`; botão primário e aviso das páginas de erro (`errors.css`); avisos, erros e botão de recusa no dark mode do portal do cliente (`public.css` + `client-portal.css`); e o formulário de lançamento financeiro (`app/templates/pages/zokyo_transacao_form.html`), que antes referenciava variáveis inexistentes (`--ink`/`--muted`/`--line`) e fundos claros fixos que quebravam o modo escuro.
- Segurança e CSP em templates: adicionados `nonce="{{ csp_nonce }}"` ausentes em `<style>`/`<script>` de `public_site.html`, `public_tracking.html`, `privacy/subject_request.html` (com ajuste de contraste em `small`) e `privacy/subject_request_received.html`. Em `app/templates/pages/public_tracking.html`, removidos `innerHTML` com dados da API (substituídos por nós DOM seguros), corrigido `ReferenceError` de `content.whatsapp` no script cliente, adicionado tratamento de erro/estado de envio (`try/catch/finally` + `role="alert"`) e ajustado contraste do botão WhatsApp.
- Revisão de português/microcopy em templates e scripts (`base.html`, `laudo_detalhe.html`, `laudo_form.html`, `laudo_templates.html`, `onboarding/step_3.html`, `public_tracking.html`, `site_config.html`, `usuarios.html`, `zokyo_configuracao.html`, `zokyo_garantia_detalhe.html`, `zokyo_garantia_form.html`, `clientes.js`, `os_detalhe.js`, `os_form.js`).
- Endurecimento de JavaScript e UX: `os_detalhe.js` sem emoji no botão de envio, com `resp.json().catch()` para respostas não JSON e `noopener,noreferrer` em `window.open`; `dashboard-tour.js` respeitando `prefers-reduced-motion` e escalando a barra de progresso até 100% na etapa final independente de etapas ocultas; `ui.js` com guardas de elemento nulo em `openModal`/`closeModal` e tratamento de erro de rede em `apiCall`; `masks.js` protegendo reposicionamento quando `selectionStart` é nulo.
- Formulário longo de laudo (`app/templates/pages/laudo_form.html` e `app/static/css/components/reports.css`) reorganizado em etapas navegáveis (Identificação, Avaliação inicial, Diagnóstico e execução, Conclusão e garantia, e Fotografias) com barra de atalhos, estado de preenchimento, contagem dinâmica de fotos obrigatórias e suporte a `prefers-reduced-motion`. Tabelas (`tables.css`, `unslop.css`) ajustadas para texto mínimo de 12 px nas notas, `tabular-nums`, zebra sutil e destaque em `:focus-within`. Versões de cache CSS atualizadas em `base.html` e `errors/base.html`.
- Ampliação da suíte unitária JS em `package.json` (`test:unit`) com 13 novas suítes (`tests/js/masks.test.js`, `tests/js/ui.test.js`, `tests/js/api.test.js`, `tests/js/dashboard-tour.test.js`, `tests/js/os-detalhe.test.js`, `tests/js/fornecedores.test.js`, `tests/js/admin.test.js`, `tests/js/login.test.js`, `tests/js/pwa-install.test.js`, `tests/js/viacep.test.js`, `tests/js/importacao-bancos.test.js`, `tests/js/clientes.test.js`, `tests/js/financeiro.test.js`) cobrindo todos os 17 módulos em `app/static/js/`, além de novos testes de contraste/CSP/tokens em `tests/js/theme-contrast.test.js` e `tests/js/os-fastbar.test.js`.
- Reorganização completa da barra lateral (`app/templates/partials/_sidebar.html`, `app/templates/admin/partials/_module_nav.html`, `app/static/css/layout/sidebar.css`, `app/templates/base.html`): `Início` fixado no topo fora dos grupos recolhíveis (`.nav-home-group`); links separados em 6 módulos e respectivos submódulos (`.nav-sublabel`) com divisores visuais, linha-guia nos subitens, destaque no grupo ativo (`.has-active`), `aria-current="page"` e 10 ícones SVG dedicados: **Atendimento** (*Ordens de serviço*: Ordens de Serviço, Kanban de OS, OS baixadas, Garantias; *Cadastros*: Clientes, Equipamentos), **Campo e Agenda** (*Agendamento*: Agenda técnica; *Logística*: Coletas, Rota de coleta), **Oficina e Estoque** (*Execução técnica*: Bancada, Checklists, Serviços; *Peças e suprimentos*: Produtos, Compras de peças, Fornecedores), **Financeiro e Vendas** (*Movimentação*: Financeiro, Vendas; *Recebíveis*: Cobranças), **Documentos e Análises** (*Documentação*: Laudos, Arquivos; *Gestão e desempenho*: Relatórios, Produtividade) e **Administração** (*Equipe e acesso*: Usuários, Permissões; *Empresa e canais*: Dados da empresa, Meu Site, Mensagens; *Segurança e dados*: Auditoria, Privacidade, Importar dados); `Admin global` subdividido em Plataforma, Privacidade e LGPD e Conta; rodapé fixo com `Ajuda`, atalho direto `Tour guiado` e `Sair`.
- Tour de apresentação completo em 12 etapas intuitivas e interativas em tema escuro com spotlight real (`partials/_product_tour.html`, `dashboard-tour.js`, `theme.css`, `zokyo.css`, `zokyo-extensions.css`, `tests/js/dashboard-tour.test.js`): recorte SVG (`<div id="tour-spotlight" hidden>` + `<mask id="tour-spotlight-mask" maskUnits="userSpaceOnUse">`, 100% compatível com CSP estrita sem `style=` inline e sincronizando o atributo HTML `hidden`) escurecendo todo o restante da tela (`--tour-spotlight-dim`) enquanto apenas o painel, módulo ou tela explicada permanece claro e nítido dentro do anel azul; cartão escuro limpo (`--tour-bg`, `--tour-surface`, `--tour-divider`, `--tour-shadow`, `color-scheme: dark`), barra de progresso fina `<progress>` proporcional, seletor `#tour-jump` organizado em `<optgroup>` por módulo e tela, itens estruturados em `#tour-highlights` e exploração interativa por módulo (`#tour-submodules`): ao entrar no módulo o bloco inteiro da barra lateral fica iluminado e o cartão exibe seus submódulos e pílulas clicáveis (`.tour-screen-pill`) que iluminam individualmente cada tela no menu, mostram `<h3 id="tour-screen-title">`, resumo, passo a passo numerado (`#tour-howto`), link direto `Abrir <Tela>` e botão `Ver módulo todo` (`.tour-module-reset`); posicionamento inteligente sem sobrepor o alvo (`.tour-pos-side`, `.tour-pos-bottom`, `.tour-pos-top-right`), setas `ArrowLeft`/`ArrowRight`, persistência via `Escape`, fallback mobile e atualização das versões de `@import` em `zokyo.css` (`20261129-15`), `dashboard-tour.js` (`20261129-8`) e `service-worker.js` (`zokyo-assets-v19`).
- Correções adicionais de frontend, PWA, ARIA e scripts inline: `base.html` não recolhe mais a sidebar no desktop ao pressionar `Escape`, encapsula `localStorage` em `try/catch` e ignora atalhos `F1`–`F7` com modal/tour aberto; `reset.css` adiciona regra global `prefers-reduced-motion: reduce`; `public_site.html` sem `style=` inline, com `.skip-link:focus` e `noopener noreferrer`; eliminadas 14 violações ARIA 1.2 (`aria-prohibited-attr`), corrigidos labels/autocomplete de `register.html`, `role="alert"` em `portal_os.html`, `--border-strong` e classes CSS ausentes (`.form-grid`, `.check-row`, `.stat-money`, `.pipeline-item`, `.btn-secondary`, `.empty-state`, `.zokyo-onboarding-*`); endurecidos `os_form.js`, `estoque.js`, `financeiro.js` (data local BRT), `login.js`, `pwa-install.js`, `importacao_bancos.js`, `clientes.js`, `fornecedores.js` (XSS), `service-worker.js` (`zokyo-assets-v19`) e scripts inline de `configuracoes.html`, `checklists.html`, `vendas_form.html`, `os_detalhe.html`, `usuarios.html` e `errors/base.html`.
- Validação local via Node v26.13.1 e Chrome headless: `scripts/check-js.js` (19 arquivos), `scripts/check-validator-coverage.js` (13 testes + trava V8 integral), `os-fastbar.test.js` (5), `theme-contrast.test.js` (14), `stock-location.test.js` (3), `masks.test.js` (3), `ui.test.js` (4), `api.test.js` (2), `dashboard-tour.test.js` (4), `os-detalhe.test.js` (2), `fornecedores.test.js` (1), `admin.test.js` (1), `login.test.js` (1), `pwa-install.test.js` (2), `viacep.test.js` (1), `importacao-bancos.test.js` (1), `clientes.test.js` (1) e `financeiro.test.js` (1) — total de **59 testes unitários JS aprovados**; renderização visual do spotlight e dos módulos/submódulos validada via capturas no Chrome headless em tema claro e escuro; balanço de blocos Jinja e tags HTML críticas verificados em 125 templates, 0 variáveis CSS indefinidas, 0 atributos `style=` inline em templates web, 0 violações ARIA `aria-prohibited-attr`, 0 riscos restantes de cor de texto CSS e `git diff --check` aprovado. Suíte Python (`pytest`), compilação Jinja2 em runtime e suíte E2E Playwright autenticada completa não foram executadas nesta estação (sem venv Python/Playwright configurado).
