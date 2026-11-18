# Retomada da cobertura — 2026-11-08

## Meta concluída — 2026-11-13

**Estado final: 1430 testes aprovados, 3 avisos conhecidos, 10 subtestes, 366,52 s.** Execução completa limpa com **100% de linhas (17806/17806) e 100% de branches (4594/4594)** em **200 arquivos Python**; **zero linhas ausentes, zero branches ausentes e zero parciais** no JSON, inclusive no recorte de modelos/serviços. Somente três imports TYPE_CHECKING continuam excluídos. CI limpa dados anteriores e exige 100% geral e no domínio.

Ruff, compilação Python, Bandit HIGH, sintaxe dos 17 arquivos JavaScript e `git diff --check` passaram. [Fechamento com correções e limites](FECHAMENTO_COBERTURA_2026_11_13.md); [inventário final dos 200 arquivos](INVENTARIO_COBERTURA_2026_11_13.md). Dados exclusivos: `/tmp/zokyo-acceptance100`, JSON `/tmp/zokyo-acceptance-report.json`, testes `/tmp/zokyo-acceptance-results.log`. Nenhum lote intermediário compõe a aceitação. Não houve execução de workflow remoto, migration operacional ou integração real. **A meta Python está encerrada; os checkpoints abaixo são históricos e a cobertura JS não foi medida.**

## Terceira continuação — 2026-11-13

**Checkpoint histórico: 1184 testes aprovados, 2 avisos conhecidos, 10 subtestes, 272,46 s.** Cobertura: **96,57% de linhas (17191/17801)** e **91,48% de branches (4197/4588)**; combinada **95,53%**, domínio **99,40% combinado**. Restam **610 linhas e 391 branches**. O [inventário atualizado](INVENTARIO_COBERTURA_2026_11_13.md) reflete esta execução, em 200 arquivos, com apenas três exclusões `TYPE_CHECKING`. Ruff, compilação Python, links locais e `git diff --check` aprovados.

Sete casos falharam antes da correção da classificação financeira genérica: tabela `contas_pagar` sem tipo era tratada como receita; tipos desconhecidos também eram convertidos silenciosamente em receita. O tipo agora é inferido pelo nome da tabela quando ausente/vazio; tipo explícito reconhecido prevalece e tipo desconhecido exige revisão antes de qualquer gravação. Os testes com SQLite descartável verificam prévia, gravação, repetição sem duplicação, outra empresa preservada e contagens completas mesmo com amostra de dez registros. Também cobrem dependências opcionais ausentes e perfil explícito para tabela sem nome reconhecido. Regras/aliases em [importação](IMPORTACAO_COBERTURA_2026_11_08.md).

Dados finais `/tmp/zokyo-round3-final`, JSON `/tmp/zokyo-round3-report.json`, saída `/tmp/zokyo-round3-results.log`. Nenhuma migration, integração real ou operação de produção. **A meta global de 100% continua aberta.**

## Segunda continuação — 2026-11-13

**Checkpoint histórico: 1158 testes aprovados, 2 avisos conhecidos, 10 subtestes, 286,33 s.** Cobertura: **96,52% de linhas (17172/17792)** e **91,29% de branches (4183/4582)**; combinada **95,45%**, domínio **99,11% combinado**. Restam **620 linhas e 399 branches**. O [inventário atualizado](INVENTARIO_COBERTURA_2026_11_13.md) substitui a tabela histórica abaixo para escolher o próximo lote. Escopo de 200 arquivos e três exclusões `TYPE_CHECKING` preservados; Ruff, compilação Python e `git diff --check` aprovados.

Foram reproduzidas três falhas antes da correção: resumo do cliente incluindo despesas internas e listas de compras/cobranças incluindo receitas de OS excluídas. `app/routes/client_api.py` agora filtra receita e OS não excluída na consulta financeira compartilhada, mantendo empresa/cliente explícitos. Os testes verificam listas e detalhes por ID, isolamento de outro cliente/tenant, vínculos inconsistentes e preservação dos registros internos. Outros casos cobrem tokens expirados/revogados, OS/cliente ausente ou incompatível, fontes de token aceitas, criação de OS negada sem efeito, resposta JSON de permissão negada e auditoria com âncora explícita sem gravação. Não houve migration, envio real, scheduler ou mudança operacional.

Dados finais `/tmp/zokyo-round2-final`, JSON `/tmp/zokyo-round2-report.json`, testes `/tmp/zokyo-round2-results.log`. **100% global continua pendente.**

## Continuação — 2026-11-13

**Rodada final completa: 1133 aprovados, 2 avisos conhecidos, 10 subtestes, 264,77 s.** Linhas: **96,43% (17156/17792), 636 ausentes**. Branches: **91,01% (4170/4582), 412 ausentes**. Combinada: **95,32%** em 200 arquivos; modelos/serviços: **99,09% combinada**. Apenas três linhas `TYPE_CHECKING` excluídas. Ruff em `app tests scripts`, compilação Python e `git diff --check` aprovados. Nenhuma nova exclusão ou redução de limiar.

Dados finais de coverage: `/tmp/zokyo-continuacao-final-20261113`; JSON com inventário atual: `/tmp/zokyo-coverage-report-20261113.json`; resultado de testes: `/tmp/zokyo-test-results-20261113.log`. O inventário de linhas ao final deste documento continua sendo o snapshot histórico de 2026-11-08; usar o JSON final para escolher o próximo lote. A versão de coverage instalada nesta sessão é 7.17.3, e diferenças em denominadores não devem ser interpretadas isoladamente como remoção de código.

