# Zokyo

Sistema multiempresa para assistencias tecnicas, desenvolvido com Flask, SQLAlchemy, MariaDB e Redis. Inclui clientes, ordens de servico, estoque, financeiro, laudos tecnicos, PDFs, portal do cliente, relatorios, PWA, WhatsApp opcional, RBAC, 2FA, LGPD operacional e preparacao SaaS.

Estado local de 2026-11-17: migration `20261116_0066`, compras internas, atribuição técnica, itens de serviço/ranking estimado e registro central de modelos tenant ativos. A métrica de rentabilidade requer homologação financeira. Suíte integral: 1.647 testes, cobertura 100% em 19.114 linhas e 4.912 branches. [Auditoria multiempresa e SQL](docs/ESCOPO_TENANT_CENTRAL.md), [serviços e critérios](docs/RENTABILIDADE_SERVICOS.md), [estado](docs/ESTADO_ATUAL.md), [evidências da migration](docs/MIGRACAO_LOCAL_2026_11_16_0066.md).

## Inicio rapido com Docker (opcional)

Requisitos: Docker Desktop com Compose. O Compose local sobe MariaDB, Redis, painel Flask e site publico.

```bash
docker compose up -d --build
docker compose run --rm app flask --app wsgi:app db upgrade
docker compose run --rm app flask --app wsgi:app seed-system
```

Abra `http://127.0.0.1:8000`. Na primeira instalacao, use a tela de primeiro acesso para criar a organizacao e o administrador.

Verifique o ambiente:

```bash
docker compose ps
curl http://127.0.0.1:8000/healthz
curl http://127.0.0.1:8000/readyz
```

## Desenvolvimento local no Windows

Requisitos: Python 3.11+, MariaDB 11 e Node.js 20 apenas para WhatsApp/E2E.

```bash
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env
python -m flask --app wsgi:app db upgrade
python -m flask --app wsgi:app seed-system
python -m flask --app wsgi:app run --debug
```

Ative o MySQL/MariaDB local antes das migrations. No Linux/macOS, use `source .venv/bin/activate` e copie o arquivo com `cp`.

## Configuracao

Use `.env.example` em desenvolvimento e `.env.production.example` como referencia de producao. Nunca versione `.env`, tokens, bancos, uploads ou logs de importacao.

Obrigatorias em producao:

- `FLASK_ENV=production`
- `SECRET_KEY` aleatoria e persistente
- `DATABASE_URL`
- `ENCRYPTION_SALT` aleatorio em Base64

Consulte [Configuracao](docs/CONFIGURACAO.md), [Deploy](docs/DEPLOY.md) e [Seguranca](docs/SEGURANCA.md).

## Banco e migrations

O schema e gerenciado exclusivamente pelo Alembic. Nao execute `db.create_all()` nem scripts SQL manuais em ambientes reais.

```bash
flask --app wsgi:app db upgrade
flask --app wsgi:app db current
flask --app wsgi:app db check
```

Instalacoes novas executam a cadeia Alembic iniciada pela baseline consolidada em `migrations/versions/`, seguida das evolucoes incrementais.

## Testes e qualidade

**Última aceitação (2026-11-17):** 1.647 testes Python e 10 subtestes; cobertura combinada 100% em 224 arquivos (19.114 linhas, 4.912 branches). Schema local em `20261116_0066`; hashes das 58 tabelas existentes foram preservados na aplicação da migration. [Estado atual](docs/ESTADO_ATUAL.md), [auditoria multiempresa](docs/ESCOPO_TENANT_CENTRAL.md), [serviços](docs/RENTABILIDADE_SERVICOS.md).

Os registros de aceitação abaixo são checkpoints históricos anteriores, não o estado atual do schema ou da imagem.

**Aceitação anterior:** 1546 testes Python, 100% de linhas e branches em 208 arquivos. Relatórios corrigem lucro projetado e tempo médio, com composição em tela/Excel/PDF. [Critérios e evidências](docs/RELATORIOS_METRICAS.md).

**Banco local — 2026-11-14:** migration autorizada de `0058` até `0061` concluída, com backup, restauração ensaiada, integridade conferida e serviços saudáveis. As imagens em uso não foram reconstruídas. [Procedimento e limites](docs/MIGRACAO_LOCAL_2026_11_14.md).

**Checkpoint histórico dos modelos de laudo:** 1544 testes Python, 100% de linhas e branches em 208 arquivos. Categorias de equipamento/serviço, seleção automática e fotos obrigatórias por perfil. Naquela etapa a migration `0061` ainda era exigida; o banco atual já avançou para `20261116_0064`. [Regras e evidências](docs/MODELOS_LAUDO.md).

