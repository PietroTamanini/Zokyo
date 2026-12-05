# Security Policy

## Reportar vulnerabilidades

Este projeto ainda nao possui canal publico formal. Enquanto isso, reporte vulnerabilidades diretamente ao mantenedor do repositorio, sem abrir issue publica com detalhes exploraveis.

Inclua:

- descricao do impacto;
- passos de reproducao;
- versao/commit afetado;
- evidencias sem expor dados reais de clientes.

## Segredos

Nunca versionar:

- `.env`;
- tokens WhatsApp;
- chaves de API;
- dumps de banco;
- backups;
- fotos/PDFs de clientes.

## Status

### Revisão de 30/11/2026

- A configuração versionada do Nginx nativo registra método, status, tamanho e duração nos logs de acesso, sem copiar caminhos, parâmetros ou Referer. A configuração foi validada em Nginx isolado e aguarda aplicação no Raspberry Pi.
- Antes de enviar ou reenviar notificações de coleta, a fila confere o contato atual do cliente e prioriza o telefone cadastrado na própria coleta.
- O agendador bloqueia cada relatório vencido antes de processá-lo e grava o próximo horário junto com a nova notificação. Em três rodadas de quatro execuções simultâneas no MariaDB isolado, cada relatório gerou uma única notificação e avançou uma vez. Uma repetição que encontra o e-mail na fila não contabiliza outro envio.
- Relatórios agendados limitam as ordens e os lançamentos ao período escolhido no filtro salvo e incluem esse período no e-mail.
- A fila revalida o agendamento, o destinatário e as permissões do responsável antes de enviar um relatório. Mensagens sem autorização ficam substituídas na fila e não são entregues.
- Relatórios agendados exigem permissão de exportação. Antes de enfileirar o e-mail, o serviço confere se o responsável ainda pertence à empresa e mantém as permissões necessárias, desativando o agendamento se a autorização foi retirada.
- A decisão de orçamento é única por OS. A reemissão de um link permite consultar a decisão registrada sem reabrir a aprovação.
- A emissão de links e a decisão de orçamento bloqueiam a OS antes de alterar tokens do portal. Três rodadas de quatro emissões simultâneas no MariaDB descartável deixaram um único link ativo por rodada.
- O histórico público consulta apenas a data e o novo status de cada transição. A emissão de links públicos também rejeita OS excluídas.
- Mudanças de status pelo Kanban, pela edição da OS, pela API e pelo formulário de garantia leem a OS sob bloqueio. Em três rodadas simultâneas de Kanban e API no MariaDB descartável, o histórico encadeou as transições e preservou as duas justificativas.
- A API de anotações valida a entrada como texto, verifica o limite da coluna e bloqueia a linha da OS durante a inclusão. Em três rodadas de quatro envios simultâneos no MariaDB descartável, a OS preservou as 12 novas anotações e o texto original, sem duplicatas.
- Mudanças de status pela API aceitam justificativa textual de até 500 caracteres e a registram no histórico interno.
- Registrar a entrega pela configuração de garantia exige permissão de gestão de OS e grava a mudança de status no histórico.
- A emissão de PDF de garantia exige OS entregue, data de saída e prazo positivo. Termos históricos permanecem disponíveis e prazos antigos que excedem o calendário recebem uma indicação no PDF.
- A API e os formulários de OS, coleta e garantia validam prazos como dias inteiros não negativos dentro do limite da coluna. O cálculo de vigência suporta prazos antigos sem construir uma data de vencimento fora do intervalo suportado.
- A API de criação de OS só vincula retornos de garantia a uma OS original do mesmo cliente, com garantia vigente e sem exclusão lógica.
- A captura de assinaturas bloqueia a linha da OS até confirmar a revogação anterior e a nova assinatura. Três rodadas de envios simultâneos em MariaDB descartável terminaram com uma única assinatura ativa por OS.
- Fotos e metadados de OS excluídas deixam de aparecer no módulo Arquivos e na API de anexos. A API também recusa alterações de checklist e novos aceites do termo após a exclusão da OS.
- Fotos de laudos são decodificadas apenas como JPEG, PNG ou WebP e respeitam o limite de 8 MB antes e depois da normalização. A API rejeita a captura e o download de assinaturas de ordens de serviço excluídas.
- O upload de sites limita o tamanho do ZIP antes de abri-lo e inclui diretórios na contagem de entradas. Caminhos duplicados, nomes reservados e conflitos entre arquivo e pasta são rejeitados antes da extração.
- Os atalhos de escrita de Vendas e Cobranças exigem a permissão do módulo e a de gestão financeira. O parcelamento valida valores, comissões e todas as datas de vencimento antes de gravar a primeira parcela.
- A recuperação de senha usa a origem pública configurada ou o subdomínio canônico da assistência em produção. A página de redefinição não repassa o endereço com o token pelo cabeçalho Referer.
- Convites e links do portal também usam o subdomínio canônico da empresa associada ao convite ou à OS. O cabeçalho Host recebido não decide o destino desses links em produção.
- O aceite de convite confirma em uma atualização atômica se o token continua válido, sem uso e sem revogação. No ensaio isolado com MariaDB, apenas uma de duas leituras concorrentes pôde confirmar o uso.
- O portal confere a empresa da OS e sua exclusão lógica antes de expor a página ou o PDF. A decisão de orçamento relê o token sob bloqueio antes de gravar, inclusive para detectar revogação ou expiração.
- Exportações legadas exigem a permissão de exportar relatórios. As financeiras também exigem acesso ao Financeiro. A proteção de texto para CSV e XLSX é compartilhada entre relatórios, laudos e contabilidade. Comprovantes de venda inserem o nome da empresa como texto no PDF.
- O consumo do token exige uma atualização atômica no banco. Em um ensaio com MariaDB isolado, duas requisições leram o mesmo token antes de disputar seu uso e somente uma conseguiu alterar a senha.
- Respostas com sessão, autenticação Bearer e formulários de autenticação têm política de cache privada com `no-store`. Os PDFs de OS carregam a logo a partir dos arquivos locais ou da imagem enviada em Dados da empresa.
- As alterações estão na cópia de trabalho. A obrigatoriedade de TOTP em produção ainda depende da configuração das contas administrativas restantes.

O projeto possui CSRF, CSP com nonce, sessões revogáveis, rate limiting persistente e concorrente, upload privado, auditoria, RBAC granular, isolamento multiempresa, 2FA administrativo, recuperação de senha por token de uso único e cobertura automatizada de segurança. Em 2026-08-27, o limitador global foi validado com 150 requisições simultâneas no MariaDB local.

A entrada em produção ainda depende de HTTPS, cofre de segredos, 2FA obrigatório configurado, backup externo com restore comprovado, alertas reais, SMTP e testes no host final. Consulte [Checklist de go-live](docs/GO_LIVE.md) e [Política de suporte e operação](docs/SUPORTE_OPERACAO.md).
