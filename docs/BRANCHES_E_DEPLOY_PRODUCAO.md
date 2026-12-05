# Branches e atualização de produção

## Fluxo

- `develop` recebe o trabalho em andamento e é a branch padrão do repositório.
- `prod` representa exclusivamente o código de produção do Raspberry Pi e está protegido contra pushes diretos, force-push e exclusão.
- Mudanças chegam à produção por promoção de `develop` para `prod`; não faça commits diretos em `prod`.
- O CI valida pushes e pull requests para `develop` e `prod`.
- `deploy/raspberry-pi/pull-prod.sh` busca somente `refs/heads/prod` e compara o SHA. Commits em `develop` nunca atualizam o servidor.
- A branch `prod` exige PR, os três jobs (`python`, `node`, `container-security`) e resolução de conversas antes do merge. Não exige segundo aprovador, já que o repositório tem um único proprietário.

## Inicialização segura

O repositório já está privado e as branches já foram criadas. `develop` é a branch padrão. `prod` começa em `e06252df5ae2368a3bafa16cae51123ec17f2832`, cujo único delta sobre o release ativo é a configuração do CI; o código de aplicação permanece no commit do release `20261120_4b94b78_rootfallback` (`4b94b78e6f66e2702951a9e36583e0dc43ddb139`). O marcador inicial do Pi é esse SHA de bootstrap. Instalador, chave read-only e timer foram configurados; o timer está ativo e seu primeiro fetch/no-op passou. O release servido permaneceu inalterado.

Antes de habilitar o timer no Pi:

1. Promover mudanças testadas de `develop` para `prod` por pull request.
2. Em cada SHA novo de `prod`, o timer cria um release isolado, salva backup cifrado, aplica migrations, reinicia o serviço e valida `/readyz`.
3. Se o serviço não ficar saudável, o symlink do código retorna ao release anterior; o banco nunca é revertido automaticamente.

O deploy é iniciado pelo próprio Pi, sem abrir outra porta pública. O workflow manual antigo de deploy Docker foi retirado porque não correspondia ao deploy nativo. O acesso ao GitHub via deploy key read-only, a simulação do fetch, a execução no-op via systemd e o timer de um minuto foram validados. Mudanças apenas em testes, documentação e CI avançam o marcador sem restart; mudanças em `app`, `migrations`, `scripts`, configuração WSGI/Gunicorn ou dependências iniciam o deploy. O caminho de sucesso e o rollback após falha de healthcheck foram simulados em diretório descartável; não foi feito deploy de novo código nem migration real nesta configuração.
