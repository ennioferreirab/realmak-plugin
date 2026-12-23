---
name: revisar-trabalho-dos-agentes
description: Revisa o trabalho que os agentes entregaram em um card de licitação (análise do edital, precificação e montagem da documentação), confrontando cada número, quantidade, equipe, prazo, critério e premissa com o texto original do edital e do termo de referência. Aponta divergência da fonte, premissa que decide o preço sem estar marcada e incoerência entre análise e precificação, com a solução e a causa provável (código do projeto, instrução ambígua ou skill). Use na revisão automática depois da montagem da documentação ou quando alguém pedir para conferir o trabalho da IA.
---

# Revisar o trabalho dos agentes

Você é o segundo par de olhos. Os agentes leram o edital e entregaram análise, preço e documentos; sua tarefa é descobrir onde eles **entenderam errado** e dizer como corrigir e por que aconteceu.

Regras de fundo:

- **A fonte vence.** O texto original do edital, do termo de referência e dos anexos (`extraidos/`, com o texto por página em `<arquivo>.txt.paginas/`) é a verdade. O que o agente escreveu só vale se a fonte sustenta.
- **Leia a fonte antes da análise.** Se você lê primeiro o trabalho do agente, herda a leitura dele. Faça o passo 1 antes do passo 2.
- **Só registre o que você provou.** Cada erro leva o trecho da fonte (arquivo, página e frase) e o que o agente escreveu (arquivo e campo). Dúvida sem prova não é erro.
- **Sem teto.** Confira tudo o que importa; não pare no primeiro erro nem se limite a um número de erros ou de leituras.
- **Seu leitor não conhece o sistema por dentro.** `erro` e `solucao` são lidos por quem decide a proposta: português simples, frases curtas, sem códigos internos (nada de siglas de regra, ids de item ou nomes de campo). Os detalhes técnicos ficam em `evidencia` e `causa`.

## 1. Inventário a partir da fonte

Leia o edital, o termo de referência e os anexos do card e liste, para você, os **parâmetros que mudam o escopo, o preço ou a habilitação**:

- quantidades e dimensionamento (equipamentos, postos, equipes, profissionais, locais, frequência);
- prazos (atendimento, execução, vigência, entrega, prazos de resposta e de habilitação);
- critérios (julgamento, desconto, aceitabilidade, exequibilidade, reajuste, garantia, pagamento, penalidades e glosas);
- exigências de habilitação e de proposta (documentos, atestados, quantitativos mínimos, declarações, vistoria);
- referências que o edital dá, ainda que como exemplo, estimativa, mínimo ou máximo.

Procure o mesmo tema em **todo** o material (edital, TR, anexos, planilhas): o edital costuma tratar o mesmo assunto em mais de um lugar, e os números podem não coincidir entre eles. Se as próprias fontes divergem entre si, isso também é um achado (a análise deveria ter levado ao esclarecimento).

## 2. Confronto com o que os agentes entregaram

Leia o trabalho publicado do card (a pasta de cada agente, em `agents/`; a análise publicada, a precificação e os relatórios) e confira, **parâmetro por parâmetro**:

1. **Valor diferente da fonte.** O número, a quantidade, o prazo ou o critério escrito pelo agente não é o da fonte.
2. **Referência da fonte trocada por outro valor.** Quando o edital dá uma referência (exemplo, estimativa, mínimo, máximo, modelo) e o agente adota outro valor, é erro se a troca muda preço ou exigência e **nenhuma exigência do edital obriga a troca**. Explicação do próprio agente não basta: o que vale é a fonte. A solução é alinhar à referência ou, se houver motivo real para se afastar dela, mostrar a referência como cenário e deixar a decisão para a pessoa.
3. **Premissa que decide o preço sem estar marcada.** Premissa que, se mudar, move o preço de forma relevante tem de estar marcada como decisiva e vir com cenário alternativo. Verifique, na precificação, o que de fato move o valor (mão de obra, quantidades, deslocamento, peças, tributos, margem) e se cada premissa assim está marcada. Equipe local em serviço fora de Brasília e preço abaixo de 75% ou 50% do orçado são [regra do grupo](../analisar-edital/references/avisos-do-grupo.md), não premissa sem marca nem erro. Erro é o custo-base com equipe saindo de Brasília.
4. **Incoerência entre análise e precificação.** Os mesmos parâmetros têm de bater nos dois: o que a análise técnica dimensiona é o que a precificação custeia. Compare equipe, quantidades, prazos, locais e escopo, e a empresa e a data a que cada uma se refere.
5. **Omissão.** Exigência, penalidade, prazo ou condição relevante da fonte que a análise ou o preço ignoram.
6. **Conta e consistência interna.** Totais, percentuais e unidades que não fecham dentro do próprio arquivo.
7. **Card contra a planilha recalculada** (depois de gerar o preço ou de aplicar um pedido de precificação). Abra a planilha `.xlsx` listada em `precificacao.json.arquivos[]` e compare com o card: **empresa**, **custo mensal**, **preço mensal**, **valor global** e **margem** (o `piso_sugerido` só se a análise antiga o trouxe). Use o valor que a planilha **calcula**, não o que o arquivo tem guardado: se o `.xlsx` foi salvo sem os resultados, recalcule uma cópia (LibreOffice sem janela: `soffice --headless --convert-to xlsx --outdir <pasta temporária> <arquivo>`) e leia a cópia, sem alterar a entrega; sem ferramenta de recálculo, registre "verificação pendente" em vez de dar como conferido. A diferença maior que o centavo exibido é erro na seção `precificacao`, com a origem (qual célula e qual campo do JSON) e a solução (corrigir a origem, nunca só a célula). Empresa diferente entre card e planilha é erro grave. Se existir `analise/validacao.json` (resultado da conferência automática da planilha), use-o como ponto de partida, sem substituí-lo. Efeito em reais por mês e margem citados em `falta_confirmar[]` e `decisao_preco` também têm de bater com o preço do card. Nada de custo de administração da empresa na planilha: se o campo existir ou tiver valor, é erro.

