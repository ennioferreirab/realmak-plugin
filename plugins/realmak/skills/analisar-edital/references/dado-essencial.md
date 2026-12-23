# Dado essencial: sem ele não há preço nem nota

Regra do grupo (23/12/2026). É o único lugar que a define; as outras skills apontam para cá.

**Dado essencial** é o que diz **o que será atendido e quanto**: número e porte dos equipamentos, área, postos, quantidade de serviços, e o que cada unidade paga cobre. Sem ele, qualquer hora, equipe, custo ou margem é suposição, e suposição não vira número no card.

**Faltou e não foi possível obter: não dimensione, não precifique, não dê nota.** Diga o que falta, onde o edital diz que está, o que isso impede e o que pedir ao órgão. A habilitação e a leitura do edital continuam completas.

| Situação | O que fazer |
|---|---|
| O termo de referência (ou projeto básico) não foi lido: só há capa, resumo de site ou a parte geral do edital | Falta, em qualquer objeto e critério de julgamento, inclusive desconto sobre tabela |
| O edital remete a um anexo com quantidade, porte ou área, e ele não veio | Procurar (abaixo). Não achou: falta |
| A "quantidade" é o valor em reais (unidade a R$ 1,00) e nenhum documento diz quantos equipamentos ou serviços há | Falta. Reais orçados não são quantidade |
| O serviço existe, mas nenhum documento diz quantos equipamentos, que porte ou que área | Falta |
| Quantidade conhecida, porte ou modelo só de parte dos itens | Não falta: o item fica como lacuna e o resto segue |
| Quantidade conhecida, falta preço de mercado | Não falta: cotar |
| Sob demanda por tabela oficial (SINAPI, SEINFRA e similares) ou preço por serviço, **com** a lista de serviços e a quantidade que o órgão estimou (orçamento sintético, analítico ou curva ABC) | Não falta: calcule pela seção "Contrato sob demanda" |
| Sob demanda, só com o desconto ou o valor total, sem a lista de serviços e quantidades | Falta: a tabela dá o preço de cada serviço, mas não diz quais serão feitos |
| Postos ou equipe mínima definidos no edital | Não falta |
| Falha de aparelho, chamados por ano, periodicidade, salário, tributo, viagem | Não falta: parâmetros do grupo e base de custos |
| O órgão estimou as quantidades, mas não garante consumo nem informa histórico de ordens | Não falta: a base é a quantidade estimada pelo órgão |
| Uma pessoa informou a quantidade no comentário do pedido | Não falta: use o número com a fonte "informado por <nome>" |

**Custo como porcentagem do valor orçado é proibido sempre** ("peças a 47% do orçado", "custo a 70% do referencial"). É tirar o custo do próprio preço. Custo vem de cotação, base de custos, tabela oficial ou composição. Peça de quantidade conhecida sem anúncio segue a regra da cotação (máximo do edital mais 5%).

**Análise refeita responde de novo.** Pode aproveitar fatos conferidos da leitura anterior, mas o dado essencial se confere nos documentos de agora. O serviço que roda a análise recusa a leitura sem essa resposta.

## Contrato sob demanda: a conta sai do orçamento do órgão

Vale para ordem de serviço, desconto sobre tabela e registro de preços de serviços.

1. **Quantidade:** a estimada pelo órgão, inteira. Nunca escolha uma fração ("25% do orçado", "cenário de 20% do valor"), nem como cenário-base, nem a partir de outros contratos.
2. **Horas:** quantidade de cada serviço × horas da composição (analítico do edital ou SINAPI do mês e estado), por função. Nunca "40% do valor é mão de obra" nem "R$ mil de ordem × horas". Exemplo: 2.360 m² de porcelanato × 0,8038 h/m² = 1.897 h de azulejista.
3. **Materiais:** quantidade × coeficiente de cada insumo. Cote os insumos que somam a maior parte do valor (curva ABC de insumos); os demais entram pelo preço do insumo na tabela, sem redução. A cotação vale no preço-base, e não só no cenário favorável; sem nenhuma cotação, diga no resumo que o material está todo a preço de tabela e que a conclusão depende da compra. Nunca "materiais a 80% da tabela".
4. **Some por script todas as composições** dos grupos disputados. Não leia três unidades e projete o resto: leia todas ou restrinja a conta aos grupos lidos e diga quais.
5. **Mão de obra por hora trabalhada**, pelo custo por hora da base de custos ou do parceiro local. O número de pessoas é o que as horas pedem se o órgão usar tudo, e não uma equipe em folha.
6. **Custo fixo exigido** (escritório, responsável técnico, plantão) entra por mês, e a análise informa o faturamento mensal que o paga: custo fixo ÷ margem por real faturado antes dele. Essa conta responde "e se o órgão pedir pouco?" sem supor volume.

