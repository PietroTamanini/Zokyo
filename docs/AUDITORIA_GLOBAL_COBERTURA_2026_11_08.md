# Auditoria global e consistência do inventário

O filtro de módulos da auditoria global agora consulta todos os tenants, de acordo com o escopo usado pela própria tabela global de eventos. Teste de rota confirma eventos, operadores e módulos de duas empresas, além de filtragem.

O inventário físico recusa quantidades fracionárias e booleanas, valida justificativa antes de mutar a contagem e bloqueia a rejeição de ajuste já aplicado sem um movimento de estorno. Isso preserva o vínculo entre estoque, movimento e aprovação.

A suíte completa passou com **1064 testes**, 2 avisos e 6 subcasos, em 216.06 s. Cobertura: **92.92% de linhas**, **83.83% de branches**, **91.06% combinada**; modelos/serviços **95,47%**. Snapshot: `/tmp/zokyo-coverage100/snapshot12.json`. A cobertura geral de 100% permanece pendente.
