# Dados da planilha de manutenção

Grave um JSON UTF-8. Campos desconhecidos são recusados. Use `null` para entrada sem dado e registre a causa em `fontes` ou na síntese. Valores monetários são números em reais. Percentuais são frações, por exemplo `0.15` para 15%. Texto que começa com `=`, `+`, `@` ou `-` entra na planilha com um apóstrofo na frente, para nunca virar fórmula.

O script `preencher_planilha.py` **gera** a planilha de 14 abas (não há mais arquivo-modelo). Sem custo de administração em lugar nenhum: o campo saiu, e `premissas.administracao` mandado por dados antigos é descartado.

Exemplo completo e real (UFRN, VRF): [assets/exemplo-planilha-dados.json](../assets/exemplo-planilha-dados.json). O resultado dele está em [assets/exemplo-planilha-modelo.json](../assets/exemplo-planilha-modelo.json).

Exemplo fictício, parcial:

```json
{
  "premissas": {
    "edital": "PE 10/2026",
    "objeto": "Manutenção de equipamentos",
    "vigencia_meses": 12,
    "teto_mensal": 8000,
    "preco_mensal": {"valor": 7200, "fonte": "Cenário-base, pendente de aprovação"},
    "tributos": {"valor": 0.15, "fonte": "Base de custos, competência do exemplo"},
    "dias_uteis": 21,
    "horas_jornada": 8,
    "parque_total": {"valor": 10, "fonte": "TR, relação de equipamentos"},
    "data_proposta": "2026-10-15"
  },
  "proposta": {"pecas": "Kit preventivo incluído. Corretivas conforme o TR."},
  "equipamentos": [
    ["Item 1", "Bomba", 10, null, null, null, "Alta", "Equipamento"],
    ["Item 1", "Bomba: visita trimestral", 10, 90, 45, "Minutos", "Alta", "Rotina", "Técnico", "Goiânia"],
    ["Item 1", "Bomba: revisão anual", 10, 365, 2, "Horas", "Alta", "Rotina", "Técnico"],
    ["Corretivas", "Corretiva de bomba, estimada", 6, 365, 3, "Horas", "Alta", "Corretiva", "Técnico"]
  ],
  "itens_edital": [
    ["1", "Manutenção de bomba", "equipamento", 10, 9000, 8100],
    ["2", "Corretiva de bomba", "serviço", 6, 1000, 900]
  ],
  "mao_de_obra": [["Técnico", 1, 4500, 0.65, 650, "Rateado conforme equipe dimensionada"]],
  "operacao": {"deslocamentos": {"mensal": 500, "fonte": "Premissa: 4 visitas"}},
  "pecas": [["Kit preventivo", 4, 120, "Incluído", 1, "7 dias"]],
  "obrigacoes": [["SLA", "Visita programada", "90 dias", "OS", "Mão de obra", "TR 3.2", "Médio"]],
  "fontes": [["TR.pdf", "Inventário", "p. 3", "Equipamentos", null, null]],
  "pendencias": [[1, "Confirmar cotação", "Analista", null, "Preço das peças", null]]
}
```

## Campos permitidos