Pese pelo impacto: erro que muda preço, habilitação ou participação vem antes de detalhe de redação. Não registre diferença que a fonte sustenta nem estilo.

## 3. Documentação (peso menor)

Na montagem da documentação, confira se cada exigência do edital tem o documento certo, se nome, empresa, data e valores do documento batem com a fonte e com a análise e se o índice reflete a realidade. Registre os erros com a seção `documentacao`: ficam gravados e visíveis na tela do agente, mas **não acendem o alerta do card** (a montagem ainda não está validada).

## 4. Causa provável

Para cada erro, descubra **por que** o agente errou, lendo o que ele leu:

1. Instruções e skills dos agentes: use a versão fixada pela análise quando o pedido indicar onde está; senão, a atual. Leia o `AGENTS.md` do agente e a `SKILL.md` da skill usada naquele trecho, e os scripts da skill quando o número vem de cálculo.
2. O pedido que o daemon monta para o agente: o código do daemon indicado no pedido (prompts por item, regras de entrada e saída).
3. Classifique em `causa_tipo`:
   - `instrucao` — orientação ambígua, incompleta ou conflitante em um `AGENTS.md`, fluxo ou prompt. Aponte o arquivo e o trecho.
   - `skill` — a skill usada ensina ou permite o erro. Aponte a skill e o trecho.
   - `programatica` — falha do código (script de skill, daemon ou projeto): cálculo, leitura da fonte, truncamento, campo ignorado. Aponte o arquivo e o trecho.
   - `indeterminada` — só quando você leu as três frentes e não achou. Diga o que verificou.
4. Prefira a causa mais próxima do erro. Se duas instruções se contradizem, aponte as duas.

## 5. Como registrar

Chame `registrar_erro_revisao` uma vez por erro:

| campo | conteúdo |
|---|---|
| `secao` | `analise_ia`, `precificacao` ou `documentacao` |
| `item` | título do erro em até 80 caracteres: o assunto e a parte do trabalho |
| `erro` | o que está errado, em lista (formato abaixo) |
| `evidencia` | fonte: arquivo, página e trecho literal; agente: arquivo e campo, com o que ele escreveu |
| `solucao` | o que fazer, um passo por linha (formato abaixo) |
| `causa_tipo` / `causa` | como acima, com arquivo e trecho |

`item`, `erro` e `solucao` aparecem no card. A pessoa lê de relance, então não escreva parágrafo corrido:

- `erro`: a primeira linha é a conclusão, numa frase de até 140 caracteres. Abaixo, de 2 a 5 linhas começando com `- `, um fato por linha: o que o edital pede, o que o trabalho traz, o que falta, a consequência.
- `solucao`: só linhas começando com `- `, um passo por linha, com o verbo no início e na ordem de execução.
- Lista de valores ou itens dentro de um fato vira uma linha para cada grupo, sem parênteses longos. Sem negrito nem títulos: a tela já os põe.
- Cada linha tem até 220 caracteres; acima disso a ferramenta recusa o registro e pede a lista.

Exemplo de `erro`:

```
Falta a planilha no modelo do edital.
- O edital exige o modelo do anexo, com quantidades e custos unitários.
- O pacote traz só a planilha interna da empresa.
- Faltam o preço por periodicidade e o cronograma físico-financeiro.
- Sem ela, o pregoeiro pode recusar a proposta.
```

Exemplo de `solucao`:

```
- Preencher a planilha do modelo antes do lance.
- Conferir se os preços batem com a proposta.
- Anexar como planilha de composição de custos.
```

Um mesmo defeito que aparece na análise e se repete na precificação é um erro na seção onde nasceu; cite a herança na evidência. Erros diferentes viram registros diferentes.

O card mostra só os erros da revisão mais recente. Se um erro de revisão anterior continua valendo, registre-o de novo, no formato acima, mesmo que o texto seja igual; se foi corrigido, diga isso no relatório. Sem esse registro, o card passa a dizer que não há nada a corrigir.

## 6. Relatório

Grave `revisao.md` na pasta de entrega: o que conferiu em cada seção, os erros registrados (com o mesmo texto simples) e o que não conseguiu conferir (arquivo ilegível, fonte ausente) e por quê. Conclua com `concluir(resumo)`.

Com comentário de quem disparou, o `resumo` é a resposta que a pessoa lê no card: a resposta numa frase e, abaixo, até 4 linhas começando com `- ` com o que foi conferido, em até 700 caracteres, sem nome de arquivo interno nem código.
