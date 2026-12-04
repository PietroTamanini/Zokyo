# WhatsApp oficial — configuração e homologação

Revisado em 2026-11-08. A implementação usa a Meta WhatsApp Cloud API. Credenciais presentes não comprovam entrega. O ambiente local revisado está sem credenciais oficiais; nenhum envio real foi realizado nesta etapa.

## Remetente e credenciais

Para operar temporariamente com links manuais `wa.me`, configure `WHATSAPP_ALLOW_MANUAL_ONLY=true` no ambiente de produção. `production-check --strict-integrations` aceita esse modo enquanto o token e o ID de telefone da Meta estiverem vazios. Configuração parcial da Meta continua sendo rejeitada. Essa opção só indica ao teste de prontidão que o modo manual é aceito.

A configuração atual mantém **um remetente por implantação**, definido no ambiente. O isolamento das notificações e dos callbacks é por notificação, empresa e ID do remetente. Isso não cadastra um número diferente por assistência. Para usar números próprios por assistência, é necessário implementar credenciais, onboarding e seleção do remetente por empresa antes de operar nesse modelo.

No aplicativo da Meta, habilite WhatsApp, vincule o número e obtenha um token com acesso ao número. Use a versão Graph habilitada para sua integração. Preencha os segredos diretamente no ambiente privado do servidor, fora do Git e do chat:

| Variável | Conteúdo |
|---|---|
| `WHATSAPP_CLOUD_API_TOKEN` | Token autorizado para envio pelo número |
| `WHATSAPP_CLOUD_PHONE_NUMBER_ID` | ID numérico do remetente na Meta; não é o telefone |
| `WHATSAPP_CLOUD_API_VERSION` | Versão Graph, no formato `vNN.N` |
| `WHATSAPP_APP_SECRET` | App Secret usado para verificar a assinatura do callback |
| `WHATSAPP_WEBHOOK_VERIFY_TOKEN` | Segredo escolhido para validar a inscrição do callback |
| `WHATSAPP_CLOUD_TEMPLATES` | Objeto JSON que liga eventos a templates aprovados |

O Compose repassa configuração de envio e templates tanto ao web app quanto ao scheduler de produção. O segredo de assinatura do callback fica apenas no web app. Após alterar o ambiente, recrie os serviços; reiniciar sem recriar não atualiza as variáveis do contêiner.

## Templates e mensagens automáticas

