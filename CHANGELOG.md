# Changelog

## Unreleased

- A importação de compras CPlus usa o identificador de origem para detectar duplicatas mesmo quando a observação histórica muda.
- A importação de vendas CPlus reconhece vendas já importadas pelo identificador de origem, mesmo quando o valor recebido muda.
- Contas CPlus a pagar e a receber usam o tipo e o identificador de origem para evitar duplicação em reimportações.
- A prévia CPlus lista compras e vendas inválidas sem interromper a análise dos demais registros.
- O importador decodifica laudos binários usando a codificação Windows-1252 quando a origem Firebird informa `WIN1252`.

- A busca global aceita os prefixos `cliente:`, `peça:` e `financeiro:` para restringir os resultados ao módulo permitido.
- A busca global reconhece `peças com estoque baixo` e `contas a receber vencidas` e aplica os filtros operacionais correspondentes.
- A consulta `clientes na cidade de ...` filtra pelo campo de cidade no cadastro de clientes.

- A busca global exibe o número de OS da empresa nos resultados por texto e por frase e encontra OS legadas pelo código exibido.

- A checagem de prontidão aceita fallback manual de WhatsApp quando `WHATSAPP_ALLOW_MANUAL_ONLY=true` e não há credenciais Meta parciais.
- Sem uma configuração Meta válida, o worker gera o link manual mesmo quando há um mapeamento antigo de templates inválido.

- `audit-verify --anchor-dir DIRETÓRIO --publish-anchor` grava a âncora após validar a cadeia de auditoria, sem alterar o banco e sem exigir o scheduler.
- O alerta de backup sinaliza falha quando o SMTP recusa parte dos destinatários, sem registrar seus endereços na mensagem de erro.
- A cópia externa usa filtros ordenados no rclone para selecionar arquivos cifrados, metadados e âncoras de auditoria.
- Validação local do backend em Docker com Python 3.13: 1.754 testes e 13 subtestes aprovados; três avisos.
- Validação posterior em Docker com Python 3.11: 1.774 testes e 13 subtestes aprovados; cobertura global de 99,61%. O importador de bancos externos concentrou as lacunas restantes.
- Validação após fechar as lacunas do importador em Python 3.11: 1.782 testes, 13 subtestes e 100% de cobertura de linhas e ramificações, no projeto e no recorte de modelos e serviços.
- Ensaio local de Gunicorn com MariaDB 11 descartável: 200 requisições por endpoint, 20 concorrentes, zero erros e p95 de 150,8 ms em `/healthz` e 43,8 ms em `/readyz`.

