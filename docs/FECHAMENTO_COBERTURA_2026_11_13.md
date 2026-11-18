# Fechamento da cobertura Python — 2026-11-13

Trabalho autorizado pelo pedido “continue agora até acabar”. **Meta concluída em uma execução completa limpa: 1430 testes aprovados, 3 avisos conhecidos, 10 subtestes, 366,52 s.** Cobertura de **100% de linhas (17806/17806) e 100% de branches (4594/4594)** em **200 arquivos**, sem ausências nem branches parciais. As únicas três linhas excluídas são imports TYPE_CHECKING em `app/models/inventario.py:31–33`, sem execução em runtime.

`coverage report --fail-under=100` e o recorte de modelos/serviços passaram. Ruff, compilação Python, Bandit HIGH, sintaxe JavaScript (17 arquivos), links Markdown locais e `git diff --check` passaram. O comando de sintaxe foi `node scripts/check-js.js`, equivalente ao script `npm test` (npm não está instalado). Os três avisos são a chave fraca intencional, ZIP duplicado de teste e depreciação de `SESSION_USE_SIGNER` ao exercitar configuração de sessão Redis sem conexão.

Aceitação: `/tmp/zokyo-acceptance100`; JSON `/tmp/zokyo-acceptance-report.json`; pytest `/tmp/zokyo-acceptance-results.log`; relatório `/tmp/zokyo-acceptance-report.txt`. Nenhum lote intermediário compõe esse conjunto. O [inventário persistente](INVENTARIO_COBERTURA_2026_11_13.md) lista todos os 200 arquivos. O CI limpa dados anteriores e exige 100% geral e no domínio; nenhum workflow remoto foi executado nesta sessão.

## Defeitos reproduzidos e corrigidos

- Restore: uma quebra de pipe era ignorada quando o cliente retornava zero, pois a verificação estava dentro do bloco que já tinha lançado exceção. Agora falha explicitamente e remove o arquivo temporário de credenciais.
- Migration `0003`: o downgrade SQLite falhava ao remover uma coluna referenciada por FK. A remoção usa batch.
- Migration `0036`: a reflexão convertia nomes de tabelas para suas primeiras letras, fazendo o guard de existência falhar. Agora compara nomes completos e tolera a reaplicação prevista pelos guards.
- Formulário de OS: Infinity no tempo de abertura gerava OverflowError. O valor passa a ser ignorado como entrada inválida.
- API de serviços/desconto: NaN/Infinity podiam ser persistidos. A validação recusa valores não finitos antes de alterar valores.
- Importação: deduplicação por nome/endereço aplicava SQL lower em ciphertext, sem encontrar registros existentes. Agora restringe a candidatos do tenant com o mesmo nome e compara endereços decifrados; outro tenant e candidatos com endereço diferente permanecem preservados.
- Garantia: o cadastro marcava como entregue uma OS não paga. Agora exige pagamento integral e encaminha entrega com prejuízo ao fluxo explícito de confirmação da OS; não cria recebimento nem altera status/data/garantia ao recusar.

## Testes e escopo

- 56 revisões Alembic com upgrade real em SQLite descartável, downgrade/reaplicação e comparação de colunas/índices, além de recusa sem alteração quando o downgrade é declarado inseguro. Guards de idempotência recebem reaplicação adicional. Backfills com dados legados verificam hashes, snapshots e triggers append-only.
- SQL de MySQL/MariaDB e rejeição de dialects sem suporte são contratos com fakes. Isso não substitui execução real nesse backend.
- Rotas, guards e APIs cobrem estados válidos/inválidos, idempotência, tenant/cliente incorreto, fila futura, falhas de banco/arquivo, corrida de symlink durante extração, publicação atômica e preservação de históricos.
- Caminhos defensivos de guards são exercitados também diretamente em contextos de request, preservando os testes integrados de autorização. Nenhuma permissão foi ampliada.
- Removidas decisões logicamente redundantes: branch de lista já provada com um elemento; fallback para dicionário fixo sempre não vazio; segunda consulta a membro de TAR já validado; guard de histórico duplicado após retorno; alternativa de movimento já excluída pela validação de enum. A limpeza da âncora temporária foi estruturada para eliminar um estado normal impossível sem alterar o tratamento de criação falha.
- `migrations/env.py` usa `db.engine`; Alembic declara `path_separator=os`. Sem migration nova nem aplicação no banco operacional.
- As únicas exclusões continuam sendo três imports TYPE_CHECKING sem efeito em runtime. A medição cobre aplicação, modelos, serviços, rotas, utilitários, scripts, migrations e inicialização/configuração, incluindo subprocessos.

Não houve integração real, envio de mensagens, expurgo, publicação ou mudança em produção. Cobertura Python não equivale a cobertura de JavaScript ou homologação comercial/jurídica.
