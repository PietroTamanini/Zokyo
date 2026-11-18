# Plano de retomada — cobertura de 100% do Zokyo

**Checkpoint histórico:** 2026-11-08. O usuário posteriormente autorizou executar agora. A meta Python foi concluída em 2026-11-13 (1430 testes, 100% de linhas e branches); resultados e inventário atualizado em [PROGRESSO_COBERTURA_100.md](PROGRESSO_COBERTURA_100.md). Os números e referências de linha abaixo são o snapshot anterior, preservado para comparação. Não agendar execução para 05:14.

## Pedido para copiar na próxima conversa

> Leia `IA.md` e `docs/PLANO_COBERTURA_100.md`. Continue a partir deste checkpoint e aumente a cobertura do Zokyo para 100%, corrigindo os defeitos encontrados e adicionando testes úteis. Preserve as alterações existentes. Não esconda código com exclusões, não enfraqueça permissões nem faça chamadas reais para Meta/SMTP. Revise o escopo e a medição de subprocessos antes de declarar 100%. Trabalhe em lotes, atualize este Markdown com resultados e conclua os critérios de aceite abaixo.

## Estado confirmado e significado dos números

- **424 testes Python aprovados; nenhuma falha conhecida na última execução completa.**
- **Cobertura de linhas: 87,34%**, correspondente a **14.111 de 16.157 instruções medidas**; **2.046 linhas não exercitadas**, distribuídas por **82 arquivos**.
- Modelos/serviços: 87% no relatório específico do CI, que atualmente exclui `cplus_firebird_importer.py` desse recorte. O relatório geral e o escopo futuro precisam ser verificados separadamente; não manter uma exclusão apenas para obter 100%.
- **Branches/decisões não foram medidos nessa execução.** Não interpretar os 87% como cobertura de branches nem como cobertura de JavaScript.
- **51 arquivos do escopo inventariado não aparecem no relatório.** Grande parte são migrations executadas em subprocessos. Ausência na medição não prova ausência de testes; exige instrumentação/agregação adequada.
- Há **23 linhas excluídas** no relatório atual, relacionadas no fim deste documento. Revisar cada uma antes da meta final.
- Banco local: Alembic `20261108_0058`, `db check` sem divergência; app, MariaDB, Redis e site local saudáveis.
- Ruff, sintaxe de 17 arquivos JavaScript, auditorias de dependências e scanner de segredos passaram na revisão anterior.
- Navegador: 213 cenários aplicáveis aprovados, 7 skips condicionais de gaveta e 24 verificações administrativas adicionais aprovadas.
- Relatórios anteriores: [varredura](VARREDURA_2026_11_08.md), [prontidão](PRONTIDAO_2026_11_08.md), [WhatsApp](WHATSAPP.md).

**Linhas sem cobertura não são, por si só, erros de produto.** São caminhos ainda não observados pelo instrumento atual. As referências de linha abaixo são um retrato deste checkpoint; recalcular antes de editar, pois os números mudam com o código.

## Ordem de execução na retomada

