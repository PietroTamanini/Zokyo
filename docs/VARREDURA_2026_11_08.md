# Varredura e correções — 2026-11-08

Revisão de código, testes, páginas em navegador, migrations, Compose, dependências e contratos de CI/release. As 26 falhas Python conhecidas no início foram tratadas. Os testes de navegador usaram banco isolado em `/tmp`, contas fictícias e integrações externas desligadas.

## Correções

| Área | Problema e correção |
|---|---|
| Super admin e 2FA | A exigência de 2FA redirecionava para uma tela bloqueada ao próprio administrador. Permitidas as funções da própria conta; regressão ativa TOTP obrigatório, confirma acesso ao painel e recusa revogação de sessão de outro usuário. |
| Autorização global | Allowlist, middleware e auditoria tinham critérios diferentes. Unificados em `can_manage_platform`, preservando o bloqueio de contas vinculadas a assistências. |
| Planos | Rotas de edição/exclusão bloqueadas ao super admin. Corrigidas e testadas, incluindo auditoria com escopo global. |
| Permissões | A tela antiga era bloqueada ao tenant, sem fluxo global por empresa. Adicionado editor nas configurações da assistência; leitura/alteração e auditoria respeitam a empresa selecionada. |
| Templates | API inacessível ao super admin e sem destino obrigatório. Empresa explícita na criação/listagem; versões de uma empresa não desativam templates de outra. |
| Auditoria | Eventos globais caíam no fallback da empresa 1. Agora usam escopo nulo; operações por empresa e eventos de segundo fator mantêm o escopo correto. |
| Domínios | `TenantSiteError` era usado sem importação, causando `NameError`. Import corrigido. |
| JSON e CSRF | Arrays, valores escalares e tokens de tipo incorreto podiam causar 500. Validação de objeto JSON e de tipo do token retorna 400 controlado; webhook Meta conserva a verificação própria de assinatura. |
| Números | Planos, indicadores, peças e lotes aceitavam `NaN`, infinito ou valores incompatíveis com o banco. Adicionados finitude, limites de preço e limite de quantidade. |
| Precisão MariaDB | Colunas não comportavam os percentuais aceitos no produto. Migration `0058` amplia hospedagem para `NUMERIC(6,2)` e margem para `NUMERIC(7,2)`. Downgrade recusa truncamento. |
| Sites e HTTP | CSS/JS publicados exigiam login; fallback de assets escondia respostas 405. Assets agora são públicos apenas no site resolvido/publicado; rotas POST mantêm 405 e API inexistente mantém 404. |
| ZIPs | Pasta raiz misturada a arquivos soltos podia desalinhá-los; ZIP corrompido deixava resíduos. Rejeitados caminhos absolutos, duplicados, extensos e raízes ambíguas; limpeza na falha e suporte correto a `INDEX.HTML`. Traversal e symlink continuam bloqueados. |
| Indexação | HTML estático de desenvolvimento/teste recebe `X-Robots-Tag: noindex, nofollow`. |
| Layout móvel | Descendentes posicionados das tabelas alargavam o documento. Wrapper agora fornece contexto de posicionamento, conservando a rolagem da tabela. |
| Contraste | Indicadores indigo e datas de atraso foram ajustados por tema; OS e kanban passaram novamente no axe-core. |
| CSP | Progresso, retenção, consulta pública, publicação de site e operações usavam estilos/handlers inline bloqueados. Substituídos por progresso nativo, CSS e scripts autorizados por nonce. A CSP não foi relaxada. |
| Acessibilidade | Rótulo da chave manual de 2FA associado explicitamente ao campo. |
| Demonstração | `seed-demo`, com credenciais conhecidas, agora recusa produção antes de acessar o banco. |
| CI/release | Atualizados os contratos fictícios de WhatsApp/Redis, instalação pelo lock de produção e caminho absoluto do SQLite em `RUNNER_TEMP`. |
| Testes/lint | Separadas contas globais/tenant e usadas publicações ZIP reais nas fixtures. Preservados testes de negação e isolamento; corrigidos imports e nomes sem reduzir regras do Ruff. |

