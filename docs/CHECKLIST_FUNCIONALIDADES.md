# Checklist geral de funcionalidades do Zokyo

Revisão do checklist fornecido pelo proprietário em 2026-11-14 (original datado de 2026-11-06). `[x]` significa implementação identificada; `[~]` indica implementação parcial ou homologação pendente; `[ ]` indica desenvolvimento pendente; `[?]` indica integração/decisão não confirmada. A identificação de código não comprova uso em produção. Este documento complementa [oque_falta.md](../oque_falta.md).

## 1. Clientes e equipamentos

- [x] Cadastro, edição, consulta, busca por nome/documento/telefone e cadastro rápido na OS.
- [x] Histórico de OS por cliente e identificação do equipamento nos campos da OS.
- [x] Importação de clientes por CSV/XLSX com prévia, mapeamento e revisão de duplicidades; acesso administrativo global em `app/routes/importacao.py`, implementação em `app/services/external_database_importer.py`. Não é importação automática sem confirmação.
- [x] Cadastro independente de equipamentos por cliente, edição/desativação, busca e vínculo com OS/histórico, incluindo retornos em garantia. Associação de ordens antigas é explícita, sem deduplicação automática por série. Ver [equipamentos e manutenção](EQUIPAMENTOS_MANUTENCAO.md).
- [?] Validação de CPF/CNPJ em base externa. A validação local de dígitos não consulta situação cadastral.
- [ ] Campanhas comerciais segmentadas, condicionadas a regras de contato e evidências apropriadas.
- [x] Programação única/recorrente de manutenção por equipamento, conclusão auditada e lembretes locais automáticos no painel. Envio externo não faz parte deste recurso.

## 2. Ordens de serviço

- [x] Abertura, numeração, cliente/equipamento, defeito, diagnóstico, observações, acessórios, estado físico, senha/padrão, fotos, histórico, kanban, bancada, prioridade e prazo.
- [x] Peças, serviços, orçamento, aprovação online, pagamentos parciais, laudo PDF, assinatura simples, garantia, impressão/download, arquivamento e restauração.
- [x] Checklists por categoria já existem (`ServiceChecklistTemplate`, `app/routes/pages.py`, `app/routes/os.py`).
- [x] Templates versionados de laudo por equipamento e serviço, seleção automática e fotos obrigatórias por perfil em `/laudos/templates`. [Regras e aceitação](MODELOS_LAUDO.md).
- [ ] Homologar textos dos modelos com técnicos e PDFs em impressoras reais.
- [ ] Medir abertura em menos de um minuto com atendente real.
- [ ] Homologar ciclo completo, incluindo prejuízo, pagamento parcial, cancelamento e garantia, numa assistência real.

## 3. Estoque e peças

- [x] Peças, fornecedores, quantidade, mínimos, movimentações, lotes, custo histórico, baixa por OS, sugestões de compra e bloqueio de inativos.
- [~] Inventário físico implementado; contagem/aprovação com estoque real pendentes.
- [x] Localização textual por peça e lote existe (`Peca.localizacao`, `InventoryLot.location`).
- [x] Endereço principal da peça por corredor/prateleira/posição, formulários, filtros combinados em tela/API e CSV. [Regras e limites](LOCALIZACAO_ESTOQUE.md). Não controla saldos por endereço.
- [x] Validade por lote e alertas locais no dashboard para lotes vencidos ou que vencem em até 30 dias, com saldo e estado ativo. Bloqueio operacional de consumo de lote vencido e homologação com estoque real ainda precisam de definição/validação.
- [ ] Identificação individual de unidades por número de série.
- [~] Solicitação, aprovação/recusa e recebimento de compra em `/compras-pecas`; recebimento aprovado cria lote, movimento e atualiza custo/saldo. Cada pedido contém um item e não inclui pagamento, recebimento parcial ou cotação formal. Aceitação em MariaDB descartável; operação real pendente. [Contrato](COMPRAS_PECAS.md).
- [~] Comparação histórica do custo da última entrada por peça/fornecedor em `/relatorios/precos-fornecedores`; não representa cotação atual. Comparação de cotações continua pendente.
- [?] Catálogo externo de peças e respectivas condições de uso.

## 4. Financeiro e gestão

- [x] Receitas/despesas, saldo, contas a pagar/receber, inadimplência, pagamentos parciais, descontos, comissões, lucro por OS, custo histórico/mão de obra, relatórios e exportações.
- [x] Caixa, sangrias, suprimentos e alerta auditado de entrega com prejuízo.
- [~] Fechamento de caixa implementado; falta homologar valores, estornos e cancelamentos com responsável financeiro.
- [x] Visão executiva no dashboard: lucro/margem projetados das OS abertas no período, inadimplência atual, peças críticas e ordens abertas sem atualização há sete dias. Dados financeiros obedecem `financeiro.view`; consultas novas filtram empresa explicitamente. Implementação em `app/services/executive_dashboard.py`, testes em `tests/test_executive_dashboard.py`.
- [ ] Conciliação bancária automática.
- [~] Adaptadores de pagamento existem; cobrança real da assistência e recorrência SaaS precisam de configuração/homologação.
- [ ] PDV completo, com escopo fiscal definido pelo proprietário.

