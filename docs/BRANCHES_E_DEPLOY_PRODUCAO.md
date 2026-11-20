# Branches e atualização de produção

## Fluxo

- `develop` recebe o trabalho em andamento e é a branch padrão do repositório.
- `prod` representa exclusivamente o código de produção do Raspberry Pi e está protegido contra pushes diretos, force-push e exclusão.
- Mudanças chegam à produção por promoção de `develop` para `prod`; não faça commits diretos em `prod`.
- O CI valida pushes e pull requests para `develop` e `prod`.
- `deploy/raspberry-pi/pull-prod.sh` busca somente `refs/heads/prod` e compara o SHA. Quando o timer for habilitado, commits em `develop` nunca atualizarão o servidor.
- A branch `prod` exige PR, os três jobs (`python`, `node`, `container-security`) e resolução de conversas antes do merge. Não exige segundo aprovador, já que o repositório tem um único proprietário.

## Inicialização segura

O repositório já está privado e as branches já foram criadas. `develop` é a branch padrão. `prod` começa em `e06252df5ae2368a3bafa16cae51123ec17f2832`, cujo único delta sobre o release ativo é a configuração do CI; o código de aplicação permanece no commit do release `20261120_4b94b78_rootfallback` (`4b94b78e6f66e2702951a9e36583e0dc43ddb139`). O marcador inicial é esse SHA de bootstrap e só deve ser instalado após conferir que o symlink ativo ainda aponta para o release indicado.

Antes de habilitar o timer no Pi:

1. Adicionar ao GitHub a chave SSH de deploy somente leitura que o instalador gerar no Raspberry.
2. Instalar o deploy idempotente, testar o fetch privado e executar uma simulação sem mudança de aplicação.
3. Conferir o backup cifrado, migrations, healthcheck e rollback; só então habilitar o timer systemd.

O workflow manual antigo de deploy Docker foi retirado porque não corresponde ao deploy nativo atual do Pi. O mecanismo é iniciado pelo Pi, sem abrir outra porta pública. O timer fica desativado até validar acesso privado ao GitHub e o ciclo de rollback. A instalação remota ainda requer uma sessão autenticada de Cloudflare Access.
