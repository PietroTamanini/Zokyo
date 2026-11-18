# Perfil de técnicos e distribuição de ordens de serviço

## Como funciona

Administradores cadastram perfis em `/usuarios`: marque quem executa reparos, informe até 20 especialidades e limite de 1 a 100 OS abertas simultâneas. Usuários operacionais/admin podem ser técnicos; uma lista vazia de especialidades identifica um generalista. A especialidade é comparada sem diferenciar caixa com o tipo de equipamento salvo na OS.

Na agenda (`/agenda`), administradores podem selecionar até 100 OS abertas para atribuição manual a um técnico ativo da mesma empresa, ou pedir distribuição automática. A distribuição prioriza especialistas compatíveis e recorre a generalistas quando necessário; dentro do grupo elegível escolhe a menor carga aberta, com desempate pelo ID. OS sem tipo de equipamento podem ser atribuídas apenas a generalistas. Limites de capacidade são respeitados e todo o lote é planejado antes de qualquer alteração.

As ações atualizam tanto o vínculo estável (`tecnico_id`) como o nome exibido, registram auditoria e confirmam em uma transação. OS fechadas, arquivadas, removidas, inexistentes ou de outra empresa recusam o lote inteiro. O vínculo legado pelo nome é migrado somente quando há exatamente um usuário com aquele nome dentro da mesma empresa; nomes duplicados e sem correspondência permanecem sem ID. Excluir um usuário preserva o nome histórico e limpa o vínculo.

## Verificações

`tests/test_technician_profiles.py`, `tests/test_order_assignment.py` e `tests/test_migration_existing_data.py` cobrem perfis, especialidades, capacidade, fallback, atomicidade, backfill e isolamento. `tests/mariadb_technician_assignment_acceptance.py` valida a migration e a distribuição em MariaDB descartável. A homologação da regra com assistências reais ainda está pendente; nenhuma integração externa é necessária.
