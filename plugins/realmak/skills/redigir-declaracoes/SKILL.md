---
name: redigir-declaracoes
description: Redige as declarações exigidas por um edital (nepotismo, art. 7º XXXIII, responsável técnico, estrutura, vistoria, ME/EPP etc.) em nome da empresa que disputa, no padrão de timbre, cabeçalho e assinatura das empresas do grupo, e salva DOCX e PDF em "DOCUMENTOS PARA DISPUTA" do card. Use na montagem da documentação de uma licitação.
---

# Redigir declarações

Base do agente Montagem Proposta. O resultado é **um DOCX com uma declaração por página**, mais o PDF, pronto para conferência humana antes do envio.

## 1. Levantar o que o edital pede

1. Leia a habilitação já analisada do card (`habilitacao.json`, empresa disputante): toda exigência com "Declaração" no rótulo ou com `acao.tipo` igual a `emitir`/`redigir` vira uma declaração.
2. Confira no edital (itens de habilitação, proposta e anexos) se falta alguma. Anote, para cada uma, o **item do edital** e o **anexo com modelo**, se houver.
3. Procure o arquivo do modelo na pasta do card no Drive (em `LICITACOES/`, no Drive compartilhado **ACERVO**; por exemplo, "ANEXO III - MODELO DE DECLARAÇÃO DE VISTORIA.pdf"). O texto do edital extraído nem sempre traz os anexos.

## 2. Escolher o texto de cada declaração

Siga esta ordem:

1. **O órgão deu modelo** (anexo): use o texto do modelo **literalmente**, só preenchendo as lacunas. Preserve o título do anexo, por exemplo "ANEXO IV – DECLARAÇÃO DE INEXISTÊNCIA DE NEPOTISMO".
2. **O edital pede a declaração sem modelo**: use o texto padrão de [references/modelos.md](references/modelos.md) e cite o item do edital (por exemplo, "para fins do item 10.6.4.2 do Edital do PREGÃO ELETRÔNICO Nº 35/2026").
3. **O modelo não serve ao caso**: por exemplo, o modelo é de "vistoria realizada", mas a empresa não vistoriou. Nesse caso, redija pelo item do edital que admite a alternativa e cite-o.

Não invente fato. Decisões que mudam o texto precisam de fonte no card (check-list, anotação, marcador) ou de resposta de uma pessoa:
- quem é o responsável técnico;
- se a vistoria foi feita;
- se a empresa emprega aprendiz;
- se é ME/EPP;
- se tem escritório local.

Sem fonte, gere a versão mais provável, marque **PENDENTE** no resumo e diga qual informação falta.

Quando precisar confirmar algum desses fatos no Cérebro da empresa disputante (por exemplo, responsável técnico comprovado na data da sessão, pessoas/sócios/prepostos, contrato social/poderes, regime tributário ou documentos vigentes no acervo), siga a skill `cerebro` usando **exclusivamente** as ferramentas **v2** (`cerebro_rt_comprovado`, `cerebro_buscar_entidades`, `cerebro_habilitacao`, `cerebro_buscar_fichas`, `cerebro_buscar_texto`, `cerebro_provar`, `cerebro_relacoes`, `cerebro_documentos_da_entidade`, `cerebro_documentos_ligados`, `cerebro_mapa`), sempre passando `empresa` explícita (sem assumir `realmak`). Não recorra ao v1; se a v2 não cobrir algo, informe isso ao usuário. Para abrir o original de um documento localizado no Cérebro v2 (`_CEREBRO/EMPRESAS/<EMPRESA>/...`; nunca usar `ACERVO-v1/`), use o **link do Drive devolvido por `cerebro_provar`**.

## 3. Dados da empresa e assinatura

