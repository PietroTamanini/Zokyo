# Continuação: integridade da importação externa

## Atualização de classificação — 2026-11-13

A classificação genérica agora também considera o nome normalizado da tabela quando o tipo está ausente/vazio: `contas_pagar` gera despesa; `contas_receber` e outras origens sem tipo mantêm receita como padrão de compatibilidade. Uma coluna `tipo`/`type`/`kind` explícita tem precedência. Valores aceitos, sem distinguir caixa/espaços:

- Despesa: `despesa`, `expense`, `pagar`, `payable`.
- Receita: `receita`, `income`, `receber`, `receivable`, `revenue`.

Tipos desconhecidos exigem revisão e interrompem a importação antes de qualquer gravação; a mensagem não repete o valor bruto. A regra anterior podia interpretar `contas_pagar` como receita e converter erros de digitação no tipo em receitas silenciosamente. Sete testes falharam antes da correção. Novos testes com SQLite descartável cobrem prévia, commit, repetição, preservação de outra empresa e tipo inválido sem gravação. A prévia mantém contagens completas mesmo com amostra de dez registros e informa valores não positivos como inválidos. Consulte o [progresso atual](PROGRESSO_COBERTURA_100.md) para a execução completa mais recente; os números abaixo são históricos.

Rodada autorizada por novo “continue” durante o trabalho. O checkpoint anterior permanece: 858 testes aprovados, 91,28% de linhas e 80,36% de branches. O [relatório principal](PROGRESSO_COBERTURA_100.md) registra o resultado consolidado mais recente; **quantidade de testes não significa 100% de cobertura**.

## Correções

- **Despesas duplicadas como receita:** a classificação comparava registros antes/depois da normalização de pagamento. Despesas com certos aliases de “pago” apareciam também no conjunto de receitas. Agora a classificação usa somente o tipo da transação, com normalização de espaços/caixa, antes de normalizar o pagamento. Os testes verificam exclusividade e preservação dos valores.
- **Datas descartadas:** CSVs fornecem texto; a conversão anterior aceitava somente objetos `date`/`datetime`, descartando vencimentos e outras datas ISO. Agora lê ISO 8601 e converte timestamps com fuso para UTC. Datas textuais inválidas/ambíguas ou fora do intervalo geram erro explícito, exigindo revisão da origem, em vez de virar campo vazio.
- **Confirmação de importação:** strings como `"false"` eram truthy e podiam confirmar uma importação. Agora somente o booleano JSON `true` confirma. Continua sendo exigida prévia com a mesma conexão, parâmetros e empresa de destino. A interface existente já envia booleano.
- **Tipos de entrada:** campos de conexão que exigem texto recusam arrays/números; porta exige inteiro de 1 a 65535; destino não aceita booleano nem float; separador CSV exige um caractere permitido. Exceções do contrato de importação retornam JSON 400 também quando a validação ocorre antes do bloco principal da rota. Encoding inexistente ou conteúdo ZIP inválido deixa de resultar em erro interno ou texto pessoal substituído silenciosamente. O leitor CSV de ZIP usa fluxo textual e preserva quebras de linha dentro de campos entre aspas.
- **Centavos em itens de OS:** o SQL textual passava `Decimal` sem tipo de bind, incompatível com o driver SQLite. O parâmetro agora usa `NUMERIC(10,2)`, validado com gravação/leitura de 10,05 e totais de peças/serviços. O vínculo continua limitado à empresa de destino.
- **Quantidades e moeda:** peças não aceitam quantidades fracionárias, negativas, não finitas ou fora de INTEGER. Valores monetários não finitos, inválidos ou fora do limite NUMERIC geram erro controlado. Os itens e totais de OS também validam os limites. Uma margem calculada impossível de armazenar exige revisão. Testes de falha verificam rollback de clientes, peças e OS criados na mesma transação.
- **Leitura de itens:** falha ao consultar os itens deixava o importador continuar como se a OS não tivesse itens. Agora interrompe explicitamente a importação.
- **Dados de origem:** flags de pagamento com espaços são normalizadas; garantia zero é preservada, em vez de ser trocada por 90 dias, inclusive na exibição do detalhe da OS.
- **Limites de fontes:** o MySQL lia `LIMIT 100000` e descartava o restante sem sinalizar. Agora lê uma linha adicional para detectar excesso e recusa a tabela. O mesmo limite de 100.000 linhas é aplicado aos leitores genéricos CSV/ZIP/XLSX/SQLite. Arquivos CSV/ZIP/XLSX têm limite de 100 MiB; archives também validam tamanho expandido e até 500 entradas. ZIP com nomes de tabela CSV duplicados é recusado para evitar sobrescrita de dados de uma entrada por outra. Limites geram erro explícito, sem importar um subconjunto silenciosamente.
- **Logs privados sem sobrescrita:** nomes baseados somente em segundos podiam sobrescrever um resultado anterior. O produtor agora cria arquivos exclusivos com timestamp e UUID, modo 0600, em diretório 0700. O leitor genérico reutiliza a implementação comum. Isso evita sobrescrita acidental pelo produtor; não transforma arquivos locais em armazenamento imutável nem substitui a cadeia de auditoria do banco.

## Evidências

Os testes usam SQLite e arquivos sintéticos descartáveis, além de transportes MySQL/Firebird simulados. Cobrem classificação de despesa/receita, centavos, histórico de OS, idempotência, rollback, destino/CSRF, confirmação tipada, tipos inválidos, vencimentos, limites, permissões dos logs e colisão de timestamps. Não abriram conexão com bancos externos reais nem importaram dados de produção.

A execução final passou com **1.011 testes, zero falhas, dois avisos, 222,55 s**. Cobertura: **91,89% das linhas / 81,71% dos branches**; faltam 1.444 linhas e 840 branches. Modelos/serviços: **94,01% combinado**. Ruff, compilação, 111 templates, Bandit HIGH, scanner de segredos (592 arquivos) e `git diff --check` passaram. O inventário completo está em [PROGRESSO_COBERTURA_100.md](PROGRESSO_COBERTURA_100.md). A meta geral continua aberta. Não houve migration adicional nesta rodada; a `0059` anterior continua necessária para bancos existentes.
