# Atualização autorizada do banco local — 2026-11-14

O proprietário autorizou expressamente a migration nesta continuação. O MariaDB do Compose local `zokyo` foi atualizado de `20261108_0058` até **`20261114_0061`**. Não foi atualizado um ambiente remoto.

| Revisão | Alteração |
| --- | --- |
| `0059` | Campo opcional para rascunho de onboarding |
| `0060` | Cadastro de equipamentos e vínculo opcional nas OS |
| `0061` | Categorias opcionais de equipamento/serviço em modelos e serviço em laudos |

## Procedimento executado

1. Conferência da revisão `0058` e dos serviços locais saudáveis.
2. Dump consistente com transação, rotinas, triggers, eventos e valores binários. Diretório local restrito a `0700`, arquivos a `0600`, ignorado pelo Git.
3. Restauração da cópia em MariaDB 11 separado, em tmpfs e rede exclusiva. Para preservar os definidores dos triggers, a restauração precisou do administrador temporário: o usuário comum foi recusado com erro de privilégio `SET USER`. Não foram removidos os definidores nem os triggers para contornar o erro.
4. Ensaio do upgrade até `0061`, comparação dos registros e `flask_migrate.check()` sem novas operações.
5. Pausa de `app` e `djtech`, mantendo banco e Redis ligados. Novo dump consistente com a aplicação pausada.
6. Aplicação explícita até `0061` por container de manutenção com código atual montado para leitura, scheduler e criação automática de tabelas desabilitados. Sem recriar a imagem da aplicação.
7. Conferência de revisão, hashes dos valores das colunas antigas e quantidades de registros nas **54 tabelas anteriores**, desconsiderando somente a tabela de controle Alembic. Todas as comparações coincidiram. Os novos campos permaneceram nulos e a tabela nova de equipamentos vazia.
8. Comparação de metadata sem diferenças. Reinício dos mesmos containers de aplicação/site. `/healthz` retornou 200; `app`, `djtech`, banco e Redis ficaram saudáveis.
9. Remoção do banco e rede exclusivos do ensaio, sem apagar volumes operacionais.

Os hashes foram calculados por registro e consolidados com ordenação, sem registrar nomes, documentos, textos livres ou valores pessoais nos logs. A conferência compara valores de colunas existentes, sem presumir igualdade de bytes físicos dos arquivos do banco.

## Evidências locais protegidas

Diretório `backups/migration-20261114-0061/`, fora do versionamento:

- `before-upgrade.sql`: backup final anterior à migration, com a aplicação pausada;
- `rehearsal.sql`: backup restaurado e migrado no ensaio isolado;
- `validation.txt`: programa de conferência e upgrade, com guarda de revisão inicial `0058`;
- `upgrade.log`: resultado do upgrade e das verificações;
- `manifest.json`: tamanhos e SHA-256 dos artefatos.

O programa operacional foi guardado como evidência, não como migration reutilizável. Ele recusa revisão diferente de `0058`; não deve ser executado novamente no banco atualizado. Não executar downgrade para tentar voltar a um estado anterior após novos cadastros.

## Limites

Este é um backup local de manutenção em SQL, **sem criptografia e sem cópia externa**. Permissões locais não substituem criptografia. O ensaio prova restauração do dump em banco separado e preservação dos registros durante estas três migrations; não é recuperação integral do serviço com uploads, Redis, segredos, DNS ou disponibilidade de produção. Não foram testadas escritas de consentimento na cópia, que preservou definidores do ambiente original.

A atualização do schema foi aplicada; os containers em uso continuaram com suas imagens anteriores. A publicação do código atual e das alterações posteriores dos relatórios não foi realizada nesta etapa. Banco compatível não significa implantação de todas as funcionalidades do repositório.

Backup externo criptografado, agendamento, alertas, política de retenção e homologação comercial continuam pendentes. [Runbook geral de backup e restauração](BACKUP_RESTORE.md).
