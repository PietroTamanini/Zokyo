# Área web do cliente

A área em `/cliente` permite consultar histórico de serviços e cobranças, baixar um resumo seguro da OS em PDF e solicitar atendimento. É independente do painel de funcionários e não depende de provedor externo, SMTP ou WhatsApp. Esta implementação não adiciona migration; permanece necessário o schema atual até `20261114_0060`.

## Conceder acesso

Na ficha da OS, use **Gerar acesso à área do cliente**. A finalidade do token é `client`, diferente de `tracking` (uma OS) e `budget` (aprovação de um orçamento). O operador precisa das permissões já exigidas para gerar links na assistência. A tela avisa que o novo acesso abre todos os serviços e cobranças do cliente nessa assistência: envie-o somente ao próprio titular.

O link inicial abre uma confirmação, sem listar dados pessoais e sem autenticar por GET. O cliente confirma a entrada por POST com CSRF. Depois disso, o navegador usa `/cliente`, sem a chave nos URLs de histórico, solicitações ou PDFs. A página inicial também aceita a chave recebida separadamente.

O segredo bruto continua armazenado somente como hash no banco e não é copiado para a sessão. A sessão da área contém IDs e um prazo absoluto de 30 minutos, protegidos pela sessão da aplicação; quando há suporte de sessão Redis, o identificador é regenerado. Não se trata de autenticar alguém apenas por conhecer um ID: a admissão exige a chave secreta válida e a integridade da sessão.

Se o navegador tiver uma sessão de funcionário, a entrada confirmada a encerra. Uma sessão antiga/inválida de funcionário não bloqueia a autenticação pública independente, mas a área não recebe permissões do funcionário. O cliente não consegue usar a concessão para entrar no painel ou nas APIs de funcionários.

## Escopo, prazo e revogação

A cada request privado, o servidor confere finalidade, expiração/revogação, OS de origem existente e não excluída, cliente/empresa e emissor ativos, além dos IDs vinculados à sessão. Domínio resolvido para outra assistência é recusado. A sessão não se renova indefinidamente: ao vencer, o cliente precisa abrir novamente o link e confirmar a entrada.

Gerar outra chave `client` para a mesma OS revoga a anterior e invalida as sessões derivadas dela na próxima consulta. Links de outras OS, mesmo para o mesmo cliente, são concessões separadas. Sair encerra a sessão do navegador, sem revogar as chaves emitidas. Reabrir o link ainda válido permite nova admissão; ele pode permanecer no histórico do navegador ou no canal onde foi recebido. Por isso o rodapé orienta evitar aparelhos compartilhados e solicitar substituição se a chave for exposta.

**Links `tracking` e `budget` não autorizam esta área nem a API de histórico completo.** Eles continuam funcionando no portal específico da OS. Não reutilize um link de acompanhamento como credencial de conta completa.

A exclusão lógica da OS que serviu de origem também encerra esse acesso. Arquivar a OS não exclui o histórico e não invalida o link por si só. Transferência de propriedade de OS/equipamento não é oferecida por esse fluxo.

## Serviços, cobranças e documentos

As listagens paginam em 20 registros e incluem OS arquivadas, mas nunca excluídas. Toda consulta especifica assistência e cliente. IDs e paginação extrema recebem limites antes da consulta.

O cliente vê equipamento, status, datas, valor total registrado, defeito informado, solução e garantia. Observações internas, diagnóstico interno, custos, comissões, dados de técnico e payloads de gateway não entram nas páginas. Cobranças são somente receitas vinculadas às OS desse cliente e assistência; descrições financeiras livres não são exibidas na área web. Despesas, vínculos inconsistentes e OS excluídas ficam fora. O total vencido usa receitas pendentes com vencimento passado.

O PDF é o resumo público já usado no acompanhamento de uma OS, após autorização para o cliente atual. Não é recibo de quitação, nota fiscal nem laudo privado. Não são expostos uploads/fotos/assinaturas internas.

A aprovação de orçamento continua pelo link específico `budget`. A chave da área do cliente não se transforma em autorização para decidir qualquer orçamento.

## Solicitar atendimento

O formulário aceita equipamento (até 120 caracteres), defeito e informações adicionais (até 5000 cada). Cliente, assistência, usuário responsável, preço e status enviados pelo navegador não definem a identidade nem os valores da nova OS.

A solicitação cria uma OS numerada em `recepcao`, com valores iniciais zero, histórico e evento de auditoria contendo somente IDs. Esse registro não comprova recebimento físico do aparelho, aceitação de orçamento ou pagamento: a assistência precisa confirmar o atendimento e preencher as condições reais.

Web e API usam o mesmo serviço de criação, com validação de textos, emissor/cliente/empresa e limites de assinatura. Assinatura em modo de leitura ou limite de OS abertas impede novas solicitações, sem revelar ao cliente detalhes comerciais do plano. Conflito de gravação recebe resposta genérica e rollback; o fluxo usa redirecionamento após sucesso. Isso não é uma garantia de idempotência para duas submissões simultâneas independentes.