O webhook `app/routes/whatsapp.py` atingiu **100% de linhas e branches** na execução focada de `tests/test_whatsapp_delivery.py` (**21 aprovados**). Foram acrescentados 12 casos para configuração ausente, corpo acima de 1 MiB, envelope inválido e conteúdo aninhado/timestamps malformados. A preservação da notificação e a ausência de auditoria de entrega indevida são verificadas no banco descartável.

A reprodução completa inicial encontrou **1129 aprovados e 4 falhas**, todas no lote anterior `test_coverage_batch2_routes.py`: fixture com `Notification.body` inexistente; colisão do ID fixo 11 com o administrador global; comparação de operação com o campo `descricao` da auditoria; redirecionamentos anteriores ao guard ABAC. Corrigidos somente os testes, usando payload/chave de idempotência, ID gerado pelo banco, `operacao` e destinos atuais `/platform`/`/app`. Após correções, **41 testes** dos dois arquivos envolvidos passaram juntos; os **8 testes** do primeiro lote também passaram após limpeza dos imports sinalizados pelo Ruff.

As medições focadas usam `/tmp/zokyo-webhook-coverage`; a reprodução inicial completa usa `/tmp/zokyo-continuacao-20261113`. Não combinar essa reprodução anterior às correções com a rodada final. O ambiente virtual `/tmp/zokyo-validation-venv` foi criado nesta sessão com os requisitos de produção e desenvolvimento. Nenhuma integração real, migration operacional ou scheduler foi executado.

Os números e a tabela de 2026-11-08 abaixo são históricos. **A meta global de 100% permanece aberta.**

O proprietário autorizou executar agora. **A meta geral de 100% ainda não foi atingida.** Este arquivo substitui o inventário histórico de linhas do [plano anterior](PLANO_COBERTURA_100.md), cujas referências mudaram com as correções.

## Resultado confirmado

- Suíte completa: **1093 aprovados**, sem falhas, 2 avisos, 10 subcasos, **244.57 s**.
- **Linhas: 94.48%** — 16822/17805; **983 ausentes**.
- **Branches: 85.93%** — 3953/4600; **647 ausentes**.
- Combinada: **92.72%** em **200 arquivos Python**; três imports `TYPE_CHECKING` não executáveis ficam fora.
- Modelos e serviços: **96,07% combinada**. CI mantém 65% geral e 80% no domínio.
- Ruff, compilação Python, Bandit HIGH e `git diff --check` passaram antes desta rodada.
- `tenant_site_service.py`, `inventario_fisico.py`, `app/routes/privacy.py` e `app/routes/inventario_fisico.py` estão em **100% de linhas e branches**.
- Auditoria antiga encaminha para `/logs`; menu global usa `/platform/audit`.
- **100% global segue pendente.**
## Correções reproduzidas por testes nesta retomada

1. Calendário financeiro: “hoje” começava no horário da consulta; quarto trimestre gerava mês 13; trimestre anterior errava início/fim/ano. **27 falhas** reproduzidas antes da correção; **96 combinações de calendário** aprovadas depois.
2. Totais financeiros ignoravam o `organization_id` solicitado em consultas sem contexto HTTP: somavam empresas distintas. Filtros explícitos agora isolam receitas, despesas e recebíveis; intervalos usam fim exclusivo, evitando contar a mesma entrada em períodos consecutivos.
3. Leitura de tabelas SQLite montava SQL sem `SELECT`. Corrigida e validada com banco real descartável, inclusive identificador contendo aspas.
4. Importação sem contexto HTTP usava escopo incorreto ao detectar duplicados, criar registros e escrever log. O tenant do administrador agora é explícito em clientes, peças, OS, histórico, transações, duplicados e log. Regressão preserva cliente homônimo de outra empresa.
5. Workbooks XLSX em leitura somente deixavam de ser fechados. Agora são fechados em `finally`.
6. Proxy DJ Tech: `OPTIONS` externo chamava método inexistente; Content-Length inválido/negativo encerrava a conexão e o corpo não tinha limite; indisponibilidade upstream não retornava resposta controlada. Agora responde 405/400/413/502 conforme o cenário, com limite de 1 MiB.
7. Assinaturas Asaas: respostas JSON fora do formato e detalhes de erro malformados causavam exceções inesperadas. São tratados como erro do provedor. Resposta sem ID de assinatura deixa de alterar o estado local para assinatura supostamente criada.
8. Benchmark criava sessão sem os campos de atividade/versão necessários, medindo redirecionamentos de login. Sessão corrigida e respostas autenticadas verificadas. Benchmark com dados sintéticos passa a recusar `FLASK_ENV=production` antes de criar a aplicação.

Os demais testes novos exercitam falhas e preservação de dados em backup/restore, metadata, âncoras, DNS, S3, criptografia, credenciais, limites HTTP e fallback/repetição limitada de rate limit. Nenhuma chamada real para Meta, SMTP, Cloudflare ou S3 foi realizada; os testes de transportes usam fakes. Nenhum scheduler/expurgo foi ativado.

## Medição e reprodução

`.coveragerc` ativa branches, subprocessos, dados paralelos, caminhos relativos e descoberta de arquivos Python sem importação. `COVERAGE_PROJECT_ROOT` mantém a raiz correta também quando o subprocesso muda de diretório; `tests/conftest.py` o define para os filhos. O coverage mínimo foi elevado para 7.10, versão que oferece o patch de subprocessos. O CI agora executa `coverage combine` antes de reportar.

Na raiz, com as dependências de desenvolvimento instaladas:

```bash
export COVERAGE_PROJECT_ROOT="$PWD"
export DATABASE_URL='sqlite:///:memory:'
export REDIS_URL=''
export SCHEDULER_ENABLED=false
python -m coverage erase
python -m coverage run -m pytest -q
python -m coverage combine
python -m coverage json -o coverage.json
python -m coverage report
python -m coverage report --include='app/models/*,app/services/*' --fail-under=80
```

A medição desta sessão usa `/tmp/zokyo-coverage100/` para os bancos de coverage e saídas de teste. O inventário abaixo é persistente no repositório. Não combinar dados antigos após editar o código: os números de linha podem deixar de corresponder.

## Trabalho ainda necessário

- Cobrir as linhas e branches inventariados abaixo, priorizando autorização, privacidade, importação e rotas de operação. Uma lacuna de cobertura **não prova um defeito**; reproduzir o comportamento e afirmar efeitos/preservação de dados.
- `scripts/test_laudo_concurrency.py` agora tem testes de contrato com empresa descartável e contador preexistente preservado. A prova concorrente em MariaDB continua no CI; Docker está indisponível nesta sessão.
- **Somente três linhas de `TYPE_CHECKING` permanecem excluídas**, em `app/models/inventario.py:31–33`, sem execução em runtime. As exclusões defensivas de PDF e manifesto foram removidas e os caminhos receberam testes.
- O relatório mede **Python**. A cobertura automatizada de JavaScript continua sem instrumentação; os testes anteriores de navegador e sintaxe não equivalem a 100% de cobertura JS.
- Avisos atuais: chave fraca intencional no teste de configuração e ZIP duplicado construído para validar rejeição. Os quinze avisos legados de `Query.get()` foram eliminados com a API atual de leitura por ID.
- Credenciais Meta/SMTP/Asaas de produção, entrega real de WhatsApp, storage remoto e aprovações operacionais/documentais LGPD seguem fora da homologação local. Cobertura não comprova funcionamento dessas contas externas.

## Inventário completo de lacunas Python

Snapshot do relatório consolidado; recalcular após alterações. Branch negativo significa saída da função indicada por sua linha inicial. A tabela contém **todas** as linhas e arestas ausentes, sem omitir arquivo para aumentar percentual.

