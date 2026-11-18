# Banco e painel local atualizados — 2026-11-15

Com a autorização existente do proprietário para continuar e aplicar migrations, o banco Compose local foi atualizado de **`20261114_0061` para `20261114_0062`**. A imagem atual do painel foi reconstruída e ativada no serviço `app`; os recursos anteriores de equipamentos, portal do cliente, laudos e relatórios também passam a estar no código em uso. Não houve publicação remota.

## Verificações e execução

- Migration ensaiada em MariaDB 11 descartável, tanto em schema limpo quanto sobre cópia restaurada do banco local. Comparação de metadata sem diferenças.
- Testes da imagem reconstruída aprovaram os fluxos anteriores e endereço/filtros/API/formulários/CSV, com dados fictícios.
- Pausa breve de app/site; novo dump consistente com rotinas, triggers, eventos e binários antes da atualização. Banco/Redis e volumes foram preservados.
- Upgrade explícito até `0062`. Hashes dos valores das colunas antigas e quantidades de registros nas **55 tabelas anteriores**, exceto controle Alembic, coincidiram antes/depois; os novos campos de endereço ficaram nulos. Metadata sem diff.
- Ativação da imagem `03a5183d05f9` no painel local e reinício do site. App, site, MariaDB e Redis ficaram saudáveis.
- `/healthz`, `/readyz`, `/cliente` e JavaScript de estoque responderam 200 no serviço em uso. O hash SHA-256 do serviço de endereços corresponde ao repositório. Scheduler e criação automática de schema permanecem desativados.
- MariaDB e rede exclusivos dos testes removidos sem apagar volumes operacionais. Nenhum cadastro fictício foi inserido no banco em uso.

## Reinicialização durante o trabalho

Uma reinicialização removeu o ambiente e os logs temporários em `/tmp` e desligou os containers. Os volumes existentes foram religados e o banco permaneceu em `0061`. A imagem que havia sido construída não iniciou na conferência; foi reconstruída integralmente, conferida e testada antes da troca. A imagem antiga `eedc9c2e9716` já não estava disponível no daemon; não declarar que existe uma tag de rollback para ela.

As evidências finais e o ambiente de testes foram refeitos após a retomada. Os artefatos finais agora ficam no projeto, fora do versionamento, para persistirem após reinicialização. A configuração `.dockerignore` também exclui `instance/` e diretórios privados de ferramentas; verificação da imagem confirmou ausência desses diretórios, `.env` e arquivos de backup.

## Evidências e limites

`backups/migration-20261114-0062/`: `before-upgrade.sql`, `rehearsal.sql`, `validation.txt`, `upgrade.log` e `manifest.json`. O programa arquivado exige origem `0061` e não deve ser reexecutado no banco atualizado.

`backups/validation-stock-20261115/`: cobertura/testes/versões, build, aceitação MariaDB, verificações do serviço em uso, Compose descartável e manifesto SHA-256. Diretórios 0700/arquivos 0600, ignorados pelo Git.

O backup SQL de manutenção é local e **não criptografado**. Não configura cópia externa, agendamento ou restauração integral de uploads/segredos/Redis. Os testes do serviço em uso foram leituras públicas e conferência técnica, sem homologação operacional com usuários ou impressoras. Integrações externas, scheduler e envios reais não foram ativados.

[Contrato de localização e aceitação completa](LOCALIZACAO_ESTOQUE.md), [atualização anterior](MIGRACAO_LOCAL_2026_11_14.md).
