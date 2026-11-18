# Solicitações internas de compra de peças

## Fluxo disponível

Em `/compras-pecas`, um usuário operacional ou administrador pode solicitar a compra de uma peça ativa vinculada a um fornecedor ativo da mesma empresa, informando quantidade, custo unitário e observação curta. A solicitação não altera o estoque. Administradores podem aprovar ou recusar pedidos pendentes. Depois da aprovação, usuário autorizado pode receber a quantidade integral: o recebimento gera lote associado ao fornecedor, movimento auditável e atualização do saldo e custo médio da peça.

Transições são protegidas por empresa e status. Um pedido só recebe uma decisão e só pode ser recebido uma vez. A atualização de lote, movimento e pedido ocorre na mesma transação da rota. O custo é armazenado com precisão de centavos e quantidade deve ser inteira positiva.

## Limites atuais

- Uma peça por pedido; faça solicitações separadas para outros itens.
- Recebimento apenas integral, sem quantidade divergente, parcial ou múltiplos recebimentos.
- O sistema registra a compra aprovada e recebida; não envia pedido ao fornecedor e não registra pagamento ou obrigação financeira.
- Não há comparação de cotações. `/relatorios/precos-fornecedores` exibe apenas custos históricos de lotes recebidos.
- Homologação com estoque real e atendentes ainda pendente.

## Validação

`tests/test_purchase_requests.py` cobre transições, valores inválidos, tenant, papéis, duplicidade e movimentação. `tests/mariadb_purchase_requests_acceptance.py` ensaia upgrade e fluxo completo em MariaDB descartável, incluindo `flask db check`. Nenhum provedor externo é chamado.