| Arquivo | Linhas % | Branches % | Linhas ausentes | Branches ausentes (origem→destino) |
|---|---:|---:|---|---|
| `app/routes/pages.py` | 93.25 | 83.50 | 155, 245, 301, 551, 567, 583–584, 586, 636, 641, 669–670, 695, 853, 1188, 1204–1206, 1245, 1265–1266, 1272–1274, 1325, 1344, 1420, 1456, 1590, 1662–1663, 1670, 1675, 2017–2018, 2034, 2106, 2131–2132, 2180, 2273–2274, 2284–2286, 2322–2325, 2363, 2393, 2395, 2397, 2414, 2470, 2513, 2515, 2537, 2553, 2570, 2574, 3277, 3378, 3448–3449, 3454–3456, 3458–3459, 3526–3527, 3735, 3798, 3860, 3920–3921, 3966–3967, 3984–3990, 4127–4128, 4201–4202, 4302–4303, 4385–4386, 4624, 4631, 4641, 4647, 4657, 4663, 4670, 4674, 4684, 4691, 4713, 4742–4743, 4773–4774 | 154→155, 170→175, 244→245, 300→301, 303→305, 305→307, 307→309, 550→551, 566→567, 585→586, 635→636, 640→641, 694→695, 739→742, 757→761, 843→846, 852→853, 865→1015, 1204→1205, 1204→1206, 1244→1245, 1271→1272, 1324→1325, 1343→1344, 1412→1420, 1455→1456, 1529→1535, 1589→1590, 1661→1662, 1662→1661, 1662→1663, 1669→1670, 1671→1673, 1673→1676, 1674→1675, 1701→1703, 2016→2017, 2033→2034, 2105→2106, 2130→2131, 2150→2158, 2179→2180, 2203→2201, 2279→2286, 2320→2322, 2323→2324, 2323→2325, 2362→2363, 2392→2393, 2394→2395, 2396→2397, 2413→2414, 2415→2427, 2469→2470, 2512→2513, 2514→2515, 2523→2526, 2536→2537, 2552→2553, 2569→2570, 2573→2574, 2623→2630, 2638→2645, 2683→2786, 2708→2706, 2891→2889, 2960→2966, 3276→3277, 3377→3378, 3432→3434, 3447→3448, 3457→3458, 3504→3506, 3525→3526, 3734→3735, 3797→3798, 3859→3860, 3919→3920, 3965→3966, 4126→4127, 4200→4201, 4301→4302, 4384→4385, 4440→4442, 4623→4624, 4630→4631, 4640→4641, 4646→4647, 4656→4657, 4662→4663, 4669→4670, 4673→4674, 4683→4684, 4687→4690, 4690→4691, 4712→4713, 4740→4742 |
| `app/routes/platform.py` | 80.73 | 67.19 | 108, 124, 127, 133, 149–150, 293, 295, 415–416, 502–505, 511, 517–524, 529–537, 543–553, 560, 567–568, 591–596, 609–614, 651–657, 675, 678, 681, 684–685, 704–706, 716, 728–730, 743–745 | 107→108, 123→124, 126→127, 132→133, 292→293, 294→295, 518→519, 518→520, 546→547, 546→548, 559→560, 563→567, 652→653, 652→654, 655→656, 655→657, 674→675, 677→678, 680→681, 683→684, 715→716 |
| `app/routes/os.py` | 90.59 | 84.21 | 81, 140, 167, 169, 197, 200–207, 214, 217–223, 271, 491, 567–568, 570, 573, 776, 784, 789–790, 804–805, 807, 809, 822, 827, 843, 847, 866–867, 894–895 | 80→81, 135→137, 139→140, 166→167, 168→169, 200→201, 200→207, 217→218, 217→223, 270→271, 490→491, 506→531, 536→540, 569→570, 572→573, 731→741, 733→741, 775→776, 783→784, 806→807, 808→809, 841→851, 842→843, 846→847 |
| `app/__init__.py` | 92.44 | 90.58 | 66–68, 75, 120–123, 188, 277–279, 350–351, 394, 412, 473, 514, 670, 686, 690, 796, 798, 800–806, 812–814, 816 | 65→66, 119→120, 187→188, 213→216, 349→350, 393→394, 411→412, 471→473, 513→514, 805→saída(791), 805→806, 812→813, 812→814 |
| `app/routes/client_api.py` | 84.08 | 76.60 | 30, 49, 53, 167, 193, 197, 201–208, 225, 276, 280, 391–393, 418, 423, 453, 477–480, 496–499 | 29→30, 44→49, 52→53, 166→167, 192→193, 196→197, 200→201, 206→207, 206→208, 221→225, 275→276, 279→280, 389→391, 417→418, 422→423, 451→453, 476→477, 478→479, 478→480, 495→496, 497→498, 497→499 |
| `app/routes/configuracoes.py` | 87.50 | 77.78 | 28, 31, 36, 45, 63, 93–94, 136, 171–172, 194–195, 228–229, 249–250, 252–253, 255–256, 258–259, 318, 324–325, 352–353, 361 | 27→28, 30→31, 32→36, 43→45, 62→63, 105→107, 134→136, 170→171, 193→194, 226→228, 248→249, 251→252, 254→255, 257→258, 317→318, 360→361 |
| `app/routes/cash.py` | 67.65 | 33.33 | 47–48, 50, 58–59, 73–77, 121–127, 129–130, 134, 157–158, 160, 176–177 | 49→50, 75→76, 75→77, 123→124, 123→129, 125→126, 125→127, 159→160 |
| `app/services/external_database_importer.py` | 95.67 | 91.84 | 358, 451, 524, 532, 631–632, 634, 643–644, 646, 683, 1076–1077, 1118, 1198, 1212, 1260, 1266, 1269, 1272–1273 | 156→158, 169→171, 342→344, 346→348, 357→358, 450→451, 503→509, 512→514, 583→575, 596→588, 618→620, 620→612, 630→631, 633→634, 635→628, 642→643, 645→646, 647→640, 682→683, 1196→1213, 1197→1198, 1211→1212, 1259→1260 |
| `app/utils/whatsapp.py` | 80.12 | 72.73 | 43, 46, 51, 102–103, 123, 130, 150–155, 160–167 | 42→43, 45→46, 50→51, 67→69, 122→123, 129→130, 151→152, 151→153, 160→161, 160→162, 163→164, 163→165 |
| `app/routes/importacao.py` | 88.65 | 85.71 | 71, 98–99, 117, 127–130, 136, 173–174, 218–219, 225, 227–228, 238–239, 271–272 | 40→44, 69→71, 116→117, 128→129, 128→130, 224→225 |
| `migrations/versions/20260909_0019_add_scaling_indexes.py` | 56.86 | 25.00 | 24–28, 53–66 | 19→saída(15), 27→saída(23), 27→28 |
| `migrations/versions/20260731_0011_add_blind_indexes.py` | 58.70 | 100.00 | 41–43, 45–51, 53–61 | — |
| `migrations/versions/20261106_0041_add_privacy_controls.py` | 59.52 | 100.00 | 59–75 | — |
| `migrations/versions/20260731_0008_reconcile_order_archive_schema.py` | 29.27 | 7.14 | 13–21, 27–28, 38–42 | 16→17, 16→21, 17→18, 17→19, 19→16, 19→20, 25→27, 27→saída(24), 27→28, 38→39, 38→40, 41→saída(37), 41→42 |
| `migrations/versions/20260925_0026_add_tenant_sites.py` | 50.00 | 25.00 | 17–19, 23–25, 29–31, 94–96, 98–101 | 40→saída(34), 98→saída(93), 98→99 |
| `app/services/billing.py` | 82.14 | 70.00 | 80, 88, 91–95, 118, 138–143, 175 | 79→80, 87→88, 89→91, 91→92, 91→93, 93→94, 93→96, 117→118, 137→138, 139→140, 139→141, 141→142, 141→144, 159→saída(148), 174→175 |
| `migrations/versions/20260729_0003_add_os_number_and_archive.py` | 53.12 | 31.82 | 27, 29, 31, 33, 40, 42, 44, 48–55 | 26→27, 28→29, 30→31, 32→33, 39→40, 41→42, 43→44, 49→50, 49→52, 50→49, 50→51, 53→saída(47), 53→54, 54→53, 54→55 |
| `migrations/versions/20260731_0010_encrypt_sensitive_text_fields.py` | 61.11 | 100.00 | 37–40, 42–46, 48–49, 51–53 | — |
| `app/utils/permissions.py` | 91.21 | 88.04 | 366, 405, 408–409, 415, 467, 482, 487, 506, 526, 576–578 | 365→366, 404→405, 414→415, 466→467, 481→482, 486→487, 505→506, 525→526, 575→576, 576→577, 576→578 |
| `scripts/backup_secure.py` | 77.65 | 50.00 | 35, 54, 70–72, 83–89, 93 | 34→35, 53→54, 85→86, 85→87, 87→88, 87→89 |
| `app/services/tenant_site_bundle.py` | 84.62 | 70.37 | 37, 39, 52, 68, 71, 74, 89, 94, 111, 122, 133, 136 | 36→37, 38→39, 51→52, 67→68, 70→71, 73→74, 81→88, 84→88, 88→89, 93→94, 108→110, 110→111, 121→122, 132→133, 135→136, 146→148 |
| `migrations/versions/20260911_0022_add_tenant_domain_fields.py` | 61.97 | 31.82 | 51, 63–73 | 31→33, 33→35, 35→37, 37→40, 42→44, 44→47, 50→51, 65→66, 65→67, 67→68, 67→69, 71→saída(62), 71→72, 72→71, 72→73 |
| `migrations/versions/20261102_0036_add_inventory_schema.py` | 58.62 | 25.00 | 89–91, 95–103 | 21→39, 39→62, 62→86, 88→89, 97→98, 97→100, 98→97, 98→99, 100→saída(94), 100→101, 102→saída(94), 102→103 |
| `app/routes/auth.py` | 95.54 | 90.00 | 94, 122–123, 126–128, 146, 195–196, 198, 209 | 93→94, 121→122, 124→126, 194→195, 197→198, 208→209, 212→223, 241→250, 302→312 |
| `migrations/versions/20260907_0016_remove_whatsapp_gateway_config.py` | 45.45 | 12.50 | 22–28, 32–35 | 20→22, 22→23, 22→27, 24→25, 24→26, 27→saída(15), 27→28 |
| `app/services/cash.py` | 86.18 | 81.25 | 25–28, 44, 85, 104, 110, 139, 150, 181 | 43→44, 103→104, 109→110, 138→139, 149→150, 180→181 |
| `migrations/env.py` | 61.90 | 16.67 | 16–20, 26–27, 38, 45–46, 58 | 16→17, 16→20, 18→19, 18→20, 57→58 |
| `migrations/versions/20261106_0046_subject_request_history.py` | 68.75 | 60.00 | 48–50, 63, 67–73 | 47→48, 48→saída(23), 48→49, 55→63 |
| `app/services/domain_resolution.py` | 84.56 | 76.09 | 39, 56–57, 59, 63, 116–118, 168, 182 | 38→39, 55→56, 56→57, 56→59, 62→63, 116→117, 116→118, 166→175, 167→168, 181→182, 204→206 |
| `app/routes/whatsapp.py` | 82.35 | 76.47 | 28, 36, 39, 44, 48, 53, 56, 60, 63–64 | 27→28, 35→36, 38→39, 43→44, 47→48, 52→53, 55→56, 58→60 |
| `app/services/audit_integrity.py` | 80.00 | 73.33 | 19–20, 30, 80–86 | 18→19, 29→30, 45→51, 65→75, 82→83, 82→84, 84→85, 84→86 |
| `migrations/versions/20260731_0012_archive_products_services.py` | 64.29 | 100.00 | 32–36, 38–42 | — |
| `app/admin/plans.py` | 88.24 | 78.57 | 33, 79, 84, 87, 97, 112, 114, 124, 152 | 32→33, 76→78, 78→79, 83→84, 86→87, 96→97, 111→112, 113→114, 123→124 |
| `migrations/versions/20260928_0032_add_cash_closure.py` | 55.88 | 25.00 | 84–92 | 21→50, 50→saída(16), 87→88, 87→90, 90→saída(83), 90→91 |
| `migrations/versions/20261106_0045_incident_revisions.py` | 66.67 | 50.00 | 39, 46–48, 61, 65–68 | 38→39, 45→46, 46→saída(24), 46→47, 53→61 |
| `app/utils/production_readiness.py` | 91.11 | 87.10 | 138, 140, 148–149, 151, 156, 162, 168 | 121→124, 137→138, 139→140, 144→150, 150→151, 155→156, 161→162, 167→168 |
| `app/services/tenant_provisioning.py` | 94.14 | 88.46 | 54, 62–64, 119, 123, 152–153 | 53→54, 58→62, 88→92, 118→119, 122→123, 149→152 |
| `migrations/versions/20261106_0043_serial_audit_chain.py` | 56.67 | 16.67 | 36, 42–45, 50, 55, 68 | 35→36, 43→44, 43→50, 44→45, 44→55 |
| `migrations/versions/20261106_0048_consent_evidence.py` | 62.50 | 50.00 | 20–22, 35, 39–42 | 19→20, 20→saída(15), 20→21, 27→35 |
| `migrations/versions/20260909_0017_add_performance_indexes.py` | 65.22 | 100.00 | 58–65 | — |
| `migrations/versions/20260730_0005_add_configurable_order_options.py` | 60.53 | 33.33 | 30–32, 34–37 | 21→20, 25→saída(18), 31→32, 31→34, 35→saída(29), 35→36, 36→35, 36→37 |
| `migrations/versions/20260926_0030_add_tenant_site_content_fields.py` | 71.15 | 20.00 | 55–57, 59–60, 77–78 | 24→saída(22), 36→saída(31), 59→saída(54), 59→60, 60→saída(54), 60→77, 77→60, 77→78 |
| `migrations/versions/20261106_0044_audit_append_only.py` | 64.00 | 50.00 | 17–19, 24, 41, 45–46 | 16→17, 29→41 |
| `migrations/versions/20260911_0024_allow_platform_admin_without_tenant.py` | 72.41 | 50.00 | 25, 42–47 | 24→25 |
| `app/utils/auth.py` | 93.10 | 86.96 | 81, 83, 96–97, 169, 187 | 80→81, 82→83, 95→96, 129→138, 168→169, 186→187 |
| `migrations/versions/20260911_0021_add_multi_tenant_query_indexes.py` | 66.67 | 37.50 | 70–75 | 64→62, 71→saída(69), 71→72, 73→71, 73→74 |
| `app/models/configuracao.py` | 92.19 | 77.78 | 50–51, 55, 58, 62, 75 | 54→55, 57→58, 61→62, 74→75 |
| `app/routes/usuarios.py` | 96.79 | 94.59 | 33–37, 330 | 31→33, 34→35, 34→36, 329→330 |
| `scripts/restore_database.py` | 94.44 | 90.48 | 63, 67, 73, 112–113, 156 | 62→63, 66→67, 72→73, 155→156 |
| `migrations/versions/20261102_0038_align_runtime_schema.py` | 55.00 | 25.00 | 18, 25, 35–37, 44 | 16→18, 35→36, 35→37 |
| `migrations/versions/20260901_0015_saas_recurring_billing.py` | 70.00 | 100.00 | 25–30 | — |
| `migrations/versions/20260927_0031_add_tenant_site_diferencias.py` | 63.33 | 25.00 | 31–35 | 25→saída(22), 26→saída(22), 33→saída(30), 33→34, 34→saída(30), 34→35 |
| `migrations/versions/20260729_0002_add_payment_gateway_fields.py` | 65.52 | 37.50 | 35, 39–42 | 34→35, 40→saída(38), 40→41, 41→40, 41→42 |
| `migrations/versions/20260729_0004_add_public_branding_fields.py` | 65.52 | 37.50 | 31, 35–38 | 30→31, 36→saída(34), 36→37, 37→36, 37→38 |
| `app/admin/organizations.py` | 95.05 | 91.30 | 54–56, 175, 182 | 72→74, 88→91, 174→175, 181→182 |
| `migrations/versions/20261106_0042_incident_timeline.py` | 72.22 | 100.00 | 24–28 | — |
| `app/utils/rate_limit.py` | 95.49 | 87.50 | 280–283 | 86→88, 94→102, 96→98, 127→129, 245→259, 276→279, 279→280, 320→323 |
| `app/utils/pdf_gen.py` | 97.89 | 93.18 | 80, 115–116, 162 | 79→80, 114→115, 118→128, 123→125, 130→132, 161→162 |
| `scripts/backup_storage.py` | 93.79 | 88.10 | 32, 88, 91, 100 | 31→32, 87→88, 90→91, 99→100, 103→106 |
| `migrations/versions/20261102_0037_reconcile_schema.py` | 69.23 | 33.33 | 42–43, 47–48 | 19→39, 41→42, 47→saída(46), 47→48 |
| `migrations/versions/20260911_0023_add_platform_admin_flag.py` | 70.83 | 25.00 | 30–33 | 24→saída(22), 31→saída(29), 31→32 |
| `migrations/versions/20261107_0052_encrypt_notifications.py` | 82.50 | 70.00 | 39, 42, 47, 56 | 38→39, 41→42, 46→47 |
| `migrations/versions/20261108_0057_whatsapp_delivery.py` | 71.43 | 0.00 | 26–28, 30 | 28→saída(25), 28→30 |
| `migrations/versions/20260924_0025_link_notifications_to_orders.py` | 75.00 | 100.00 | 34–37 | — |
| `app/services/payment_gateways.py` | 94.55 | 80.36 | 82, 108, 179 | 81→82, 107→108, 178→179, 193→195, 195→197, 197→199, 199→201, 201→203, 203→205, 263→270, 344→346 |
| `app/services/laudos.py` | 98.46 | 95.08 | 507–509 | 385→382, 506→507, 508→509, 508→510, 600→618, 680→682 |
| `migrations/versions/20260731_0009_add_search_performance_indexes.py` | 70.37 | 37.50 | 40–42 | 35→34, 40→saída(39), 40→41, 41→40, 41→42 |
| `app/admin/operations.py` | 85.37 | 50.00 | 34, 36, 39 | 33→34, 35→36, 38→39 |
| `app/routes/laudos.py` | 98.26 | 93.48 | 80, 115, 498 | 79→80, 114→115, 497→498 |
| `app/routes/pecas.py` | 97.68 | 95.00 | 40, 170, 202 | 39→40, 169→170, 201→202 |
| `migrations/versions/20260730_0006_add_entry_checklist_options.py` | 72.73 | 25.00 | 25–27 | 20→saída(18), 26→saída(24), 26→27 |
| `migrations/versions/20260731_0007_add_os_part_purchase_link.py` | 72.73 | 25.00 | 25–27 | 20→saída(18), 26→saída(24), 26→27 |
| `app/utils/import_files.py` | 88.89 | 90.00 | 25, 34–35 | 24→25 |
| `migrations/versions/20261106_0047_subject_identity_evidence.py` | 78.57 | 100.00 | 22–24 | — |
| `migrations/versions/20261107_0050_subject_export_evidence.py` | 78.57 | 100.00 | 22–24 | — |
| `app/routes/public_site.py` | 95.05 | 89.29 | 38, 76 | 18→20, 37→38, 75→76 |
| `app/admin/security.py` | 87.50 | 66.67 | 35, 41 | 34→35, 40→41 |
| `app/routes/site_config.py` | 97.59 | 90.91 | 31, 33 | 27→33, 30→31 |
| `app/services/inventory.py` | 94.94 | 90.91 | 35, 37 | 34→35, 36→37 |
| `app/services/privacy_deadlines.py` | 85.19 | 75.00 | 12, 36 | 11→12, 35→36 |
| `migrations/versions/20260718_0001_initial_mysql_schema.py` | 97.12 | 0.00 | 849, 892 | 849→saída(848), 849→892 |
| `migrations/versions/20261105_0039_add_tenant_site_bundles.py` | 77.78 | 0.00 | 25–26 | 25→saída(24), 25→26 |
| `app/services/platform_settings.py` | 81.25 | 50.00 | 12–13 | 19→21 |
| `app/models/inventario.py` | 96.43 | 100.00 | 85, 164 | — |
| `app/routes/logs.py` | 97.26 | 100.00 | 44–45 | — |
| `app/services/privacy.py` | 98.83 | 100.00 | 280–281 | — |
| `migrations/versions/20260901_0014_add_order_labor_cost.py` | 83.33 | 100.00 | 21–22 | — |
| `migrations/versions/20260910_0020_harden_laudo_counter_tenant_fk.py` | 81.82 | 100.00 | 25–26 | — |
| `migrations/versions/20261106_0040_add_site_hosting_pricing.py` | 83.33 | 100.00 | 21–22 | — |
| `migrations/versions/20261107_0051_notification_redaction.py` | 83.33 | 100.00 | 21–22 | — |
| `app/models/evento_log.py` | 95.35 | 78.57 | 99 | 65→67, 91→93, 98→99 |
| `app/services/password_reset.py` | 95.18 | 81.25 | 65 | 64→65, 100→102, 103→105 |
| `app/routes/portal.py` | 96.67 | 75.00 | 135 | 120→127, 134→135 |
| `app/routes/transacoes.py` | 98.99 | 97.44 | 48 | 47→48, 98→105 |
| `app/utils/operational_metrics.py` | 96.43 | 91.67 | 26 | 25→26, 32→28 |
| `app/routes/public_tracking.py` | 88.89 | 75.00 | 23 | 22→23 |
| `app/services/notifications.py` | 98.51 | 96.67 | 80 | 79→80 |
| `app/services/order_notifications.py` | 93.94 | 83.33 | 27 | 26→27 |
| `app/services/portal.py` | 96.88 | 93.75 | 66 | 65→66 |
| `app/services/privacy_encryption_audit.py` | 94.59 | 90.00 | 53 | 52→53 |
| `app/utils/request_data.py` | 92.00 | 87.50 | 22 | 21→22 |
| `dj-tech/server.py` | 96.97 | 92.86 | 68 | 67→68 |
| `migrations/versions/20261102_0034_add_onboarding_step.py` | 86.67 | 50.00 | 27 | 19→saída(16) |
| `migrations/versions/20261102_0035_add_onboarding_completed.py` | 86.67 | 50.00 | 27 | 19→saída(16) |
| `scripts/backup_offsite.py` | 98.85 | 98.08 | 137 | 136→137 |
| `scripts/provision_runtime_db.py` | 96.15 | 93.75 | 60 | 59→60 |
| `app/models/empresa.py` | 94.44 | 100.00 | 24 | — |
| `app/models/tenant_site.py` | 97.78 | 100.00 | 75 | — |
| `migrations/versions/20260901_0013_snapshot_os_part_cost.py` | 90.91 | 100.00 | 25 | — |
| `migrations/versions/20260909_0018_add_order_financial_index.py` | 88.89 | 100.00 | 23 | — |
| `migrations/versions/20261102_0033_add_platform_settings.py` | 90.00 | 100.00 | 28 | — |
| `migrations/versions/20261106_0049_encrypt_privacy_fields.py` | 95.00 | 100.00 | 41 | — |
| `migrations/versions/20261107_0053_clear_legacy_rate_keys.py` | 88.89 | 100.00 | 22 | — |
| `migrations/versions/20261107_0054_pseudonymize_login_attempts.py` | 96.43 | 100.00 | 52 | — |
| `migrations/versions/20261107_0055_encrypt_session_signature_metadata.py` | 98.11 | 100.00 | 76 | — |
| `migrations/versions/20261107_0056_platform_session_retention.py` | 90.00 | 100.00 | 31 | — |
| `app/config/branding.py` | 93.33 | 62.50 | — | 88→92, 92→94, 94→97 |
| `app/routes/fornecedores.py` | 97.62 | 91.18 | — | 32→34, 38→40, 50→52 |
| `app/utils/email_delivery.py` | 94.44 | 75.00 | — | 23→25, 26→28 |
| `scripts/backup_database.py` | 98.98 | 95.24 | — | 59→52, 261→263 |
| `scripts/benchmark_performance.py` | 98.77 | 95.00 | — | 129→133, 159→saída(61) |
| `app/cli.py` | 99.67 | 98.81 | — | 160→152 |
| `app/models/platform_setting.py` | 95.00 | 50.00 | — | 21→24 |
| `app/routes/relatorios.py` | 99.37 | 94.44 | — | 89→100 |
| `app/services/message_templates.py` | 97.30 | 87.50 | — | 29→25 |
| `app/services/retention.py` | 98.70 | 95.83 | — | 124→129 |
| `app/services/user_sessions.py` | 98.31 | 91.67 | — | 64→saída(63) |
| `app/utils/observability.py` | 96.77 | 75.00 | — | 28→30 |
| `app/utils/security.py` | 98.48 | 93.75 | — | 75→74 |
| `scripts/audit_anchor.py` | 98.75 | 94.44 | — | 65→67 |
| `scripts/backup_crypto.py` | 99.09 | 95.45 | — | 84→86 |
| `app/admin/__init__.py` | 100.00 | 100.00 | — | — |
| `app/admin/constants.py` | 100.00 | 100.00 | — | — |
| `app/admin/dashboard.py` | 100.00 | 100.00 | — | — |
| `app/config/__init__.py` | 100.00 | 100.00 | — | — |
| `app/extensions.py` | 100.00 | 100.00 | — | — |
| `app/models/__init__.py` | 100.00 | 100.00 | — | — |
| `app/models/billing.py` | 100.00 | 100.00 | — | — |
| `app/models/cash.py` | 100.00 | 100.00 | — | — |
| `app/models/cliente.py` | 100.00 | 100.00 | — | — |
| `app/models/coleta.py` | 100.00 | 100.00 | — | — |
| `app/models/defeito_padrao.py` | 100.00 | 100.00 | — | — |
| `app/models/fornecedor.py` | 100.00 | 100.00 | — | — |
| `app/models/inventory.py` | 100.00 | 100.00 | — | — |
| `app/models/laudo.py` | 100.00 | 100.00 | — | — |
| `app/models/message_template.py` | 100.00 | 100.00 | — | — |
| `app/models/notification.py` | 100.00 | 100.00 | — | — |
| `app/models/operational.py` | 100.00 | 100.00 | — | — |
| `app/models/ordem_servico.py` | 100.00 | 100.00 | — | — |
| `app/models/order_signature.py` | 100.00 | 100.00 | — | — |
| `app/models/os_foto.py` | 100.00 | 100.00 | — | — |
| `app/models/os_historico.py` | 100.00 | 100.00 | — | — |
| `app/models/password_reset.py` | 100.00 | 100.00 | — | — |
| `app/models/peca.py` | 100.00 | 100.00 | — | — |
| `app/models/portal.py` | 100.00 | 100.00 | — | — |
| `app/models/privacy.py` | 100.00 | 100.00 | — | — |
| `app/models/retention.py` | 100.00 | 100.00 | — | — |
| `app/models/saved_report.py` | 100.00 | 100.00 | — | — |
| `app/models/service_checklist.py` | 100.00 | 100.00 | — | — |
| `app/models/transacao.py` | 100.00 | 100.00 | — | — |
| `app/models/user_invite.py` | 100.00 | 100.00 | — | — |
| `app/models/user_session.py` | 100.00 | 100.00 | — | — |
| `app/models/usuario.py` | 100.00 | 100.00 | — | — |
| `app/routes/__init__.py` | 100.00 | 100.00 | — | — |
| `app/routes/clientes.py` | 100.00 | 100.00 | — | — |
| `app/routes/defeitos_padrao.py` | 100.00 | 100.00 | — | — |
| `app/routes/health.py` | 100.00 | 100.00 | — | — |
| `app/routes/inventario_fisico.py` | 100.00 | 100.00 | — | — |
| `app/routes/onboarding.py` | 100.00 | 100.00 | — | — |
| `app/routes/privacy.py` | 100.00 | 100.00 | — | — |
| `app/services/__init__.py` | 100.00 | 100.00 | — | — |
| `app/services/asaas_subscriptions.py` | 100.00 | 100.00 | — | — |
| `app/services/finance.py` | 100.00 | 100.00 | — | — |
| `app/services/financial_analytics.py` | 100.00 | 100.00 | — | — |
| `app/services/inventario_fisico.py` | 100.00 | 100.00 | — | — |
| `app/services/object_storage.py` | 100.00 | 100.00 | — | — |
| `app/services/operational_alerts.py` | 100.00 | 100.00 | — | — |
| `app/services/order_signatures.py` | 100.00 | 100.00 | — | — |
| `app/services/scheduled_reports.py` | 100.00 | 100.00 | — | — |
| `app/services/tenant_site_service.py` | 100.00 | 100.00 | — | — |
| `app/services/two_factor.py` | 100.00 | 100.00 | — | — |
| `app/services/user_credentials.py` | 100.00 | 100.00 | — | — |
| `app/services/user_invites.py` | 100.00 | 100.00 | — | — |
| `app/utils/__init__.py` | 100.00 | 100.00 | — | — |
| `app/utils/blind_index.py` | 100.00 | 100.00 | — | — |
| `app/utils/exceptions.py` | 100.00 | 100.00 | — | — |
| `app/utils/field_crypto.py` | 100.00 | 100.00 | — | — |
| `app/utils/logging_config.py` | 100.00 | 100.00 | — | — |
| `app/utils/sanitizers.py` | 100.00 | 100.00 | — | — |
| `app/utils/tenancy.py` | 100.00 | 100.00 | — | — |
| `app/utils/validators.py` | 100.00 | 100.00 | — | — |
| `config.py` | 100.00 | 100.00 | — | — |
| `gunicorn.conf.py` | 100.00 | 100.00 | — | — |
| `migrations/versions/20261108_0058_percentage_precision.py` | 100.00 | 100.00 | — | — |
| `migrations/versions/20261108_0059_onboarding_draft.py` | 100.00 | 100.00 | — | — |
| `scripts/generate_production_env.py` | 100.00 | 100.00 | — | — |
| `scripts/load_test.py` | 100.00 | 100.00 | — | — |
| `scripts/secure_storage.py` | 100.00 | 100.00 | — | — |
| `scripts/test_laudo_concurrency.py` | 100.00 | 100.00 | — | — |
| `wsgi.py` | 100.00 | 100.00 | — | — |
