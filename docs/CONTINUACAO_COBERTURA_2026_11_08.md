# Continuação da cobertura — 2026-11-08

Retomada autorizada pelo proprietário com “pode continuar”. As alterações anteriores foram preservadas. A meta geral de 100% continua aberta; o inventário atualizado está em [PROGRESSO_COBERTURA_100.md](PROGRESSO_COBERTURA_100.md).

## Falhas corrigidas

- **Onboarding:** entrada `/` colidia com o dashboard; `onboarding_data` não existia no modelo; um template chamado pelas rotas não existia e o outro tentava incluir um nome de arquivo literal com `{{ step }}`. O fluxo agora tem prefixo `/onboarding`, template funcional, navegação pelas dez etapas, rascunho persistente e cifrado, preservação de etapas anteriores e campos multivalorados. Campos são aceitos por lista explícita; senhas, tokens, campos extras e CSRF não são gravados. Etapas futuras e skips desconhecidos são recusados sem avançar o estado. As etapas 4–10 apontam para as telas existentes; o guia informa que seus rascunhos não substituem configurações feitas nessas telas.
- **Schema:** migration `20261108_0059` adiciona `configuracoes.onboarding_data`, `TEXT` no SQLite / `LONGTEXT` no MySQL, usando `EncryptedJSON` no ORM. O scanner de criptografia e o comando de recifragem incluem o novo campo. Upgrade limpo da cadeia e upgrade/downgrade específico foram testados em SQLite descartável, preservando os outros campos.
- **Administração do site:** a tela exigia contexto de empresa selecionada pelo super admin, mas não havia entrada global correspondente. Agora `/platform/companies/<id>/settings/site` fornece esse contexto com autorização global, ações explícitas e URLs que preservam a empresa selecionada. Link incluído nas configurações da empresa; leituras entram na auditoria. Administradores das assistências continuam impedidos de usar essas ações globais; CSRF e métodos HTTP são verificados.
- **Reset de demonstração:** `seed-demo --reset` falhava com chaves estrangeiras ativas porque removia OS antes de `os_pecas`. Os vínculos são removidos antes, limitados às OS da empresa demonstrativa. O teste ativa chaves estrangeiras, verifica idempotência, recuperação de administrador ausente, reset completo e preservação de cliente de outra empresa.
- **Teste operacional de laudos:** apagava o contador de uma empresa fixa. Agora cria empresa/contador descartáveis, usa limites de trabalhadores/reservas/ano e limpa somente seus próprios registros ao terminar ou falhar. Os testes preservam um contador preexistente, incluindo numeração duplicada e erro de alocação. São testes de contrato usando SQLite com um trabalhador; não equivalem à prova de row locking concorrente no MariaDB.
- **Exclusões de cobertura:** removidos os `pragma: no cover` restantes de execução defensiva. O manifesto ilegível do backup e a falha de limpeza do PDF têm testes que verificam preservação do destino, rollback, registro do aviso e manutenção da exceção original. Restam apenas as três linhas de importação para `TYPE_CHECKING`, sem execução em runtime.

## Validação

- Antes das correções do onboarding, seus nove testes iniciais falhavam; os vinte cenários atuais passaram.
- Trinta e quatro testes focados de onboarding, migration, manutenção e contrato operacional passaram; vinte testes da tela de site e autorização passaram; os dois caminhos defensivos passaram.
- A última execução integrada passou com **774 testes, zero falhas e 17 avisos em 186,05 s**. Cobertura: **90,74% das linhas / 79,52% dos branches**, em 200 arquivos; faltam **1.643 linhas e 934 branches**. Modelos/serviços: **91,63% combinado**, acima do limite de 80% do CI. Onboarding e contrato do comando operacional atingiram 100% de linhas e branches.
- Ruff, compilação Python, 111 templates Jinja, `git diff --check`, scanner de segredos em 582 arquivos textuais e Bandit no critério HIGH passaram. Duas senhas comprovadamente fictícias de testes receberam anotação local para o scanner; nenhuma credencial real foi adicionada.

## Implantação e limites

**Aplicar a migration `0059` antes de executar esta versão contra um banco existente.** Nenhuma migration foi aplicada a banco em uso nesta rodada. Docker está indisponível nesta sessão; a validação real em MariaDB e o comando de concorrência permanecem para o ambiente descartável do CI. O teste de SQLite não comprova o comportamento concorrente de outro banco.

Nenhuma mensagem real, publicação de site real, alteração de DNS remoto, expurgo ou scheduler foi executado. As credenciais e homologações externas já relacionadas no relatório de prontidão permanecem pendentes.