- Corrigida a raiz dos subdomínios de tenant sem bundle público publicado (modo builder, upload sem versão ou site desabilitado): usuários anônimos são encaminhados ao login e usuários autenticados da mesma empresa chegam à dashboard. Teste com sessões independentes confirma bloqueio ao tentar abrir a raiz de outro tenant.
- Reservado `zokyo`, `www` e `pietro` para impedir que subdomínios de clientes colidam com a aplicação/plataforma e sites existentes.
- Carga MariaDB multiempresa com 5 empresas/25 usuários encontrou e corrigiu colisões de número de OS e deadlocks causados por ordem inconsistente de locks; migration `20261117_0067` aplicada localmente após dump restrito. Repetição: 1.425 requisições, 12 concorrentes, zero erros e isolamento cruzado aprovado. Suíte: 1.651 testes/10 subtestes, 100% de 19.160 linhas e 4.928 branches; sintaxe/testes JS também aprovados. [Medições e limites](docs/BENCHMARK_MULTIEMPRESA_2026_11_17.md).
- Auditoria complementar de SQL textual: os vínculos de estoque entre OS e peças mantêm escopo explícito por empresa; cenário com associação cruzada foi recusado com 404 sem alterar saldo/vínculo. Exceções globais documentadas. Suíte integral: 1.647 testes, 10 subtestes e cobertura 100% (19.114 linhas/4.912 branches). Sem mudança de app, imagem ou schema nesta rodada. [Escopo e limites](docs/ESCOPO_TENANT_CENTRAL.md).
- Segurança multiempresa: todos os modelos ORM mapeados com `organization_id` agora estão no filtro central. Incluído teste estrutural para detectar modelos não registrados; rotas de serviços/desconto da OS também restringem a consulta à empresa. Sem alteração de schema.
- Aceitação da auditoria: 1.646 testes integrais, 10 subtestes, 3 avisos; cobertura 100% em 224 arquivos (19.114 linhas, 4.912 branches). Imagem local atualizada e saudável; schema em `20261116_0066`. [Detalhes e limites](docs/ESCOPO_TENANT_CENTRAL.md).
- Serviços de OS agora são itens estruturados com snapshot, quantidade, preço e vínculo opcional tenant-scoped ao catálogo. Novo ranking em `/relatorios/rentabilidade-servicos` estima lucro/margem por rateio de custos diretos. Migration `20261116_0066` aplicada localmente com backup e restore ensaiado; exportação LGPD inclui os itens. Serviços legados não são inferidos e o rateio financeiro ainda requer homologação.
- Aceitação: 1.645 testes integrais, 10 subtestes, 3 avisos; 100% em 224 arquivos (19.112 linhas, 4.912 branches). MariaDB 11, backup restaurado com hashes preservados, `db check`, Ruff, Bandit, compilação e healthchecks aprovados. [Regras e evidências](docs/RENTABILIDADE_SERVICOS.md).
- Técnicos agora podem ter até 20 especialidades e capacidade de OS abertas. A agenda permite atribuição manual ou distribuição automática por especialidade, menor carga e limite, com isolamento e auditoria; migration `20261116_0065` aplicada localmente.
- Aceitação final deste lote: 1.636 testes integrais, 10 subtestes e 3 avisos; 19.027 linhas e 4.898 branches em 221 arquivos, 100%. Restore MariaDB descartável, preservação de hashes, Ruff, Bandit `-ll`, compilação, `db check` e healthchecks aprovados. Homologação real permanece pendente. [Procedimento](docs/MIGRACAO_LOCAL_2026_11_16_0065.md).
- Compras internas: solicitação de reposição por peça/fornecedor, decisão administrativa e recebimento integral aprovado, com lote, custo médio, estoque e movimentação vinculados. Uma compra não é enviada nem paga pelo sistema; pedidos com vários itens, recebimento parcial e cotações seguem pendentes. Migration `20261116_0064` aplicada localmente após backup e ensaio restaurado.
- Aceitação do fluxo de compras: 1.601 testes Python na suíte integral, 19 focados após fechar três ramos de rota, 10 subtestes, 3 avisos; 18.814 linhas e 4.820 branches a 100% combinados. MariaDB 11, preservação de hashes e metadata sem divergências aprovados.
- Relatório local de preços por fornecedor apresenta a última entrada registrada para cada peça/fornecedor, com busca, paginação e isolamento por empresa. O relatório identifica os dados como históricos; não substitui fluxo de cotação.
- Aceitação após o relatório: 1.581 testes Python, 10 subtestes, 3 avisos e 100% de linhas/branches em 215 arquivos (18.609 linhas, 4.790 branches). MariaDB 11 descartável, isolamento e metadata sem diff aprovados.
- Migration `20261116_0063` aplicada ao banco Compose local depois de backup e ensaio em restauração MariaDB; 55 tabelas/36 linhas antigas preservadas por comparação SHA-256. Imagem local mais recente reconstruída e saudável, schema sem divergência. Não houve publicação remota.
- Aceitação final Python: 1.581 testes, 10 subtestes e 100% de linhas/branches em 215 arquivos (18.609 linhas, 4.790 branches). MariaDB descartável, runtime local, Ruff, Bandit e compilação aprovados.
- Avaliação de satisfação por link público de uso único após entrega: notas de serviço/comunicação e recomendação viram apenas totais mensais por empresa. Sem comentários ou pontuações ligadas à OS; médias ficam ocultas abaixo de cinco respostas. Migration `20261116_0063`.

