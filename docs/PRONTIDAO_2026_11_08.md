# Prontidão operacional — 2026-11-08

**Atualização posterior:** as 26 falhas Python deste diagnóstico foram tratadas na [varredura completa](VARREDURA_2026_11_08.md), com 424 testes aprovados, verificações em navegador e migration local `0058`. Os bloqueadores externos abaixo continuam pendentes; os resultados de testes nas seções antigas são históricos.

**Resultado: ambiente local funcional; produção comercial ainda não liberada.** A revisão combina código, suíte Python, configuração Compose e verificações do MariaDB local. Não houve acesso a ambiente comercial nem entrega real por WhatsApp/SMTP. Este documento atualiza as prioridades; checklists antigos com 334 testes e migration `0038` são históricos.

## WhatsApp: corrigido e implementado

- Credenciais de envio e templates chegam ao scheduler de produção e ao web app. Antes, o scheduler não recebia os dados da Meta e caía em envio manual.
- Templates Meta BODY de texto por evento, com variáveis do contexto de OS no payload cifrado. O texto local não substitui aprovação na Meta.
- Callback `/api/whatsapp/webhook` com handshake, assinatura HMAC-SHA256, vínculo de mensagem/remetente e estados de entrega, leitura ou falha; não armazena mensagens recebidas nem descrições pessoais de erros.
- Migração `0057` aplicada no MariaDB local, com campos de acompanhamento de entrega. `status=sent` representa aceitação de envio; `delivery_status` representa confirmação do provedor.
- Tomada atômica de notificações, controle de retentativas e revisão manual quando o envio fica sem confirmação. Teste real com dois consumidores MariaDB gerou uma única chamada simulada e uma tentativa.
- Validação de credencial e teste de envio no painel global; status de configuração não anuncia conexão comprovada. A ação de OS usa a fila, o status atual e o histórico.
- Fila de mensagens por assistência no painel global, com seleção de empresa preservada no filtro, paginação e retry. Testes bloqueiam acesso tenant e retry cruzado.
- Correção da normalização de números brasileiros com DDD 55, validação de entrada e exigência de identificador na resposta da Meta para reconhecer sucesso.
- CLI `whatsapp-check [--online]` e `notifications-process --limit N` documentados em [WHATSAPP.md](WHATSAPP.md).

## Bloqueadores externos verificados

O `production-check --strict-integrations` executado no app local reprovou por ausência de configuração operacional. Um ambiente de desenvolvimento não deve ser convertido em produção alterando apenas o nome do ambiente.

| Prioridade | Falta | Evidência/condição de conclusão |
|---|---|---|
| P0 | Definir remetente WhatsApp | A configuração existente é um número por implantação. Números próprios por assistência exigem implementação adicional antes de operar assim. |
| P0 | Habilitar conta/aplicativo/número na Meta e configurar token, phone ID e versão | `whatsapp-check` encontrou credenciais ausentes; nenhuma mensagem real foi enviada. |
| P0 | Aprovar e mapear templates Meta | `WHATSAPP_CLOUD_TEMPLATES` ausente; texto livre não garante notificações fora da janela de atendimento. |
| P0 | Configurar callback público HTTPS, App Secret, verify token e inscrição `messages` | Segredos ausentes; callback só foi homologado localmente com eventos assinados fictícios. |
| P0 | Comprovar recebimento real e estados de entrega | Consulta de metadados e HTTP de aceitação não substituem teste em telefone controlado e OS fictícia. |
| P0 | Preparar host de produção, domínio, DNS, HTTPS e URL pública | Ambiente revisado está em desenvolvimento, com acesso HTTP local. |
| P0 | Provisionar segredos de produção e custódia das chaves | Não reutilizar credenciais dev-only. Confirmar também backup/rotação/recuperação das chaves. |
| P0 | Configurar SMTP e remetente | Ausentes no diagnóstico; comprovar recuperação de senha recebida em endereço controlado. |
| P0 | Configurar canal de alerta e token de métricas | Ausentes no diagnóstico; comprovar alerta recebido e coleta de métricas autenticada. |
| P0 | Configurar backup cifrado, agenda e destino externo independente | O processo web não recebe chave de backup por decisão de segregação; a ausência nesse diagnóstico não comprova ausência nos serviços de manutenção. Scripts/serviços existem, mas configuração e operação externa atual não foram comprovadas. |
| P0 | Comprovar restore de banco e arquivos no ambiente alvo | Evidências antigas de outros ambientes não comprovam restauração do servidor que será usado. |
| P0 | Ativar e observar scheduler dedicado | Compose local não o executa. Em produção deve processar filas e heartbeats sem duplicar jobs nos workers web. Ativá-lo também executa outros jobs configurados: revisar antes. |
| P0 | Revisar a suíte geral e atualizar contratos/fixtures obsoletos | Há falhas fora da integração WhatsApp. Não declarar o projeto inteiro validado enquanto persistirem. |
| P0 | Homologar OS, orçamento, pagamento, entrega, garantia, estoque e PDFs no piloto | Há testes automatizados, mas não evidência operacional atual com usuários e impressora do piloto. |
| P0 comercial | Aprovar termos, privacidade, retenção, papéis LGPD e assinatura | `.lgpd/` contém rascunhos e pendências; a infraestrutura no Brasil não encerra análise de operadores/transferências. |
| P0 comercial | Validar proteção de menores por fluxo | Aplicabilidade e medidas continuam pendentes em `.lgpd/eca-digital.md`. |
| Condicional | Homologar cobrança recorrente Asaas | Se habilitada: credenciais, webhook, preços/ciclo, checkout, cancelamento e conciliação no ambiente alvo. A revisão antecipou a validação de parâmetros antes de chamadas externas. |
| Antes de ampliar | Definir licença, preços, SLA e suporte | Decisões do proprietário; ver [DECISOES_EXTERNAS.md](DECISOES_EXTERNAS.md). |

