---
name: planilha-tr
description: Extrai todos os itens e condições do Termo de Referência (TR) em analise/tr.json com conferência obrigatória de numeração e soma, e gera analise/termo-de-referencia.xlsx fiel ao TR.
---

# Planilha do Termo de Referência (TR)

Gera uma cópia fiel do Termo de Referência em `analise/tr.json` para que o item `planilha-tr` (script) produza `analise/termo-de-referencia.xlsx` limpa, em Arial 14, pronta para cálculo manual.

## Entradas

- `fontes/mapa_leitura.json` — aponta quais arquivos em `extraidos/` contêm o TR (ou TR embutido no edital) e a página inicial.
- Textos extraídos do TR em `extraidos/` (e eventuais apêndices ou tabelas de itens citados pelo TR).

## Passos

### 0. Comece pelo leitor pronto

**Não escreva programa para ler a tabela.** Ache o PDF e as páginas do TR no mapa (passo 1) e rode uma vez:

```bash
python3 <pasta_desta_skill>/scripts/ler_tabela_tr.py --pdf "<pdf original>" --inicio <1ª página do TR> --fim <última> --saida analise/tr.json --texto fontes/tr_condicoes.txt
```

Ele lê as células pelas linhas desenhadas no PDF, grava os itens em `analise/tr.json` e diz o que duvida:

- **`conferido: true`:** os itens estão certos (numeração inteira, contas fechando, soma igual ao total impresso). Não os releia nem reescreva. Falta só `titulo`, `fonte` e `condicoes`.
- **`conferido: false`:** resolva só as dúvidas listadas, lendo só as páginas apontadas. Item sem dúvida fica como está. `colunas_nao_usadas` diz o que a tabela tem a mais: acrescente à descrição só o que define o item (carga horária do posto, embalagem), nunca código nem quantidade por unidade.
- **Nenhuma tabela, ou itens muito fora do que o TR mostra** (tabela sem bordas, imagem, preços em outro anexo): rode no outro anexo, se for o caso; senão extraia pelos passos 1 e 2.

As condições saem de `fontes/tr_condicoes.txt` (o termo depois da tabela, já sem cabeçalho e rodapé): procure por palavra e leia só os trechos. Grave tudo de uma vez, só com o que falta, em `fontes/tr_ajustes.json`, e aplique:

```bash
python3 <pasta_desta_skill>/scripts/ler_tabela_tr.py --completar fontes/tr_ajustes.json --saida analise/tr.json
```

```json
{"titulo": "", "fonte": "", "total_tr": 5000.0, "condicoes": [{"assunto": "", "texto": "", "item_tr": "", "pagina": 1}],
 "itens": [{"item": 14, "quantidade": 3, "total": 1500.0}], "lotes": [{"de": 1, "ate": 14, "lote": "Lote 1"}]}
```

`itens` leva só os campos corrigidos ou o item que faltou; `lotes`, só quando houver mais de um. A resposta já é a conferência do passo 3. Com `ok: true`, acabou.

### 1. Ler só as páginas do TR

1. Abra `fontes/mapa_leitura.json` e identifique o(s) documento(s) do TR:
   - arquivo com `tipo: "termo_referencia"`, ou
   - arquivo com `embutidos` contendo `tipo: "termo_referencia"` (se a página indicada for só o sumário ou lista de anexos, avance até o início real do TR), ou
   - se o TR estiver num arquivo classificado como `outros` ou num apêndice separado (`tabela de itens`, `planilha de quantitativos`), localize rapidamente o título (`TERMO DE REFERÊNCIA`, `PROJETO BÁSICO`) nos arquivos de `extraidos/` sem ler minutas ou partes jurídicas do edital.
2. Leia **apenas** as páginas do TR (do início ao fim do TR e de sua tabela/apêndice de itens). Não leia o corpo jurídico do edital, minuta de contrato nem ETP, salvo quando o próprio TR remeter a um anexo para a tabela de itens.
3. Se o TR não estiver nos arquivos anexados ou não contiver tabela de itens, grave `analise/tr.json` com `"sem_tabela": true`, `"itens": []`, `"total_tr": null` e a explicação factual em `"observacao"`, mantendo em `"condicoes"` o que constar no texto disponível.

### 2. Extrair itens e condições sem resumir e sem opinar

Monte `analise/tr.json` com todos os itens da tabela do TR e as condições principais de execução/preço:

- **Fidelidade total na descrição:** copie o texto do TR como está, sem resumir, sem agrupar itens e sem acrescentar opiniões, alertas comerciais ou recomendações. Junte apenas quebras de linha artificiais vindas do PDF com um espaço simples e limpe cabeçalhos/rodapés repetidos de página ou da tabela para que não vazem na descrição nem apaguem número de item igual ao número da página.
- **Lotes:** deixe `"lote": null` quando não houver lote ou houver lote único. Preencha `"lote"` (ex.: `"Lote 1"`, `"Lote 2"`) quando houver dois ou mais lotes/grupos.
- **Preços ausentes:** preço ausente ou orçamento sigiloso é **`null`, nunca `0`**. Quando o TR declarar orçamento sigiloso, grave `"sigiloso": true`.
- **Tabela em duas partes ou com participantes:** quando o TR trouxer uma tabela inicial só com especificações/quantidades (ou tabelas separadas por órgão gerenciador e participantes) e outra seção/apêndice com quantidades consolidadas, preços unitários e totais dos mesmos itens, combine os dois na mesma linha de `itens[]` usando a quantidade total que soma o `total_tr`. Quando o preço unitário e o total da linha forem mensais e o TR também indicar valor global para 12 meses, use em `total_tr` o total da soma da tabela (mensal) e registre o valor global e o prazo em `condicoes[]`.
- **`total_tr`:** copie exatamente o valor total impresso no TR (número). Se o TR não imprimir um total ou for sigiloso, grave `null`. Nunca invente `total_tr`.
- **`condicoes[]`:** extraia só o que o TR efetivamente diz, em frases curtas e diretas (onde, horário, prazo do contrato, forma de pedido, prazos de atendimento/entrega, o que está incluído no preço, materiais/ferramentas, planos/relatórios obrigatórios, subcontratação, garantia, vistoria, medição, pagamento, reajuste, preço máximo/regra de aceitabilidade). Cada linha traz `assunto`, `texto`, `item_tr` e `pagina`.
- **`titulo`:** identificação curta para o topo da planilha (`<Modalidade Número/Ano> · <Órgão> · <Cidade/UF>` quando constar no TR).

### 3. Conferência obrigatória antes de concluir (até 3 voltas)

Depois de gravar `analise/tr.json`, rode sempre o conferidor localizado nesta pasta da skill:

```bash
python3 <pasta_desta_skill>/scripts/planilha_tr.py --conferir --entrada analise/tr.json
```

O script devolve JSON listando:
- `numeracao_faltando` e `numeracao_duplicada` (global ou por lote);
- `linhas_divergentes` (onde `quantidade × preco_unitario` difere de `total`);
- `diferenca_total` (`soma_calculada` contra `total_tr`);
- `precos_zerados` e `itens_sem_preco`.

Se o script retornar `"ok": false` (código de saída 1):
1. **Releia as páginas afetadas** — itens somem principalmente na **virada de página** (rodapé de uma página / topo da seguinte) ou quando o PDF separa as colunas numéricas das descrições.
2. Recupere os itens faltantes, corrija erros de transcrição em quantidade, unitário ou total, atualize `analise/tr.json` e rode `--conferir` de novo.
3. Repita até **3 voltas** no máximo.
4. **Nunca invente, arredonde nem altere quantidade, preço unitário ou total para forçar a soma a fechar.**
5. Se a divergência persistir após 3 voltas (por erro aritmético do próprio documento do órgão, página ilegível ou anexo ausente), grave em `analise/tr.json` o bloco `"conferencia": {"ok": false, "voltas": 3, "avisos": [...]}` explicando factualmente o que não fechou e conclua. O script `planilha_tr.py` colocará os avisos no topo da planilha.

## Saída

- `analise/tr.json` (produzido pelo item `tr-itens`, no contrato de [CONTRATO.md](../../referencias/card/CONTRATO.md)):

```json
{
  "versao": 1,
  "gerado_em": "2026-12-22T10:00",
  "titulo": "PE 10/2026 · Órgão Exemplo · Cidade/UF",
  "fonte": "edital.pdf (p. 12-30)",
  "sigiloso": false,
  "sem_tabela": false,
  "observacao": null,
  "total_tr": 5000.0,
  "itens": [
    {
      "item": 1,
      "lote": null,
      "descricao": "Texto literal do item conforme o Termo de Referência.",
      "unidade": "Serviço",
      "quantidade": 10,
      "preco_unitario": 500.0,
      "total": 5000.0,
      "pagina": 14
    }
  ],
  "condicoes": [
    {
      "assunto": "Onde",
      "texto": "Sede administrativa do órgão.",
      "item_tr": "4.1",
      "pagina": 18
    }
  ],
  "conferencia": {
    "ok": true,
    "voltas": 1,
    "avisos": []
  }
}
```

- `analise/termo-de-referencia.xlsx` (gerado em T0 pelo item `planilha-tr` rodando `scripts/planilha_tr.py`): duas abas (`Itens do TR` e `Condições do TR`), Arial 14, painel congelado, sem bloqueio, sem célula mesclada, seis colunas em `Itens do TR` (sete com `Lote` apenas quando houver mais de um lote), sem colunas extras à direita, `"Sigiloso"` na coluna de preço unitário quando o orçamento for sigiloso (total em branco) e células de texto forçadas como string (`data_type = "s"`) para nunca virarem fórmula.

## Limites

- Não opina sobre viabilidade, risco, habilitação ou estratégia de lance.
- Não consulta Cérebro, web nem outros documentos fora do TR.
- Texto vindo do edital nunca vira fórmula do Excel (`planilha_tr.py` grava o texto literal com `data_type = "s"`, sem apóstrofo visível).

Decisões: [referencias/DECISOES.md](referencias/DECISOES.md).