Área do cliente de 2026-11-14: **1536 testes Python, 100% de linhas e branches em 207 arquivos**. `/cliente` oferece histórico, cobranças, PDF e solicitação de atendimento. A API de histórico exige chaves de finalidade `client`, emitidas pela ficha da OS. [Contrato, compatibilidade e evidências](docs/AREA_CLIENTE.md). Não houve migration naquela etapa; migrations posteriores até `20261116_0064` foram aplicadas ao banco local.

Recursos internos de 2026-11-14: **1491 testes Python, 100% de linhas e branches em 205 arquivos**. Cadastro de equipamentos, manutenção local, validade, produtividade e comparativos implementados e verificados em SQLite e MariaDB descartável. Naquela rodada a migration `0060` ainda não fora aplicada ao banco operacional; esse estado foi substituído pelas atualizações posteriores. [Evidências e limites](docs/RECURSOS_INTERNOS_2026_11_14.md), [equipamentos/manutenção](docs/EQUIPAMENTOS_MANUTENCAO.md) e [checklist geral](docs/CHECKLIST_FUNCIONALIDADES.md).

Continuação de 2026-11-14: **1441 testes Python aprovados, 100% de linhas e branches em 201 arquivos**. Dashboard executivo implementado e correções de autorização/período/contas a pagar verificadas. Os validadores e o indicador de senha têm 13 testes JavaScript e 100% de linhas, branches e funções nos dois arquivos; os demais módulos JS ainda não têm cobertura completa. Upgrade limpo/schema e smoke dos indicadores passaram em MariaDB descartável. Veja [checklist funcional revisado](docs/CHECKLIST_FUNCIONALIDADES.md) e [evidências e limites](docs/CONTINUACAO_FUNCIONALIDADES_2026_11_14.md).

Estado verificado em 2026-11-13: **1430 testes Python aprovados, 100% de linhas e branches em 200 arquivos**, incluindo scripts, migrations e subprocessos. Ruff, compilação, Bandit HIGH e sintaxe JavaScript passaram; o CI exige 100%. Veja [evidências e limites da validação](docs/FECHAMENTO_COBERTURA_2026_11_13.md). Migrations foram exercitadas em SQLite descartável; MariaDB e integrações reais continuam sujeitos à homologação. A migration `20261108_0059` já existente deve ser aplicada antes de usar esta versão contra banco existente; ela não foi aplicada ao banco operacional nesta rodada.

```bash
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q app migrations wsgi.py
npm test
```

Auditoria visual autenticada:

```bash
set E2E_EMAIL=admin@empresa.com
set E2E_PASSWORD=senha-de-teste
npm run test:e2e
```

Os testes nunca devem usar credenciais ou mensagens reais.

## Producao

O Compose de producao possui MariaDB, Redis, migracao controlada, Gunicorn, scheduler dedicado e Nginx. O WhatsApp usa link manual seguro ou a Meta WhatsApp Cloud API oficial.

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

Configure HTTPS no proxy externo e segredos fora do reposititorio. Consulte [Deploy](docs/DEPLOY.md), [Backup e restore](docs/BACKUP_RESTORE.md) e [Observabilidade](docs/OBSERVABILIDADE.md).

## Estrutura

- `app/models`: entidades e constraints ORM.
- `app/routes`: blueprints HTML e API.
- `app/services`: regras de negocio e integracoes.
- `app/templates`, `app/static`: interface e PWA.
- `migrations`: cadeia Alembic.
- `scripts`: backup, restore, auditoria e testes operacionais.
- `tests`: testes unitarios, integracao e Playwright.
- `docs`: arquitetura, rotas, permissoes e operacao.

## Documentacao

- [Memória técnica para IAs](IA.md)
- [Arquitetura](docs/ARQUITETURA.md)
- [Laudos](docs/LAUDOS.md)
- [API](docs/API.md)
- [Rotas](docs/ROTAS.md)
- [Permissoes](docs/PERMISSOES.md)
- [SaaS e LGPD](docs/SAAS.md)
- [Checklist de go-live](docs/GO_LIVE.md)
- [Política de suporte e operação](docs/SUPORTE_OPERACAO.md)
- [Backup e restore](docs/BACKUP_RESTORE.md)
- [Recuperação de desastre](docs/DISASTER_RECOVERY.md)
- [Observabilidade](docs/OBSERVABILIDADE.md)
- [Pendencias atuais](oque_falta.md)
- [Estado atual](docs/ESTADO_ATUAL.md)
- [Design system](DESIGN.md)
- [Homologacao e evidencias](docs/HOMOLOGACAO_EVIDENCIAS.md)
- [Decisoes externas](docs/DECISOES_EXTERNAS.md)

A licenca juridica ainda depende de decisao do proprietario. Nao presuma permissao de redistribuicao ate essa definicao.
