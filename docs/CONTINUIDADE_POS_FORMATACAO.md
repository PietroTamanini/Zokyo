# Guia completo de continuidade do Zokyo

Atualizado em **28/11/2026** para permitir retomar o trabalho após formatar o computador, mesmo sem acesso a este chat. Este guia resume o que foi construído, o que foi verificado, o que está em produção e o que ainda depende de trabalho ou decisão. Os documentos ligados contêm evidências e detalhes técnicos. Não inclua aqui senhas, tokens, chaves privadas, arquivos `.env`, bancos brutos ou dados pessoais de clientes.

## Em poucas linhas

- O repositório privado `PietroTamanini/Zokyo` está no GitHub; `develop` é a branch padrão de desenvolvimento e `prod` controla o deploy no Raspberry Pi.
- O sistema é uma aplicação Flask multiempresa com MariaDB, Redis, Nginx no desenho Docker, e também tem implantação nativa por systemd no Pi. SQLite é usado somente onde apropriado para testes; produção é MariaDB.
- Os projetos de site que devem ser preservados são Zokyo, Respawn Tech, DJTech e Tamanini Dev. O site Nani foi mantido a pedido do proprietário; o Nani ERP foi retirado. Hosts antigos `djtech.zokyo.tamanini.dev.br` e `respawntech.zokyo.tamanini.dev.br` foram autorizados para remoção, preservando `djtech.tamanini.dev.br` e `respawntech.tamanini.dev.br`.
- A base legada Firebird `CPlus.FDB` da DJ-Tech foi importada parcialmente com conferência de duplicatas e integridade. A fonte foi preservada no armazenamento privado do Pi e incluída em backup cifrado verificado.
- A restauração completa dos backups reais, a homologação em assistências reais e várias integrações comerciais ainda estão pendentes. Não se deve declarar o sistema “100% homologado”.
- **Atenção às datas:** `IA.md` e alguns resumos têm registros históricos anteriores aos relatórios de novembro. O estado do host registrado é uma fotografia, não uma garantia de que continua igual. Verifique branch, release ativo, migrations, serviços e backups antes de qualquer operação.

## Como retomar após formatar

1. Entrar no GitHub com uma conta que tenha acesso ao repositório privado e clonar `develop`.
2. Abrir o repositório no Codex e ler, nesta ordem, `IA.md`, este guia, `oque_falta.md`, `docs/ESTADO_ATUAL.md` e o documento específico da próxima tarefa.
3. Conferir `git status`, branch e remoto antes de editar. Não sobrescrever alterações locais sem examiná-las.
4. Recriar o acesso ao Raspberry de forma segura. Configuração SSH, chave privada, sessão Cloudflare e credenciais locais não são armazenadas no GitHub nem neste guia.
5. Confirmar a saúde atual do Pi e do domínio pelos runbooks antes de concluir que a produção está ativa. Não fazer deploy direto de `develop`; a publicação usa `prod` e o fluxo documentado em [Branches e deploy](BRANCHES_E_DEPLOY_PRODUCAO.md).
6. Nunca restaurar/copiar banco ou arquivos privados sem confirmar origem, destino, backup e autorização. Os dados CPlus e backups não pertencem ao repositório.