- `premissas`: `edital`, `contratante`, `objeto`, `uasg_orgao`, `processo`, `local`, `data_proposta` (AAAA-MM-DD), `validade_dias`, `vigencia_meses`, `teto_mensal`, `preco_mensal` (o lance), `verba_pecas_sob_demanda`, `tributos`, `contingencia`, `margem_minima`, `dias_uteis`, `horas_jornada` (de 0 a 16), `fator_produtivo` (até 100%), `ausencia_horas_mes` (férias, feriados e treinamento, por pessoa), `reserva_horas`, `glosa_maxima`, `capital_giro_meses`, `primeiro_ciclo_dias`, `limite_desconto` (abaixo disso o órgão pode pedir prova de exequibilidade), `proponente`, `cnpj`, `contato`, `representante_legal`, `responsavel_tecnico`, `parque_total` (equipamentos do edital, obrigatório com `equipamentos`), `primeiro_ciclo_horas` e `primeiro_ciclo_capacidade` (toda a carga do primeiro prazo e as horas da equipe presente nele), e os novos `caixa_livre` (caixa que a empresa tem livre), `meses_ate_receber` (aceite mais pagamento, em meses), `diferenca_lances` (decremento mínimo entre lances), `equipe_minima` (pessoas em campo que o edital fixa), `gasolina_litro`, `km_mes`, `valor_global_edital`. Um valor pode vir com sua fonte (`{"valor": ..., "fonte": "..."}`).

  **Lance com a verba de peças dentro** (`lance_inclui_pecas: true`, exige `verba_pecas_sob_demanda`): quando o edital manda somar a verba de peças no lance (valor mensal no sistema do órgão = (serviços × 12 + verba) ÷ meses), `preco_mensal` e `teto_mensal` são os **totais do sistema**, e a célula de teste do Resumo é o lance total. Dois campos opcionais completam a conta: `verba_pecas_custo` (R$ por ano: custo de varejo posto se toda a verba for usada; sem ele vale o próprio valor da verba, peça sem lucro, marcado como estimativa) e `verba_pecas_tributos` (fração; sem ele vale a dos serviços). O Resumo, o BDI e Preço (bloco "No sistema do órgão"), os testes da Exequibilidade (teto, limite do edital, margem, cenários e sensibilidade) e os Checks passam a usar os totais; os serviços ficam de detalhe. O caixa mês a mês continua só dos serviços. Em `planilha-modelo.json` (`inclui_pecas: true`), os nomes `lance`, `teto`, `lucro`, `margem`, `zero` e `piso` são os do sistema; os de serviços saem como `lance.srv`, `teto.srv`, `lucro.srv` e `margem.srv`, a verba por mês como `verba.m`, o custo das peças da verba como `vbc.m`, e `custo.sis`, `trib.sis` e `lim.sis` (limite do edital, o único limite de preço mínimo) completam o conferir. `conferir_planilha.py` compara esses totais com o card quando ele traz `lance_inclui_pecas`.
- `parametros`: os parâmetros do painel do CRM, pela chave estável (`preventiva.mensal_min`, `preventiva.semestral_min`, `preventiva.anual_min`, `preventiva.mensal_dia_pessoa`, `preventiva.semestral_dia_pessoa`, `preventiva.anual_dia_pessoa`, `corretiva.falha_mensal_pct` (em %), `corretiva.horas`, `deslocamento.km_por_litro`). Cada um pode vir como número ou `{"valor", "origem": "n|g|p|e|b"}`. Sem a chave, vale o padrão do grupo, com origem "a confirmar".
- `proposta`: `preco`, `pecas`, `atendimento`, `mobilizacao`, `reajuste`, `observacoes`. Só isto vai ao órgão.
- `operacao`: cada grupo aceita `mensal`, `fonte` e, opcionais, `inicio` (pago antes de começar), `volta_fim` (caução que volta no fim), `pendente: true` (exigido pelo edital e ainda sem valor) e `exigido`. Grupos: `pecas`, `cmms`, `deslocamentos`, `ferramentas`, `ensaios`, `epis`, `garantias`, `treinamentos`, `residuos`, `subcontratacao`, `comunicacao`, `mobilizacao`, `capital_giro`, `bases` (base, escritório, oficina, depósito), `plantao` (sobreaviso e acionamento), `consumiveis` (material de consumo fora do kit de peças), `instalacao` (material e obra civil) e `outro`. Com preço formado, **todo grupo é obrigatório**, com valor e fonte: se não se aplica, `mensal: 0` e `"Não se aplica: <motivo>"`; se falta cotação, valor estimado e `"Estimado: <base da estimativa>"`; se o custo está em outra linha, `mensal: 0` e diga em qual. Quando há peças detalhadas, a planilha calcula a reserva e a inclui uma vez no custo.
- `ferramentas`: `{"compra": 30000, "vale_no_fim": 0, "parte_deste_contrato": 0.5, "aluguel_mes": null}`. A planilha compara comprar só para este contrato, comprar e usar por 5 anos, dividir com outro contrato e alugar, e o Resumo pergunta se a empresa já tem as ferramentas. Com `ferramentas`, a linha `operacao.ferramentas` fica com `mensal: 0`.
- `equipamentos`: item, família, quantidade, periodicidade em dias, tempo por evento, `Minutos` ou `Horas`, criticidade, tipo da linha, e opcionais: quem faz (nome da função de `mao_de_obra`, `Dupla` ou `Qualquer um`), local, observação, visita, vezes por ano e extra (horas por vez além do tempo, na 14ª coluna; as horas por vez da planilha são tempo + extra):
  - `Equipamento`: uma linha por item do edital, com a quantidade dele. Só esta soma no parque. Inclua também o equipamento sem preventiva, com periodicidade e tempo `null`.
  - `Rotina`: outra visita do mesmo equipamento (semestral, anual). Soma visitas e horas, não aparelhos. Em ar-condicionado de pequeno e médio porte, `visita` = `mensal`, `bimestral`, `trimestral`, `semestral` ou `anual` faz as horas saírem dos parâmetros (jornada ÷ aparelhos por dia por pessoa), e `vezes` diz quantas vezes no ano; a visita maior entra no lugar da mensal, sem somar.
  - `Corretiva`: falhas e emergências. `visita: "falha"` usa a taxa e as horas dos parâmetros (`corretiva.falha_mensal_pct` e `corretiva.horas`).
  - `Serviço`: laudo, documento, gestão, deslocamento. Soma só horas.
  - `Início`: vistoria e correções do começo. Contam por inteiro no primeiro mês; `visita: "mes2"` deixa a linha para o mês seguinte.
