# Equipamentos e manutenção preventiva

Implementação interna, sem provedor de envio, em 2026-11-14. **A migration `20261114_0060` deve ser aplicada antes de executar esta versão contra um banco existente.** Não foi aplicada ao banco operacional durante o desenvolvimento. As migrations são a única forma de criar o schema fora dos testes.

## Cadastro e histórico

O menu **Equipamentos** abre `/equipamentos`. O cadastro pertence a uma assistência e a um cliente; o cliente do equipamento não muda na edição. Tipo, marca, modelo e número de série são os dados atuais do aparelho. Desativar preserva cadastro, programação e histórico; impede novas OS pelo atalho e novos vínculos manuais.

A listagem permite buscar tipo/modelo/número de série, filtrar `cliente_id` e paginar. A ficha mostra as ordens vinculadas, incluindo arquivadas, sem ordens excluídas. O acesso usa `clientes.view`; criar/editar/programar exige `clientes.manage`. O histórico da OS só aparece com `os.view`.

**Abrir OS deste equipamento** preenche os dados do cadastro e cria um vínculo pelo ID. Os dados de cada entrada ficam na própria OS: editar marca/modelo/série do cadastro não reescreve entradas anteriores. O servidor rejeita equipamento de outro cliente/empresa ou inativo na criação normal. O cliente selecionado no formulário deve continuar sendo o dono do equipamento.

A ficha da OS permite abrir o histórico do equipamento vinculado ou começar um cadastro com seus dados atuais. Para ordens antigas, cadastre/confira o aparelho e use **Vincular OS anterior** na ficha do equipamento, informando o ID interno da ordem. Essa ação exige `clientes.manage` e `os.manage`; só aceita a mesma assistência e o mesmo cliente ativo. Repetir o mesmo vínculo não cria outro evento; substituir um vínculo existente é recusado.

Não há associação automática por série: números ausentes, reutilizados ou digitados incorretamente não autorizam unir históricos. Cada equipamento tem identidade própria por ID. O sistema não impõe unicidade global de série, nem migra automaticamente aparelhos de OS antigas.

Na API `POST /api/os` ou `/api/v1/os`, o campo opcional `equipamento_id` vincula uma identidade já cadastrada. Os demais campos descrevem a entrada e continuam explícitos no payload. IDs malformados, equipamentos inativos e pares cliente/empresa incorretos retornam 400 antes da criação. Retornos em garantia herdam o equipamento da OS original; a API recusa um equipamento diferente quando a origem já tem vínculo.

## Programação de manutenção

O cadastro aceita uma próxima data e, opcionalmente, intervalo de 1 a 3650 dias. Sem intervalo, a manutenção é única. Datas/intervalos inválidos são recusados antes de salvar. A programação pode ser removida pela edição, mantendo a última manutenção registrada.

Ao abrir o dashboard ou a listagem de equipamentos, aparecem os aparelhos ativos de clientes ativos com manutenção para hoje ou vencida. Na listagem, o contador inclui todos; os detalhes mostram os 20 mais antigos. A data usada é a data do servidor, seguindo a convenção atual da aplicação.

**Registrar manutenção concluída** exige que a programação já tenha vencido ou seja de hoje. A próxima data é o dia efetivo da conclusão mais o intervalo, não a data antiga mais o intervalo. Na manutenção única, a programação é encerrada. Não há conclusão antecipada por esse botão.

A conclusão utiliza atualização condicional pela programação ainda vigente e pelo estado ativo, e atualiza o objeto ORM após a gravação. Uma requisição baseada em data já alterada é recusada. O vínculo de OS também utiliza atualização condicional para impedir substituir um vínculo gravado por outra operação. As mudanças e eventos são confirmados na mesma transação da rota; os eventos registram IDs, sem copiar nome, série ou observações pessoais.

Os lembretes são locais. Nenhuma mensagem é enviada e nenhuma tarefa de envio é ativada. Cadência de comunicação ao cliente e evidência de realização do serviço não são inferidas do botão: a conclusão é uma declaração do operador.

## Exportação e limites

A exportação administrativa do titular inclui os equipamentos do cliente e as datas/intervalos de manutenção, filtrando assistência e cliente explicitamente. As OS exportadas incluem `equipamento_id`. Isso não conclui um pedido de titular nem substitui revisão antes da entrega.

Continuam separados deste módulo: rastreamento GPS, transferência de propriedade entre clientes, números de série de unidades de estoque, campanhas comerciais e envio externo de lembretes. A disponibilidade de um cadastro de equipamento não significa homologação operacional do atendimento ou das políticas de manutenção.

## Rotas e testes

| Rota | Uso |
| --- | --- |
| `GET /equipamentos` | Listar e consultar lembretes locais |
| `GET/POST /equipamentos/novo` | Criar |
| `GET /equipamentos/<id>` | Ficha e histórico |
| `GET/POST /equipamentos/<id>/editar` | Editar cadastro e programação |
| `POST /equipamentos/<id>/ativar` ou `/desativar` | Mudar disponibilidade |
| `POST /equipamentos/<id>/manutencao` | Concluir programação de hoje/vencida |
| `POST /equipamentos/<id>/vincular-os` | Associar OS existente sem substituir vínculo |
| `GET /equipamentos/<id>/nova-os` | Abrir formulário preenchido |

Todas as mutações exigem CSRF e respeitam assinatura em modo de leitura. Consultas/mutações especificam assistência; o modelo também participa do escopo central de tenant. Não há remoção física oferecida pela interface. O downgrade da migration recusa destruir equipamentos já cadastrados.

Regressões: `tests/test_equipment_maintenance.py`, `tests/test_internal_indicators.py`, `tests/test_cli_maintenance.py` e testes existentes de migrations/relatórios/privacidade. A aceitação manual `tests/mariadb_internal_acceptance.py` só aceita o banco `zokyo_validation` no host de teste `db`; requer ambiente descartável e executa migrations antes dos dados fictícios. Não aponte para ambientes em uso.
