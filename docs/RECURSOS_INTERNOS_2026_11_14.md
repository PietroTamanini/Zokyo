# Recursos internos — 2026-11-14

Registro histórico do checkpoint de **2026-11-14**. A migration e a imagem descritas como pendentes abaixo foram atualizadas em etapas posteriores; o banco Compose local está em `20261116_0063`. Consulte o [estado atual](ESTADO_ATUAL.md) e o [registro operacional atual](MIGRACAO_LOCAL_2026_11_16.md). Esta página mantém os resultados e limites daquela rodada.

Continuação autorizada pelo proprietário: avançar em tudo que não dependa de provedor externo, preservando 100% de cobertura. Esta rodada entrega equipamentos, manutenção local e indicadores/relatórios adicionais. As lacunas restantes continuam no [checklist geral](CHECKLIST_FUNCIONALIDADES.md); o conjunto completo de funcionalidades ainda não está encerrado.

Na data deste checkpoint, a migration `20261114_0060` ainda não tinha sido aplicada ao banco operacional; upgrades e downgrades foram exercitados apenas em bancos descartáveis. Esse bloqueio foi resolvido em checkpoints posteriores.

## Funcionalidades entregues

1. **Equipamentos independentes por cliente:** cadastro, consulta, busca/paginação, edição, desativação e histórico com OS arquivadas. O menu e a ficha da OS dão acesso ao cadastro. Abertura pelo equipamento preenche o formulário e grava o vínculo; a API de OS aceita `equipamento_id`. Retornos em garantia preservam a identidade da origem e recusam substituição por equipamento diferente.
2. **Histórico preservado:** vínculos antigos são explícitos, sem deduplicação automática por série. Alterações no cadastro não reescrevem os dados registrados em cada OS. Vínculo existente não é substituído por outra operação, e repetir o mesmo vínculo não gera outro evento.
3. **Manutenção preventiva local:** programação única ou com intervalo de 1–3650 dias; lembretes automáticos no painel/listagem; conclusão auditada; próxima data calculada a partir da conclusão. Clientes/equipamentos inativos ficam fora dos lembretes. Não foram criados envios externos nem ativado scheduler.
4. **Validade de lotes:** dashboard apresenta lotes vencidos ou com vencimento em até 30 dias, somente ativos, com saldo, de peças ativas e da mesma empresa. Há contador completo e amostra dos dez primeiros. Isso não implementa bloqueio de consumo de lotes vencidos.
5. **Produtividade:** filtro de período de entrada e tempo médio por técnico usando entrada/saída efetivas de OS entregues. Datas ausentes/negativas não entram na média; canceladas e arquivadas não contam como trabalho aberto/atrasado. Recebimentos só aparecem com permissão financeira. O tempo inclui esperas, não apenas trabalho técnico.
6. **Ranking de consumo:** soma unidades de peças utilizadas nas OS do período, incluindo entregues/arquivadas e excluindo canceladas/excluídas e vínculos externos. A implementação anterior contava vínculos em vez de unidades.
7. **Comparativos de períodos:** receitas/despesas/saldo dos lançamentos e quantidade de OS, comparados ao período anterior contíguo, em tela/Excel/PDF. Consideram lançamentos pagos e pendentes, sem cancelados; não representam saldo bancário nem lucro líquido contábil. Fronteiras são semiabertas; calendário mínimo recebe tratamento sem underflow.
8. **Integrações internas:** equipamentos participam do escopo central de tenant e da exportação administrativa do titular; OS exportadas incluem o vínculo. O reset demonstrativo remove cadastros da própria empresa na ordem permitida pelas FKs e preserva os de outra empresa.

Fluxos e permissões em [Equipamentos e manutenção](EQUIPAMENTOS_MANUTENCAO.md). Todas as novas mutações web exigem CSRF, assinatura com escrita habilitada e permissões; os eventos usam IDs sem copiar nome/série.

## Defeito reproduzido e corrigido

Uma atualização condicional de manutenção gravava a data corretamente no SQL, mas deixava o atributo `ultima_manutencao` ausente no objeto ORM quando o equipamento havia acabado de ser inserido na mesma transação. A divergência apareceu na aceitação real do MariaDB e foi reproduzida em um novo teste SQLite. O serviço atualiza o objeto a partir do banco após o UPDATE bem-sucedido. A regressão passa nos dois backends.

As atualizações condicionais de vínculo e conclusão recusam estado já alterado, sem gerar evento de sucesso. Os testes de perda de disputa simulam UPDATE sem linha elegível. Não foi executada uma corrida real entre consumidores/operadores nesta etapa; isso não é uma garantia de execução externa exactly-once.

