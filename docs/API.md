# API

Estado revisado em 2026-11-02. As rotas documentadas possuem cobertura automatizada e mutações auditadas nos fluxos centrais; integrações externas e consumidores reais ainda devem ser homologados antes de produção.

As APIs autenticadas usam `/api/*` e retornam JSON. Requisições `POST`, `PUT`, `PATCH` e `DELETE` exigem CSRF, exceto os fluxos bearer documentados.

## Ordens de servico

- `GET /api/os`
- `GET /api/os/<id>`
- `POST /api/os`
- `PUT /api/os/<id>`
- `DELETE /api/os/<id>`
- `POST /api/os/<id>/pecas`
- `DELETE /api/os/<id>/pecas/<peca_id>`
- `GET /api/os/<id>/pdf`
- `POST /api/os/<id>/whatsapp`

Ao alterar uma OS para `entregue`, o pagamento integral deve estar registrado. Se o lucro projetado for negativo, a API responde `409` com `code=loss_risk_confirmation_required`; após revisão consciente, repita a requisição com `confirm_loss_risk: true`. A confirmação fica registrada na auditoria geral sem copiar valores financeiros.

## Outros recursos

- Clientes: `/api/clientes`
- Pecas: `/api/pecas`
- Fornecedores: `/api/fornecedores`
- Dashboard gerencial: indicators de faturamento, receitas, despesas, lucro/margem, contas a receber, inadimplência, OS status, tempo médio de atendimento, serviços mais realizados, desempenho por período. Filtros por período (?period=last_month, etc.), suporta multi-tenant.
- Caixa / fechamento: `/api/cash/*` (sessoes, movimentos e relatorio)
- Inventário físico: `/api/inventario/*` (sessões, contagens, aprovação, fechamento e histórico)
- Usuarios: `/api/usuarios`
- Defeitos padrao: `/api/defeitos`
- Logs: `/api/logs`
- Consulta pública de OS: `POST /api/public/os-consulta`
- Portal bearer: `/api/v1/client/auth`, `/api/v1/client`, `/api/v1/client/os`, `/api/v1/client/compras`, `/api/v1/client/cobrancas`
- Importação de banco: `/api/importacao/bancos/*`
- Health e operação: `/healthz`, `/readyz`, `/metrics`, `/api/operations/status`

## Erros

APIs retornam:

```json
{"success": false, "erro": "Mensagem"}
```

## Laudos

O modulo de laudos atual e deliberadamente HTML-first. Downloads e fotos usam rotas autenticadas HTML; uma API JSON dedicada so deve ser criada quando houver consumidor externo definido.

## Tenancy e dados públicos

Rotas públicas não confiam em `organization_id` enviado pelo cliente. A empresa é resolvida pelo host, domínio/subdomínio validado, identificador explícito permitido ou por uma correspondência única em fixtures de teste. Em produção, múltiplas empresas exigem host ou empresa explícita.

## Área do cliente e finalidade da credencial — 2026-11-14

A API `/api/v1/client/*` exige agora token de finalidade **`client`**, gerado pela opção **Gerar acesso à área do cliente** na ficha da OS. As URLs e os campos das respostas foram preservados. Chaves `tracking` e `budget` continuam destinadas ao acompanhamento/aprovação de uma OS e recebem 401 nas APIs de histórico de cliente. Integrações existentes devem emitir uma chave própria; não há ampliação automática de escopo dos links antigos.

A autenticação também verifica empresa/cliente/emissor ativos e o domínio resolvido. Páginas e respostas JSON privadas não são cacheáveis. POST de OS usa o mesmo serviço da área web: numeração por assistência, texto validado, limites de assinatura e auditoria sem copiar conteúdo livre. Dados enviados de identidade/preço/status não mudam o cliente autenticado nem criam recebimentos.

Ver [área do cliente, compatibilidade e rotas](AREA_CLIENTE.md).

## Endereço físico de peças — 2026-11-14

POST/PUT de `/api/pecas`, `/api/v1/pecas` e `/api/v1/produtos` aceitam `corredor`, `prateleira` e `posicao` como textos opcionais de até 50 caracteres. Os mesmos parâmetros filtram a listagem por correspondência exata combinada. Campo omitido preserva; vazio/null limpa. Respostas acrescentam esses campos e `localizacao_formatada`, preservando `localizacao` livre. [Normalização, compatibilidade e limites](LOCALIZACAO_ESTOQUE.md). Requer schema `0062`.

## Templates de confirmação de coleta — 2026-11-15

O POST administrativo de `/api/message-templates` aceita `active` booleano, padrão `true`. O fluxo novo de coleta respeita a versão mais recente inativa para não criar confirmações futuras do canal. Campos anteriores e controle global de acesso permanecem. [Contrato e limites](CONFIRMACOES_COLETA.md). Notificações substituídas recusam retry/reenvio e podem ser filtradas por `status=superseded`.
