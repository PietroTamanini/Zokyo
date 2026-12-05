# Migração CPlus para DJ-Tech

Data: 28/11/2026

Tenant: DJ-Tech (`organization_id=2`)

Fonte: banco Firebird CPlus, preservado fora do repositório

## Dados importados

| Entidade | Criados na importação | Observação |
| --- | ---: | --- |
| Clientes | 164 inicialmente; 1 ficha duplicada foi reimportada após a limpeza manual | 165 no estado final |
| Fornecedores | 3 |  |
| Peças de estoque | 8 | Produtos antigos marcados como serviço não foram tratados como estoque |
| Ordens de serviço | 187 |  |
| Históricos de laudo | 158 | 19 linhas de laudo da origem estavam vazias |
| Lançamentos financeiros | 2 | Contas a pagar |
| Vendas | 11 | Totais financeiros, sem linhas de produto |
| Compras | 4, com 4 linhas | Estoque atual veio do saldo da origem, sem somar compras históricas de novo |
| Itens de OS | 11 | Peças/serviços e valores preservados conforme o mapeamento disponível |

O preview não encontrou registros inválidos. Um segundo preview confirmou que os dados importados eram reconhecidos como duplicados, sem reaplicação.

## Remoção dos dados manuais solicitada pelo proprietário

Foram removidos 1 cliente, 1 peça e 1 OS criados manualmente pela conta admin da DJ-Tech, além de 1 vínculo de peça, 1 notificação, 1 lote, 2 movimentos de estoque e 1 histórico da OS. Os eventos append-only foram preservados e uma entrada de auditoria registrou a limpeza.

O cliente manual também correspondia à ficha `00000001` do CPlus. A ficha manual foi apagada e o registro da origem foi reimportado; assim, os dados legados permanecem completos e a origem do registro agora é a migração.

## Estado final e validações

- 165 clientes, 8 peças, 187 OS, 3 fornecedores, 13 transações, 4 compras e 4 linhas de compra.
- Nenhuma OS sem cliente do mesmo tenant; nenhum histórico sem OS do mesmo tenant.
- Nenhuma dependência restante dos IDs manuais removidos.
- Respawn Tech permaneceu sem alterações.
- A cadeia de auditoria continuou íntegra.
- Zokyo e MariaDB ativos; `/healthz` respondeu `ok` e `/readyz` respondeu `ready`.
- Backups MariaDB criptografados antes e depois da limpeza terminaram com sucesso e validaram a descriptografia pelo hash do dump. A restauração completa ainda não foi testada.
- Telefone e endereço da configuração DJ-Tech foram preenchidos a partir do registro de empresa CPlus, somente nos campos que estavam vazios. O cadastro antigo não continha CNPJ.

## Registros CPlus ainda sem mapeamento seguro

A origem tem 13 linhas de venda (`MOVENDAPROD`), 13 movimentos de caixa (`CAIXA`), 11 movimentos de pagamento (`MOVIMENTOCAIXA`), 11 documentos de caixa, 5 comissões e um ajuste de estoque com uma linha. O Zokyo não possui entidades equivalentes para todos esses detalhes. Eles não foram convertidos em vendas, sessões/fechamentos de caixa, comissões ou movimentos de estoque porque faltam relações e saldos históricos que permitam uma conversão sem suposições. A cópia Firebird preserva o restante dos dados para uma futura migração com mapeamento próprio.

## Segurança e limites

Este relatório contém apenas contagens e identificadores estruturais. O arquivo CPlus, CSVs de clientes, credenciais e backups de banco não devem ser adicionados ao GitHub, mesmo com o repositório privado. O arquivo fonte e cópias devem permanecer em armazenamento privado, com acesso restrito. Nenhum dado pessoal de cliente foi incluído neste documento.

A cópia `CPlus.FDB` também foi transferida para o armazenamento privado persistente do Raspberry (`instance/legacy-imports/djtech/CPlus.FDB`), com permissão `600`; o SHA-256 foi conferido contra a cópia local. Em 28/11/2026 às 15:37 (-03), o serviço de backup privado criou um arquivo cifrado AES-256-GCM do diretório de storage, incluindo essa cópia; a rotina verificou descriptografia, hash e manifesto. A restauração completa do storage ainda não foi ensaiada. Após validar esse backup, o ZIP normalizado, os CSVs de staging e a cópia de inspeção foram removidos dos diretórios temporários do PC e do Pi. A cópia CPlus original permanece no diretório privado do Pi e dentro do backup cifrado; nenhum arquivo bruto ou CSV com dados de clientes foi enviado ao GitHub.
