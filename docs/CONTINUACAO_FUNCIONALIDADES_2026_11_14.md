# Continuação funcional — 2026-11-14

Pedido: reconciliar o checklist geral das 13 áreas, corrigir e desenvolver as lacunas mantendo a cobertura. O [checklist revisado](CHECKLIST_FUNCIONALIDADES.md) conserva as pendências e distingue código existente, implementação parcial e homologação externa. Este lote conclui a visão executiva e correções associadas; não conclui todo o desenvolvimento listado.

## Alterações entregues

- Visão executiva na página inicial: filtro de período, valor/lucro/margem projetados das OS com entrada no intervalo, dívida vencida atual, até cinco ordens sem atualização há sete dias e até cinco peças críticas. As contagens incluem todos os resultados elegíveis, não apenas as amostras.
- Projeção usa o valor total da OS após desconto, custo histórico de peças, custo de mão de obra e comissões pagas. Não é lucro líquido nem regime contábil. OS canceladas/excluídas e empresas externas não compõem a projeção. A inadimplência atual independe do período selecionado, exclui despesas, pagamentos, cancelamentos, OS excluídas e vínculos com outra empresa.
- Todos os novos filtros empresariais especificam `organization_id`; o serviço também funciona fora de requests. Contas sem `financeiro.view` deixam de ver o resumo financeiro, os alertas monetários, as vendas do dia e a nova projeção. Concessões/revogações individuais são respeitadas, além do perfil padrão.
- Corrigido o filtro Hoje do dashboard, que estendia o intervalo até o mesmo horário do dia seguinte. Agora termina à meia-noite seguinte, sem incluir esse instante.
- Corrigido A pagar: o serviço não retornava a chave, e a tela usava zero como fallback. A soma agora usa empresa e os mesmos critérios de período das contas a receber existentes. O teste reproduziu `KeyError` antes da correção.
- Ampliados os testes de validadores/indicador visual de senha para 13 casos comportamentais. O `npm test` verifica sintaxe e exige execução de todas as funções/ranges V8 dos dois módulos, com arquivos temporários próprios e limpeza. Nenhuma dependência adicional. Removido somente o fallback redundante de um helper privado que recebe uma string após validação do chamador.

## Aceitação final

| Verificação | Resultado |
| --- | --- |
| Suíte Python completa | 1441 aprovados, 10 subtestes, 3 avisos conhecidos, 330,19 s |
| Linhas Python | 17827/17827, 100% |
| Branches Python | 4592/4592, 100%; zero branches parciais |
| Arquivos Python medidos | 201 |
| Domínio modelos/serviços | 4951 linhas e 1244 branches, 100% |
| Exclusões Python | Somente os três imports TYPE_CHECKING já existentes |
| JavaScript: validadores e indicador de senha | 13 testes; 100% de linhas, branches e funções nos dois arquivos |
| Sintaxe JavaScript | 17 arquivos da aplicação/configuração e os dois arquivos novos de teste/verificação |
| Ruff, compilação Python, Bandit HIGH | Aprovados |
| Whitespace e links Markdown locais alterados | Aprovados |

Dados Python finais exclusivos: `/tmp/zokyo-checklist-final-20261114`; JSON `/tmp/zokyo-checklist-final-20261114-coverage.json`; relatório `/tmp/zokyo-checklist-final-20261114-coverage.txt`; pytest `/tmp/zokyo-checklist-final-20261114-tests.log`. Esse conjunto contém somente a execução completa da versão final e seus subprocessos. Não combinar com `/tmp/zokyo-executive-20261114`, a primeira aceitação de 1438 testes anterior à correção A pagar.

Relatório JavaScript nativo: `/tmp/zokyo-checklist-js-coverage-20261114.txt`. Comandos executados diretamente com Node porque npm está indisponível nesta sessão:

```bash
node scripts/check-js.js
node scripts/check-validator-coverage.js
node --experimental-test-coverage --test-coverage-lines=100 --test-coverage-branches=100 --test-coverage-functions=100 tests/js/validators.test.js
```

A trava usada pelo `npm test` lê os dados V8 e não depende dos flags de limites da versão local Node 26. Não foi executado workflow remoto nem validado esse comando num runtime Node 20 nesta sessão. A cobertura de 100% JavaScript é restrita aos dois módulos nomeados; não abrange os outros arquivos da aplicação nem o próprio script de verificação. Os testes simulam contratos de DOM, sem navegador.

## MariaDB real descartável

Foi iniciado um projeto Compose independente `zokyo-validation-20261114`, com imagem `mariadb:11`, credenciais fictícias, porta aleatória somente em loopback e dados em tmpfs. Não compartilhou banco nem volumes com os serviços existentes.

1. Upgrade limpo de toda a cadeia até `20261108_0059` aprovado.
2. `flask_migrate.check()` retornou `No new upgrade operations detected.`
3. Dados de duas empresas comprovaram valor de OS 200, custo histórico de peças 40 (apesar de custo cadastral 999), mão de obra 60, comissão paga 8, lucro projetado 92 e margem de 46%.
4. Receitas vencidas ligadas à OS e avulsas somaram 75; a receita de 999 da outra empresa permaneceu isolada. A pagar retornou 40; prioridades retornaram uma peça e uma OS da empresa correta.
5. Inserções fictícias receberam rollback. O container e a rede temporários foram removidos com `down`, sem apagar volumes dos serviços existentes; o banco temporário estava em memória.

Artefatos: `/tmp/zokyo-mariadb-validation-20261114.yml`, `/tmp/zokyo-mariadb-validation-20261114-upgrade.log`, `/tmp/zokyo-mariadb-dashboard-smoke-20261114.py` e `/tmp/zokyo-mariadb-dashboard-smoke-20261114.log`. A primeira tentativa do smoke falhou porque a fixture inseria filhos antes de efetuar flush dos pais; a ordem da fixture descartável foi corrigida e a repetição passou. Isso não exigiu alteração do produto.

Este smoke não equivale à execução dos 1441 testes em MariaDB, a um teste de concorrência nem à homologação da migração de uma base legada real. O banco operacional não recebeu migrations nem dados de teste nesta etapa.

## Continuidade

Permanecem no checklist: cadastro independente de equipamentos, lembretes recorrentes, área web completa do cliente, modelos de laudo por equipamento/serviço, compras/estoque avançados e os demais módulos ainda não desenvolvidos. Integrações fiscal/bancária/IA exigem definição apropriada de escopo/provedor. A escolha dos documentos/provedor fiscal foi solicitada ao proprietário; ausência de resposta não foi tratada como aprovação.

SMTP/Meta/backup externo reais, produção, validações humanas, decisões comerciais/jurídicas e piloto continuam pendentes. Nenhum envio real, publicação, ativação de retenção ou alteração de produção foi executado. A cobertura técnica não encerra essas pendências.
