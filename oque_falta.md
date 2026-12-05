# O que falta para concluir o Zokyo

**Restauração no Pi — 29/11/2026:** os backups reais de MariaDB e storage foram restaurados em destinos temporários no próprio Pi. Foram recuperados 60 tabelas, 8 triggers, 82 eventos de auditoria verificados e 4 arquivos de storage. O [registro do ensaio](docs/BACKUP_RESTORE.md) identifica os artefatos e o isolamento utilizado.

**Suíte Python — 29/11/2026:** a cópia de trabalho foi testada em Docker com o ambiente isolado do pytest. Resultado: 1.784 testes e 13 subtestes aprovados, com 3 avisos, em 12 min 19 s.

**DJ-Tech / importação CPlus — 2026-11-28:** a cópia Firebird `CPlus.FDB` foi preservada e importada no tenant DJ-Tech. Após remover, a pedido do proprietário, os registros manuais criados pela conta admin (cliente, peça, OS e dependências), a ficha de cliente que também existia na origem foi reimportada do CPlus. Estado final: 165 clientes, 8 peças, 187 OS, 3 fornecedores, 13 transações e 4 compras com 4 linhas. Não foram encontrados vínculos órfãos nem alterações na Respawn Tech. Telefone e endereço vazios da configuração DJ-Tech foram preenchidos; o banco antigo não continha CNPJ. Backups MariaDB criptografados antes e depois da limpeza concluíram a verificação de descriptografia/hash; o backup criptografado de storage também inclui o arquivo CPlus e passou pelas verificações de descriptografia, hash e manifesto. Restauração completa ainda não ensaiada. Serviços Zokyo/MariaDB e `/healthz`/`readyz` permaneceram saudáveis. Evidências agregadas sem dados de clientes: [relatório CPlus da DJ-Tech](docs/MIGRACAO_DJTECH_CPLUS_2026_11_28.md).

**Pendência de migração CPlus:** não há mapeamento seguro nos modelos atuais para os 13 itens de venda (`MOVENDAPROD`), movimentos/documentos de caixa (`CAIXA`: 13; `MOVIMENTOCAIXA`: 11; `DOCUMENTOCAIXA`: 11), 5 comissões (`COMISSAO`) e 1 ajuste de estoque (`ACERTO`/`ACERTOPRODUTO`). Não foram reinterpretados como vendas, sessões de caixa ou ajustes para não distorcer saldos. A base Firebird original deve permanecer em armazenamento privado; não será incluída no GitHub. Restauração completa do backup ainda precisa ser ensaiada.

**Banco de produção — 2026-11-19:** no release ativo `20261119_1a64bdd_opssearch`, `flask db heads` e `flask db current` apontam para `20261118_0068 (head)`. Executei `flask db upgrade`: nenhuma migration estava pendente. `flask db check` retornou “No new upgrade operations detected”; `/healthz` e `/readyz` confirmaram aplicação e banco disponíveis. Nenhum dado foi alterado por uma migration nesta rodada.

**Continuação e publicação — 2026-11-19:** a busca global agora reconhece consultas operacionais simples de OS (atrasadas, prontas para retirada, em reparo, aguardando aprovação, em análise e recepção), sem serviço de IA externo. A busca por texto passou a omitir módulos sem permissão do usuário; antes, a tela podia incluir linhas financeiras para perfis sem `financeiro.view`. Suíte final: **1.732 testes, 13 subtestes e 3 avisos**, 100% de cobertura (**19.496 instruções e 5.028 branches**; modelos/serviços: **5.653 e 1.474**, também 100%). Ruff, Bandit HIGH e pip-audit passaram. CI `44657797567` verde. Commit `1a64bdd` publicado no Raspberry em `/home/tamanini/sites/Zokyo/releases/20261119_1a64bdd_opssearch`; sem migration. `/healthz`, `/readyz`, login DJTech e login Respawn Tech retornaram 200, o banco continua no head `20261118_0068` e `flask db check` não detectou operações. Hashes de `pages.py` e `natural_search.py` conferem com o release. Busca semântica ampla sobre clientes/peças/financeiro e geração de textos por IA seguem pendentes; o parser é intencionalmente limitado. Não foi feito login real ou teste visual autenticado nesta publicação.

Também corrigi dois itens desatualizados: a página global de operação e saúde já está em `/platform/operations`, acompanhada por `/api/operations/status`; a tela tem teste de autorização/estado, e o Playwright valida CSP, acessibilidade e overflow. Isso não substitui alertas externos nem uma página pública de status.

**Validação local — 2026-11-19:** suíte completa em Python 3.14 antes dos últimos três casos do proxy: **1.717 aprovados, 13 subtestes, 3 avisos, 486,22 s**. A cobertura combinada com retestes direcionados ficou em **100%: 19.475 instruções e 5.018 branches**. A CI de `5afb772` havia apontado 99,44%; acrescentei testes para rotas de senha temporária, resolução de tenant, chaves protegidas, entrypoints de backup/restore e proxy do Respawn. O proxy aceita somente `PANEL_API` HTTP/HTTPS; URLs `file://`, sem host ou malformadas são recusadas sem chamada upstream. A consulta sintética revelou divergência entre o limite da API (10 dígitos) e a página/proxy (20); alinhei página, JavaScript e proxy em 10 dígitos, e 26 testes focados passaram. Publicado em `/opt/respawn-tech/public/releases/20261119T185222Z_oslimit`; o formulário público agora entrega `maxlength=10`, a página e home respondem 200 e o serviço não registra erros recentes. Consulta pública sintética com 11 dígitos retorna 400; com 10 dígitos e documento válido de teste retorna 404 esperado (OS inexistente). Não foi possível testar um resultado real de sucesso sem dados de cliente. A suíte completa Python 3.13 anterior passou com 1.687 testes; após estes ajustes, **79 testes focados passaram em Python 3.13**. A CI Python 3.11 do commit `66a7faa` confirmou o total integral: 1.721 testes aprovados, cobertura 100% em 19.475 instruções e 5.018 branches.

**Verificação CI e produção — 2026-11-19:** workflow `44630218456` concluído com sucesso em todos os jobs: 1.721 testes, 13 subtestes, cobertura de 100% (19.475 instruções e 5.018 branches), migrations/readiness, upgrade limpo MariaDB, concorrência, carga (200 requisições, 0 erros; média 64,1 ms, p95 121,6 ms), templates, secret scan, Node e scanner de imagem. Os workflows posteriores `44639526136` (commit `40bbc07`, correção do teste E2E) e `44639916197` (commit `4a6cdfb`, documentação) também terminaram verdes. Playwright público: 20/20 aprovados em cinco viewports; Axe adicional Respawn/Tamanini: 9/9 sem violações sérias/críticas. Revalidação de agora: Zokyo health, logins DJTech/Respawn e site/consulta Respawn deram HTTP 200; serviços Zokyo, Respawn, Nginx, MariaDB, Redis e Cloudflare Tunnel estão ativos no Pi.

**Inspeção visual em Chrome — 2026-11-19:** 18 capturas em 390×844, 768×1024 e 1366×900 para login Zokyo, DJTech, Respawn Tech, home Respawn, consulta de OS e site Tamanini Dev. Nenhuma apresentou overflow horizontal, erros de console/JavaScript, falhas de rede ou recursos HTTP 4xx/5xx; imagens lazy terminaram carregadas após rolagem. Menu móvel Respawn abriu; validação sintética de 11 dígitos foi recusada antes de consultar a API. Capturas/relatório fora do repositório em `/home/pietro/Backups/Zokyo/ui-audit-20261119/`. Embora `npm` não esteja instalado, rodei `tests/e2e/public_pages.spec.js` com dependências temporárias do lockfile e Chrome: 20/20 passaram em cinco viewports, sem violações Axe WCAG 2 A/AA sérias/críticas. O teste limitou `X-Forwarded-For` a requisições same-origin para não afetar o beacon da Cloudflare. Uma suíte Axe adicional nas páginas Respawn (home/OS) e Tamanini passou **9/9** em três viewports, sem violações WCAG 2 A/AA sérias/críticas. Páginas autenticadas, dark mode completa, impressão e teste com pessoas seguem pendentes.