Sobre o chat: use a mesma conta/workspace e procure a conversa salva, mas não dependa dela após formatar. A documentação oficial explica que chats e contexto podem ser retomados em projetos/Codex, mas sincronizar a conversa não envia os arquivos locais; não dá para confirmar por este guia se esta conversa específica estará disponível. O repositório e este documento são a continuidade durável. [Projetos e chats — ChatGPT Learn](https://learn.chatgpt.com/docs/projects).

## Produto e funcionalidades construídas

O Zokyo é uma plataforma SaaS multiempresa para assistências técnicas. A aplicação reúne atendimento, OS, técnicos, estoque, compras, financeiro, relatórios, portal, comunicação e administração global. As principais áreas já implementadas no código incluem:

- **Acesso e SaaS:** autenticação, recuperação de senha, sessões revogáveis, TOTP, primeiro acesso com troca obrigatória de senha temporária, usuários/convites, organizações, planos, limites, onboarding e administração global.
- **Clientes e equipamentos:** cadastro e busca, cadastro rápido durante abertura de OS, equipamentos vinculados e histórico.
- **Ordens de serviço:** abertura/edição/consulta, sequência por empresa com reserva atômica, kanban/bancada, prioridade, prazos, checklist, acessórios, estado físico, fotos, senha/padrão, diagnóstico, peças/serviços, orçamento, pagamentos parciais, garantia, restauração e histórico de eventos.
- **Portal e documentos:** consulta pública por token com expiração/revogação, aprovação de orçamento, assinatura eletrônica simples, comprovantes, garantias, laudos PDF privados com hash, revisão e modelos por tipo de equipamento/serviço.
- **Estoque e compras:** peças, fornecedores, lotes, custo histórico, mínimos, movimentos, baixa vinculada à OS, inventário físico, localização por corredor/prateleira/posição, histórico de preço de fornecedor, pedidos internos e sugestão de compra.
- **Financeiro e gestão:** receitas/despesas, contas a pagar/receber, pagamentos parciais, inadimplência, descontos, comissões, caixa, sangrias/suprimentos, fechamento de caixa e cálculo de margem/lucro por OS.
- **Técnicos e serviço externo:** perfis/especialidades/capacidade, atribuição manual e distribuição por especialidade/carga, agenda, coleta/entrega, múltiplos pontos e comprovantes.
- **Relatórios e satisfação:** indicadores e relatórios financeiros/operacionais, exportação, comparação entre períodos, rentabilidade de serviços, feedback de clientes e ranking de consumo de peças.
- **Notificações:** fila, tentativas/erros/retry, templates versionados, variáveis restritas, eventos idempotentes da OS, histórico na OS e fallback manual `wa.me`.
- **Ajuda e experiência:** tour guiado revisto/reexecutável nas configurações, ajuda contextual e busca operacional local para estados simples de OS.
- **Operação e conformidade técnica:** escopo multiempresa, RBAC/ABAC, trilhas de auditoria, consentimento, exportação/anonimização, retenção configurável, health/readiness, métricas e runbooks.

O inventário detalhado por funcionalidade e a indicação de homologação estão em [Checklist geral](CHECKLIST_FUNCIONALIDADES.md). “Implementado” descreve código/testes conhecidos, não necessariamente validação com clientes, hardware ou provedores reais.

## Histórico do trabalho e decisões relevantes

Esta é uma síntese de alto nível. Os relatórios vinculados registram resultados, datas, limites e evidências de cada rodada.

### Produto, interface e fluxos

- Foram trabalhados o atendimento e a abertura rápida de OS, com busca/cadastro de cliente e peças, sugestões de defeito, checklist dinâmico e medição interna do tempo de abertura.
- A interface recebeu rodadas de correção de CSS, contraste, tokens visuais, responsividade, tabelas, menus, estados vazios, formulários e acessibilidade. O tour pode ser revisto nas configurações.
- Foram adicionados indicadores de dashboard do proprietário, ajuda contextual, pesquisa operacional, atalhos/ações de OS, perfis e atribuição de técnicos, rentabilidade de serviços, histórico de preços, compras e localização de estoque.
- Foram documentados manutenção preventiva, equipamentos por cliente, modelos de laudo e confirmação de coleta. Consulte os relatórios de cobertura em `docs/` e atualize a evidência antes de reexecutar.
- Alterações visuais e testes de navegador citados em relatórios ocorreram em datas específicas; não implicam inspeção visual atual de todas as páginas autenticadas, temas e dispositivos.

### Segurança, arquitetura e qualidade

- Isolamento por `organization_id` foi reforçado em consultas ORM e SQL manual, APIs e páginas, com auditorias de escopo e testes de acesso cruzado.
- Foi corrigida uma condição concorrente do rate limit MariaDB usando atualização atômica e retry limitado. A numeração de OS também foi tornada atômica por empresa na migration `20261117_0067`.
- Auditoria de mutações foi ampliada para OS, estoque, financeiro, privacidade, billing, autenticação e portal, evitando dados livres/sensíveis nos eventos gerais.
- Foram adicionados/ajustados CI, testes Python/Node/Playwright, cobertura, verificação de migrations, MariaDB limpo, carga, secret scan, análise de dependências e imagem. Relatórios históricos registram marcos de 1.721/1.732 testes e 100% de cobertura em commits de novembro; esses números são **históricos**, não uma execução da suíte no estado atual.
- MariaDB é o banco de produção. SQLite pode existir nos testes isolados, mas não é alternativa para a base operacional. Migrations Alembic são a única evolução válida de schema; não usar `db.create_all()` em produção.
- A assinatura existente é eletrônica simples, não ICP-Brasil. WhatsApp automático deve usar a Cloud API oficial da Meta; o fallback manual continua disponível.

### Hospedagem, repositório e sites

- O repositório é privado. A branch `develop` recebe desenvolvimento; `prod` é a única fonte do atualizador do Pi. O timer busca apenas `prod`, aplica migration e valida readiness conforme o runbook. O rollback de aplicação não reverte schema automaticamente.
- O código em desenvolvimento não é publicado automaticamente por commit em `develop`. Promoção deve seguir CI/PR para `prod`; não faça push direto nem force-push em `prod`.
- O Raspberry foi configurado com deploy nativo por systemd, releases separados, diretórios persistentes e validação de health/readiness. Há também configuração Docker local/de produção documentada; não confundir esses dois modos.
- Projetos/domínios trabalhados incluem Zokyo (`zokyo.tamanini.dev.br`), DJTech (`djtech.tamanini.dev.br`), Respawn Tech (`respawntech.tamanini.dev.br` e `respawn.tec.br`) e Tamanini Dev. Sites antigos `djtech.zokyo.tamanini.dev.br` e `respawntech.zokyo.tamanini.dev.br` foram marcados para apagar a pedido do proprietário, preservando os domínios acima. Verifique a zona DNS atual antes de mudar qualquer registro.
- A pedido do proprietário, o site `nani.tamanini.dev.br` deve permanecer; o Nani ERP foi retirado. Zokyo antigo em `os.djtechinfo.com.br` foi identificado como não autorizado para remoção. Este guia não certifica o inventário atual de containers ou DNS: confirmar no host antes de limpar qualquer recurso.
- Os endpoints e projetos externos têm configuração e credenciais próprias, não publicadas neste repositório. Não remover serviços compartilhados sem comprovar dependências.

## Dados legados da DJ-Tech — CPlus.FDB

Em 28/11/2026 foi auditado o Firebird CPlus (ODS 11.1, banco legado de 2009) e feita importação segura para o tenant DJ-Tech. O importador está em `develop` no commit `8176b44`; não presumir que esse código está em `prod`.

### Resultado final conhecido

- 165 clientes, 8 peças, 187 OS, 3 fornecedores, 13 transações e 4 compras com 4 linhas.
- 158 históricos de laudo importados; 19 históricos vazios foram ignorados.
- 11 itens de OS mapeados. Dois itens antigos catalogados como serviço não foram inventados como peças de estoque.
- Preview sem linhas inválidas; novo preview identificou duplicatas e confirmou que a importação não reaplicaria registros.
- Foram removidos os registros de teste/manual solicitados: 1 cliente, 1 peça, 1 OS, além de vínculos, notificação, lote, 2 movimentos de estoque e histórico dependente. Eventos append-only da auditoria foram preservados. A ficha manual de cliente coincidia com o CPlus `00000001`, então foi reimportada da fonte legada.
- Telefone/endereço vazios da empresa foram preenchidos a partir do registro CPlus; a origem não tinha CNPJ. Não houve OS órfã nem alteração na Respawn Tech.

### O que ficou fora e por quê

Continuam apenas no arquivo Firebird: 13 linhas de venda (`MOVENDAPROD`), 13 registros de caixa (`CAIXA`), 11 movimentos (`MOVIMENTOCAIXA`), 11 documentos de caixa, 5 comissões e um ajuste/linha de estoque (`ACERTO`/`ACERTOPRODUTO`). Os modelos atuais não permitem mapear com segurança os significados, relações, cancelamentos e efeitos de saldo. Não os converter por aproximação; preservar a fonte e projetar uma importação reversível antes de alterar contabilidade/estoque.

### Localização e proteção da fonte

- Último local verificado no Pi: `/home/tamanini/sites/Zokyo/instance/legacy-imports/djtech/CPlus.FDB`, modo `0600`.
- SHA-256 da cópia no Pi conferido contra a fonte local. Backup privado cifrado do storage criado em 28/11/2026 e validado por descriptografia, hash e manifesto; backups MariaDB antes e depois da limpeza também validaram criptografia/hash.
- ZIP/CSV normalizados e cópias temporárias de inspeção foram removidos de PC/Pi após essa verificação. O arquivo bruto, dumps, backups e dados de clientes **não** foram enviados ao GitHub.
- Chave de backup permanece somente no servidor com permissão restrita; não publicá-la nem copiá-la junto ao backup. Ainda não houve restauração completa dos artefatos reais.

Detalhes e limitações: [Relatório CPlus](MIGRACAO_DJTECH_CPLUS_2026_11_28.md). A cópia original também estava no PC na última checagem, mas não dependa dela como única fonte; verificar a situação após formatar.

## Banco, backup e estado do servidor

- Há timers locais no Pi para backup MariaDB, backup do storage persistente `instance` e verificação de frescor, com retenção local de 14 dias. Os arquivos são cifrados e verificados no host.
- Foi feito restore MariaDB com dump sintético em schema descartável; **não** foi feito restore integral de banco e storage reais. Backups no mesmo Pi não protegem contra perda do Pi. Cópia manual para outro equipamento foi feita historicamente, mas não substitui destino off-site automático e cofre separado de chaves.
- O SMTP aceitou mensagens de teste, mas aceitação SMTP não prova entrega ao inbox. Recuperação de senha real e recebimento operacional de alertas ainda precisam de piloto.
- Scheduler dedicado foi instalado, porém mantido desabilitado/inativo por poder enviar e-mails/notificações e aplicar políticas de retenção; ativar só após homologar esses efeitos.
- Registros de novembro apontam MariaDB/Redis/app/Nginx/Cloudflare Tunnel ativos, `/healthz` e `/readyz` OK, firewall no Pi com SSH/HTTP limitados à LAN, SSH por senha/root desabilitados. Um conjunto adicional de updates de host, incluindo kernel, ficou pendente de janela com recuperação física; revisão do roteador/port-forward também ficou pendente.
- Essas são evidências pontuais de 18–28/11, não monitoramento vivo. A situação atual precisa ser novamente inspecionada.

Runbooks: [Backup e restore](BACKUP_RESTORE.md), [Recuperação de desastre](DISASTER_RECOVERY.md), [Go-live](GO_LIVE.md), [Deploy Raspberry Pi](DEPLOY_RASPBERRY_PI.md), [Domínios](DOMINIOS.md).

## Testes e evidências conhecidas

- Em auditorias históricas de novembro houve suíte Python/CI completa aprovada (1.721 ou 1.732 testes conforme commit), cobertura registrada em 100%, validações de migration/MariaDB, scanner de segredos e imagem. Confira o workflow correspondente e não trate contagem antiga como aprovação do HEAD atual.
- Benchmark multiempresa local: 5 empresas, 25 usuários, 12 concorrentes, 1.425 requisições e zero erros; medições e condições em [benchmark](BENCHMARK_MULTIEMPRESA_2026_11_17.md). Carga CI anterior de 200 requisições também ficou sem erros. Isso não é benchmark atual do Raspberry sob tráfego real.
- Foram registradas inspeções públicas de Chrome em várias resoluções e testes Playwright/Axe em páginas públicas (20/20 e 9/9 em rodadas históricas). Páginas autenticadas, temas completos, impressão real e testes com usuários reais ainda não estão integralmente homologados.
- A importação CPlus foi verificada por contagens, duplicatas, dependências, tenant e readiness; isso não é teste funcional de toda a plataforma.
- Relatórios de auditoria, cobertura, deploy e benchmark ficam em `docs/`. Artefatos com dumps/dados foram mantidos fora do Git, em pastas de backup locais.

## Pendências principais

Consulte [oque_falta.md](../oque_falta.md) como backlog oficial e [checklist geral](CHECKLIST_FUNCIONALIDADES.md) para estado por módulo. Em ordem prática:

1. **Recuperação:** escolher destino externo/região/retention e custódia da chave; automatizar cópia cifrada off-site; realizar restore completo de backup real em ambiente isolado incluindo banco, uploads, relatórios e login; cronometrar RPO/RTO.
2. **Confirmar operação atual:** verificar releases/branch/migration do Pi, serviço systemd, timers, logs, espaço, firewall, certificados, DNS, storage e backups; concluir updates de host somente com janela e recuperação física. Rever exposição do roteador.
3. **Homologação presencial:** fazer ciclo real de OS com atendente/técnico/proprietário, orçamento, aprovação, pagamentos, caixa, entrega e garantia; medir abertura em menos de 1 minuto; testar impressão/PDF, inventário e mobilidade sem alterar dados de clientes sem consentimento.
4. **CPlus residual:** mapear vendas, caixa, comissões e ajuste de estoque; definir reversibilidade e reconciliar saldos antes de importar.
5. **Integrações comerciais:** Meta WhatsApp oficial, revisão/aprovação de templates, cobrança recorrente/gateway, política fiscal/NF-e/NFC-e/NFS-e ou parceiro, e confirmação real de entrega SMTP/alertas.
6. **Go-live/legal/comercial:** termos e privacidade, retenção/região, validade jurídica da assinatura simples, responsável LGPD, preço/licença/impostos/SLA/suporte e materiais comerciais; decisões não devem ser inventadas pelo código.
7. **UX e produto:** terminar testes de usabilidade, revisão integral de telas autenticadas/dark mode/mobile, indicadores e relatórios com dados reais controlados, busca semântica além dos estados de OS, assistência de orçamento/laudo com revisão humana e lembretes recorrentes conforme regras aprovadas.
8. **Produção:** confirmar que o código desejado foi promovido por CI/PR a `prod` e que o deploy foi observado. Não há prova neste guia de que as mudanças em `develop` feitas após o release de 20/11 estejam em produção.

O checklist tem outros itens de roadmap (app nativo/offline, GPS, roteirização, previsão e recursos avançados). Não iniciar módulos complexos antes de completar as validações de operação e recuperação prioritárias.

## Mapa de documentos

| Precisa entender… | Leia |
| --- | --- |
| Regras que a IA/agente deve respeitar e comandos do projeto | [`IA.md`](../IA.md) |
| Pendências ordenadas e plano de execução | [`oque_falta.md`](../oque_falta.md) |
| Estado técnico verificado e limites dos testes | [`ESTADO_ATUAL.md`](ESTADO_ATUAL.md) |
| Funcionalidades implementadas vs homologação pendente | [`CHECKLIST_FUNCIONALIDADES.md`](CHECKLIST_FUNCIONALIDADES.md) |
| Branches, CI, promoção e atualização do Pi | [`BRANCHES_E_DEPLOY_PRODUCAO.md`](BRANCHES_E_DEPLOY_PRODUCAO.md) |
| Dados e limites da importação DJ-Tech | [`MIGRACAO_DJTECH_CPLUS_2026_11_28.md`](MIGRACAO_DJTECH_CPLUS_2026_11_28.md) |
| Backup, chaves e restauração | [`BACKUP_RESTORE.md`](BACKUP_RESTORE.md), [`DISASTER_RECOVERY.md`](DISASTER_RECOVERY.md), [`KEY_MANAGEMENT.md`](KEY_MANAGEMENT.md) |
| Liberação e validação externa | [`GO_LIVE.md`](GO_LIVE.md), [`HOMOLOGACAO_EVIDENCIAS.md`](HOMOLOGACAO_EVIDENCIAS.md), [`DECISOES_EXTERNAS.md`](DECISOES_EXTERNAS.md) |
| Arquitetura, segurança, permissões, API e rotas | [`ARQUITETURA.md`](ARQUITETURA.md), [`SEGURANCA.md`](SEGURANCA.md), [`PERMISSOES.md`](PERMISSOES.md), [`API.md`](API.md), [`ROTAS.md`](ROTAS.md) |
| Domínios, suporte e operação | [`DOMINIOS.md`](DOMINIOS.md), [`SUPORTE_OPERACAO.md`](SUPORTE_OPERACAO.md), [`OBSERVABILIDADE.md`](OBSERVABILIDADE.md) |

`IA.md` contém histórico acumulado e tem trechos datados; relatórios de estado com data mais nova devem prevalecer. `CHANGELOG.md` registra mudanças versionadas. O backlog e os relatórios de homologação devem ser atualizados quando uma pendência for realmente concluída.

## Limites e cuidado operacional

- Nunca declarar “tudo funcionando” com base apenas em healthcheck ou página abrindo. Registrar ações executadas, resultado, ambiente, data e limitações.
- Usar dados sintéticos em testes; não modificar clientes/OS reais para montar demonstração.
- Não executar exclusões de projetos, volumes, tenants, registros, DNS ou backups sem inventário de dependências e autorização explícita.
- Não aplicar migrations/deploy/restore no Pi sem backup válido, revisão do diff e plano de retorno. Aplicação pode reverter por symlink; banco não volta automaticamente.
- Não adicionar arquivos `instance`, arquivos Firebird/SQL/CSV, backups, credenciais ou screenshots com PII ao GitHub, mesmo sendo privado.
- Não ativar o scheduler ou notificações em produção sem validar templates, destinatários, cadência, cancelamento e retenção.
- Ao alterar schema, criar migration Alembic; ao mudar uma regra de segurança/tenant, cobrir HTML, API e SQL manual conforme aplicável.

## Registro específico desta atualização

Este guia foi ampliado em 28/11/2026 a partir de `IA.md`, `oque_falta.md`, dos relatórios em `docs/` e do estado Git verificado. Foi escrito como síntese com referências, não como nova auditoria do host nem como repetição de testes. A branch/release de produção, services e backup devem ser conferidos novamente ao retomar.