## 5. Pagamentos e fiscal

- [x] Pagamentos e histórico financeiro vinculados à OS, incluindo parciais.
- [~] Planos/assinaturas SaaS e adaptador Asaas implementados; credenciais, trial, recorrência, inadimplência e conciliação reais pendentes.
- [ ] Homologar pagamentos reais dos clientes da assistência.
- [ ] Escolher integração fiscal e implementar NF-e, NFC-e e/ou NFS-e conforme o escopo aprovado.
- [ ] Configuração fiscal por empresa, impostos e armazenamento/consulta de documentos fiscais.

A escolha do provedor e do enquadramento fiscal depende do proprietário e de orientação especializada. Não considerar uma integração sandbox como emissão homologada.

## 6. WhatsApp e notificações

- [x] Fila, idempotência local, tentativas, erros, retry, templates/variáveis, histórico por OS e fallback `wa.me`.
- [x] Eventos de abertura, orçamento aguardando aprovação, reparo aprovado, OS pronta/entregue, cobrança e retorno em garantia ligados à fila (`app/services/order_notifications.py`, `app/services/message_templates.py`). Isso não significa entrega automática real.
- [x] Cloud API oficial e callback assinado de entrega implementados (`app/utils/whatsapp.py`, `app/routes/whatsapp.py`).
- [~] Remetente por implantação; falta configuração própria por assistência quando necessário.
- [ ] Homologar credenciais, templates aprovados e envio/recebimento real na Meta com destinatários definidos.
- [ ] Lembretes periódicos de orçamento, retirada, cobrança e vencimento de garantia, com cadência, interrupção após resolução e prevenção de duplicidade. Eventos existentes não equivalem a lembretes recorrentes.
- [x] Confirmações de agendamento/cancelamento/conclusão de coleta na fila, transação com a coleta, bloqueio concorrente e supressão de agendamentos obsoletos. [Regras e limites](CONFIRMACOES_COLETA.md).
- [~] Entrega mantém evento de status da OS; homologar a comunicação e a logística com operadores reais, sem declarar módulo separado de entrega física.

## 7. Portal do cliente

- [x] Consulta, status, aprovação, assinatura simples, comprovantes, garantia e tokens com expiração/revogação.
- [x] Metadados de SEO e compartilhamento existem; publicar/verificar domínio, DNS, HTTPS e indexação continua pendente.
- [x] Área web independente em `/cliente`, com histórico paginado, cobranças, resumo público da OS em PDF e solicitação de atendimento; sessão curta, revogação e escopo por cliente/empresa. API de histórico exige finalidade `client`; links por OS não dão acesso à conta completa. Ver [contrato, compatibilidade e testes](AREA_CLIENTE.md).
- [ ] Homologar usabilidade e compartilhamento da área web com clientes reais no domínio definitivo.

## 8. Técnicos, agenda e serviços externos

- [x] Técnicos, comissões, agenda, coleta/entrega, localização, status, comprovantes e múltiplos pontos.
- [x] Produtividade básica individual por técnico (abertas, entregues, atrasadas e receitas) em `/produtividade`.
- [x] Tempo médio por técnico entre entrada e saída efetivas de OS entregues, filtro de período de entrada, amostra de OS válidas e tratamento de datas negativas/ausentes. Não representa somente horas de reparo.
- [~] Perfil de técnico com até 20 especialidades e capacidade de OS abertas; atribuição manual ou distribuição automática por especialidade, menor carga e capacidade, até 100 OS por lote. Migration `20261116_0065`; cadastro e comportamento precisam de homologação com assistência real. [Contrato e limites](ATRIBUICAO_OS.md).
- [ ] Homologar rotas/comprovantes em aparelhos reais.
- [ ] Otimização de rotas por distância/trânsito, GPS em tempo real e check-in/out por localização.
- [ ] Aplicativo nativo e modo offline completo com resolução de conflitos.

## 9. Relatórios e indicadores

- [x] Relatórios de OS/financeiro, inadimplência, lucro por OS, movimentações e exportações.
- [x] Visão executiva implementada nesta continuação; ver seção 4.
- [x] Indicadores básicos de tempo médio e conversão de orçamento já existem em `app/routes/relatorios.py`; produtividade básica por técnico já existe. Ainda exigem homologação das definições e dados usados.
- [x] Comparativo de receitas/despesas/saldo lançados e quantidade de OS com período anterior contíguo, incluindo Excel/PDF, escopo de empresa e fronteiras semiabertas.
- [ ] Lucro líquido gerencial completo, com critérios e fontes contábeis homologados.
- [x] Link manual de avaliação após entrega; guarda somente agregados mensais por empresa e oculta métricas abaixo de cinco respostas. Não relaciona nota a cliente/OS nem envia lembretes. [Contrato e privacidade](SATISFACAO_CLIENTE.md).
- [ ] Homologar texto/usabilidade da avaliação com clientes reais.
- [x] Ranking de peças por quantidade de unidades consumidas nas OS do período, incluindo entregues/arquivadas e excluindo canceladas/excluídas e vínculos externos.
- [~] Itens de serviço estruturados e ranking de lucro/margem estimados em `/relatorios/rentabilidade-servicos`; custos de OS são rateados pela participação no faturamento. OS anteriores a `20261116_0066` não são inferidas. Homologar critérios com responsável financeiro antes de usar como indicador contábil. [Regras e limites](RENTABILIDADE_SERVICOS.md).
- [ ] Previsão de demanda/faturamento com dados e avaliação adequados.