- Confirmações de coleta por evento/canal na mesma transação do agendamento/cancelamento/conclusão, sem envio externo na requisição. Bloqueio de linha evita OS/eventos duplicados por operadores concorrentes; agendamentos obsoletos ficam substituídos e não podem ser reenviados. Templates por empresa/versão e ativação booleana no POST administrativo. Essa etapa não exigiu migration; o schema avançou posteriormente para `20261116_0063` na avaliação de satisfação.

- Aceitação local das confirmações de coleta concluída: 1.559 testes, 10 subtestes e cobertura Python de linhas/branches em 100% (211 arquivos). Imagem local ativada e saudável; scheduler e envios externos continuam desligados. [Contrato e evidências](docs/CONFIRMACOES_COLETA.md).

- Banco e painel Compose locais atualizados em 2026-11-15: migration0062 com backup e integridade conferida, imagem reconstruída/validada e ativada. Evidências finais persistentes; 1551 testes e cobertura Python100%. [Procedimento](docs/MIGRACAO_LOCAL_2026_11_15.md).

- Endereço principal de peças por corredor, prateleira e posição, com formulários, filtros combinados em tela/API, paginação e exportação CSV. Localização livre preservada. Migration `20261114_0062` adiciona campos opcionais/índice e protege downgrade com dados. Corrigido evento de auditoria de edição que era emitido na criação da peça.

- Relatórios gerenciais corrigem lucro projetado para descontar custo histórico de peças, mão de obra e comissões pagas, excluindo OS canceladas/excluídas. Tela, Excel e PDF discriminam os componentes e a margem. Tempo médio considera somente entregues com datas efetivas válidas e informa a amostra. Consultas explicitam a empresa.
- Banco Compose local atualizado com autorização de `0058` até `0061`, após backup e ensaio de restauração isolado; conferência dos registros anteriores e metadata aprovadas. Imagens em uso preservadas. [Evidências operacionais](docs/MIGRACAO_LOCAL_2026_11_14.md).

- Modelos de laudo com categorias de equipamento/serviço, seleção automática por especificidade e fotos obrigatórias por perfil. Editor mostra pendências reais; finalização recusa mudança incompatível de equipamento e preserva classificação no snapshot. Listas vazias legadas mantêm cinco fotos padrão. Migration `20261114_0061` obrigatória antes de atualizar banco existente.

- Área web do cliente com histórico, cobranças, resumo público em PDF e solicitação de atendimento. Autenticação por chave própria `client`, sessão de 30 minutos, revalidação/revogação e separação do painel de funcionários. **Mudança de compatibilidade:** a API de histórico `/api/v1/client/*` também exige finalidade `client`; integrações que usavam `tracking`/`budget` precisam de nova chave. Links de acompanhamento e aprovação continuam funcionando por OS.
- Web/API passam a compartilhar criação de solicitações numeradas, limites do plano e auditoria sem conteúdo livre. Páginas/API privadas recebem no-store, no-referrer e noindex inclusive em erros; o middleware preserva políticas de referrer mais restritivas e o service worker bloqueia cliente/portal explicitamente. Sintaxe do service worker incluída no `npm test`.

- Cadastro independente de equipamentos por cliente, com busca, histórico de OS, edição/desativação e vínculo explícito de ordens antigas. Novas OS no formulário/API e retornos em garantia preservam a identidade do equipamento sem reescrever snapshots de entradas anteriores. Migration `20261114_0060` necessária antes de atualizar um banco existente; downgrade recusa perda de cadastros.
- Manutenção preventiva única/recorrente por equipamento, com lembretes locais no painel, conclusão auditada e atualização condicional. Corrigida a sincronização ORM da última manutenção em equipamentos recém-criados na mesma transação. Exportação do titular inclui cadastro/programação e ID do equipamento nas OS.
- Dashboard passa a exibir validade de lotes com saldo e ranking de peças por unidades consumidas, incluindo ordens entregues/arquivadas do período. Produtividade ganha filtro e tempo médio por técnico com datas efetivas; canceladas/arquivadas não entram como trabalho aberto/atrasado e recebimentos respeitam permissão financeira.
- Relatórios ganham comparação com período anterior em tela, Excel e PDF. O reset demonstrativo respeita a nova FK de equipamento e preserva cadastros de outras empresas. Nenhum envio externo foi ativado.