## Triagem da suíte geral

Na primeira rodada desta revisão: **359 aprovados e 29 falhas**. Uma falha era a verificação de retenção global inserida no teste de incidente, corrigida para ficar no teste de administrador tenant. Duas envolviam o checkout Asaas, que agora valida parâmetros antes de consultar/criar cliente externo.

As outras falhas observadas precisam de revisão dos seguintes contratos, sem reduzir as proteções do produto para satisfazer testes antigos:

| Grupo | Arquivos | Divergência observada |
|---|---|---|
| Administração global | `test_billing.py` | Fixtures usam usuário vinculado a empresa e esperam acesso global por allowlist; o produto exige conta de plataforma sem empresa. Também há teste de domínio esperando landing padrão. |
| Configuração/importação | `test_auth_config_whatsapp_edges.py`, `test_core_api.py`, `test_route_edges.py`, `test_pages_smoke.py` | Testes tentam configurar ou importar com conta tenant, hoje bloqueada; é preciso separar testes de negação tenant dos fluxos super admin por empresa. |
| Site público | `test_public_landing_seo.py`, `test_public_landing_two_companies.py` | Testes esperam landing gerada por conteúdo do banco; a implementação atual exige bundle ZIP publicado. Atualizar fixtures com bundle real e preservar verificações de isolamento/SEO aplicáveis ao conteúdo publicado. |
| Rotas/erros | `test_app_factory_edges.py`, `test_health_errors.py`, `test_pages_smoke.py` | Expectativas 405/404/401 e inventário de rotas públicas divergem das rotas atuais, incluindo login global e canal LGPD. Revisar autenticação, método e fallback de assets antes de classificar como defeito. |

Essa classificação é triagem técnica, não dispensa correção e nova execução. Não foi removido teste nem reaberto acesso tenant para obter resultado verde.

Rodada anterior à varredura completa: **372 aprovados e 26 falhas**, em 398 cenários. Os 26 testes restantes estão nos grupos acima. Os testes novos de WhatsApp, permissões, entrega e concorrência simulada passaram. Comandos de reprodução: `python -m pytest -q --tb=short`; os arquivos `test_whatsapp_delivery.py`, `test_whatsapp.py`, `test_notifications.py`, `test_order_notifications.py`, `test_os_routes_edges.py`, `test_cli.py`, `test_retention.py`, `test_privacy_workflows.py`, `test_migrations_config.py` e `test_production_readiness.py` compõem a verificação focada.

## Verificações locais

- Migração MariaDB `20261108_0057`; `db check` não encontrou novas operações de upgrade.
- App, MariaDB, Redis e site público ficaram healthy no Compose local.
- `privacy-encryption-audit --strict`: zero valores legados/ilegíveis nas colunas cobertas; arquivos, backups e colunas fora do inventário não entram nessa validação.
- `audit-verify`: cadeia local atual vazia (`GENESIS`, zero eventos). Isso não demonstra preservação/restauração da cadeia histórica citada em sessões anteriores.
- Concorrência MariaDB: dois consumidores, uma chamada simulada e uma tentativa; registros fictícios criados pelo teste foram removidos.
- Compose de produção expandido com variáveis fictícias, validando presença igual das credenciais/templates no app e scheduler e ausência do App Secret no scheduler.
- JavaScript: sintaxe dos 17 arquivos validada com `node scripts/check-js.js`. `npm` não está disponível neste host; o script equivalente foi executado diretamente.
- Os 111 templates Jinja compilaram; `/healthz` e `/readyz` retornaram HTTP 200.
- Testes focados de WhatsApp, fila, OS, retenção, workflows LGPD, CLI, migrations e prontidão: 67 aprovados antes da última revisão do checkout. O teste específico de checkout, CLI e WhatsApp aprovou 21 cenários após a correção.
- Nenhum scheduler automático, política de eliminação, envio real, publicação jurídica ou implantação comercial foi ativado.

## Ordem para concluir

1. Confirmar modelo de remetente e configurar Meta com segredos no ambiente privado.
2. Homologar consulta, teste recebido e callback usando dados fictícios.
3. Concluir a triagem da suíte e repetir as verificações do produto.
4. Preparar staging com HTTPS, SMTP, alertas, métricas e scheduler dedicado.
5. Provar backup externo e restore no ambiente alvo.
6. Executar o piloto operacional e aprovar as pendências jurídicas/comerciais.
7. Aplicar [GO_LIVE.md](GO_LIVE.md), registrar evidências e obter liberação do proprietário.