## 10. Inteligência artificial

- [x] Há documentação de continuidade para agentes (`IA.md`). Esse arquivo não é infraestrutura de IA do produto.
- [ ] Definir provedor, limites de envio de dados, orçamento e política operacional da IA do produto.
- [ ] Assistentes de diagnóstico/causas/procedimentos, orçamento e laudo, sempre com revisão humana antes de finalizar.
- [ ] Busca em linguagem natural com permissões, escopo de empresa e acesso de leitura controlados.
- [ ] Análise de recorrência de defeitos e sugestões de peças com avaliação de qualidade.

## 11. Administração e SaaS

- [x] Multiempresa, isolamento, RBAC/ABAC, administração global, planos, limites, assinaturas, convites, auditoria, sessões, recuperação e TOTP.
- [x] Docker de produção com banco/Redis/scheduler/Nginx.
- [x] Painel global de operação e gargalos (`/platform/operations`) e alertas operacionais implementados em `app/admin/operations.py`, `app/services/operational_alerts.py`.
- [~] Onboarding, trial e cobrança precisam de homologação com usuários/integração reais.
- [~] Runbooks de deploy/suporte/onboarding existem; responsáveis, canais, materiais comerciais e processo de atendimento não estão definidos.
- [ ] Monitoramento real de disponibilidade e entrega confirmada de alertas em produção.

## 12. Segurança, LGPD e infraestrutura

- [~] Permissões, isolamento, auditoria, consentimento com evidências, exportação, retenção técnica, documentos privados, hash de laudos e healthchecks; remoção/minimização cadastral tem limites e não equivale a anonimização integral.
- [~] Remoção de dados cadastrais existe. Anonimização integral de históricos, textos livres, imagens, auditoria e backups não foi implementada/homologada; não anunciar anonimização completa.
- [x] Scripts de backup criptografado/restauração e testes automatizados existem.
- [x] Restaurar dump local em MariaDB isolado e ensaiar migrations com conferência dos registros. [Evidências até 0066](MIGRACAO_LOCAL_2026_11_16_0066.md); recuperação externa completa continua pendente.
- [ ] Escolher destino/região/retenção do backup externo, configurar rotina e alertas e homologar recuperação integral, incluindo uploads e segredos.
- [ ] Configurar produção real, segredos, SMTP, DNS/HTTPS, storage privado persistente e monitoramento.
- [ ] Aprovar retenção, termos, política de privacidade e limites jurídicos da assinatura simples. Não inventar dados institucionais para o protótipo.

## 13. Ordem de execução e critérios de aceitação

1. Corrigir defeitos reproduzíveis nos recursos centrais e preservar isolamento, pagamento e histórico. Executar testes focados após cada alteração.
2. Executar suíte Python completa em conjunto novo de dados de coverage antes de fechar um lote. Exigir 100% de linhas e branches globalmente e nos novos módulos; não misturar execuções de versões diferentes nem adicionar exclusões para atingir a meta.
3. Nos módulos JavaScript de validação, exigir todas as funções/ranges V8 executadas via `npm test`; ampliar a medição aos demais módulos gradualmente. A cobertura desses dois arquivos não é cobertura global de JavaScript. Testes DOM simulados não substituem navegador.
4. Conferir permissões e empresa com dados de pelo menos duas organizações e testar vazios, fronteiras, falhas e ausência de efeitos indevidos conforme a mudança.
5. Cadastro de equipamentos, manutenção preventiva local, validade, rankings de consumo e rentabilidade estimada, tempo médio por técnico, comparativos, área web completa do cliente, templates de laudo por equipamento/serviço, avaliação anônima, solicitação/aprovação/recebimento unitário de compras e atribuição manual/automática de OS por capacidade/especialidade foram implementados. Itens internos ainda abertos estão marcados nas seções correspondentes, incluindo cotação formal, controle serializado de estoque e recursos offline. Avançar sem provedor externo conforme orientação do proprietário; não ativar envios reais.
6. Fazer homologação de OS/financeiro/PDF/WhatsApp/backup e piloto com assistência real antes de venda. A homologação não pode ser encerrada por testes fictícios.
7. Fiscal, bancos e IA conectados dependem de definições/provedores. Recursos internos ainda abertos, como cotação formal, estoque serializado e trabalho offline, não devem ser marcados como bloqueados por provedor quando não dependem dele.

A validação atual e seus limites ficam no início de [IA.md](../IA.md). Itens externos permanecem abertos até haver evidência real; o pedido de desenvolvimento não autoriza envio a destinatários reais, publicação de políticas nem alteração de produção.