1. [x] Ler `IA.md`, este plano, `.coveragerc`, os testes existentes e `git status`. Há muitas alterações não commitadas das sessões anteriores; não usar reset/limpeza nem sobrescrevê-las.
2. [x] Reproduzir o estado com banco descartável e configurações de teste antes de alterar testes ou regras do produto.
3. [x] Fixar e documentar o escopo: aplicação, serviços, modelos, rotas, utilitários, scripts operacionais, migrations e arquivos de inicialização/configuração. Inventariar arquivos que ainda não entram na medição. Excluir código de testes/ambientes virtuais é diferente de omitir código de produção para subir a porcentagem.
4. [x] Ativar medição de branches e configurar captura/agregação dos subprocessos usados por Alembic, CLIs e testes. Manter bancos e integrações reais fora da execução. Não declarar 100% usando apenas arquivos importados pela suíte.
5. [x] Recalcular relatórios JSON e de linhas ausentes. O denominador pode aumentar quando os 51 arquivos sem medição entrarem no escopo.
6. [x] Testar primeiro autorização/isolamento, privacidade, criptografia, cobrança, filas, backup/restore e importação; depois completar os demais caminhos por impacto e volume de linhas ausentes.
7. [x] Para cada defeito reproduzido, corrigir a causa e adicionar regressão. Para uma simples lacuna, criar testes de comportamento com asserções úteis, sem alterar o produto só para facilitar cobertura.
8. [x] Rodar testes focados por lote; repetir a suíte completa e as verificações do CI quando houver mudanças que justifiquem a integração.
9. [x] Só elevar os limites do CI para 100% quando os números reais atingirem a meta. Não reduzir escopo, acrescentar `pragma: no cover`, desativar testes ou baixar regras para conseguir resultado verde.
10. [x] Atualizar este documento, `IA.md`, changelog e relatório final com cobertura de linhas e branches separadas, comandos usados, escopo, testes e pendências externas.

## Critérios de aceite

Concluídos com validação local; MariaDB e workflow remoto não foram executados. Evidências em [fechamento](FECHAMENTO_COBERTURA_2026_11_13.md).

- [x] 100% das linhas executáveis do escopo acordado, com **zero linhas ausentes** no JSON, sem depender de arredondamento da exibição.
- [x] 100% das decisões/branches do mesmo escopo, com **zero branches ausentes**, ou registro explícito de que essa segunda meta ainda está aberta. Não chamar cobertura de linhas de cobertura total de decisões.
- [x] Arquivos sem medição resolvidos e exclusões existentes revisadas, justificadas e visíveis.
- [x] Testes cobrem sucesso, falha, entrada inválida e isolamento entre empresas; asserts verificam efeitos e preservação de dados.
- [x] Suíte completa, Ruff, compilação, JavaScript, migrations e requisitos de cobertura do CI aprovados.
- [x] Nenhum acesso ampliado, segredo real versionado, envio real, alteração de produção ou eliminação automática ativada para satisfazer testes.

## Lotes prioritários e cenários a procurar

| Lote | Componentes | Cenários úteis |
|---|---|---|
| A — Segurança e dados | Auth, super admin, permissões, privacidade, criptografia, APIs | Tenant errado, conta desativada, sessão revogada, CSRF/JSON inválido, 2FA obrigatório, leitura privilegiada auditada, chaves incorretas e ciphertext corrompido |
| B — Integrações e tarefas | WhatsApp, notificações, SMTP, Asaas, scheduler, alertas | Timeout sem confirmação, erro permanente/transitório, idempotência, disputa de consumidores, callback duplicado/fora de ordem, assinatura inválida, credencial ausente, nenhuma chamada externa não autorizada |
| C — Importação e provisão | Importador externo, criação de empresas, domínios, site | CSV/XLSX/ZIP e bancos falsos, mapeamento, limites, erro de leitura/commit, rollback, limpeza temporária, duplicidades e destino de empresa explícito |
| D — Operação e arquivos | Backup, restore, storage, chaves, PDFs | Arquivo ausente/corrompido, checksum divergente, destino perigoso, falha de subprocesso, limpeza após exceção, storage privado, recuperação sem PII nos logs |
| E — Fluxos de produto | Páginas, onboarding, financeiro, estoque, OS, laudos | Etapas do onboarding, limites numéricos, pagamentos/entrega, reserva/baixa, prejuízo, rollback, templates e casos vazios |
| F — Infra de medição | Migrations, entrypoints, scripts e CI | Subprocessos medidos, upgrades/downgrades válidos, truncamento recusado, falhas de banco, permissões DML/DDL e caminhos de execução CLI |

## Inventário completo das lacunas medidas

Ordenado pelo número de linhas ausentes. Todos os 82 arquivos incompletos constam aqui, não apenas os maiores.