- `carga` e `custo_ref`: `carga` é o conteúdo de `carga.json` (lido sozinho da pasta da planilha; `--carga` indica outro). Traz as horas por função e por mês, as famílias de aparelhos, as exigências e a origem dos parâmetros. `custo_ref` liga cada exigência à linha de custo que a paga: `{"R-01": ["Equipe (Custos MO)"]}`. Exigência de execução, de peça ou de prazo sem linha vira "✕ sem linha de custo" em Obrigações e SLA, nos Checks e em `validacao.json`.
- `itens_edital`: item, descrição, unidade, quantidade, valor máximo unitário (`null` se sigiloso), valor unitário proposto, e opcionais: papel (`"lance"` para o item cujo unitário é o lance, `"verba"` para a verba de peças) e quantidade garantida (em registro de preços, mostra o resultado com a quantidade máxima e com a que o órgão garante). Copie todos os itens da planilha de preços do edital. A soma fecha com `preco_mensal` × `vigencia_meses` (com `lance_inclui_pecas`, menos a verba). A aba Proposta Comercial lista todos esses itens, com valor unitário e total de cada um.
- `mao_de_obra`: função, FTE, salário com adicionais, fração de encargos, benefícios, observação, e opcionais: mínimo do edital, papel (`campo` ou `apoio`; engenheiro, responsável, preposto e plantão são apoio por padrão), jornada própria em horas por dia (até 16) e aproveitamento próprio da jornada (fração). Os dois valem no lugar dos gerais para aquela função. O custo vem pronto da base (`consultar_base.py`): a conta é salário × (1 + encargos) + benefícios.
- `pecas`: descrição, quantidade anual, preço do pacote, tratamento, estoque mínimo, prazo de reposição, e opcionais: unidades no pacote, frete do pacote, impostos (fração), loja, data, quão certo (`preço cotado`, `estimativa`), link. O custo unitário é o custo posto: (preço × (1 + impostos) + frete) ÷ unidades.
- `especialidades`: profissionais que o edital exige (profissional, quantos, nível, especialidade, conselho, quando cobra, executa?, está no custo?, situação com ✓ ! ✕, o que falta).
- `cenarios`: `{nome, corretivas, pecas, produtividade, atraso}`, multiplicadores sobre a base (1 mantém). Sem a lista, valem Difícil, Como está e Favorável.
- `temas`: os 14 temas de termo contra contrato (`tema`, `termo`, `situacao`: `igual`, `diverge`, `só um fala` ou `nenhum fala`, `contrato`, `efeito`, `uso`).
- `cotacoes` e `verba_pecas`: saída de `cotacoes.py` (skill `cotar-pecas-materiais-licitacoes`) e as trocas de exemplo da verba do órgão.
- `capacidade_por_local`: conta básica de viabilidade, `[tipo e capacidade, local, quantidade, TR cada, família]`.
- `obrigacoes`: tema, obrigação, prazo/meta, evidência, custo previsto, referência, risco (`Alto`, `Médio`, `Baixo`), e opcionais: o que o prazo mede e como conta.
- `fontes`: arquivo ou URL, conteúdo usado, página/aba/item, aplicação, data-base, observação.
- `pendencias`: número, ação, responsável, prazo, impacto, evidência.
- `rastreio`: os números das versões usadas, para a aba Fontes (`skills`, `custos`, `instrucoes`, `parametros`, `empresa`, `documentos`, `cotacoes`, `modelo`). O que faltar aparece como "sem registro".

Não há limite de linhas. O script recusa, com a causa: parque diferente do edital, aparelho contado duas vezes, horas de serviço repetidas em `reserva_horas`, custo sem valor nem motivo, item acima do máximo, itens que não fecham com o valor global e turno de mais de 16 horas. Corrija o dado; não ajuste `parque_total` para fazer a conta fechar.

Depois de gerar, rode `conferir_planilha.py` (ver o Passo 4 do `SKILL.md`).
