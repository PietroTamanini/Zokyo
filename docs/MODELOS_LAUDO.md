# Modelos de laudo por equipamento e serviço

Em `/laudos/templates`, cada versão pode ter categoria de equipamento e de serviço opcionais, além das fotos obrigatórias. A categoria do equipamento corresponde ao campo `tipo_aparelho` da OS. A comparação remove espaços excedentes e normaliza maiúsculas/minúsculas; não faz aproximação entre nomes diferentes. Campo vazio no modelo significa qualquer categoria.

Na criação do laudo, a categoria de serviço é informada pelo atendente. A seleção automática considera apenas modelos ativos da mesma empresa e do mesmo tipo de laudo, nesta ordem: equipamento e serviço; equipamento; serviço; genérico. Empates usam maior versão e depois ID. Sem categoria de serviço informada, modelos específicos de serviço não são escolhidos automaticamente. Ao escolher um modelo explicitamente, o serviço pode ser preenchido por ele; incompatibilidades são recusadas.

A configuração não gera diagnóstico nem conclusão técnica. O profissional continua responsável pelos textos. A categoria de serviço é administrativa, sem efeito fiscal. Modelos são versionados; criação e ativação/desativação registram auditoria por IDs.

Novas configurações exigem ao menos uma foto válida. O editor mostra somente as fotos realmente exigidas e a quantidade pendente. Listas vazias legadas continuam exigindo as cinco fotos padrão; não foram reinterpretadas como dispensa. A finalização mantém as validações de conteúdo e fotos e recusa incompatibilidade caso o equipamento da OS tenha mudado após criar o rascunho. O tipo de um rascunho vinculado a modelo não pode ser trocado diretamente: é necessário outro rascunho.

Ao finalizar, o snapshot guarda a classificação do modelo, a categoria de serviço selecionada e a política de fotos. Alterações posteriores não reescrevem o documento finalizado. Revisões e duplicações preservam a categoria de serviço. A exportação do titular inclui esse campo.

## Atualização de banco

**Aplicar a migration `20261114_0061_report_template_categories` antes de executar esta versão contra banco existente.** Ela sucede a `0060`, adiciona campos opcionais e preserva documentos, snapshots e listas de fotos existentes. Downgrade recusa apagar classificações preenchidas. Nenhuma migration foi aplicada ao banco operacional nesta etapa.

## Evidências e limites

Aceitação exclusiva: **1544 testes, 10 subtestes, 3 avisos conhecidos, 411,34 s; 18342/18342 linhas e 4704/4704 branches em 208 arquivos Python, 100%**. Dados `/tmp/zokyo-template-accepted-20261114`, relatórios `-coverage.json`/`-coverage.txt` e testes `-tests.log`. [Inventário por arquivo](INVENTARIO_MODELOS_COBERTURA_2026_11_14.md). Nenhuma exclusão de cobertura nova.

Ruff, compilação Python/Jinja, Bandit HIGH, sintaxe de 18 arquivos JS e os 13 testes dos validadores com trava V8 passaram. A cobertura JavaScript global e testes em navegador continuam pendentes.

`tests/mariadb_laudo_categories_acceptance.py` passou em MariaDB 11 descartável: upgrade limpo até `0061`, schema sem diff, fluxos anteriores de equipamentos/portal, seleção de modelo, isolamento, recusa de incompatibilidade, bloqueio por foto ausente, upload JPEG e geração/download de PDF. Container e rede de teste foram removidos; o banco em uso permaneceu intacto. Isso não substitui a suíte inteira em MariaDB, homologação de impressão, nem revisão de modelos com técnicos reais. Nenhum provedor externo foi utilizado.
