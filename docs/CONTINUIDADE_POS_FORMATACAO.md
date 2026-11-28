# Continuidade do Zokyo depois de formatar o computador

Atualizado em 28/11/2026. Este documento permite retomar o trabalho sem depender do histórico do chat. Não contém senhas, chaves, tokens nem dados pessoais de clientes.

## O que foi feito nesta etapa

- Auditado o banco antigo `CPlus.FDB` da DJ-Tech e importados os registros suportados pelo Zokyo.
- Removidos os registros criados manualmente pela conta admin da DJ-Tech: 1 cliente, 1 peça e 1 OS, além de 1 vínculo de peça, 1 notificação, 1 lote, 2 movimentos de estoque e 1 histórico da OS. Os eventos append-only de auditoria permaneceram.
- A ficha manual de cliente também existia no CPlus. A linha manual foi removida e a ficha da origem foi importada novamente para não perder o dado legado.
- Preenchidos telefone e endereço vazios da configuração DJ-Tech a partir do cadastro da empresa CPlus. O banco antigo não tinha CNPJ.
- Feitos backups MariaDB criptografados antes e depois da limpeza. Os serviços reportaram sucesso e verificaram descriptografia e hash. O backup criptografado do storage também foi executado depois de guardar o arquivo CPlus no Pi; verificou descriptografia, hash e manifesto.
- Conferidos vínculos entre OS, clientes e históricos, isolamento da Respawn Tech, integridade da cadeia de auditoria e saúde de Zokyo/MariaDB. `/healthz` e `/readyz` passaram.
- Removidos os ZIPs, CSVs e a cópia de inspeção temporária do PC e do Raspberry depois de verificar o backup persistente.

## Estado final da DJ-Tech

- 165 clientes, 8 peças, 187 OS, 3 fornecedores, 13 transações, 4 compras com 4 linhas.
- A importação também trouxe 158 históricos de laudo; 19 laudos vazios foram ignorados.
- Nenhuma OS ou histórico órfão foi encontrado. A Respawn Tech não foi alterada.
- A ficha do cliente CPlus `00000001` foi reimportada após remover a versão manual duplicada.

## Arquivo CPlus e backups

- Cópia privada persistente no Raspberry: `/home/tamanini/sites/Zokyo/instance/legacy-imports/djtech/CPlus.FDB`, permissão `600`.
- Backup cifrado do storage do Zokyo: criado em 28/11/2026, após a cópia do Firebird para `instance`. O serviço terminou com `Result=success` e verificou o arquivo cifrado. Os backups MariaDB ficam no diretório de backups privado do Pi.
- O CPlus original e uma cópia protegida também ainda estavam no computador na última verificação. A cópia do Pi já foi conferida por SHA-256 contra a original; portanto, o PC não é a única cópia.
- Nenhum banco, exportação CSV ou dado de cliente foi colocado no GitHub. O storage criptografado do Pi usa a chave mantida no servidor; não copiar nem publicar essa chave.
- A restauração completa de MariaDB e do storage criptografado ainda precisa ser ensaiada em destino isolado.

## O que falta na migração CPlus

Os dados a seguir permanecem na cópia Firebird preservada. Não foram convertidos porque o Zokyo não tem modelos equivalentes suficientes e uma conversão por aproximação poderia duplicar ou distorcer valores:

- 13 linhas de venda (`MOVENDAPROD`).
- 13 registros de caixa (`CAIXA`), 11 movimentos de pagamento (`MOVIMENTOCAIXA`) e 11 documentos de caixa.
- 5 registros de comissão.
- 1 ajuste de estoque e sua linha (`ACERTO`/`ACERTOPRODUTO`).

Para completar isso, primeiro mapear as relações, datas, tipos, cancelamentos e valores contra as telas e entidades corretas do Zokyo; depois preparar importação reversível, preview e reteste de saldos. A documentação detalhada está em [MIGRACAO_DJTECH_CPLUS_2026_11_28.md](MIGRACAO_DJTECH_CPLUS_2026_11_28.md).

## GitHub e branches

- Repositório: `PietroTamanini/Zokyo`, **privado**; branch padrão `develop`.
- Código do importador CPlus está no commit `8176b44` de `develop`.
- O relatório desta migração e este documento estão publicados em `develop`. A branch `prod` é separada e a publicação de produção segue o fluxo de commits nela; os commits deste documento não alteraram código de runtime nem foram implantados.
- Depois de formatar, autenticar no GitHub com uma conta autorizada e clonar o repositório. Não versionar `CPlus.FDB`, backups, `.env`, chaves SSH, tokens ou arquivos do diretório `instance`.
- A configuração local de SSH usada para alcançar o Raspberry não fica no GitHub. Será necessário recriar o acesso SSH/Cloudflare de forma segura; não colocar senhas ou chaves privadas neste arquivo.

## Retomar o trabalho

1. Entrar na mesma conta/workspace do ChatGPT e procurar o chat salvo. A documentação descreve chats salvos dentro de projetos e transcritos do Codex, mas não confirma se esta conversa específica ligada a um diretório local continuará disponível depois de formatar. Por segurança, usar este documento e o repositório como contexto durável. [Projetos e chats — ChatGPT Learn](https://learn.chatgpt.com/docs/projects).
2. Clonar `develop` do repositório privado e abrir o diretório local `Zokyo` no Codex.
3. Ler `IA.md`, `oque_falta.md` e `docs/CHECKLIST_FUNCIONALIDADES.md`; estes documentos guardam o histórico técnico e a lista geral de pendências.
4. Reconfigurar acesso SSH ao Pi sem copiar segredos para o repositório.
5. Próximas prioridades: ensaiar restauração de backups; desenhar e testar o mapeamento seguro dos registros CPlus restantes; continuar homologação real de OS, financeiro/caixa e integrações conforme o checklist.

## Limites conhecidos

- As verificações feitas nesta etapa foram direcionadas à importação, integridade de dados, isolamento de tenant e disponibilidade. Não equivalem a um teste ponta a ponta de todas as telas ou funcionalidades do Zokyo.
- Não houve teste completo de restauração de backup.
- A lista funcional geral, incluindo integrações e homologações pendentes, está em [oque_falta.md](../oque_falta.md), [IA.md](../IA.md) e [CHECKLIST_FUNCIONALIDADES.md](CHECKLIST_FUNCIONALIDADES.md).