Os templates locais de texto do Zokyo não equivalem à aprovação de um template na Meta. Fora da janela de atendimento iniciada pelo cliente, mensagens automáticas precisam usar templates aprovados. Consulte o [guia da AWS para envio via WhatsApp](https://docs.aws.amazon.com/social-messaging/latest/userguide/whatsapp-send-message.html) e a [coleção oficial da Meta sobre templates](https://www.postman.com/meta/whatsapp-business-platform/request/o65u5m5/send-message-template-text).

Exemplo de valor JSON, a adaptar aos nomes e idiomas efetivamente aprovados:

```json
{
  "connection_test": {"name": "hello_world", "language": "en_US", "variables": []},
  "os_status_pronto": {"name": "os_pronta", "language": "pt_BR", "variables": ["cliente", "os_id", "empresa"]}
}
```

`hello_world` só funciona se disponível no número/conta usados. A ordem de `variables` deve corresponder às posições `{{1}}`, `{{2}}`, etc. do BODY aprovado. Esta implementação aceita parâmetros BODY de texto posicionais; templates com cabeçalho, mídia, botões dinâmicos ou parâmetros nomeados precisam de extensão específica. Variáveis permitidas: `cliente`, `os_id`, `status`, `equipamento`, `total`, `empresa`.

Mapeie os eventos efetivamente usados: `os_status_recepcao`, `os_status_aguardando_aprovacao`, `os_status_em_reparo`, `os_status_pronto`, `os_status_entregue` e `warranty_return`. Outros status e `payment_due` só entram no WhatsApp quando o canal/evento estiver habilitado. Eventos sem mapeamento mantêm texto livre, sujeito à janela de atendimento e à recusa da Meta. Notificações antigas sem contexto suficiente falham de forma controlada quando o template exige variáveis; revise antes de reenviar.

## Callback de entrega

Cadastre `https://SEU_DOMINIO/api/whatsapp/webhook` no aplicativo da Meta, com o verify token definido no servidor, e assine os eventos `messages` da conta WhatsApp usada. O endereço precisa ser acessível pela Meta com HTTPS válido. O GET devolve o desafio apenas com token válido; o POST exige HMAC-SHA256 sobre o corpo bruto usando o App Secret. Essa autenticação substitui o CSRF neste endpoint específico, conforme o [protocolo documentado pela Meta](https://whatsapp.github.io/WhatsApp-Nodejs-SDK/api-reference/webhooks/start/).

A aceitação HTTP do envio grava o `wamid` e o remetente na notificação; o callback registra `sent`, `delivered`, `read` ou `failed`. Não confundir aceitação pela Meta com entrega. Eventos repetidos e regressões de estado são ignorados; eventos de outro remetente não alteram a notificação. O endpoint não guarda mensagens recebidas, nomes ou descrições de erros da Meta. Somente o código numérico de falha é conservado. O webhook não implementa caixa de entrada nem atendimento automático de respostas.

## Operação e teste

```bash
docker compose exec -T app flask --app wsgi:app whatsapp-check
docker compose exec -T app flask --app wsgi:app whatsapp-check --online
```

O primeiro comando valida a configuração local; o segundo consulta os metadados do número sem enviar mensagem. Nenhum imprime token ou telefone. A consulta aceita não garante permissão de envio, aprovação de template, opt-in, saldo ou recebimento.

Nas configurações de uma empresa, o super admin pode validar a credencial e enviar um teste para um número próprio. O teste usa `connection_test` quando mapeado; sem ele, usa texto livre. Confirme o recebimento no telefone. O teste direto não entra no histórico de OS; para homologar callbacks ponta a ponta, dispare também uma notificação de OS com dados fictícios e confira a evolução no histórico ou em **Mensagens** da empresa.

O Compose local não executa scheduler por padrão. O comando abaixo processa uma rodada da fila e pode enviar mensagens reais se houver credenciais: use apenas com destinatários de homologação revisados.

```bash
docker compose exec -T app flask --app wsgi:app notifications-process
```

Confira o nome disponível com `flask --app wsgi:app --help` antes de executar comandos administrativos. Em produção, use o scheduler dedicado do Compose; nunca o duplique nos workers web.

A fila usa uma tomada atômica da notificação para evitar disputa entre web app e scheduler. Erros HTTP permanentes encerram a tentativa; erros 429/5xx recebem retentativas limitadas. Timeout/erro de transporte com resultado desconhecido exige conferência manual antes de novo envio. Um processamento interrompido há mais de 15 minutos passa para revisão manual na próxima rodada do consumidor. Isso reduz duplicações; não promete exatamente uma entrega quando o provedor ou a rede não confirmam o resultado.

## Critérios para liberar

- [ ] Modelo de remetente confirmado: central ou próprio por assistência.
- [ ] Aplicativo, conta, número, token e versão Graph configurados.
- [ ] Templates aprovados e mapeados para cada evento usado.
- [ ] Destinatários e finalidade dos avisos revisados pela assistência.
- [ ] HTTPS e inscrição do webhook confirmados na Meta.
- [ ] Consulta online aceita e teste recebido no telefone controlado.
- [ ] OS fictícia gerou mensagem, entrega e histórico na empresa correta.
- [ ] Scheduler dedicado observável e ativo, com credenciais de envio.
- [ ] Falha de credencial, mensagem recusada e timeout homologados.
- [ ] Operador, transferências e retenção revisados conforme `.lgpd/`.

## Confirmações de coleta — 2026-11-15

Agendamento, cancelamento e conclusão preparam notificações sem I/O externo, com templates por evento/canal e supressão de agendamentos obsoletos. [Contrato](CONFIRMACOES_COLETA.md). Envio Meta exige credenciais e mapeamentos aprovados para os eventos novos; nada disso foi ativado.
