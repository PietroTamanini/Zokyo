# Exportação LGPD: anexos sob validação

A exportação de dados do titular agora tem um teste de integração que usa diretórios temporários e um adaptador de storage simulado. O ZIP contém anexos locais presentes de laudos e ordens de serviço. Caminhos que escapam das raízes permitidas e arquivos ausentes não são incluídos; o arquivo externo de controle permanece intacto.

A continuação adicionou testes para limites de metadados de consentimento, motivo e referência de exportação/remoção, cobrindo rejeições e gravação auditada válida.

A suíte completa passou com **1056 testes, 2 avisos, 227.77 s**. Resultado geral: **92.74% de instruções, 83.30% de branches e 90.80% combinado**. Modelos e serviços: **94,56% combinado**. Dados atuais: `/tmp/zokyo-coverage100/snapshot7.json`.

A cobertura total de 100% ainda não foi alcançada. Os testes comprovam o comportamento do código e do storage local simulado; não homologam uma integração S3 real.