## Aceitação final limpa

| Verificação | Resultado |
| --- | --- |
| Testes Python | 1491 aprovados, 10 subtestes, 3 avisos conhecidos; 422,96 s |
| Arquivos Python | 205 |
| Linhas Python | 18111/18111, 100% |
| Branches Python | 4660/4660, 100%; zero parciais |
| Modelos/serviços | 5068 linhas, 1280 branches; 100% |
| Exclusões | Somente os três imports TYPE_CHECKING anteriores |
| Validadores JS | 13 testes; trava V8 dos dois módulos aprovada |
| Qualidade | Ruff, compilação Python, Bandit HIGH, sintaxe JS e whitespace aprovados |

[Inventário dos 205 arquivos](INVENTARIO_COBERTURA_2026_11_14.md). Dados exclusivos finais: `/tmp/zokyo-internal-accepted-20261114`, JSON `-coverage.json`, relatório `-coverage.txt`, pytest `-tests.log`. Foram combinados somente os subprocessos dessa execução completa. `/tmp/zokyo-internal-candidate` e `/tmp/zokyo-internal-final-20261114` são rodadas intermediárias anteriores às últimas correções/funcionalidades e não compõem a aceitação.

Os 17 arquivos JS da aplicação/configuração passaram na sintaxe. `node scripts/check-validator-coverage.js` passou; a cobertura completa de linhas/branches/funções dos validadores continua restrita a `validators.js` e `password-policy.js`. npm está indisponível nesta sessão, portanto os scripts foram executados diretamente com Node. Nenhum código JS novo foi necessário para estas telas.

## MariaDB e verificações HTTP

Foi usado um projeto Compose próprio `zokyo-internal-validation-20261114`, com MariaDB 11 em tmpfs e credenciais fictícias. Um validador com as dependências da imagem local importou o código atual montado somente para leitura, sem montar `.env` e sem acessar o banco em uso. O banco ficou acessível apenas na rede temporária desse projeto.

- Upgrade limpo de toda a cadeia até `0060`; `flask_migrate.check()` retornou `No new upgrade operations detected.`
- FKs reais, duas empresas, vínculo idempotente, preservação dos snapshots, reagendamento, recusa de conclusão repetida e validade de lotes aprovados.
- GETs de dashboard, equipamentos, detalhe/edição, formulário/detalhe de OS, produtividade e relatórios/Excel/PDF retornaram 200. Acesso ao equipamento da outra empresa retornou 404. POST da API criou OS com o equipamento correto.
- Dados fictícios ficaram apenas no banco em memória. Container e rede foram removidos ao concluir, sem `down -v` e sem tocar volumes dos serviços existentes.

Teste reproduzível: `tests/mariadb_internal_acceptance.py`. Ele exige banco `zokyo_validation` no host `db` e deve ser executado exclusivamente em ambiente descartável com `SCHEDULER_ENABLED=false`. O teste contém dados fictícios e executa migrations; não usar contra ambientes em uso. Compose de execução `/tmp/zokyo-internal-validation-20261114.yml`; log final `/tmp/zokyo-internal-mariadb-smoke-20261114.log`.

Não foram executados os 1491 testes inteiros no MariaDB, navegador/Playwright, CI remoto ou homologação com pessoas/aparelhos reais. O smoke não equivale à migração de uma base legada em produção. Os testes automatizados não encerram decisões jurídicas/comerciais nem o piloto.

## Próximas lacunas internas

Lacunas registradas naquele checkpoint: lembretes recorrentes de retirada/cobrança, compras/cotações, identificação serializada de unidades, rentabilidade por serviço, distribuição de trabalho e suporte offline. A área web do cliente e a classificação de templates por equipamento/serviço foram concluídas em etapas posteriores. Consulte o [checklist atual](CHECKLIST_FUNCIONALIDADES.md) para os estados vigentes.

Atualização em 2026-11-16: avaliação de satisfação local implementada por link público de uso único após entrega. Persistem apenas totais mensais por empresa, e os indicadores ficam ocultos abaixo de cinco respostas. Não há comentário, envio ou vínculo entre nota e OS. [Contrato e limites](SATISFACAO_CLIENTE.md). Migration `20261116_0063` aplicada localmente após restore ensaiado; hashes das tabelas anteriores preservados. [Procedimento](MIGRACAO_LOCAL_2026_11_16.md).