| Arquivo | Cobertura de linhas | Linhas ausentes | Intervalos do checkpoint |
|---|---:|---:|---|
| `app/routes/pages.py` | 88.73% | 281 | 156, 246, 302, 552, 568, 584–585, 587, 637, 642, 670–671, 696, 854, 1058–1059, 1093, 1095–1099, 1121–1123, 1129–1134, 1189, 1205–1207, 1246, 1266–1267, 1273–1275, 1326, 1345, 1359–1364, 1366–1383, 1385–1389, 1410–1411, 1466, 1502, 1562, 1564, 1566, 1568–1570, 1575–1576, 1581, 1636, 1708–1709, 1716, 1721, 1775–1781, 1787–1789, 1796–1800, 2063–2064, 2080, 2152, 2177–2178, 2226, 2237, 2247–2250, 2319–2321, 2330–2332, 2339–2343, 2358–2360, 2366–2371, 2409, 2436–2437, 2439, 2441, 2443, 2460, 2474, 2516, 2529, 2559, 2561, 2580–2588, 2599, 2603, 2605, 2616, 2620, 2633–2635, 2648, 2650, 2847–2849, 2904, 2908–2909, 3240–3242, 3264–3267, 3287–3288, 3309–3311, 3323, 3383–3384, 3387–3388, 3409–3410, 3424, 3494–3495, 3500–3502, 3504–3505, 3572–3573, 3781, 3844, 3906, 3966–3967, 4012–4013, 4030–4036, 4050, 4052–4053, 4173–4174, 4247–4248, 4348–4349, 4431–4432, 4459, 4465, 4471–4473, 4475–4476, 4479–4480, 4589–4591, 4593–4594, 4597–4598, 4601, 4604–4605, 4607–4608, 4619–4620, 4630, 4670, 4677, 4687, 4693, 4703, 4709, 4716, 4720, 4730, 4737, 4759, 4768–4773, 4775, 4781–4789, 4819–4820 |
| `app/services/external_database_importer.py` | 63.01% | 246 | 63, 315, 317–319, 403–404, 406, 463, 479, 487, 495–500, 513, 582–591, 594–603, 638, 732–739, 743, 746, 763–764, 766–770, 772, 774, 779–784, 787–792, 965–966, 970, 974–976, 979, 982–987, 990–992, 994, 997–1002, 1012–1021, 1023–1026, 1029–1069, 1072–1080, 1082–1083, 1087–1089, 1092–1101, 1104–1115, 1121, 1123–1126, 1130–1134, 1137–1141, 1144, 1147, 1150, 1153–1157, 1160–1165, 1168–1171, 1173, 1176, 1179, 1182–1183, 1186–1187, 1190–1194, 1198, 1201–1204, 1207–1208, 1223, 1231, 1235–1240, 1244–1245 |
| `app/cli.py` | 48.39% | 112 | 30–32, 43, 46, 50, 52, 64–67, 141, 147–161, 166–173, 206–208, 213–218, 220, 224–228, 238–239, 242–243, 251–253, 255–262, 264–266, 269, 272, 275, 278, 282, 285–286, 288–290, 299–301, 303–304, 316–317, 330–332, 334–336, 346–348, 350–356, 383–386, 388–389, 401–402, 414–415, 419 |
| `app/routes/site_config.py` | 27.41% | 98 | 26, 31–33, 37–43, 47–50, 56–57, 71–74, 76–78, 83–91, 98–102, 107–115, 121–124, 128–130, 136–147, 153–167, 173–182, 184–185, 191–195 |
| `app/routes/platform.py` | 79.37% | 91 | 106, 122, 125, 131, 147–148, 154–155, 264, 266, 386–387, 437–441, 443–444, 464–465, 471–474, 480, 486–493, 498–506, 512–522, 529, 536–537, 560–565, 578–583, 620–626, 644, 647, 650, 653–654, 673–675, 685, 697–699, 712–714 |
| `app/services/tenant_provisioning.py` | 56.15% | 82 | 54, 62–64, 78, 85, 115–116, 119, 123, 152–153, 160–161, 187–206, 213–215, 220–230, 236–248, 252–256, 260–266, 273–276, 278–282 |
| `app/routes/privacy.py` | 81.20% | 75 | 88–89, 94, 105, 114–115, 190–191, 196–198, 201–202, 235–236, 238–239, 298, 327–328, 337–339, 341–342, 368–369, 374–375, 377–378, 420–421, 432–433, 442, 446–448, 461–462, 512–513, 515–516, 546–548, 554–555, 565–567, 571–576, 582–585, 589–591, 597–605 |
| `app/utils/pdf_gen.py` | 81.09% | 73 | 57–59, 63, 72, 80, 114–121, 123–128, 134, 159–171, 178–195, 203–217, 262, 276–280 |
| `app/routes/onboarding.py` | 25.56% | 67 | 28–34, 39–40, 47–49, 52–53, 56, 58, 78–79, 82–83, 86–87, 90–91, 94–100, 109, 111, 120, 122–123, 125, 127–128, 131–132, 135–136, 140, 142, 159, 162–163, 165, 167–168, 170–171, 173, 180–185, 192–198 |
| `app/routes/importacao.py` | 63.69% | 61 | 29–30, 49, 56–58, 61–62, 75–91, 95–100, 106–109, 115, 152–153, 189–207, 217–218, 250–251 |
| `app/admin/organizations.py` | 53.72% | 56 | 21, 39–41, 45, 50, 55–62, 67–76, 85–86, 88–89, 93–94, 110, 120, 132, 137–140, 148, 153–154, 158–172, 174 |
| `app/routes/auth.py` | 86.72% | 51 | 86–87, 89–92, 94–99, 102, 105–108, 110, 112–113, 115–121, 126, 154–155, 158–160, 178, 227–228, 230, 241, 525, 527–529, 531–532, 541–547 |
| `scripts/secure_storage.py` | 61.16% | 47 | 14–18, 22–25, 30, 34, 38, 43, 57, 60, 76–78, 88, 91, 93, 107, 110, 115, 120–136, 138–141, 146, 150 |
| `app/routes/os.py` | 92.32% | 43 | 81, 140, 167, 169, 197, 200–207, 214, 217–223, 271, 491, 567–568, 570, 573, 776, 784, 789–790, 804–805, 807, 809, 822, 827, 843, 847, 866–867, 894–895 |
| `app/services/asaas_subscriptions.py` | 45.33% | 41 | 22, 31–33, 46–54, 58–64, 66, 73–77, 87–92, 101–105, 109–112 |
| `app/services/financial_analytics.py` | 68.80% | 39 | 25–26, 30, 33–36, 38–41, 43–53, 56–62, 65–67, 69, 86, 90, 92, 94, 97, 178 |
| `app/__init__.py` | 92.77% | 35 | 66–68, 75, 120–123, 187, 270, 276–278, 349–350, 393, 411, 472, 513, 669, 685, 689, 795, 797, 799–805, 811–813, 815 |
| `app/routes/client_api.py` | 87.03% | 31 | 30, 49, 53, 167, 193, 197, 201–208, 225, 276, 280, 391–393, 418, 423, 453, 477–480, 496–499 |
| `app/routes/inventario_fisico.py` | 70.19% | 31 | 18–21, 63–67, 143–144, 174–175, 187–191, 193–196, 198, 207–209, 215–219 |
| `app/services/tenant_site_service.py` | 83.89% | 29 | 45, 47, 49, 51, 53, 55, 57, 84, 106–110, 118, 120, 122, 125, 134–135, 170, 174–175, 226, 244, 248–249, 275, 277, 281 |
| `app/routes/configuracoes.py` | 90.00% | 28 | 28, 31, 36, 45, 63, 93–94, 136, 171–172, 194–195, 228–229, 249–250, 252–253, 255–256, 258–259, 318, 324–325, 352–353, 361 |
| `app/utils/rate_limit.py` | 86.63% | 27 | 179–180, 202–214, 216, 250–254, 258, 265, 280–283 |
| `app/services/payment_gateways.py` | 86.67% | 26 | 81, 107, 123, 135, 153–154, 157–163, 166–167, 172, 211, 215, 240, 253, 260–261, 281, 283, 285, 287 |
| `app/routes/cash.py` | 72.22% | 25 | 47–48, 50, 58–59, 73–77, 121–127, 129–130, 134, 157–158, 160, 176–177 |
| `app/services/tenant_site_bundle.py` | 81.25% | 24 | 37, 39, 50, 52, 68, 71, 74, 89, 94, 111, 122, 133, 136, 145–155 |
| `app/services/privacy.py` | 82.44% | 23 | 101, 165, 170, 261–267, 271–281, 313, 318 |
| `scripts/backup_secure.py` | 68.49% | 23 | 12–14, 35, 54, 70–72, 77–89, 93, 97 |
| `app/services/inventario_fisico.py` | 85.81% | 22 | 36–37, 39, 48, 55, 69, 107, 127–128, 139–140, 164, 166, 172, 207, 209, 215, 218, 226, 279, 283, 299 |
| `app/utils/whatsapp.py` | 81.97% | 22 | 43, 46, 51, 59, 102–103, 123, 130, 150–155, 160–167 |
| `app/services/billing.py` | 87.29% | 15 | 80, 88, 91–95, 118, 138–143, 175 |
| `app/utils/permissions.py` | 92.82% | 13 | 363, 402, 405–406, 412, 464, 479, 484, 503, 523, 573–575 |
| `app/services/cash.py` | 87.91% | 11 | 25–28, 44, 85, 104, 110, 139, 150, 181 |
| `migrations/versions/20261106_0046_subject_request_history.py` | 71.05% | 11 | 48–50, 63, 67–73 |
| `scripts/backup_offsite.py` | 90.83% | 11 | 20–21, 58, 62, 65, 68, 78, 81, 83, 86, 137 |
| `app/routes/whatsapp.py` | 85.29% | 10 | 28, 36, 39, 44, 48, 53, 56, 60, 63–64 |
| `app/services/audit_integrity.py` | 83.33% | 10 | 19–20, 30, 80–86 |
| `app/services/domain_resolution.py` | 88.89% | 10 | 39, 56–57, 59, 63, 116–118, 168, 182 |
| `app/utils/blind_index.py` | 76.74% | 10 | 22, 30, 41–47, 54 |
| `app/utils/field_crypto.py` | 88.24% | 10 | 32–33, 35, 53, 81, 109, 111, 116, 120, 122 |
| `app/admin/plans.py` | 91.89% | 9 | 33, 79, 84, 87, 97, 112, 114, 124, 152 |
| `app/services/object_storage.py` | 74.19% | 8 | 17, 22–23, 35, 48, 51, 55–56 |
| `app/utils/production_readiness.py` | 93.22% | 8 | 138, 140, 148–149, 151, 156, 162, 168 |
| `migrations/versions/20261106_0048_consent_evidence.py` | 66.67% | 8 | 20–22, 35, 39–42 |
| `app/models/configuracao.py` | 94.50% | 6 | 50–51, 55, 58, 62, 75 |
| `app/routes/usuarios.py` | 97.48% | 6 | 33–37, 330 |
| `app/utils/auth.py` | 95.31% | 6 | 81, 83, 96–97, 169, 187 |
| `scripts/audit_anchor.py` | 90.32% | 6 | 18, 34, 40, 43, 72, 81 |
| `scripts/restore_database.py` | 95.45% | 6 | 63, 67, 73, 112–113, 156 |
| `migrations/versions/20261107_0052_encrypt_notifications.py` | 86.67% | 4 | 39, 42, 47, 56 |
| `scripts/backup_storage.py` | 95.96% | 4 | 32, 88, 91, 100 |
| `app/admin/operations.py` | 91.43% | 3 | 34, 36, 39 |
| `app/routes/laudos.py` | 98.99% | 3 | 80, 115, 498 |
| `app/routes/pecas.py` | 98.49% | 3 | 40, 170, 202 |
| `app/services/laudos.py` | 99.35% | 3 | 507–509 |
| `app/utils/import_files.py` | 88.46% | 3 | 25, 34–35 |
| `migrations/versions/20261106_0047_subject_identity_evidence.py` | 78.57% | 3 | 22–24 |
| `migrations/versions/20261107_0050_subject_export_evidence.py` | 78.57% | 3 | 22–24 |
| `app/admin/security.py` | 92.31% | 2 | 35, 41 |
| `app/models/inventario.py` | 96.43% | 2 | 85, 164 |
| `app/routes/logs.py` | 96.72% | 2 | 44–45 |
| `app/routes/public_site.py` | 97.26% | 2 | 38, 76 |
| `app/services/inventory.py` | 96.49% | 2 | 35, 37 |
| `app/services/notifications.py` | 98.08% | 2 | 80, 167 |
| `app/services/platform_settings.py` | 85.71% | 2 | 12–13 |
| `app/services/privacy_deadlines.py` | 89.47% | 2 | 12, 36 |
| `migrations/versions/20261107_0051_notification_redaction.py` | 83.33% | 2 | 21–22 |
| `app/models/empresa.py` | 94.44% | 1 | 24 |
| `app/models/evento_log.py` | 98.61% | 1 | 99 |
| `app/models/tenant_site.py` | 97.78% | 1 | 75 |
| `app/routes/portal.py` | 98.78% | 1 | 135 |
| `app/routes/public_tracking.py` | 92.86% | 1 | 23 |
| `app/routes/transacoes.py` | 99.54% | 1 | 48 |
| `app/services/order_notifications.py` | 96.30% | 1 | 27 |
| `app/services/password_reset.py` | 98.51% | 1 | 65 |
| `app/services/portal.py` | 97.92% | 1 | 66 |
| `app/services/privacy_encryption_audit.py` | 96.30% | 1 | 52 |
| `app/utils/operational_metrics.py` | 98.33% | 1 | 26 |
| `app/utils/request_data.py` | 94.12% | 1 | 22 |
| `migrations/versions/20261106_0049_encrypt_privacy_fields.py` | 93.75% | 1 | 41 |
| `migrations/versions/20261107_0053_clear_legacy_rate_keys.py` | 88.89% | 1 | 22 |
| `migrations/versions/20261107_0054_pseudonymize_login_attempts.py` | 95.45% | 1 | 52 |
| `migrations/versions/20261107_0055_encrypt_session_signature_metadata.py` | 97.56% | 1 | 76 |