- Dashboard ganha visão executiva com lucro/margem projetados de OS por período, inadimplência atual, peças críticas e OS abertas sem atualização há sete dias. Custos históricos, mão de obra e comissões pagas integram a projeção. Resumo, alertas e valores financeiros do dashboard passam a respeitar a permissão efetiva `financeiro.view`, inclusive concessões/revogações específicas.
- Corrigidos o filtro Hoje do dashboard, que incluía parte do dia seguinte, e o total A pagar, antes omitido no serviço e apresentado como zero. Checklist geral das 13 áreas reconciliado com as implementações e lacunas existentes.
- Validação JavaScript e indicador de senha passam a ter 13 testes, com 100% de linhas, branches e funções nos dois módulos. O `npm test` exige execução de todas as funções/ranges V8 desses módulos sem novas dependências. A cobertura dos demais módulos JavaScript continua pendente.

- Validação JavaScript de formulários passa a incluir campos com apenas o atributo `required`, inclusive no feedback ao sair do campo. Nove testes comportamentais de validadores são executados pelo `npm test`, além da checagem de sintaxe.

- Concluída a meta de cobertura Python: 1430 testes aprovados, 100% de linhas e branches em 200 arquivos, sem novas exclusões. CI limpa medições anteriores e exige 100% geral e no domínio. Evidências em `docs/FECHAMENTO_COBERTURA_2026_11_13.md`.

- Garantias deixam de entregar OS com saldo em aberto ou contornar a confirmação de prejuízo; a operação recusa a alteração sem criar recebimento implícito. APIs de serviços/desconto recusam valores não finitos, e o contador de tempo de abertura trata Infinity sem erro interno.
- Restore passa a recusar pipe interrompido mesmo com saída zero do cliente. Corrigidos downgrade SQLite da migration `0003`, reconhecimento de tabelas existentes em `0036` e comparação de endereço cifrado na detecção de clientes duplicados. Migrations usam a API atual de engine e configuração atual de caminhos do Alembic.

- Importação genérica reconhece `contas_pagar` como despesa quando a coluna de tipo está ausente/vazia; tipos explícitos reconhecidos têm precedência sobre o nome da tabela. Tipos financeiros desconhecidos passam a exigir revisão, impedindo sua conversão silenciosa em receita. Testes cobrem prévia sem gravação, confirmação, repetição sem duplicação e preservação da outra empresa.

- API do portal deixa de expor despesas internas no resumo financeiro e oculta receitas de OS excluídas em resumo, listas e consultas por ID de compras/cobranças. Testes verificam preservação de dados e isolamento entre clientes/empresas, inclusive vínculos inconsistentes, tokens expirados e revogados.

- Ampliada a verificação do callback WhatsApp para configuração ausente, payload excessivo e eventos malformados assinados, com preservação do estado e da auditoria. Corrigidas fixtures/expectativas antigas dos lotes de cobertura sem alterar permissões ou comportamento do produto.

- Administração preserva a senha exata informada e exige plano existente/ativo; reset global de usuário de assistência registra evento sem credencial e revoga sessões. PDF usa a empresa da OS e fecha a resposta do logo remoto em todos os caminhos, sem registrar detalhes sensíveis de URL em falhas. Evidências em `docs/ADMIN_PDF_COBERTURA_2026_11_08.md`.

- Importação externa deixa de duplicar despesas como receitas, preserva datas ISO/garantia zero e exige confirmação booleana. Adicionadas validação de campos, limites explícitos de fontes, rejeição de números inválidos, bind decimal de itens e interrupção em erro de leitura. Logs privados usam arquivos exclusivos, sem sobrescrever resultados no mesmo segundo. Evidências em `docs/IMPORTACAO_COBERTURA_2026_11_08.md`.

- Endurecidos transportes Asaas contra JSON malformado, redirecionamentos e timeout inválido; login e segundo fator recusam organizações inativas. Corrigidos validação/canonicalização de domínio, limites de incidentes de privacidade, destino do primeiro acesso global e diagnóstico de template WhatsApp nulo. Removido login privado obsoleto sem referências; formulários de privacidade usam a API atual de leitura por ID. Evidências em `docs/SEGURANCA_COBERTURA_2026_11_08.md`.