O resultado que interessa é o desconto que ainda dá lucro.

## Obra ou reforma com planilha do órgão

Use as quantidades da planilha. Cada item tem uma só destas bases, nesta ordem: cotação; insumo e horas da composição (analítico do edital ou SINAPI); preço do item sem BDI, inteiro, como custo do serviço pronto. Na última, material e mão de obra já estão dentro: não some horas desse item de novo. Nunca separe material por porcentagem ("58% do preço sem BDI").

## Procurar antes de dizer que falta

1. Outros arquivos da pasta: o anexo costuma vir com outro nome ou dentro de outro PDF.
2. PNCP: lista de arquivos da contratação.
3. Portal da disputa e site do órgão, pelo link do edital.
4. Pasta na nuvem citada no edital ou num PDF de links. No fluxo do card, `fontes/mapa_leitura.json` já traz em `pastas_nuvem` cada arquivo da pasta com o link de download, e o validador recusa dizer que falta o que está lá. **Google Drive:** a página da pasta mostra só os nomes, sem link, e isso não é barreira. Rode `python3 <pasta_skills>/analisar-edital/scripts/listar_pasta_drive.py "<link da pasta>" curva orcamento planilha termo`: cada linha traz o arquivo e o link que `baixar_documento` aceita. Sem palavras, lista tudo.
   - Anexe o termo e os anexos de quantidade que faltam no card. Com uma planilha por unidade, baixe as dos grupos que a empresa pode disputar.
   - Só diga que a pasta não abriu quando o comando sair com erro, e copie o erro em `procurado`.

Achou: anexe com `baixar_documento` (quando houver a ferramenta) e leia. Registre onde procurou em `procurado`. Barreira de login ou captcha encerra aquele portal.

## Campo `dados_essenciais` (obrigatório em `edital.json`)

```json
{"completo": false,
 "faltam": [{"documento": "Estudo Técnico Preliminar", "dado": "quantidade e capacidade das câmaras",
   "fonte": "TR 4.3", "impede": "calcular horas, peças e preço", "pedir": "o Estudo Técnico Preliminar e a relação de câmaras por unidade",
   "procurado": "pasta, PNCP e portal da disputa"}]}
```

- `completo: true` exige `faltam: []` e `base`: documento, página e a quantidade encontrada, por exemplo `{"completo": true, "base": "TR 1.1, p. 3: 22 aparelhos de 9.000 a 60.000 BTU/h", "faltam": []}`. Sem conseguir escrever a `base`, falta. `completo: false` exige ao menos um item, com todos os campos; `documento` pode ser `null` quando o edital não cita nenhum.
- Textos para leigo, sem sigla com nome comum, sem código e até 160 caracteres.
- Com o termo de referência em `nao_lido`, `completo: true` é recusado.
- A análise técnica pode descobrir a falta depois: grava o mesmo campo em `tecnica.json`. Basta um dos dois dizer que falta.
- A técnica também pode achar o que faltava: anexe o documento, leia e corrija `dados_essenciais` e `nao_lido` em `edital.json`, com a `base`. Sem essa correção o preço e a nota continuam bloqueados.
- O mesmo ponto entra em `atencao[]` só com o que ele acrescentar; não repita o texto.

Quem aplica a regra é o script `scripts/dado_essencial.py`, usado pela nota e pelo validador: com dado faltando a nota não sai, mesmo que haja preço gravado.