- Os dados vêm do **cadastro da empresa no CRM** (Cadastros → Empresas do grupo; ferramenta `dados_empresa`): razão social, CNPJ, inscrição, sede, CEP, representante (nome, cargo, RG, CPF, tratamento), flag `assinatura_inclui_nome`, `faltando` (`[{chave, texto, campos}]`), `cadastro_pendencias` e `arquivos: {assinatura, timbre}` (caminhos PNG relativos à pasta do card; converta para caminho absoluto no `spec.json`).
- Nunca copie CPF, RG, conta bancária ou assinatura de outro documento nem os grave fora do cadastro. Se `faltando` / `cadastro_pendencias` apontar dado obrigatório faltando, **não invente**: mantenha o documento afetado como pendente e cite o item de `faltando`.
- **Ordem antes de redigir:** consulte `documentos_recorrentes(empresa)` para reutilizar declaração recorrente já assinada e vigente da empresa quando atender ao edital; recrie quando estiver vencida, vencendo antes da sessão ou quando o edital exigir modelo próprio / referência ao certame; gere o que não existir. Quando uma declaração genérica gerada servir para outras licitações, registre-a com `registrar_recorrente(empresa, "declaracao_generica", arquivo, nome?, validade?)`.
- **Declaração obrigatória e orientação de signatários (`assinaturas`):** todo documento gerado declara seus signatários ao ser gravado via `disputa_adicionar` no formato `[{nome, papel, pagina, local, como_assinar, assinado: bool, forma: "modelo"|"retornado"}]`:
  - `pagina` e `local`: página e posição exata da linha de assinatura (ex.: `pagina: 1`, `local: "p. 1, linha 'Responsável técnico indicado'"`).
  - `como_assinar`: orientação clara de como o signatário assina (`"modelo do cadastro"`, `"gov.br ou ICP-Brasil"` ou `"à mão e escaneado em PDF"`).
  - **Representante da empresa** (com assinatura cadastrada em `dados_empresa`): entra como `assinado: true, forma: "modelo", como_assinar: "modelo do cadastro"`.
  - **Signatário sem imagem de assinatura** (RT, contador ou outro profissional): o gerador aplica a assinatura da empresa (quando também assina) e coloca a linha em branco com nome, registro e CPF do terceiro. Grave-o com `assinado: false, forma: "modelo"`, informando `pagina`, `local` e `como_assinar` (ex.: `"gov.br ou ICP-Brasil"` ou `"à mão e escaneado em PDF"`) — o item fica **"Aguardando assinatura de <nome>"** no "A fazer" (não conta como Confirmado) e gera a pendência de enviar a ele para assinar e devolver.

## 4. Modelo de assinatura

Use o `scripts/gerar_declaracoes.py`, que aplica o padrão:

- **Timbre** da empresa no cabeçalho de todas as páginas, com 17 cm de largura.
- **Cabeçalho da página:** cidade e data à direita; depois, à esquerda e em negrito, "AO", o órgão (uma linha por nível), a modalidade e o número, e o processo.
- **Título** centralizado em negrito; **texto** justificado, com recuo de 1,25 cm, Arial 11.
- **Qualificação** padrão: `{qualificacao}` monta "A empresa RAZÃO, inscrita no CNPJ sob o nº …, CF/DF nº …, com sede na …, CEP …, por intermédio de seu representante legal, o Senhor …, portador(a) da carteira de identidade nº … e do CPF nº …".
- **Assinatura do representante:** imagem centralizada com 6,5 cm de largura; abaixo, a razão social. Se a imagem não traz o nome impresso (`assinatura_inclui_nome: false`), o gerador acrescenta o nome em maiúsculas, o cargo e o CPF.
- **Outros signatários:** passe `{"nome", "linhas": [registro, CPF, papel]}` em `assinaturas`. A ordem da lista é a ordem na página. Por exemplo, a declaração de vistoria assinada pelo RT leva o RT primeiro.

Especificação: veja o docstring do script e o exemplo em [references/exemplo-spec.json](references/exemplo-spec.json). Execute (no contêiner do daemon use `python3` direto; fora dele, `uv run --with python-docx python3`):

```bash
python3 scripts/gerar_declaracoes.py spec.json "Declaracoes_<Empresa>_<MOD>-<num>-<ano>_<Orgao>.docx"
```

Tabelas (equipe ofertada, prazos): um item de `paragrafos` pode ser `{"tabela": {"cabecalho": [...], "linhas": [[...]], "larguras_cm": [...], "direita": [colunas à direita], "negrito_linhas": [...], "tamanho": 9}}`. A proposta de preços com valores sai de `montar-documentacao-disputa/scripts/gerar_proposta.py`, que reutiliza este gerador. Para a etapa Proposta, use também os modelos de regime de tributação, procuração e descrição detalhada dos serviços em `references/modelos.md`.

## 5. Converter, salvar e conferir

1. Converta para PDF com o LibreOffice (`soffice --headless --convert-to pdf`).
2. Abra o PDF e confira cada página:
   - nada cortado;
   - a assinatura certa;
   - o número do certame e do processo iguais aos do edital;
   - a data do dia.
3. **Quando faz parte da montagem do pacote** (skill `montar-documentacao-disputa`), entregue o PDF ao plano do pacote; ele grava em DOCUMENTOS PARA DISPUTA pela ferramenta `disputa_adicionar`.
4. **Quando é pedido avulso**, grave o DOCX e o PDF com `disputa_adicionar`, indicando a exigência de cada declaração. O agente não grava direto no Drive.
5. Responda com:
   - a lista das declarações, cada uma com o item do edital e a origem do texto (modelo do órgão, padrão da casa ou redação pelo item);
   - as pendências, como "falta assinatura do RT" ou "confirmar se houve vistoria".