- Corrigidos fluxo e rascunho cifrado do onboarding (migration `0059`), acesso global ao site por empresa e reset demonstrativo com chaves estrangeiras. Teste operacional de laudos usa empresa descartável e preserva contadores existentes. Removidas as exclusões defensivas de cobertura, agora exercitadas por testes. Detalhes em `docs/CONTINUACAO_COBERTURA_2026_11_08.md`.

- Retomada de cobertura com branches e subprocessos, incluindo scripts e migrations; removida a exclusão do importador no recorte do CI. Corrigidos períodos e isolamento financeiro, SQL SQLite, escopo de importação, fechamento de XLSX, falhas do proxy DJ Tech, respostas inválidas de assinaturas Asaas e sessão/proteção de produção do benchmark. Evidências e lacunas completas em `docs/PROGRESSO_COBERTURA_100.md`.

- Corrigidos bloqueios do super admin em 2FA/sessões próprias e edição de planos; adicionada gestão de permissões por empresa e isolamento explícito da API de templates. Eventos globais deixam de ser atribuídos à empresa 1.
- Corrigidos assets anônimos de sites ZIP, respostas 404/405 do fallback, extração de raiz ambígua, validação de caminhos e limpeza após ZIP inválido.
- Valores não finitos e fora do limite passam a ser rejeitados; migration `0058` alinha a precisão de hospedagem/margem aos limites aceitos pelo produto. Dados demonstrativos são bloqueados em produção.
- Corrigidos overflow de tabelas, contraste e violações CSP em progresso, retenção, consulta e operação global; contratos e dependências de CI/release atualizados. Varredura registrada em `docs/VARREDURA_2026_11_08.md`.

- Integração WhatsApp ganha templates oficiais por evento, callback com assinatura Meta para entrega/leitura/falha, diagnóstico de credencial e teste no painel global. O Compose repassa credenciais de envio também ao scheduler; a fila usa tomada atômica para evitar disputa entre consumidores e exige conferência após timeout sem confirmação.
- Histórico da OS e fila por assistência distinguem aceitação pela Meta de entrega ao telefone; o botão da OS passa pela fila persistente, respeita o status atual e preserva a tentativa.
- Checkout Asaas valida forma de pagamento, período de teste e preço antes de consultar/criar cliente externo.

- Retenção de tokens de recuperação e portal passa a contar o prazo desde expiração ou uso/revogação, preservando tokens válidos e encerrados recentemente; contagem e limpeza mantêm isolamento por empresa.
- Corrigida a permissão global para salvar a política de retenção de sessões da plataforma; usuários das assistências continuam impedidos de alterá-la.

- Configuracoes do site agora aceitam publicacao de ZIP estatico por empresa, com `index.html`, CSS, JavaScript e assets servidos no dominio do tenant.
- A tela de site foi simplificada para operar somente como publicacao de arquivos; a landing padrao nao e mais exibida quando a empresa ainda nao enviou um ZIP.
- O super admin ganhou publicacao/despublicacao de sites por empresa e auditoria global filtravel por empresa, com eventos de dominio, visibilidade e upload sem registrar conteudo do site ou dados pessoais desnecessarios.
- Adicionada central operacional do super admin em `/platform/operations`, com gargalos de fila, alertas abertos, heartbeats de jobs, eventos das ultimas 24 horas e estado de publicacao dos sites.
- Planos agora permitem configurar percentual de hospedagem opcional; o super admin escolhe por empresa se o site será hospedado no Zokyo e o checkout calcula o valor mensal ajustado.
- Planos agora permitem editar todos os campos disponíveis: código, nome, preço, ciclo de cobrança, percentual de hospedagem, limites e disponibilidade. O ciclo pode ser mensal, trimestral, semestral ou anual.
- Criadas páginas profissionais e independentes, sem sidebar, para os erros HTTP 400, 401, 403, 404, 405, 408, 500, 502, 503 e 504, com handlers globais para timeout e gateway.
- A tela global de nova empresa foi refinada para uma composição única, mais limpa e com largura controlada; o resumo lateral foi removido por excesso visual.
- Corrigida a sidebar do super admin: Operação e gargalos e Auditoria global agora preservam o workspace correto e exibem o estado ativo da rota.
- Corrigido o fallback da navegação global que marcava Visão geral como ativa nas páginas de Auditoria global e Operação e gargalos.
- O super admin agora pode abrir as configurações de uma empresa pelo detalhe em `/platform/companies/<id>/settings`, com edição de dados gerais, opções de OS e alertas. Usuários da assistência não acessam mais essa área nem os aliases antigos de configuração.
- A criação de administradores pelo super admin, a criação de empresas e o cadastro de funcionários agora enviam as credenciais iniciais para o e-mail informado. Quando a senha fica vazia, ela é gerada automaticamente; senhas nunca aparecem na auditoria. A redefinição de senha de administrador também passou a enviar o acesso por e-mail.
- Permissões, dados da empresa, site, mensagens administrativas, auditoria, privacidade e importação agora ficam ocultos e bloqueados para usuários de assistência; essas áreas são controladas pelo super admin.

