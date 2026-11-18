# Confirmações de coleta na fila

Agendar, cancelar e concluir uma coleta agora preparam confirmações para e-mail e WhatsApp, quando há contato válido. Os registros ficam pendentes na fila: o fluxo não chama SMTP, Meta nem outro provedor na requisição. O envio real depende da configuração e do processamento da fila, que não foram ativados nesta etapa.

| Evento | Momento | Conteúdo padrão |
| --- | --- | --- |
| `coleta_agendada` | Agendamento confirmado | Número da coleta, empresa e horário informado ou “a combinar” |
| `coleta_cancelada` | Cancelamento confirmado | Número da coleta e orientação para novo agendamento |
| `coleta_concluida` | Recebimento com fotos e criação da OS | Número da coleta e número público da OS criada |

A conclusão preserva também a notificação de abertura da OS que já existia. São eventos diferentes; a prevenção de duplicidade é por coleta/evento/canal. Não há módulo novo de entrega física: as mensagens existentes de entrega continuam vinculadas ao evento `os_status_entregue`, com suas regras anteriores.

## Transação e concorrência

As novas confirmações são adicionadas na mesma transação da coleta e do seu registro de auditoria. O serviço `queue_collection_event` não faz commit nem envio; o chamador confirma ou reverte a transação. Falha ao preparar a fila reverte a alteração de banco. A criação de arquivos de foto segue o armazenamento existente e não é uma transação de filesystem.

Cancelamento e conclusão usam bloqueio de linha no MariaDB. Repetir uma ação concluída não cria outra confirmação nem outra OS. A chave única da fila protege o vínculo coleta/evento/canal. Agendar novamente o formulário cria uma nova coleta: isso não deduplica dois agendamentos distintos por nome, telefone ou data.

Ao cancelar ou concluir, confirmações de agendamento em `pending`, `retry`, `failed` ou `manual_required` passam a **Substituída** (`superseded`) na mesma transação. A tela permite filtrar esse estado e retira a ação de reenvio; o backend também recusa retry/reenvio. Registros enviados ou em processamento são preservados. Uma mensagem já assumida pelo processador/provedor pode continuar em trânsito: a atualização não desfaz envio iniciado.

O fluxo acompanha novas transições. Não existe disparo retroativo em lote para coletas antigas já canceladas ou concluídas.

## Templates, contatos e escopo

Há textos padrão para os três eventos, nos dois canais, sem necessidade de gravar seeds no banco existente. Templates da própria empresa substituem os padrões. A versão mais recente é a referência; se estiver inativa, novas confirmações daquele evento/canal não são criadas. Isso não altera mensagens já enfileiradas.

O administrador global pode criar uma nova versão em `POST /api/message-templates` com `organization_id`, `event_type`, `channel`, `body` e `active: false` (booleano JSON). A ausência de `active` preserva o padrão `true`; textos como `"false"` são recusados. O controle de desativação descrito aqui é aplicado pelo fluxo novo de coletas; os eventos legados de OS conservam sua política de fallback.

Variáveis preenchidas nas confirmações: `cliente`, `empresa`, `coleta_id`, `data_agendada` e `os_id` (disponível após conclusão). Endereço, observações, documentos e dados técnicos não entram automaticamente no contexto. Os templates continuam usando substituição restrita; variáveis não permitidas ficam vazias.

E-mail usa o contato válido do cliente. WhatsApp usa o telefone de contato da coleta, com fallback para o telefone cadastrado quando o contato não foi informado. Um contato informado inválido não recebe confirmação; não é substituído silenciosamente por outro número. Cliente/empresa inativos, vínculo de outra empresa ou OS incompatível/excluída impedem a nova confirmação. Destinos e conteúdo usam a criptografia da fila existente.

## Validação e operação

`tests/test_collection_notifications.py` cobre atomicidade/rollback, idempotência, escopo, contatos inválidos/ausentes, templates/versões, desativação por canal, supressão de agendamentos antigos, retries bloqueados, rotas e filtros da administração. Mocks de envio falham caso um teste tente chamar provedor.

`tests/mariadb_collection_notifications_acceptance.py` usa MariaDB 11 exclusivamente descartável, JPEG real e dois operadores concorrentes. Duas conclusões produziram uma OS e uma confirmação por canal; dois cancelamentos produziram um evento e uma confirmação por canal. Verifica também estados substituídos e desativação de canal pela API global. Fluxos anteriores de equipamentos, portal, laudos, relatórios e endereços foram executados antes.

Não há migration nova: o schema permanece em `20261114_0062`. A imagem local foi ativada; `/healthz`, `/readyz`, `/cliente` e o asset JS responderam HTTP 200, com scheduler e criação automática do schema desativados. A imagem anterior continua disponível na tag `zokyo-app:before-collections-20261115`.

Aceitação completa: 1.559 testes e 10 subtestes aprovados, três avisos conhecidos, 100% de linhas (18.486/18.486) e branches (4.758/4.758) em 211 arquivos Python, sem ausências ou branches parciais. Evidências: `backups/validation-collections-20261115/`. A compilação e Ruff passaram; Bandit não apontou itens nos módulos alterados. A varredura ampla Bandit ainda relata quatro alertas médios/um baixo em duas áreas antigas de importação/consulta de criptografia; nenhum está nos arquivos desta etapa. A homologação com atendentes, destinatários reais e provedores continua pendente.
