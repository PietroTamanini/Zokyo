# Localização física das peças

O cadastro da peça agora tem **corredor, prateleira e posição**, opcionais e independentes da localização livre antiga. É o endereço principal do cadastro da peça, não um controle de saldo por endereço, de unidade serializada ou de transferências entre depósitos. A localização de cada lote continua independente.

## Cadastro, edição e consulta

Os campos estão nos formulários completos de produto e nos modais de cadastro/edição do estoque. A listagem mostra o endereço formatado no desktop e no celular; o detalhe mostra também o texto livre preservado.

Cada campo aceita até 50 caracteres após normalização Unicode, remoção de controles, redução de espaços e conversão para maiúsculas. Os identificadores são textos: na API, enviar `"01"` para conservar zeros iniciais. Números, listas e objetos são recusados. Campos vazios ou `null` limpam o campo; campos omitidos preservam o valor anterior, inclusive em edição parcial. A localização livre antiga não é convertida automaticamente em corredor/prateleira/posição.

Editar endereço não altera quantidade, custo, lotes, reservas nem histórico de movimentação. A atualização da API registra edição no momento correto: foi corrigido um evento que antes era emitido durante a criação da peça.

## Filtros e API

`/estoque` e `/produtos` oferecem os três filtros, combinados por **E**, com correspondência exata após normalização. O filtro não faz busca por trecho nem interpreta `%` como curinga. A igualdade SQL respeita a collation do banco, incluindo suas equivalências de acentos. A paginação conserva os filtros e codifica os parâmetros na URL. Os indicadores gerais de estoque baixo/valor continuam globais para a empresa; a lista e sua contagem respeitam os filtros.

Os aliases `/api/pecas`, `/api/v1/pecas` e `/api/v1/produtos` aceitam os novos campos no POST/PUT e os mesmos filtros no GET. As respostas acrescentam `corredor`, `prateleira`, `posicao` e `localizacao_formatada`; `localizacao` continua com o texto livre. O endereço formatado usa os campos estruturados preenchidos; se nenhum estiver preenchido, mostra o texto livre.

Exemplo de corpo JSON:

```json
{"nome": "Bateria", "corredor": "A", "prateleira": "P1", "posicao": "02"}
```

As permissões existentes, CSRF, bloqueio de peças inativas/excluídas e isolamento por empresa continuam aplicáveis. Dados de outra empresa não ficam acessíveis por compartilhar um endereço. Os relatórios CSV de produtos/SKU acrescentam as três colunas ao final, preservando as posições anteriores e o escape de células de planilha.

## Banco e validação

A migration `20261114_0062_stock_location` sucede `0061`: acrescenta três colunas opcionais e índice composto por empresa/endereço. Dados antigos permanecem intactos com campos novos nulos. Downgrade recusa apagar endereços preenchidos. Aplicar a migration antes de usar o código atualizado em banco existente.

`tests/test_stock_location.py` exercita validação, normalização, edição parcial, limpeza, legado, API/tela, filtros combinados, paginação, CSV, isolamento e recusa de downgrade com dados. Três testes JavaScript adicionais verificam os campos nos modais e o escape de valores, incluídos em `npm run test:unit`; o ambiente local executou os comandos diretamente com Node, pois npm está indisponível.

`tests/mariadb_stock_location_acceptance.py` foi aprovado em MariaDB 11 descartável: upgrade limpo até `0062`, metadata sem diff, endereços/filtros/API/formulários/CSV, isolamento e fluxos anteriores de equipamentos, portal, laudos e relatórios. O backup do banco local também foi restaurado nessa instância para ensaiar a atualização `0061` → `0062`; valores e quantidades das 55 tabelas existentes foram preservados e metadata permaneceu sem diff.

O teste de produtividade recebeu relógio fixo para a massa e o filtro, eliminando dependência da divergência entre dia local e UTC após 21h no fuso desta máquina. Isso estabiliza o teste existente, sem alterar o critério do produto nesta etapa.

**Checkpoint de 2026-11-15:** banco local em `0062` e imagem daquela etapa ativada. Em 2026-11-16, o schema avançou para `20261116_0063`; consulte o [estado atual](ESTADO_ATUAL.md) e o [registro da migration](MIGRACAO_LOCAL_2026_11_16.md). Cobertura automatizada não substitui homologação com o estoque físico de uma assistência.

## Aceitação final

**Aceitação final de 2026-11-15: 1551 testes, 10 subtestes, 3 avisos conhecidos, 448,28 s; 18426/18426 linhas e 4730/4730 branches em 210 arquivos Python, 100%, zero ausências/parciais.** Modelos/serviços: 5185 linhas/1322 branches, 100%. Somente as três exclusões TYPE_CHECKING anteriores; nenhuma exclusão nova.

Dados finais exclusivos persistentes em `backups/validation-stock-20261115/`: `.coverage-python`, `coverage.json`, `coverage.txt`, `tests.log`, versões em `environment.txt`, logs de build/MariaDB/runtime e manifesto SHA-256. Diretório ignorado pelo Git e protegido (0700/arquivos 0600). [Inventário por arquivo](INVENTARIO_ESTOQUE_COBERTURA_2026_11_15.md). Nenhum dado de rodadas intermediárias foi combinado.

Ruff, compilação Python/121 templates Jinja, Bandit HIGH, sintaxe de 18 arquivos JS, 13 testes dos validadores com trava V8 e três testes novos dos modais passaram. A cobertura JS global e os testes em navegador continuam pendentes. Não foi executada a suíte inteira em MariaDB nem CI remoto.