- Login global separado em `/platform/login`; `/login` agora aceita somente usuários de empresas.
- Adicionados aliases do painel em `/platform/dashboard`, `/platform/companies`, `/platform/subscriptions` e `/platform/audit`.
- Criação de empresas aceita domínio próprio opcional, mantendo o subdomínio gerenciado pelo Zokyo como fallback.
- `.env.example` e a documentação de DNS usam `zokyo.com.br` como exemplo de domínio base.

### Estado verificado em 2026-11-02

- Suíte Python estabilizada com **334 testes aprovados**.
- Migration head atualizado para `20261102_0038`, com alinhamento de defaults e validação limpa do schema local.
- Adicionados configuração de domínio base, onboarding, caixa, inventário físico e landing pública por empresa.
- Corrigidos isolamento multiempresa, resolução de domínios, dashboard, analytics, APIs públicas, autenticação e fluxo landing/dashboard.
- Documentação central atualizada em `docs/ESTADO_ATUAL.md` e `DESIGN.md`.

### Alterado

- A OS agora mostra as 20 mensagens mais recentes enviadas ao cliente, com canal, estado, destino mascarado, conteúdo e tentativas.
- O reenvio contextual a partir da OS cria uma nova entrada na fila e preserva a tentativa anterior para auditoria.
- Notificações de eventos de OS possuem vínculo explícito com a ordem por `os_id`.
- O detalhe da OS agora alerta quando o total não cobre peças, mão de obra e comissões; a entrega com prejuízo exige confirmação explícita no painel e na API.
- A confirmação de entrega com prejuízo gera auditoria resumida, sem copiar dados financeiros para o log geral.
- O Compose de desenvolvimento agora sobe Redis 7 com volume persistente e configura `REDIS_URL` no app, aproximando o ambiente local do caminho de sessao e rate limit distribuido usado em producao.
- O Compose de desenvolvimento agora define `SECRET_KEY`, `ENCRYPTION_SALT` e `BLIND_INDEX_KEY` dev-only validos, evitando falha local em `create-organization` e fluxos que geram indices cegos.
- Adicionado gerador local de variaveis de producao com segredos fortes, imprimindo apenas em stdout para armazenamento fora do Git.
- Formulario de OS ganhou sugestoes rapidas de defeito por tipo de equipamento para acelerar o atendimento de balcao.
- Formulario de OS agora exibe o checklist ativo do tipo de equipamento antes de salvar e grava o snapshot na OS criada pelo painel.
- A abertura de OS pelo painel agora mede o tempo do primeiro preenchimento ate o salvamento e registra apenas a duracao agregada no evento de criacao.
- Formulario de OS ganhou campos especificos para acessorios recebidos, estado visual e senha/padrao, salvos em bloco estruturado nas observacoes da OS.
- Formulario de OS ganhou barra compacta de abertura rapida com progresso, cronometro e atalho de salvamento.