**Verificação pública — 2026-11-19:** quatro URLs públicas (`zokyo/healthz`, logins DJTech/Respawn Tech e home Respawn) retornaram HTTP 200 em uma rodada pontual. O estado público e os limites de homologação descritos abaixo continuam válidos; a suíte local não substitui piloto, testes com provedores externos nem inspeção visual real nesta rodada.

**CI migration — 2026-11-19:** o workflow reprovou ao executar o comando de migração com SQLite sem `ZOKYO_TEST_MODE`; a restrição está correta para runtime. Ajustei a etapa para ativar explicitamente o modo de teste, mantendo a URI SQLite só no teste de migration. Reprodução local aplicou toda a cadeia até `20261118_0068` num arquivo descartável; o CI `44630218456` confirmou o comando com sucesso.

**CI completo — 2026-11-19, commit `19934d5`:** 1.721 testes passaram (13 subtestes, 3 avisos); cobertura passou em 100%; comandos de migration, readiness, upgrade limpo em MariaDB, teste de concorrência, carga e templates passaram. O smoke de carga no MariaDB retornou 200 requisições, zero erros, média 52,0 ms e p95 97,6 ms. Naquele commit, o único passo reprovado foi secret scan por padrões nos exemplos/documentação e credenciais sintéticas dos testes. Revisei as ocorrências, marquei as exceções locais e atualizei o baseline. O CI `44630218456`, commit `66a7faa`, confirmou o scanner e todos os jobs aprovados. A carga mais recente registrou 200/200 respostas, zero erros, média 64,1 ms e p95 121,6 ms.

**Imagem Docker — 2026-11-19:** a CI identificou `CVE-2026-85091` HIGH no `zlib1g` trazido pela imagem base Debian. O Dockerfile agora atualiza pacotes do sistema antes de instalar dependências. Build local confirmou `zlib1g 1:1.3.dfsg+really1.3.1-1+deb13u1`; Trivy 0.69.3 e a CI de `f121256` examinaram a imagem com severidade HIGH/CRITICAL e `ignore-unfixed`, sem findings.

**Deploy e CI — 2026-11-19:** acesso SSH por `zokyo-pi` via Cloudflare Tunnel voltou a funcionar. Publiquei `/home/tamanini/sites/Zokyo/releases/20261119_f121256`, com `.venv`, `.env` e `instance` apontando para os recursos persistentes e com o release anterior preservado. O primeiro healthcheck foi instantâneo demais e provocou rollback automático; a segunda tentativa esperou o Gunicorn iniciar. Confirmação final no Pi: serviço ativo, `/healthz` e `/readyz` 200, migration `20261118_0068` no head e `flask db check` sem operações pendentes. Backup MariaDB e storage mais recentes estão com `Result=success` em 19/11 às 02:16 e 02:37 locais. Após deploy, `zokyo/healthz`, login DJTech, login Respawn Tech e home Respawn responderam 200. Publiquei também o proxy atualizado de Respawn em `/opt/respawn-tech/public/releases/20261119T184500Z_bf30691`, preservando o release anterior; `respawn-public.service`, `/`, `/os/` e os quatro domínios estão 200. Trivy local e a CI de `f121256` confirmaram imagem sem findings HIGH/CRITICAL; O CI mais recente, `44630218456` no commit `66a7faa`, passou integralmente: Python/testes/cobertura, migrações, MariaDB, carga, templates, Node, scanner de segredos e Trivy.

**MariaDB da estação — 2026-11-18:** restringi o listener de desenvolvimento a `127.0.0.1:3306`; o serviço reiniciou e continua ativo, o cliente local executou `SELECT 1`, `my_print_defaults` confirma o bind e `ss` não mostra listener IPv4/IPv6 externo. Backup da configuração anterior: `/etc/my.cnf.d/server.cnf.before-loopback-20261118`. A alteração foi apenas adicionar `bind-address=127.0.0.1` em `[mysqld]`; nenhum dado do banco foi alterado.

**Operação e scheduler — 2026-11-18:** painel global `/platform/operations`, endpoint agregado `/api/operations/status` e `/metrics` já estão implementados; 20 testes de alertas, prontidão e healthchecks passaram. No Pi, segredos obrigatórios foram verificados sem imprimir valores: `.env` modo `0600` e chave de backups separada em arquivo root-only. A unidade systemd dedicada do scheduler foi instalada e validada, mas segue `disabled/inactive`: os jobs enviam notificações/e-mails e aplicam políticas de retenção, então requerem homologação operacional antes da ativação.

**Backup e prontidão — atualizado em 2026-11-19:** o restore E2E foi executado contra schema MariaDB descartável com dump sintético; linha sintética conferida e schema removido. Os fluxos cifrados seguem aprovados nos testes. `production-check --strict-integrations` no Pi aponta somente `WHATSAPP_CLOUD` sem credenciais Meta.

**Host e recuperação — atualização 2026-11-19:** migration/schema e auditoria estrita anteriormente verificadas no MariaDB de produção: sem operações pendentes, 0 dados cobertos em claro e 0 ciphertexts ilegíveis. `nftables` limita SSH/HTTP à LAN; SSH por senha e root desativados, chave pública pelo Cloudflare Tunnel testada. `apt upgrade` atualizou 140 pacotes, sem remoções. Simulação `full-upgrade` mostrou 10 upgrades, 11 instalações novas e 1 remoção (troca de `libcamera0.7` por `libcamera0.8`), incluindo kernel 6.18.60; requer reinício para ativar o kernel, então não apliquei remotamente sem canal físico de recuperação. Nenhum marcador de reboot requerido no kernel atual. Serviços Zokyo, Nginx, MariaDB, Redis, nftables, SSH e Cloudflare Tunnel ativos; `/healthz`, `/readyz` e logins de DJTech/Respawn retornaram 200. UPnP não encontrou gateway IGD; portas 80/443 do gateway respondem, mas sem painel administrativo não foi possível inspecionar encaminhamentos. A atualização de kernel e revisão do roteador continuam pendentes.

**Backup no Pi — 2026-11-18:** timers systemd ativos para backup MariaDB (02:15), pasta persistente `instance` (02:35) e verificação de frescor (04:00), horários locais, com 14 dias de retenção local. Backups reais do Pi foram gerados cifrados em `/home/tamanini/backups/zokyo`; `--verify-only` validou os dois artefatos. Copiei 8 arquivos cifrados/metadados para `/home/pietro/Backups/Zokyo/pi-20261118-2207`, fora do repositório, e os SHA-256 coincidiram com o Pi. A cópia é manual, não off-site e não inclui a chave; não foi feito restore do banco real. SMTP aceitou teste sem confirmação de entrega na caixa. Sem destino externo/cofre da chave, recuperação após perda dos dois equipamentos não está garantida.

Como a implantação nativa armazena relatórios em `instance/reports` e mídias privadas em `instance/uploads`, o procedimento foi ajustado para arquivar a pasta persistente `instance` completa. A pasta atual tem 1 arquivo regular e nenhum symlink; não copiei esses dados. O usuário da aplicação foi confirmado sem permissão para ler a chave root-only.

**Hardening de host — 2026-11-19:** firewall `nftables` com entrada negada por padrão, loopback e conexões estabelecidas liberadas, SSH/HTTP permitidos apenas na LAN `192.168.100.0/24`; SSH por senha, login interativo e root desativados. Validado `sshd -t`, config efetiva e nova sessão por chave via túnel; autenticação por senha rejeitada. Health/readiness e logins locais responderam 200. O roteador e possível encaminhamento externo permanecem fora do alcance desta validação.