## Arquivos sem medição no snapshot original — resolvidos

Os arquivos abaixo foram instrumentados e estão resolvidos no inventário final de 2026-11-13. No snapshot original, migrations/CLIs podiam ter sido executados em subprocessos cuja cobertura não fora combinada. Arquivos vazios ou sem instruções foram classificados no escopo, sem serem tratados como defeitos.

- [x] `gunicorn.conf.py`
- [x] `migrations/env.py`
- [x] `migrations/versions/20260718_0001_initial_mysql_schema.py`
- [x] `migrations/versions/20260729_0002_add_payment_gateway_fields.py`
- [x] `migrations/versions/20260729_0003_add_os_number_and_archive.py`
- [x] `migrations/versions/20260729_0004_add_public_branding_fields.py`
- [x] `migrations/versions/20260730_0005_add_configurable_order_options.py`
- [x] `migrations/versions/20260730_0006_add_entry_checklist_options.py`
- [x] `migrations/versions/20260731_0007_add_os_part_purchase_link.py`
- [x] `migrations/versions/20260731_0008_reconcile_order_archive_schema.py`
- [x] `migrations/versions/20260731_0009_add_search_performance_indexes.py`
- [x] `migrations/versions/20260731_0010_encrypt_sensitive_text_fields.py`
- [x] `migrations/versions/20260731_0011_add_blind_indexes.py`
- [x] `migrations/versions/20260731_0012_archive_products_services.py`
- [x] `migrations/versions/20260901_0013_snapshot_os_part_cost.py`
- [x] `migrations/versions/20260901_0014_add_order_labor_cost.py`
- [x] `migrations/versions/20260901_0015_saas_recurring_billing.py`
- [x] `migrations/versions/20260907_0016_remove_whatsapp_gateway_config.py`
- [x] `migrations/versions/20260909_0017_add_performance_indexes.py`
- [x] `migrations/versions/20260909_0018_add_order_financial_index.py`
- [x] `migrations/versions/20260909_0019_add_scaling_indexes.py`
- [x] `migrations/versions/20260910_0020_harden_laudo_counter_tenant_fk.py`
- [x] `migrations/versions/20260911_0021_add_multi_tenant_query_indexes.py`
- [x] `migrations/versions/20260911_0022_add_tenant_domain_fields.py`
- [x] `migrations/versions/20260911_0023_add_platform_admin_flag.py`
- [x] `migrations/versions/20260911_0024_allow_platform_admin_without_tenant.py`
- [x] `migrations/versions/20260924_0025_link_notifications_to_orders.py`
- [x] `migrations/versions/20260925_0026_add_tenant_sites.py`
- [x] `migrations/versions/20260926_0030_add_tenant_site_content_fields.py`
- [x] `migrations/versions/20260927_0031_add_tenant_site_diferencias.py`
- [x] `migrations/versions/20260928_0032_add_cash_closure.py`
- [x] `migrations/versions/20261102_0033_add_platform_settings.py`
- [x] `migrations/versions/20261102_0034_add_onboarding_step.py`
- [x] `migrations/versions/20261102_0035_add_onboarding_completed.py`
- [x] `migrations/versions/20261102_0036_add_inventory_schema.py`
- [x] `migrations/versions/20261102_0037_reconcile_schema.py`
- [x] `migrations/versions/20261102_0038_align_runtime_schema.py`
- [x] `migrations/versions/20261105_0039_add_tenant_site_bundles.py`
- [x] `migrations/versions/20261106_0040_add_site_hosting_pricing.py`
- [x] `migrations/versions/20261106_0041_add_privacy_controls.py`
- [x] `migrations/versions/20261106_0042_incident_timeline.py`
- [x] `migrations/versions/20261106_0043_serial_audit_chain.py`
- [x] `migrations/versions/20261106_0044_audit_append_only.py`
- [x] `migrations/versions/20261106_0045_incident_revisions.py`
- [x] `migrations/versions/20261107_0056_platform_session_retention.py`
- [x] `migrations/versions/20261108_0057_whatsapp_delivery.py`
- [x] `scripts/benchmark_performance.py`
- [x] `scripts/load_test.py`
- [x] `scripts/provision_runtime_db.py`
- [x] `scripts/test_laudo_concurrency.py`
- [x] `wsgi.py`

