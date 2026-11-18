# Avaliação anônima de satisfação

## Como funciona

Após uma OS ser entregue, um usuário autorizado pode gerar manualmente um link de avaliação. O link é público, aleatório, expira/revoga com as regras existentes do portal e aceita uma única resposta. A tela de avaliação não apresenta número da OS, equipamento, histórico, cliente, valor ou dados de contato. Ela não envia e-mail nem WhatsApp; o atendente compartilha o link pelo canal que já usa.

A avaliação pede somente nota de 1 a 5 para serviço e comunicação e se o cliente recomendaria a assistência. Não há campo de comentário livre ou identificação. O backend volta a conferir a entrega, bloqueia a OS durante a resposta e serializa links concorrentes para impedir duas avaliações para a mesma ordem.

## Dados e privacidade

O banco guarda somente totais mensais por empresa: quantidade de respostas, soma das duas notas e quantidade de recomendações. Não existe linha por resposta, nem colunas com OS, cliente, token, nota individual ou comentário. O token do portal já existente continua associado à OS e registra que foi usado; esse estado não registra a nota. O evento de auditoria é genérico e não contém pontuação.

O relatório apresenta resultados dos últimos 12 meses apenas quando há pelo menos cinco respostas. Abaixo desse limite, médias, percentual e quantidade exata ficam ocultos. Isso reduz a possibilidade de inferir a resposta de uma pessoa em empresas com pouco volume. Abaixo de cinco, a página informa apenas que há respostas suprimidas.

Os agregados respeitam o escopo da empresa. A migration `20261116_0063` cria uma tabela mensal com restrições de consistência; downgrade recusa perder agregados existentes. Exclusão/anonimização de clientes não precisa reescrever esses totais, pois nenhum identificador foi salvo neles.

## Validação e limites

`tests/test_customer_feedback.py` cobre validação, token vencido/revogado/usado, entrega, segunda tentativa, separação entre empresas, limite de exibição, auditoria sem notas e migration. `tests/mariadb_feedback_acceptance.py` verifica MariaDB 11, comparação de metadata, atualização atômica dos totais e duas submissões concorrentes do mesmo link.

A feature é interna e não depende de provedor externo. Ainda precisa de teste de usabilidade com clientes e atendentes reais. O processo é manual: não há lembrete automático para avaliar nem tentativa de associar respostas a uma OS para investigação individual.