**Recuperação de senha — 2026-11-18:** revisão do fluxo e 11 testes focados aprovados (`test_password_reset.py`, casos de autenticação/SMTP e contratos de serviço). Verificados token aleatório persistido apenas como hash, TTL, uso único, revogação das sessões, política forte e mensagem anti-enumeração. Em produção, GET `/recuperar-senha` retornou 200 e um token inválido redirecionou de volta à solicitação sem expor conta. Não solicitei reset de usuário real nem enviei link; resta validar a entrega e o uso de um link na caixa de entrada de uma conta piloto.

**2026-11-18 — primeiro acesso com senha temporária:** migration `20261118_0068` e release implantados no Raspberry Pi. Contas com senha temporária agora ficam limitadas à tela de troca até definirem uma senha forte; a operação encerra sessões e pede login novamente. `/healthz` e `/readyz` 200; `flask db check` limpo; 40 testes focados passaram. Conferi no banco de produção quatro contas administrativas ativas: os dois donos estão com troca de senha obrigatória; as duas contas de Pietro (aliases Gmail, uma por empresa) já têm TOTP ativo. Não registrei senhas nem endereços aqui. Backup anterior à migration está em `/home/tamanini/backups/zokyo-deploy-20261118/` com permissões restritas.

**2026-11-18 — auditoria de produção e remoção dos hosts antigos:** suíte Python completa aprovada após corrigir a criação de usuário demo sem hash de senha e refatorar a auditoria de ciphertext: **1.659 testes, 13 subtestes, 3 avisos, 516,73 s**. Ruff, compilação Python, `git diff --check` e `pip-audit` passaram; o Bandit baixou de quatro para dois B608 de baixa confiança: ambos estão nas consultas externas que usam nomes de tabelas obtidos do catálogo, com aspas duplicadas e limite parametrizado; os testes incluem identificadores hostis e confirmam escaping. Os outros dois alertas foram removidos usando SQLAlchemy Core e allowlist estática na auditoria de privacidade. No Raspberry, Zokyo, Respawn, Nginx, MariaDB, Redis e Cloudflare Tunnel estão ativos; Nginx validado, Redis `PONG`, `/healthz` e `/readyz` 200 após reinício, consulta DJTech 200, sem linhas recentes nos logs de erro consultados. Configurei `ALERT_EMAIL` para o endereço autorizado e um envio SMTP real foi aceito pelo servidor; a mensagem de teste não gravou alerta nem alterou o banco. `production-check --strict-integrations` agora reporta somente WhatsApp Cloud sem credenciais Meta. Testes isolados em browser real cobriram os sites permitidos em desktop/tablet/celular e as consultas OS usaram apenas números sintéticos; nenhum dado de cliente foi alterado. Removi da zona Cloudflare o único registro DNS `*.zokyo.tamanini.dev.br`; a consulta DNS externa agora retorna NXDOMAIN para os dois hosts antigos. `djtech.tamanini.dev.br`, `respawntech.tamanini.dev.br` e `zokyo.tamanini.dev.br` continuam com TLS válido e HTTPS 200. O registro anterior está descrito em `/home/tamanini/backups/zokyo-audit-20261118/dns-wildcard-zokyo-before-removal.txt`. Não havia empresas ativas usando o namespace antigo. Removi também o wildcard antigo das configurações Nginx e Cloudflare Tunnel; mantive o bloqueio exato HTTP 410 para os dois nomes. Backups dessas configurações estão em `/home/tamanini/backups/zokyo-audit-20261118/`. Nenhum outro projeto foi excluído. Pendem piloto com usuários reais, recuperação a partir de backup externo, integração Meta; a MariaDB local da estação já foi restringida a `127.0.0.1:3306` em 2026-11-18 (ver registro no topo). A falha de `seed-demo` foi corrigida em código local e retestada; não muda produção porque o comando é bloqueado fora de ambiente não produtivo.

**Runtime adicional — 2026-11-18:** `REPORTS_UPLOAD_FOLDER=instance/reports` resolve para o diretório persistente compartilhado do deploy; criei-o no Pi com modo `700` e um teste de escrita/leitura passou. Redis está configurado, `REQUIRE_ADMIN_2FA` está ativado e `PUBLIC_BASE_URL` está definido. A fila de notificações está vazia, relatórios agendados vencidos = 0 e políticas de retenção ativas = 0. A unidade systemd do scheduler está agora instalada e validada, porém continua desativada; é necessário homologar o envio automático e as políticas de retenção antes de iniciá-la.

**Hardening de SQL — 2026-11-18:** a auditoria de privacidade agora usa SQLAlchemy Core sobre uma allowlist estática; os leitores de SQLite/MySQL vinculam o limite como parâmetro e escapam nomes de tabelas do catálogo. Foram adicionados cenários de nome hostil e aprovados 80 testes focados, Ruff e a suíte completa (1.659 testes, 13 subtestes). Bandit ainda mostra dois B608 de baixa confiança nessas consultas de importação. Alterações publicadas no Raspberry no release `20261118_1540_sqlhardening`, após cópia do release anterior e backup restrito dos dois arquivos; sem migration. `flask db check` sem operações novas, serviço ativo, health/readiness e sites públicos 200. A auditoria de ciphertext executada contra o MariaDB de produção encontrou **0 valores em claro e 0 ciphertexts ilegíveis**. Os releases anteriores continuam disponíveis para rollback.

**Verificação de continuidade — 2026-11-18:** o primeiro handshake SSH pelo Cloudflare Access expirou; após login no navegador, o SSH conectou. Revalidei diretamente por HTTPS os endpoints de saúde, os logins de DJTech e Respawn Tech e `respawn.tec.br/`; todos retornaram 200. Os tempos variaram de 0,21 s a 3,37 s, numa rodada pontual que não é benchmark. As correções de enumeração e hardening de SQL foram publicadas nos releases descritos acima.

**Enumeração de e-mails — 2026-11-18:** os endpoints autenticados de criação de usuário e convite retornam mensagens genéricas de conflito e têm limite de 20 operações por hora/IP. Mantida a unicidade global do e-mail. Os testes cobriram as respostas duplicadas; 11 testes de rotas/utilitários passaram, Ruff, compilação e `git diff --check` passaram. Publicado no release atual `20261118_1540_sqlhardening` (inclui a correção já presente em `20261118_1529_enumfix`), sem migration; `flask db check` limpo, serviço ativo, hash da rota confere com o arquivo revisado e health/readiness/login dos dois tenants retornaram 200. Os releases anteriores foram preservados para rollback. `production-check --strict-integrations` reporta apenas WhatsApp Cloud sem credenciais Meta.

