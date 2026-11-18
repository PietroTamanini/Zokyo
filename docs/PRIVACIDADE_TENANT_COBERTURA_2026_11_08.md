# Privacidade por tenant

Os handlers legados de privacidade por cliente estavam protegidos como área global, embora usem escopo do tenant e seus formulários ofereçam fallback para essas rotas. Admins de tenant agora podem consultar o perfil, registrar/revogar consentimento, exportar e anonimizar seus próprios clientes. Tentativas de cruzar para outro tenant continuam em 404. Teste cobre ciclo de rota com armazenamento isolado.

Suíte completa: **1093 aprovados**, 2 avisos, 10 subcasos, 244.57 s. Cobertura: **94.48% linhas**, **85.93% branches**, **92.72% combinada**; modelos/serviços **96,07%**. Snapshot: `/tmp/zokyo-coverage100/snapshot34.json`. `app/routes/privacy.py` está em **100% de linhas e branches**. API de inventário físico está em 100% de linhas e branches. A cobertura global de 100% permanece pendente.