### Corrigido

- A seleção de peças no formulário de OS agora funciona também para resultados vindos da API, não apenas para a lista embutida na página; removido bloco JavaScript morto do fluxo de busca.
- Checklists técnicos da API e do painel agora respeitam explicitamente o tenant e a versão ativa por tipo de equipamento.
- CRUD financeiro da API agora registra `EventoLog` em criação, edição e exclusão, com tenant correto e sem copiar a descrição livre da transação para a auditoria.
- Fluxos centrais da API de OS agora registram `EventoLog` em criação, edição, exclusão, vínculo/remoção de peças e reservas, sem copiar defeitos ou observações livres.
- API de estoque agora registra eventos gerais de edição, exclusão direta, ajuste e recebimento de lote, mantendo justificativas livres na trilha especializada de movimentações.
- Privacidade e relatórios salvos ganharam cobertura de auditoria geral: consentimento, exportação, anonimização, criação e exclusão de relatório agora são validados sem copiar dados pessoais, nomes livres ou destinatários.
- Planos, assinaturas, checkout/cancelamento Asaas e webhooks de billing agora possuem eventos administrativos resumidos, sem payloads, documentos, tokens ou identificadores externos sensíveis.
- Recuperação/reset de senha, aceite de convite, troca de senha pela API e regeneração de token agora têm auditoria segura em `EventoLog`, sem registrar e-mail, token ou senha.
- Portal público agora registra evento de segurança para decisão negada com token válido, sem gravar o token ou dados internos da OS.
- Corrigida a regressao do CI no benchmark, mantendo o lint estrito sem ignorar o arquivo inteiro.
- Corrigida a agregacao de ordens atrasadas que causava erro 500 no dashboard.
- A contagem de pecas pendentes do dashboard agora filtra explicitamente a organizacao no SQL manual.
- Mutacoes ORM de objetos pertencentes a outro tenant agora sao bloqueadas antes do flush.
- O contador sequencial de laudos passou a integrar o escopo central e ganhou chave estrangeira para a organizacao.
- O teste concorrente de numeracao agora provisiona seu tenant, respeitando a nova integridade referencial.
- O pool MariaDB agora usa LIFO, `READ COMMITTED` e limites configuraveis por ambiente.
- Corrigido o CI: o teste concorrente de laudos agora carrega o projeto pela raiz e o scanner Trivy usa uma versão existente fixada por SHA imutável.
- Atualizadas e fixadas as ferramentas de build da imagem para remover vulnerabilidades HIGH presentes nas cópias vendorizadas do `setuptools` da imagem base.
- Removidos `pip`, `setuptools` e `wheel` da imagem final após instalar as dependências; essas ferramentas não são necessárias em runtime e mantinham cópias vendorizadas vulneráveis.
- O job Python agora instala o lock de produção antes das ferramentas de teste e inicia Gunicorn como módulo, com verificação explícita de saúde antes do teste de carga.
- Logs e pidfile do Gunicorn agora são configuráveis no smoke de CI, evitando dependência dos diretórios persistentes existentes apenas na imagem de produção.
- Eliminada falha de concorrência do rate limit global no MariaDB, com incremento atômico e retry limitado para conflitos transitórios reconhecidos.
- Tornada determinística a auditoria E2E do modal de clientes quando a tela vazia oferece mais de um link com o mesmo texto.
- Corrigida a comparação entre vencimentos sem fuso do banco e horário UTC na inadimplência por OS, evitando erro 500 com cobrança vencida.
- O resumo financeiro agora é identificado como resumo do período e acompanha corretamente filtros semanais, anuais e personalizados.
- Comissões no lucro por OS agora consideram somente receitas pagas, sem incorporar comissão indevida de uma despesa vinculada.
- Fechado o atalho do formulário de edição que permitia entregar uma OS com saldo aberto criando uma quitação implícita; todas as rotas agora exigem pagamento previamente registrado.
- Eventos de OS do painel, API, coleta, orçamento, cobrança e garantia agora entram na fila persistente usando templates e chaves idempotentes.
- Templates disparados pelo portal público agora são resolvidos pelo tenant explícito da OS, impedindo uso de mensagem ou configuração de outra empresa.
- Mudanças de status feitas no formulário de edição agora registram histórico, notificam o cliente e preservam a devolução de estoque no cancelamento.
- Corrigida a atribuição de tenant em `EventoLog`: mutações autenticadas agora usam a organização da requisição em vez do fallback fixo para a empresa 1.