## Evidências

| Verificação | Resultado |
|---|---|
| Python completo | **424 aprovados; zero falhas** |
| Cobertura do CI | **87% geral e 87% modelos/serviços**; limites exigidos de 65% e 80% aprovados |
| Navegador: páginas públicas | 20 aprovados nos cinco viewports |
| Navegador: painel global | 28 aprovados; 2 cenários de menu não aplicáveis ao viewport |
| Navegador: assistência | 160 cenários aplicáveis aprovados, incluindo repetição dos 8 inicialmente falhos; 5 cenários de gaveta não aplicáveis |
| Navegador: operação global/CSP/axe | 5 aprovados nos cinco viewports |
| Verificações administrativas adicionais | 24/24 em 320 e 1366 px: configurações, permissões, notificações, privacidade, pedidos, incidentes, governança, retenção, operações, auditoria, 2FA e sessões |
| JavaScript | 17 arquivos validados por `node scripts/check-js.js` |
| Templates | Compilação Jinja e testes das páginas alteradas aprovados |
| Ruff | Sem erros |
| Segredos | 565 arquivos de conteúdo verificados com a baseline; fixtures/placeholders confirmados receberam exceções pontuais, e o scanner atualizou a baseline. Validação com cópia temporária para preservar o staging do usuário |
| Dependências Python de produção | 50 auditadas; nenhuma vulnerabilidade conhecida encontrada |
| Dependências JavaScript de teste | `npm audit`: zero vulnerabilidades |
| Bandit | Critério de alta severidade do CI aprovado; avisos menores revisados abaixo |
| MariaDB | `0058` aplicada e schema sem operações pendentes; hospedagem 1000%, margem 10000% e mensalidade máxima preservados sem truncamento em teste real |
| Carga local | 150/150 HTTP 200 em `/healthz`; p95 1,888 s, máximo 1,993 s nesta máquina |
| Criptografia/auditoria | Zero legados/ilegíveis nas colunas cobertas; cadeia operacional local vazia (`GENESIS`), sem alegar validação do histórico de outro ambiente |

São 213 cenários de navegador aplicáveis e 24 verificações adicionais. Os 7 skips são condicionais do comportamento de gaveta conforme o viewport, não testes que falharam e foram desativados. Os casos corrigidos mantiveram as asserções de runtime, overflow e acessibilidade.

A varredura completa do Bandit retornou três avisos médios e um baixo: duas consultas em `privacy_encryption_audit.py` usam tabelas/colunas de inventário constante; a leitura MySQL em `external_database_importer.py` usa identificador do catálogo com escape de crases; a senha conhecida de `seed-demo` fica restrita à demonstração fora de produção. Não foram adicionadas supressões para esconder os avisos.

## Reprodução

```bash
python -m pytest -q
ruff check app tests scripts
python -m compileall -q app migrations tests scripts
node scripts/check-js.js
bandit -q -r app scripts -x tests -lll
pip-audit -r requirements-prod.lock
flask --app wsgi:app db check
flask --app wsgi:app privacy-encryption-audit --strict
```

Specs de navegador: `tests/e2e/`. Executar conta fictícia de assistência e conta fictícia de plataforma separadamente; nunca usar o banco operacional. Registros descartáveis do teste numérico MariaDB foram removidos.

## Fora da validação local

Continuam pendentes credenciais/conta/número/templates e webhook HTTPS da Meta, SMTP real, host/domínio/HTTPS de produção, alertas, backup offsite com restore no ambiente alvo e homologação operacional/jurídica. Não houve envio real, ativação de scheduler/eliminação LGPD, publicação jurídica ou implantação comercial. Veja [WHATSAPP.md](WHATSAPP.md) e [GO_LIVE.md](GO_LIVE.md).
