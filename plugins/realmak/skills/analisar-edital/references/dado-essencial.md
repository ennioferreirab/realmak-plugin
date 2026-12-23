# Dado essencial: sem ele não há preço nem nota

Regra do grupo (23/12/2026). É o único lugar que a define; as outras skills apontam para cá.

**Dado essencial** é o que diz **o que será atendido e quanto**: número e porte dos equipamentos, área, postos, quantidade de serviços, e o que cada unidade paga cobre. Sem ele, qualquer hora, equipe, custo ou margem é suposição, e suposição não vira número no card.

**Faltou e não foi possível obter: não dimensione, não precifique, não dê nota.** Diga o que falta, onde o edital diz que está, o que isso impede e o que pedir ao órgão. A habilitação e a leitura do edital continuam completas.

| Situação | O que fazer |
|---|---|
| O edital remete a um anexo com quantidade, porte ou área, e ele não veio | Procurar (abaixo). Não achou: falta |
| A "quantidade" é o valor em reais (unidade a R$ 1,00) e nenhum documento diz quantos equipamentos ou serviços há | Falta. Reais orçados não são quantidade |
| O serviço existe, mas nenhum documento diz quantos equipamentos, que porte ou que área | Falta |
| Quantidade conhecida, porte ou modelo só de parte dos itens | Não falta: o item fica como lacuna e o resto segue |
| Quantidade conhecida, falta preço de mercado | Não falta: cotar |
| Sob demanda por tabela oficial (SINAPI, SEINFRA e similares) com desconto, ou com preço por serviço definido | Não falta: o preço de cada serviço é conhecido |
| Postos ou equipe mínima definidos no edital | Não falta |
| Falha de aparelho, chamados por ano, periodicidade, salário, tributo, viagem | Não falta: parâmetros do grupo e base de custos |
| Uma pessoa informou a quantidade no comentário do pedido | Não falta: use o número com a fonte "informado por <nome>" |

**Custo como porcentagem do valor orçado é proibido sempre** ("peças a 47% do orçado", "custo a 70% do referencial"). É tirar o custo do próprio preço. Custo vem de cotação, base de custos, tabela oficial ou composição. Peça de quantidade conhecida sem anúncio segue a regra da cotação (máximo do edital mais 5%).

**Análise refeita responde de novo.** Pode aproveitar fatos conferidos da leitura anterior, mas o dado essencial se confere nos documentos de agora. O serviço que roda a análise recusa a leitura sem essa resposta.

## Procurar antes de dizer que falta

1. Outros arquivos da pasta: o anexo costuma vir com outro nome ou dentro de outro PDF.
2. PNCP: lista de arquivos da contratação.
3. Portal da disputa e site do órgão, pelo link do edital.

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
- A análise técnica pode descobrir a falta depois: grava o mesmo campo em `tecnica.json`. Basta um dos dois dizer que falta.
- O mesmo ponto entra em `atencao[]` só com o que ele acrescentar; não repita o texto.

Quem aplica a regra é o script `scripts/dado_essencial.py`, usado pela nota e pelo validador: com dado faltando a nota não sai, mesmo que haja preço gravado.
