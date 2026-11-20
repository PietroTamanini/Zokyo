# Branches e atualização de produção

## Fluxo

- `develop` recebe o trabalho em andamento e é a branch padrão do repositório.
- `prod` representa exclusivamente o código de produção do Raspberry Pi.
- Mudanças chegam à produção por promoção de `develop` para `prod`; não faça commits diretos em `prod`.
- O CI valida pushes e pull requests para `develop` e `prod`.
- O Raspberry Pi deve buscar somente `refs/heads/prod`, em intervalo curto, e iniciar um deploy quando o SHA mudar. Commits em `develop` nunca atualizam o servidor.

## Inicialização segura

O primeiro ponteiro de `prod` deve corresponder ao release atualmente ativo no Pi: `20261120_4b94b78_rootfallback` (`4b94b78e6f66e2702951a9e36583e0dc43ddb139`). Se a configuração do CI for adicionada depois desse commit, comparar os arquivos de aplicação e tratar essa revisão apenas como bootstrap; não atualizar o marcador de versão implantada sem conferir o hash do código efetivamente servido.

Antes de habilitar o timer no Pi:

1. Tornar o repositório privado e criar uma chave SSH de deploy somente leitura para o Raspberry.
2. Criar e validar `develop` e `prod`; exigir pull request e CI aprovado para atualizar `prod`.
3. Instalar um deploy idempotente, com lock, backup cifrado antes de migrations, healthcheck e rollback do symlink do release em falha.
4. Fazer um ensaio sem mudança de aplicação; só então habilitar a verificação periódica de `prod`.

O GitHub Actions atual não consegue alcançar diretamente o SSH do Pi: o serviço aceita conexões na LAN e o alias remoto exige Cloudflare Access interativo. O mecanismo planejado é iniciado pelo Pi, sem abrir outra porta pública. O timer não deve ser ativado antes de conferir o backup, o acesso privado ao GitHub e o rollback.