**2026-11-18 — publicação Respawn e URLs temporárias:** a pasta `respawn-tech/` está no domínio próprio `https://respawn.tec.br/`, servida pelo Raspberry Pi. Site, `/os/`, admin legado e proxy da consulta respondem; o serviço Node legado foi preservado. Para as empresas no Zokyo, o domínio base foi temporariamente definido como `tamanini.dev.br`: [djtech.tamanini.dev.br](https://djtech.tamanini.dev.br/login) e [respawntech.tamanini.dev.br](https://respawntech.tamanini.dev.br/login). Ambos resolvem para a empresa certa e retornam HTTPS/200; Chrome isolado mostrou os títulos de login correspondentes. Os antigos hosts de dois níveis foram retirados: o wildcard DNS `*.zokyo.tamanini.dev.br` foi excluído e esses nomes agora retornam NXDOMAIN; os domínios atuais e `zokyo.tamanini.dev.br` mantêm HTTPS válido. Após comprar/configurar `zokyo.com.br`, será necessário mudar o domínio base e configurar DNS/certificados novos. [Registro técnico](IA.md).

**2026-11-17 — carga e concorrência multiempresa:** 5 empresas, 25 usuários simulados, 12 concorrentes, 1.425 requisições e zero erros na repetição final. A primeira carga revelou colisões na numeração de OS; a repetição intermediária encontrou deadlock de ordem de locks. Ambos foram corrigidos e cobertos pela migration `20261117_0067`, aplicada ao MariaDB local após dump protegido. Suíte completa: 1.651 testes, 10 subtestes; cobertura 100% em 19.160 linhas e 4.928 branches (o harness de carga fica fora da métrica de cobertura e foi executado em MariaDB). Latências e limites: [relatório de carga](docs/BENCHMARK_MULTIEMPRESA_2026_11_17.md). [Auditoria de tenant](docs/ESCOPO_TENANT_CENTRAL.md), [estado local](docs/ESTADO_ATUAL.md). Homologação real, produção e backup externo permanecem pendentes.

**Banco local — 2026-11-14:** atualizado com autorização até `0061`; backup local final, restauração ensaiada e integridade das 54 tabelas anteriores conferida. [Evidências e limites](docs/MIGRACAO_LOCAL_2026_11_14.md). Backup externo e publicação das imagens continuam pendentes.

**Área do cliente — 2026-11-14:** histórico/cobranças/PDF/solicitação implementados em `/cliente`. API também exige finalidade `client`, separada dos links por OS. Aceitação: 1536 testes, 100% em 207 arquivos, smoke MariaDB isolado aprovado. [Compatibilidade e limites](docs/AREA_CLIENTE.md). Naquela etapa não houve migration nova; o banco local já recebeu até `0061` na continuação posterior. Homologação com clientes reais continua aberta.

**Continuação sem provedor externo — 2026-11-14 (registro histórico):** equipamentos/histórico, manutenção preventiva local, validade de lotes, ranking por unidades, tempo médio por técnico e comparativo de períodos entregues. Naquele checkpoint, a migration `20261114_0060` ainda estava pendente. Depois, o banco local avançou até `20261116_0063`; veja o [estado atual e procedimento](docs/MIGRACAO_LOCAL_2026_11_16.md). [Evidências daquela etapa](docs/RECURSOS_INTERNOS_2026_11_14.md). As demais lacunas e homologações continuam no checklist.

**Escopo funcional solicitado em 2026-11-14:** o [checklist geral revisado](docs/CHECKLIST_FUNCIONALIDADES.md) cobre as 13 áreas fornecidas pelo proprietário, corrige itens já existentes e explicita lacunas de desenvolvimento/homologação. O dashboard executivo foi implementado nesta continuação, incluindo proteção de dados financeiros por permissão. Aceitação: 1441 testes Python e 100% de linhas/branches em 201 arquivos; dois módulos JS com 13 testes e 100%. Upgrade limpo/schema/smoke dos indicadores em MariaDB descartável aprovados. [Evidências e limites](docs/CONTINUACAO_FUNCIONALIDADES_2026_11_14.md).

**Continuação JavaScript em 2026-11-14:** nove testes comportamentais de validadores adicionados ao `npm test`, com correção de campos `required` ignorados na validação completa. Sintaxe dos 17 arquivos e testes passaram via Node direto (npm indisponível na sessão). Cobertura JS e verificação em navegador continuam pendentes.

**Cobertura Python concluída em 2026-11-13:** 1430 testes aprovados, 100% de linhas e branches em 200 arquivos, sem lacunas e sem novas exclusões. CI exige 100%. Foram corrigidos portal financeiro, classificação/deduplicação de importação, restore interrompido, migrations e garantia que contornava pagamento/confirmação de prejuízo. Veja [evidências e limites](docs/FECHAMENTO_COBERTURA_2026_11_13.md) e [inventário final](docs/INVENTARIO_COBERTURA_2026_11_13.md). Cobertura de JavaScript, homologação real de MariaDB/integrações e bloqueadores externos de produção continuam pendentes; as verificações de 2026-11-08 abaixo são históricas.

Varredura posterior de 2026-11-08: as 26 falhas de testes foram resolvidas; 424 testes Python aprovados, cobertura 87% geral/domínio e verificações em navegador aprovadas. Banco local em `0058`. Consulte [o relatório da varredura](docs/VARREDURA_2026_11_08.md); os bloqueadores externos de produção abaixo continuam abertos.

Revisão operacional de 2026-11-08: consulte [o relatório de prontidão](docs/PRONTIDAO_2026_11_08.md) para o diagnóstico atual e [WhatsApp](docs/WHATSAPP.md) para a homologação. A implementação ganhou templates Meta, callback assinado, confirmação de entrega e correção das credenciais do scheduler. A migração local chegou a `0057`; credenciais e entrega real ainda pendem. Os números de testes de 2026-11-02 abaixo são históricos, não a validação atual.

Atualizado em **2026-11-18**. Os registros de 2026-11-14 e anteriores abaixo são históricos. [docs/ESTADO_ATUAL.md](docs/ESTADO_ATUAL.md) é o snapshot do ambiente local em 2026-11-17 (revision `20261117_0067`); as atualizações implantadas no Raspberry estão nos blocos de 2026-11-18 acima. A suíte completa após a auditoria deste dia está resumida no bloco mais recente.

Legenda: `[x]` indica implementação existente e verificada; `[~]` indica implementação parcial ou homologação/configuração pendente; `[ ]` indica desenvolvimento pendente. Itens de infraestrutura, credenciais, validação humana ou decisão comercial não podem ser concluídos somente no repositório.

## Estado atual

Em 29/11/2026, o Raspberry Pi foi conferido por SSH em `192.168.100.250`. O release `7028eeb` estava ativo com a migration `20261120_0069`; os endpoints públicos de saúde e prontidão retornaram HTTP 200. Os backups cifrados recentes de banco e storage passaram em `--verify-only`. A [evidência operacional](docs/BACKUP_RESTORE.md) registra os limites dessa checagem. As observações anteriores abaixo são históricas.

O build local está operacional para continuar um piloto controlado, mas ainda não está liberado para produção comercial. O snapshot local documentado usa a revisão `20261117_0067`; o Raspberry Pi também hospeda a implantação real do site, com a migration `20261118_0068` registrada acima. Não confundir testes automatizados em SQLite isolado com homologação integral de produção. O status detalhado do snapshot local está em [Estado atual](docs/ESTADO_ATUAL.md).

Continuam pendentes backup externo criptografado com restauração completa, monitoramento/alertas comprovados, homologações de integrações e validação com uma assistência real. O wildcard DNS antigo foi removido. Nesta continuação, a checagem pública via Cloudflare Access respondeu 403 por falta de sessão; validações internas no próprio Pi retornaram 200 e não substituem a confirmação externa autenticada. SSH voltou a funcionar após login no Cloudflare Access. Isso não equivale a ensaio de recuperação ou piloto operacional. Não tratar credenciais locais dev-only como segredos de produção. Use `scripts/generate_production_env.py` para preparar segredos fora do Git e [Homologação e evidências](docs/HOMOLOGACAO_EVIDENCIAS.md) para registrar testes e responsáveis.

## Pendências finais para fechar o checklist

O release ativo e o estado da migration estão publicados e verificados. Os itens abaixo permanecem abertos porque dependem de implementação ainda não feita, credenciais/serviços externos, execução em ambiente físico, validação de usuários ou decisão/aprovação do responsável:

- **Integrações e operação externa:** credenciais/templates oficiais da Meta; homologação real de cobrança Asaas e decisão fiscal; confirmação de entrega SMTP; cópia criptografada de backup e recuperação de chaves fora do Pi; ativação do scheduler após aprovação dos envios e retenção.
- **Assistência piloto:** atendente, técnico, proprietário e clientes para validar OS ponta a ponta, tempo de balcão, financeiro/caixa, inventário, busca em base real, PDFs em impressora, rotas móveis e usabilidade.
- **Segurança física e recuperação:** janela com recuperação física para o reboot/kernel; acesso ao roteador para revisar encaminhamento; backup externo e simulado de desastre completo.
- **Decisões do proprietário e revisão especializada:** domínio final, política de backup, operação manual ou WhatsApp oficial, licença, preço/impostos/moeda, SLA/suporte, controlador LGPD, termos, retenção e validade jurídica da assinatura.
- **Implementação local restante:** lembretes recorrentes com cadência/cancelamento, assistente para orçamento/laudo e busca natural além dos estados de OS. O assistente exige escolher e operar um modelo local; lembretes precisam de regras de negócio antes de ativar envios. As cores literais de CSS foram consolidadas em tokens por tema em 2026-11-29 (restam apenas escalas opcionais de espaçamento/tipografia e revisão visual em aparelhos reais).
- **Material comercial:** ainda requer demonstração validada e decisões sobre concorrentes, contrato, licença, preço e suporte; não publiquei alegações competitivas sem pesquisa e validação.
- **Revisão humana de acabamento:** revisão integral de português, telas autenticadas/dark mode em aparelhos reais, hierarquia dos formulários e leitura de tabelas com diferentes usuários.

O checklist só pode ser encerrado após essas evidências e aprovações serem anexadas. O caminho operacional restante está em [GO_LIVE.md](docs/GO_LIVE.md); registre cada validação em [HOMOLOGACAO_EVIDENCIAS.md](docs/HOMOLOGACAO_EVIDENCIAS.md).

## Roadmap para superar concorrentes

Prioridade: vencer primeiro em velocidade de balcão, comunicação com cliente e lucro real por OS. Novos módulos só entram quando melhorarem esses três pontos sem deixar a operação mais pesada.

### A. OS de balcão mais rápida do mercado

- [x] Busca de cliente por nome, documento e telefone com API no formulário de OS.
- [x] Cadastro rápido de cliente dentro da OS.
- [x] Busca de peças por API no formulário de OS e seleção correta de resultados remotos.
- [x] Medidor interno de tempo de abertura da OS, do primeiro campo ao salvamento.
- [x] Sugestões rápidas de defeito por tipo de equipamento.
- [x] Checklist dinâmico por tipo de equipamento logo na abertura.
- [x] Campos específicos para acessórios recebidos, estado visual e senha/padrão do aparelho.
- [x] Fluxo guiado compacto para abrir OS no balcão em até 60 segundos.

### B. WhatsApp e portal que reduzem ligações

- [x] Portal público de consulta de OS.
- [x] Aprovação de orçamento por link.
- [x] Fallback manual por `wa.me`.
- [x] Fila idempotente de notificações por evento de OS.
- [ ] WhatsApp Cloud API homologado em produção.
- [x] Histórico de mensagens visível dentro da OS, com canal, estado, destino mascarado e conteúdo enviado.
- [x] Reenvio manual contextual a partir da OS, preservando a tentativa original na trilha.
- [~] Templates e eventos de status, cobrança e garantia estão ligados à fila; revisar textos com a assistência, homologar Meta em produção e desenvolver lembretes recorrentes de retirada/cobrança/garantia com cadência e cancelamento após resolução. Ver [checklist de notificações](docs/CHECKLIST_FUNCIONALIDADES.md#6-whatsapp-e-notificações).

### Equipamentos e manutenção local

- [x] Cadastro independente por cliente, busca, edição/desativação e histórico com vínculo explícito a OS anteriores.
- [x] Abertura de OS pelo equipamento e vínculo opcional pela API, preservando snapshots e identidade em retornos de garantia.
- [x] Programação única/recorrente e lembretes locais de manutenção, com conclusão auditada e reagendamento.
- [ ] Homologar esses fluxos com assistência real; mensagens externas continuam fora da continuação atual.

### C. Financeiro e estoque com lucro real

- [x] Lucro por OS com custo histórico de peças, mão de obra, comissão e desconto.
- [x] Lista direta de OS com pagamento incompleto.
- [x] Baixa automática de estoque por peça usada na OS.
- [x] Sugestão de compra e estoque mínimo.
- [x] Endereço principal de peças por corredor/prateleira/posição, filtros combinados e CSV. [Regras e limites](docs/LOCALIZACAO_ESTOQUE.md).
- [x] Fechamento de caixa implementado e coberto por testes; falta homologação com responsável financeiro.
- [x] Inventário físico guiado com divergências e aprovação; falta homologação com dados reais.
- [x] Alertas locais de validade para lotes com saldo e ranking de peças por unidades consumidas no período.
- [x] Alertas de OS com risco de prejuízo antes da entrega, com confirmação explícita e auditada no painel e na API.
- [x] Dashboard do dono com margem projetada por OS, inadimplência atual, peças críticas e OS sem atualização há sete dias; falta homologação com proprietário real.

### D. Produto premium

- [x] Laudos técnicos com PDF privado, hash e verificação.
- [x] Auditoria e permissões multiempresa.
- [x] PWA responsivo com auditoria visual em múltiplos viewports.
- [x] Templates de laudo por equipamento/serviço, seleção automática e fotos obrigatórias por perfil. [Regras e evidências](docs/MODELOS_LAUDO.md); homologação dos textos e impressão continua pendente.
- [ ] Assistente de texto para orçamento/laudo com revisão humana.
- [x] Busca operacional local reconhece frases explícitas de status de OS, filtros `cliente:`, `peça:` e `financeiro:`, `clientes na cidade de ...`, estoque no mínimo/baixo e contas a receber/pagar vencidas; consultas não reconhecidas continuam busca textual e resultados respeitam permissões por módulo.
- [ ] NFS-e/NF-e ou integração fiscal definida.

### E. SaaS comercial

- [x] Admin global, planos, assinaturas e limites implementados.
- [x] Compose de produção com app, Redis, MariaDB, scheduler, migrate e Nginx.
- [x] Gerador local de variáveis de produção com segredos fortes.
- [~] Estrutura de trial, cobrança recorrente e inadimplência implementada; faltam credenciais, configuração e homologação comercial do gateway em produção.
- [x] Onboarding guiado da primeira empresa implementado em 10 etapas; falta apenas homologação com usuários reais.
- [x] Mensagens genéricas de conflito e limite de 20 criações/convites por hora/IP implantados para reduzir enumeração, preservando a unicidade global; testes focados e healthchecks passaram.
- [x] Painel global de operação/saúde em `/platform/operations` e API restrita a admin em `/api/operations/status`; cobertura de testes da tela, alertas, autorização, CSP e acessibilidade. Não é status page pública nem monitoramento externo.
- [ ] Materiais comerciais: demonstração, comparação com concorrentes, contrato e política de suporte.

## 1. Bloqueadores de produção

- [x] Configurar o host real com `FLASK_ENV=production`; release de produção ativa no Raspberry Pi, verificação de `/healthz` e `/readyz` registrada em 2026-11-18.
- [~] Segredos de produção verificados fora do repositório: `.env` modo `0600`, comprimentos mínimos válidos e sem imprimir valores. A chave de backup foi movida para `/etc/zokyo-secrets/backup.key` (`root:root`, `0600`) e removida das cópias de configuração; o Gunicorn não recebe a chave. Falta cofre/cópia de recuperação externa para as chaves e segredos restantes.
- [~] Domínios atuais, DNS, HTTPS e proxy reverso ativos e testados (`zokyo.tamanini.dev.br`, `djtech.tamanini.dev.br`, `respawntech.tamanini.dev.br`, `respawn.tec.br`); compra/configuração futura de `zokyo.com.br` ainda pendente.
- [x] Definir `PUBLIC_BASE_URL` com a URL HTTPS pública; verificado configurado no `.env` de produção.
- [~] Em 29/11/2026, o processo ativo estava com `REQUIRE_ADMIN_2FA` desabilitado. Três dos cinco administradores ativos tinham TOTP habilitado e segredo cadastrado. Validar a inscrição das duas contas restantes e planejar a reativação do requisito antes do go-live.
- [x] Configurar SMTP e `MAIL_FROM`; envio real de teste aceito pelo SMTP em 2026-11-18. Ainda falta testar recuperação de senha de uma conta piloto.
- [~] Em 29/11, `ALERT_EMAIL` foi configurado com o destinatário autorizado. O SMTP aceitou o teste do watchdog; falta confirmar o recebimento na caixa de entrada.
- [x] Operação manual autorizada e configurada no Pi com `WHATSAPP_ALLOW_MANUAL_ONLY=true` no release `435796a`, em 29/11/2026. A checagem estrita do novo backend aceita a configuração. A integração automática continua pendente até a contratação e homologação da Meta.
- [x] Configurar Redis para sessões e rate limit distribuídos; URL configurada e serviço respondeu `PONG`.
- [x] Definir `REPORTS_UPLOAD_FOLDER` em storage privado persistente; diretório `instance/reports` criado sob o symlink persistente de `instance`, modo `700`, teste de escrita/leitura aprovado em 2026-11-18.
- [x] MariaDB da estação de desenvolvimento restrito a `127.0.0.1:3306`; serviço e conexão SQL locais verificados após restart. O Pi também escuta em loopback. Como ambos os listeners agora são locais, não dependem de regra de firewall para bloquear acesso remoto ao banco.
- [~] Auditoria do host Pi: MariaDB/Redis/Gunicorn em loopback; `nftables` ativo com entrada negada por padrão e SSH/HTTP restritos à LAN; SSH por senha/root desativados e acesso por chave testado pelo túnel. `apt upgrade` atualizou 140 pacotes; 11 upgrades dependentes de instalação/remoção, incluindo kernel, seguem pendentes de janela com recuperação física. Falta auditar roteador/port-forward.
- [~] Em 29/11/2026, a URL pública, o Redis local e o SMTP foram recuperados. Após o deploy do release `435796a` com o WhatsApp manual e a configuração de `ALERT_EMAIL`, a validação estrita do ambiente apontou apenas `REQUIRE_ADMIN_2FA`.
- [~] Unidade dedicada `zokyo-scheduler.service` instalada e validada no Pi, mas `disabled/inactive`. A fila estava vazia, sem relatórios vencidos e sem políticas de retenção ativas na última checagem. O worker pode enviar notificações/e-mails e aplicar retenção; ativar após homologar esses fluxos.
- [ ] Executar o checklist de [go-live](docs/GO_LIVE.md).

## 2. Backup e recuperação

- [x] Scripts de banco, storage privado, criptografia, manifesto, integridade e restore implementados.
- [x] Runbooks de backup e recuperação documentados.
- [x] Manter os backups no Raspberry Pi, fora do repositório, conforme decisão do proprietário em 29/11.
- [x] Agendar backup diário cifrado do MariaDB e de toda a pasta persistente `instance` em timers systemd no Pi, com 14 dias de retenção local. Restore `--verify-only` dos artefatos reais passou; dados continuam no mesmo host.
- [~] Backups cifrados no Pi em `/home/tamanini/backups/zokyo`. A cópia para fora do host foi adiada por decisão do proprietário.
- [~] Watchdog diário de backup ausente/vencido e `OnFailure` SMTP configurados. Testes do watchdog passaram e SMTP aceitou mensagem de teste; falta confirmar recebimento e validar o alerta em homologação operacional.
- [x] Restaurar dump local em MariaDB isolado e ensaiar migrations com conferência dos registros; essa prova local não representa recuperação externa completa. [Evidências até 0066](docs/MIGRACAO_LOCAL_2026_11_16_0066.md) e [migration 0067](docs/MIGRACAO_LOCAL_2026_11_17_0067.md).
- [x] Restaurar os backups cifrados reais de MariaDB e storage em destinos isolados no Pi. Ensaio concluído em 29/11/2026.
- [ ] Repetir o ensaio mensalmente e, se a estratégia de cópia externa for retomada, homologar a recuperação de banco, uploads e segredos fora do host.
- [ ] Simular recuperação de desastre trimestralmente.

## 3. Fluxo de ordem de serviço

- [x] Criar, editar, aprovar, pagar parcialmente, imprimir, baixar, restaurar e consultar OS.
- [x] Impedir finalização sem pagamento integral.
- [x] Manter OS baixadas fora da lista operacional principal.
- [x] Checklist, fotos, assinatura, laudo, peças, serviços e observações internas separados.
- [x] Fluxo principal coberto por testes automatizados.
- [x] Barra de progresso da abertura navega por cliente, equipamento, defeito e valor, com foco acessível, suporte a movimento reduzido e retorno do passo atual.
- [x] Reservar números de OS atomicamente por empresa e sincronizar importações; migration `20261117_0067` e carga concorrente local aprovadas. [Evidências](docs/MIGRACAO_LOCAL_2026_11_17_0067.md) e [medição](docs/BENCHMARK_MULTIEMPRESA_2026_11_17.md).
- [~] Carga técnica de 25 usuários e cinco empresas aprovada no ambiente local; ainda falta medir o fluxo com atendentes reais e infraestrutura de produção.
- [ ] Medir com atendente real se uma OS pode ser aberta em menos de um minuto.
- [ ] Homologar a busca de clientes com uma base grande e nomes/documentos semelhantes.
- [ ] Testar o formulário com atendente e técnico e reduzir etapas que gerarem dúvida.
- [ ] Aprovar visualmente o PDF final com a identidade da assistência e uma impressora real.
- [ ] Executar um ciclo real de orçamento, aprovação, pagamento parcial, entrega e garantia no piloto.

## 4. Financeiro

- [x] Mostrar entrada do dia, receitas, despesas, saldo, caixa, valores a receber e a pagar.
- [x] Filtrar lançamentos por período, tipo e status.
- [x] Registrar pagamentos, conciliação, descontos e comissões.
- [x] Exportar dados contábeis e gerar relatórios gerenciais.
- [x] Criar uma lista direta de OS com pagamento incompleto.
- [x] Calcular lucro por OS usando custo histórico das peças, custo de mão de obra (`horas_trabalho * custo_hora`), comissão de receita e desconto.
- [x] Exibir inadimplência por cliente e OS, com vencimento e total em atraso.
- [x] Criar um resumo simplificado para o proprietário conforme o período filtrado.
- [x] Comparar receitas/despesas/saldo lançados e volume de OS com período anterior, em tela, Excel e PDF.
- [ ] Homologar valores, estornos, cancelamentos e fechamento de caixa com o responsável financeiro.

## 5. WhatsApp e notificações

- [x] Registrar tentativas, resultados e erros de envio.
- [x] Manter fallback manual por `wa.me`.
- [x] Suportar templates versionados e variáveis restritas.
- [x] Permitir retry administrativo de notificações.
- [x] Criar templates padrão editáveis para OS aberta, orçamento enviado, aprovado, pronto para retirada, cobrança e garantia. A aprovação final do texto ainda depende do proprietário/Meta.
- [x] Ligar abertura de OS, orçamento enviado/aprovado, mudança de status, cobrança pendente e retorno em garantia aos templates correspondentes, com fila idempotente e testes.
- [ ] Homologar templates e credenciais na Meta.
- [ ] Decidir se o gateway local continuará permitido e em quais ambientes.

## 6. Estoque, bancada, agenda e coleta

- [x] Baixa automática, estoque mínimo, histórico, lotes, fornecedor e sugestão de compra.
- [x] Produtos e serviços inativos não aparecem em novas OS.
- [x] Bancada por etapa, prioridade, prazo, checklist, laudo e aviso ao cliente.
- [x] Agenda de coleta/entrega, múltiplos pontos, rota externa, status, confirmação e comprovantes.
- [x] Tempo médio por técnico usando entrada/saída efetivas, com filtro por período e sem expor recebimentos a perfis sem permissão.
- [ ] Homologar contagem física e ajuste de estoque com dados reais do piloto.
- [ ] Confirmar rotas e comprovantes em um aparelho móvel real.

## 7. Portal e site público

- [x] Consulta pública de OS integrada ao site.
- [x] Status simples, prazo, aprovação, assinatura, comprovante, garantia e botão de WhatsApp.
- [x] Site e consulta possuem description, canonical, Open Graph e dados estruturados.
- [x] Páginas privadas e links de convite usam `noindex`.
- [ ] Publicar no domínio final e validar DNS, HTTPS, compartilhamento social e indexação.
- [ ] Fazer teste de usabilidade com clientes reais sem explicar previamente a tela.

## 8. Auditoria, permissões e LGPD

- [x] RBAC/ABAC, isolamento por empresa e restrições de financeiro/configuração testados.
- [x] Administrador pode revisar usuários, sessões, eventos e configurações críticas.
- [x] Ações centrais de clientes, OS, estoque, financeiro, usuários, privacidade e segurança geram auditoria.
- [x] CRUD financeiro da API gera `EventoLog` para criacao, edicao e exclusao sem copiar a descricao livre da transacao.
- [x] Fluxos centrais da API de OS geram `EventoLog` para criacao, edicao, exclusao, pecas e reservas sem copiar defeitos ou observacoes livres.
- [x] API de estoque gera `EventoLog` para criacao, edicao, exclusao, ajuste e recebimento de lote, mantendo justificativas detalhadas no livro de estoque.
- [x] Consentimento, exportacao, anonimizacao e relatorios salvos possuem `EventoLog` testado sem dados pessoais ou destinatarios.
- [x] Planos, assinaturas, checkout, cancelamento e webhooks de billing possuem `EventoLog` testado sem payloads, documentos, tokens ou ids externos sensiveis.
- [x] Recuperacao/reset de senha, aceite de convite, troca de senha pela API e regeneracao de token possuem `EventoLog` testado sem e-mail, token ou senha.
- [x] Portal registra evento de seguranca para decisao publica negada com token valido, sem copiar token ou dados internos da OS.
- [x] Exportação, consentimento, anonimização e retenção estão implementados.
- [x] Criar uma [matriz formal das mutações](docs/AUDITORIA_MUTACOES.md), distinguindo `EventoLog` e trilhas especializadas.
- [x] Fechar as lacunas automatizaveis de auditoria rota por rota listadas na matriz e confirmar tenant, tipo, modulo e ausencia de dados sensiveis com testes.
- [ ] Aprovar juridicamente os prazos de retenção antes de ativá-los.
- [x] Corrigir a contagem e a limpeza de tokens para considerar o prazo após expiração ou uso/revogação, preservando tokens ativos e o isolamento entre assistências (2026-11-08).
- [ ] Aprovar termos de uso, política de privacidade e natureza da assinatura eletrônica.

## 9. Experiência e homologação

- [x] Auditoria automatizada em viewports compact, mobile, tablet, desktop e wide.
- [x] Tema, menu, foco, modal, tabelas e ausência de overflow crítico testados.
- [x] Contraste dos botões primário, sucesso e perigo usa tokens compartilhados e foi medido em tema claro e escuro com mínimo WCAG AA.
- [x] Badges de status (vermelho, azul, verde, âmbar, azul-claro, índigo e cinza), alertas, toasts, erros de formulário, páginas de erro, lançamento financeiro e portal do cliente usam tokens por tema e mantêm pelo menos 4,5:1 de contraste WCAG AA em claro e escuro; barra lateral reorganizada em 6 módulos e submódulos lógicos com divisores e ícones dedicados, tour guiado completo de 12 etapas em tema escuro com spotlight SVG real e exploração interativa de submódulos/telas sem obstrução sobre alvos, central de ajuda, estilos de onboarding/formulários/botão secundário/estado vazio, CSP estrita em estilos/scripts inline, endurecimento de JS/PWA e suíte unitária JS expandida para 59 testes cobrindo todos os 17 módulos em `package.json` (`test:unit`) verificados em 2026-11-29.
- [x] Os cinco níveis do indicador de força de senha usam tokens por tema e mantêm pelo menos 4,5:1 de contraste no formulário.
- [x] Sugestões de defeitos da OS e varredura automatizada de acentuação em templates/JS (laudos, usuários, garantias, site, onboarding e modais de OS/clientes) revisadas; a revisão integral do português ainda depende de revisor humano.
- [x] Screenshots representativos revisados manualmente.
- [ ] Revisar português de todas as telas com revisor humano.
- [ ] Homologar dark mode página por página em aparelhos reais.
- [ ] Testar com atendente, técnico, proprietário e clientes com diferentes níveis de familiaridade digital.
- [~] Formulários longos de OS (fastbar) e laudo técnico (barra de etapas navegáveis e agrupamento lógico em 2026-11-29) organizados em etapas; falta validar usabilidade com atendentes e técnicos reais.
- [~] Tabelas refinadas (texto mínimo de 12 px nas notas, `tabular-nums`, zebra sutil e destaque em `:focus-within` em 2026-11-29); falta confirmar legibilidade com usuários mais velhos.

## 10. Operação e comercialização

- [x] Instalação, configuração, deploy, rollback, observabilidade e recuperação documentados.
- [x] CI, release versionada, imagem imutável e deploy staging/produção disponíveis.
- [x] Checklist de go-live e política operacional documentados.
- [ ] Definir licença e condições de distribuição.
- [ ] Definir planos, preços, impostos e moeda. O adapter recorrente Asaas, checkout por API, cancelamento e webhooks já estão implementados; faltam credenciais e homologação.
- [ ] Definir SLA, canais, horários e responsáveis pelo suporte.
- [ ] Definir controlador LGPD e procedimento de atendimento ao titular.
- [ ] Executar piloto com uma assistência e registrar problemas por pelo menos um ciclo operacional.
- [ ] Aprovar formalmente o go-live após o piloto.

## Ordem recomendada

1. [x] Salvar e publicar as correções verificadas; release `20261119_1a64bdd_opssearch` ativo, CI verde, health/readiness 200 e schema no head `20261118_0068`.
2. Configurar staging com segredos, HTTPS, SMTP, alertas e WhatsApp.
3. Configurar backup externo e provar o restore.
4. Homologar o fluxo de OS, financeiro e PDFs com usuários reais.
5. Executar piloto controlado.
6. Corrigir os problemas do piloto.
7. Concluir decisões jurídicas e comerciais.
8. Executar o checklist de go-live.
9. Liberar produção gradualmente e monitorar.

## Auditoria técnica e visual de 2026-11-02

- [x] Suíte Python completa verde: 334 testes.
- [x] JavaScript validado: 16 arquivos sem erro de sintaxe.
- [x] Ruff, compilação Python e migrations verificadas.
- [x] Comparar o schema MySQL local com `20261102_0038`; `flask db check` não detecta novas operações.
- [ ] Fazer revisão visual humana em celular Android/iOS, dark mode, tabelas extensas e impressão de PDF.
- [ ] Decidir se a faixa azul lateral do logo será mantida como assinatura visual ou removida.
- [~] Cores literais de CSS consolidadas no sistema de tokens por tema em 2026-11-29 (com guarda automatizada em `tests/js/theme-contrast.test.js`); tamanhos literais de espaçamento/tipografia seguem como refinamento opcional.
- [ ] Validar todos os textos, acentos e mensagens de erro com revisão humana.

## Auditoria de estabilidade e publicação — 2026-11-24

- [x] Corrigir falha de produção causada por `BLIND_INDEX_KEY` ausente; validar logins e health/readiness nos domínios ativos.
- [x] Validar configuração da chave cega no startup para detectar configuração ausente/inválida antes de receber tráfego.
- [x] Aplicar e conferir em MariaDB descartável local a migration `20261120_0069`; nenhum dado do banco de produção foi alterado.
- [x] Suíte Python atual: 1.763 testes + 13 subtestes, 100% de linhas e branches.
- [x] Ruff, compileall, Bandit, pip-audit, sintaxe JS e 16 testes JS.
- [x] Corrigir acessibilidade e erro de inicialização JS no site DJTech; versionar assets para invalidar cache do Cloudflare e publicar com cópia de retorno.
- [x] Retestar DJTech em 320/390/768/1366 px, axe sem violações, console limpo e consulta sintética de OS com 404 genérico esperado.
- [x] Testar os domínios públicos e consultas de OS de DJTech/Respawn com identificadores sintéticos, sem alterar dados de clientes.
- [x] CI final verde (Python/cobertura 100%, Node, segurança de container, migração e carga MariaDB); PR #16 mesclado em `prod`; release `fbd092d3ac2f09c7bdd6f4270db644db72a787ad` ativa, health/readiness/logins 200.
- [ ] Repetir carga representativa no staging (múltiplos usuários e empresas), com limites definidos e sem estressar produção.
- [ ] Completar homologação autenticada dos fluxos CRUD com usuários de teste e bases isoladas; auditoria desta rodada não alterou nem testou mutações sobre dados reais.
- [ ] Fazer inspeção visual com aparelhos físicos e validar fluxos autenticados para todos os perfis.

### Resultado de carga concorrente — 2026-11-24

- [x] Rodar benchmark isolado MariaDB com 3 empresas × 2 usuários e concorrência 6; verificar isolamento de listagens e consultas cross-tenant.
- [x] Corrigir retry de deadlock limitado para o endpoint que aplica peça à OS, com rollback completo e repetição de leitura/escrita do handler.
- [x] Repetir benchmark: 342 amostras, 0 falhas; adição de peça p95 291 ms, criação de OS p95 488 ms, listagem de OS p95 136 ms no MariaDB local.
- [x] CI atualizado passou após tratar cobertura e atualizar referências existentes do secret baseline; deploy automático da branch `prod` confirmado no release `fbd092d3ac2f09c7bdd6f4270db644db72a787ad`.
- [ ] Medir carga no hardware real do Pi em janela controlada; o benchmark local não estima capacidade máxima do servidor.
- [x] Remover execução Python duplicada no CI; a execução única mantém suíte completa e limite de 100% de cobertura.


### Inventário extra no Raspberry Pi — decisão e estado

- [x] Preservar **Nani Empório** (`nani.tamanini.dev.br`), conforme decisão do proprietário. O site permanece no vhost Nginx, proxy `127.0.0.1:8070`, serviço `nani-emporio.service` e banco SQLite próprios (`/var/lib/nani-emporio/db.sqlite3`). Após retirar o ERP, serviço ativo, banco presente (172.032 bytes, proprietário `nani:nani`, modo `0600`) e domínio HTTP 200; nenhum registro foi lido ou alterado.
- [ ] Revisar com o proprietário se deve sair o site estático **Pietro** (`pietro.tamanini.dev.br`): vhost Nginx ativo, raiz `/var/www/pietro.tamanini.dev.br`, 388 KB, respondeu 200. Nenhum arquivo foi removido.
- [x] Retirar o **Nani ERP** (`nani.service`) conforme autorização do proprietário. Unidade systemd desativada e removida do caminho ativo; `/opt/nani`, `/var/lib/nani` e a unidade foram movidos, sem inspeção do conteúdo privado, para o backup reversível `/home/tamanini/backups/nani-erp-retired-20261126T001000Z` (modo `0700`). A porta 8069 não tinha listener antes da operação. Verificação posterior: ERP inativo, Nani Empório e Zokyo ativos, zero unidades failed; os domínios Nani, Zokyo, DJTech e Respawn responderam HTTP 200. Não houve remoção permanente nem alteração do banco do Empório.

### Busca operacional e validação local — 2026-11-27

- [x] Expandir a busca por frases conservadoras para peças com quantidade no mínimo ou abaixo, contas a receber vencidas e contas a pagar vencidas. A consulta só lista peças ativas no estoque; no financeiro só lista transações pendentes com vencimento anterior ao momento da busca. O texto da consulta precisa corresponder a uma frase explicitamente reconhecida; casos ambíguos continuam como busca textual.
- [x] Os atalhos de busca mantêm controle de permissão (`estoque.view`/`financeiro.view`), limites de 50 resultados e links diretos para os registros/módulos.
- [x] Testes focados: 23 aprovados. Suíte Python integral: 1.780 testes, 13 subtestes aprovados; cobertura 100% (5.934 instruções e 1.604 branches), incluindo modelos/serviços; Ruff, compileall, Bandit HIGH, pip-audit e secret scan passaram. JavaScript: sintaxe em 19 arquivos, 13 validadores e três casos de localização aprovados.
- [x] Playwright público na produção: 20/20 casos aprovados em cinco viewports; login, recuperação de senha e convite inválido sem overflow, erro de runtime ou violação Axe séria/crítica. Login foi revisado manualmente em 390×844 e 1366×900.
- [~] A CI correspondente ainda precisa passar após publicar o patch; telas autenticadas seguem sem auditoria real nesta rodada por falta de credenciais E2E, e continuam pendentes testes com usuários/aparelhos físicos.
# Auditoria autenticada e concorrência SQLite — 2026-11-27

- [x] Auditar 25 páginas autenticadas do Zokyo em cinco viewports com dados sintéticos isolados: Playwright 165 aprovados, 5 skips condicionais de viewport e nenhuma falha. Sem overflow horizontal, erros de runtime/HTTP 5xx ou violações Axe sérias/críticas; interações de navegação, tour, tema, drawer, modal e permissão exercitadas.
- [x] Preservar as capturas e resultados fora do repositório em `/home/pietro/Backups/Zokyo/ui-auth-audit-20261127`.
- [x] Corrigir concorrência no fallback de rate limit para SQLite descartável por upsert atômico; cobrir incremento e janela expirada com teste determinístico do banco real.
- [x] Suíte integral: 1.783 testes + 13 subtestes; cobertura 100% (19.879 instruções, 5.184 branches), modelos e serviços também em 100%. Ruff, compileall, Bandit, pip-audit e detect-secrets passaram. Três avisos conhecidos não bloqueantes.
- [x] PR #21 mesclado no commit `cc3f686358f2c8640ec92035ad43fb5b4fc27185`; CI Python, Node e segurança de container aprovadas. O harness multithread local foi retirado após causar segfault no runtime Python/SQLAlchemy da suíte completa, apesar de passar isoladamente. O caminho de produção é MariaDB.
- [x] Confirmar o deploy automático de `prod`: timer `zokyo-pull-prod` concluiu com sucesso no commit `3fd3488`; release Pi `cc3f686358f2c8640ec92035ad43fb5b4fc27185`, com SHA-256 de `rate_limit.py` igual ao repo. Zokyo e timer ativos; `/healthz` e `/readyz` HTTP 200. Sem migration ou alteração de dados; SQLite continua somente para testes.
- [ ] Continuam pendentes homologação de fluxos autenticados com usuários reais e inspeção em dispositivos físicos; a auditoria visual local não substitui essas validações.

### Atualização das GitHub Actions — 2026-11-27

- [x] Remover referências às actions que geravam aviso de runtime Node 20: checkout atualizado para v5, setup-node para v6, runtime Node da validação para 24 em CI e release.
- [x] Validar sintaxe dos workflows e scripts JavaScript localmente: YAML dos três workflows válido, 19 arquivos sem erros, 13 testes de formulário e três de estoque aprovados.
- [x] CI do PR #23 passou nos jobs Python, Node e segurança de container; checkout v5 e setup-node v6 executaram com sucesso sem os avisos de runtime Node 20. O `npm` não está instalado nesta estação, então os scripts do package foram executados diretamente com Node.