### Verificado

- 334 testes Python, compilação Python e validação JavaScript aprovados em 2026-11-02.
- Compose de desenvolvimento reconstruído e validado no MariaDB 11 após recuperação do WSL: migration `20260924_0025` aplicada, `flask db check` sem divergências, app/site saudáveis, Redis com `PONG` e endpoints `/healthz` e `/readyz` em HTTP 200.
- Auditoria visual autenticada passou em 175 cenarios e 5 viewports em 2026-09-23.
- Ambiente Docker local com MariaDB, Redis, painel e site publico saudavel em 2026-09-23.
- 223 testes Python, lint, compilacao e validacao JavaScript aprovados em 2026-09-23.
- 223 testes Python, lint, compilação e validação JavaScript aprovados em 2026-09-15.
- Indicadores de pagamento incompleto, custo de peças, custo de mão de obra, comissão, lucro e inadimplência por OS cobertos por testes dedicados.
- Auditoria autenticada das telas em compact, mobile, tablet, desktop e wide, incluindo runtime, HTTP 500, overflow e WCAG.
- Teste local com 150 requisições simultâneas sem erro após a correção de concorrência.

### Documentação

- Adicionado `IA.md` como memória técnica viva para continuidade entre agentes e desenvolvedores.
- Adicionada matriz formal de auditoria das mutações, com mecanismos atuais e lacunas priorizadas por domínio.
- Reescrita a lista de conclusão do produto para separar código, infraestrutura, homologação e decisões externas.
- Adicionados checklist de go-live e política de suporte/operação.
- Adicionado roteiro de homologacao e evidencias para fechar pendencias externas sem registrar segredos ou dados sensiveis.
- Adicionado ao `oque_falta.md` um roadmap competitivo para priorizar OS rápida, WhatsApp/portal, lucro real por OS, produto premium e SaaS comercial.

- Revisao geral removeu entrypoints, templates, assets e utilitarios sem uso comprovado.
- PDFs de OS foram consolidados em ReportLab, com escape de conteudo; `pdfkit`/wkhtmltopdf foram removidos.
- Cryptography e Pillow foram atualizados para versoes sem vulnerabilidades conhecidas; `pip-audit` passou sem achados.
- Arquivamento de clientes e fornecedores passou a preservar OS, laudos, pecas, financeiro e auditoria.
- APIs agora rejeitam chaves estrangeiras de outro tenant e perfis somente consulta nao executam mutacoes.
- Ruff foi ampliado para imports, nomes e estilo estrutural; Bandit, pip-audit e detect-secrets foram adicionados a CI.
- Bancos Firebird, uploads e logs locais deixaram de ser versionados, sem apagar os arquivos locais.
- Adicionado modulo de laudos tecnicos com rascunho, finalizacao, PDF privado, hash, fotos, revisoes e cancelamento.
- Integracao de laudos com ordens de servico.
- Adicionados healthchecks `/healthz` e `/readyz`.
- Adicionado tratamento separado de erros HTML/API.
- Adicionados Flask-Migrate/Alembic incremental e migracao inicial do modulo de laudos.
- Adicionados Dockerfile, Compose dev/prod e exemplos de ambiente.
- Adicionados testes iniciais de laudos, healthchecks, erros, uploads e configuracao de migracao.
- Adicionado CI inicial, Ruff e separacao de requirements dev/prod.
## 2026-11-06

- Importação externa ampliada para Firebird, SQLite, MySQL/MariaDB, CSV, XLSX e ZIP com CSVs, com aliases de colunas, perfis por entidade, upload temporário e prévia antes da confirmação.
- Importação movida para as configurações de cada empresa no painel do super admin, com validação do tenant de destino em todas as etapas.
