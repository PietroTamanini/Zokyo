# Inventário físico: validação de sessão e ajustes

A contagem aceita somente inteiros (ou texto numérico inteiro), valida justificativa antes de alterar a linha e não permite rejeitar uma aprovação já aplicada sem estorno. A abertura de sessão recusa organização ausente, inválida, zero ou negativa com erro de domínio claro.

Corrigido o fallback de tenant que chamava o proxy de sessão Flask como função. A resolução usa `g.organization_id`, depois a sessão, e retorna `None` fora de requisição. Testes cobrem abertura idempotente, consultas isoladas, sessão/peça ausentes, estado inválido, duplicidade e limite de estoque.

Suíte completa: **1093 aprovados**, 2 avisos, 10 subcasos, 244.57 s. Cobertura: **94.48% linhas**, **85.93% branches**, **92.72% combinada**; modelos/serviços **96,07%**. Snapshot: `/tmp/zokyo-coverage100/snapshot34.json`. `inventario_fisico.py` está em **100% de linhas e branches**. API de inventário físico está em 100% de linhas e branches. A cobertura global de 100% permanece pendente.