## Exclusões já existentes — revisar sem aumentar artificialmente

| Arquivo | Linhas excluídas no checkpoint |
|---|---|
| `app/models/inventario.py` | 31–33 |
| `app/services/laudos.py` | 731–732 |
| `scripts/backup_crypto.py` | 102–103 |
| `scripts/backup_database.py` | 266–267 |
| `scripts/backup_offsite.py` | 155–156 |
| `scripts/backup_storage.py` | 83–84, 137–138 |
| `scripts/generate_production_env.py` | 104–105 |
| `scripts/restore_database.py` | 20–21, 25–26, 170–171 |

## Avisos e pendências ainda abertos

- [x] **Bandit:** três avisos médios de SQL dinâmico: `app/services/privacy_encryption_audit.py` (duas consultas com identificadores do inventário constante) e `app/services/external_database_importer.py` (nome de tabela do catálogo, com crases escapadas). Foram revisados sem identificar entrada arbitrária de requisição nesses identificadores; conservar a análise e testar limites. O critério de alta severidade do CI passou.
- [x] **Bandit baixo:** senha conhecida do `seed-demo`. O comando foi bloqueado em produção; revisar se esse contrato permanece adequado. Não remover a proteção.
- [x] **Warnings de testes:** 17 na última execução, incluindo uso legado de `Query.get`, aviso proposital de `SECRET_KEY` ausente em teste de configuração e aviso provocado pelo ZIP com entrada duplicada. Distinguir aviso intencional de depreciação a corrigir.
- [x] **Instrumentação:** não há medição de branches no snapshot; migrations/subprocessos e entrypoints precisam de escopo explícito. Os 51 arquivos listados podem alterar a porcentagem real quando incluídos.
- [x] **JavaScript:** testes de navegador e validação de sintaxe passaram, mas cobertura de linhas/branches JavaScript não foi medida. Tratar como frente separada se a meta de 100% abranger também o frontend; não misturar métricas Python e JS.
- [x] **Meta/WhatsApp:** faltam credenciais reais, conta/número habilitado, decisão de remetente central ou por assistência, templates aprovados, callback HTTPS público e prova de entrega. Código atual usa um remetente por implantação.
- [x] **Infraestrutura:** SMTP/alertas reais, domínio/HTTPS de produção, scheduler operado e monitorado, backups externos e restore comprovado no ambiente alvo.
- [x] **Operação/LGPD:** piloto, aprovações institucionais/jurídicas, operadores/transferências, retenção e proteção de menores conforme `.lgpd/`. O projeto continua protótipo; não inventar CNPJ, encarregado ou política vigente.