Há limite de tentativas de entrada e de POSTs de solicitação por IP pseudonimizado. O acesso ao formulário não consome o limite de POST. Não há agendamento automático de envios ou contato com provedores. A solicitação não envia mensagem de confirmação por SMTP/Meta nesta etapa.

## Mudança de compatibilidade da API

Os caminhos e formatos da API `/api/v1/client/*` foram mantidos, assim como Bearer, `X-Portal-Token` e os aliases JSON suportados. **A credencial precisa agora ter finalidade `client`**, com cliente/empresa/emissor ativos. Integrações que usavam `tracking` ou `budget` devem receber uma nova chave pelo botão da área do cliente; não há conversão automática que amplie os links antigos.

- Autenticação inválida/incompatível: HTTP 401, sem dados pessoais.
- Solicitação inválida ou indisponível por regra de acesso/plano: HTTP 400, sem detalhes privados.
- Conflito de gravação: HTTP 409, sem SQL no corpo.
- Perda do responsável entre autenticação e gravação: resposta genérica de indisponibilidade, sem criar OS.

As páginas e a API recebem `Cache-Control: no-store, private`, `Referrer-Policy: no-referrer` e `X-Robots-Tag` de não indexação, inclusive em erros. O middleware global passou a preservar a política de referrer mais restritiva emitida pelas rotas existentes. O service worker também bloqueia explicitamente os caminhos de cliente/portal; ele não passa a armazenar dados privados offline.

## Rotas e validação

| Método e caminho | Uso |
| --- | --- |
| `GET /cliente` | Entrada ou histórico autenticado |
| `GET /cliente/acesso/<chave>` | Confirmação de acesso próprio, sem abrir sessão por GET |
| `POST /cliente/entrar` | Trocar chave válida por sessão curta |
| `POST /cliente/sair` | Encerrar sessão do navegador |
| `GET /cliente/os/<id>` | Informações públicas de um serviço do cliente |
| `GET /cliente/cobrancas` | Cobranças do cliente |
| `GET /cliente/os/<id>/comprovante` | Resumo público da OS em PDF |
| `GET/POST /cliente/solicitar` | Solicitar novo atendimento |

Regressões em `tests/test_web_client_portal.py`, testes de portal/API e a varredura geral de acesso a páginas. O novo caminho `/cliente` é uma página pública de entrada; a varredura continua exigindo bloqueio/redirect para os demais caminhos privados sem concessão. As fixtures de integração da API passaram a emitir chaves `client`, e há testes explícitos recusando links antigos nas mesmas APIs.

Aceitação real de MariaDB em `tests/mariadb_client_portal_acceptance.py`, exclusivamente no banco descartável `zokyo_validation` do host `db`. O teste não é apropriado para ambientes em uso. Os resultados finais de cobertura e seus limites ficam no início de [IA.md](../IA.md). Usabilidade com clientes reais, navegação em dispositivos reais e operação comercial continuam pendentes.

## Aceitação de 2026-11-14

Execução completa limpa: **1536 testes aprovados, 10 subtestes, 3 avisos conhecidos, 439,03 s; 100% de linhas (18291/18291) e branches (4692/4692) em 207 arquivos**. Modelos/serviços: 5135 linhas/1304 branches, 100%. [Inventário persistente](INVENTARIO_PORTAL_COBERTURA_2026_11_14.md). Nenhuma exclusão nova. Ruff, compilação Python, 121 templates Jinja, Bandit HIGH, sintaxe dos 18 arquivos JS/configuração/service worker e a trava V8 dos 13 testes dos validadores passaram. JavaScript global e navegador real continuam pendentes.

Dados exclusivos `/tmp/zokyo-client-scope-accepted-20261114`, JSON/relatório com sufixos `-coverage.json`/`-coverage.txt`, pytest `-tests.log`. Não combinar com `client-web-focus`, `client-web-focus2` ou `client-area-accepted`: são rodadas anteriores à correção de escopo da API e à classificação da nova página pública de entrada.

MariaDB 11 real em projeto Compose separado com tmpfs: upgrade limpo até `0060`, schema sem diff, admissão explícita, sessão sem chave bruta, histórico/cobranças/PDF, negativas cross-tenant, solicitação numerada e revogação passaram. A API aceitou somente finalidade `client` e recusou `tracking`/`budget`. O teste reproduzível é `tests/mariadb_client_portal_acceptance.py`; Compose `/tmp/zokyo-client-portal-validation-20261114.yml`; log `/tmp/zokyo-client-portal-mariadb-20261114.log`. O banco, o container e a rede temporários foram removidos. Nenhum banco operacional ou aplicação em uso foi alterado, nenhum envio/scheduler foi ativado. Isso não é a suíte inteira em MariaDB, teste de concorrência, Redis real de sessões, CI remoto nem homologação comercial.