## Problemas já corrigidos — não reabrir acesso nem desfazer para obter cobertura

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

Também foram corrigidos nas etapas anteriores: credenciais de WhatsApp ausentes no scheduler; suporte a templates e callback assinado; disputa de consumidores da fila; reenvio automático após resultado incerto; normalização de DDD 55; mensagem de OS anunciando retirada indevidamente; retenção de tokens baseada apenas na criação; e bloqueio da configuração de retenção global. A implementação não comprova integração real sem credenciais e homologação.

## Comandos de referência para a próxima sessão

Primeiro ajustar e revisar o escopo/configuração da medição; os comandos abaixo leem essa configuração. Usar ambiente de testes, não credenciais/banco operacional.

```bash
python -m pytest -q
coverage run --branch -m pytest -q
coverage report --show-missing
coverage json -o coverage.json
coverage html
ruff check app tests scripts
python -m compileall -q app migrations tests scripts
node scripts/check-js.js
git diff --check
```

Na revisão anterior foi usado um ambiente Python temporário em `/tmp/zokyo-lgpd-venv`. Relatórios originais estão em `/tmp/zokyo-sweep.coverage`, `/tmp/zokyo-sweep-coverage.txt` e `/tmp/zokyo-sweep-domain-coverage.txt`. **Não depender desses caminhos para retomar:** `/tmp` pode desaparecer; este Markdown preserva os números e todas as lacunas observadas. Reinstalar dependências pelo lock de produção e requisitos de desenvolvimento se necessário.

## Registro de progresso da retomada

| Lote/data | Correções e testes novos | Linhas ausentes antes/depois | Branches ausentes antes/depois | Verificação |
|---|---|---|---|---|
| Checkpoint 2026-11-08 | Plano preparado; nenhuma execução nova da suíte nesta etapa | 2.046 / 2.046 no escopo antigo | Não medidos | Snapshot de 424 testes aprovados |
