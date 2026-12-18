# Painel e relatório da análise (desenho v3)

O painel (`analise-manutencao.html`) e o relatório (`analise-manutencao-relatorio.html`, mais o `.md`) saem dos mesmos dados: `dados-analise.json` (a análise) e, depois da precificação, `planilha-modelo.json` (o preço, vindo do mesmo cálculo da planilha). Tudo que é novo é **opcional**: sem o bloco, a seção mostra uma frase curta ("Ainda sem preço: a precificação não rodou") e nada quebra. Análise antiga continua abrindo.

## Ordem

1. O item `tecnica` gera os dois arquivos sem preço.
2. A precificação grava a planilha e o `planilha-modelo.json` na pasta `analise/` e **refaz os dois arquivos** com o preço:
   `python <plugin>/skills/analisar-edital-manutencao/scripts/gerar_analise.py analise/dados-analise.json analise`.
   O script usa `analise/planilha-modelo.json` quando existe (ou o caminho de `--preco`).

## Painel: 11 abas em formato de planilha

Resumo · Preço e cenários · Dados do serviço · Equipamentos · Requisitos · Escopo e carga · Dimensionamento · Peças e materiais · Pontos de atenção · Documentos · Parâmetros e versões.

Um só `<script>` fixo, com a linha `const DADOS=<json>;` sozinha numa linha (o Odoo confere o código fixo pelo sha256; mudou o script, o realmak-crm acrescenta o novo hash). O que muda de uma análise para outra vai em `DADOS`, nunca no código.

## Relatório: 24 seções, sem script

1 Leitura rápida · 2 Preço e margem · 3 Cenários · 4 Caixa · 5 Horas por mês · 6 Para dar certo, precisa ter · 7 O que pode dar errado · 8 Prazos depois da ordem de início · 9 Quem paga o quê · 10 Dados do serviço · 11 Deslocamento e gasolina · 12 Equipamentos · 13 Escopo e carga · 14 Equipe · 15 A equipe aguenta? · 16 O que foi considerado · 17 Peças e materiais · 18 Requisitos · 19 Pontos de atenção · 20 Termo e contrato, tema por tema · 21 Próximos passos · 22 Parâmetros usados · 23 Versões para refazer a análise · 24 Documentos lidos. Com índice no alto.

## Campos novos de `dados-analise.json` (todos opcionais)

| Campo | Formato | Onde aparece |
| --- | --- | --- |
| `riscos[]` | as 4 colunas de hoje + `[4]` sinal de alerta, `[5]` quem cuida, `[6]` custo do controle (texto, com o valor quando houver) | Painel (Resumo) e relatório 7 |
| `documentos[]` | as 5 colunas de hoje + `[5]` páginas lidas (número) | Painel (Documentos) e relatório 24 |
| `documentos_faltam[]` | `[documento, quem cita, como a conta resolveu]` | Documentos |
| `viabilidade[]` | uma linha por local: `{local, aparelhos, capacidade_tr, horas_mes, pessoas, km_mes, litros, gasolina, situacao}` | Dados do serviço |
| `deslocamento` | `{gasolina_litro, km_litro, velocidade_kmh, cidades:[{nome, km_ida, fonte}]}` | Dados do serviço (calculadora) e relatório 11 |
| `carga_funcao[]` | `{funcao, pessoas, horas_necessarias, horas_tem, papel}` | Dimensionamento e relatório 14 |
| `semana_tipica` | `{equipes:[{nome, dias:[[manha, tarde] x5]}]}` com `manha`/`tarde` em `preventiva\|corretiva\|relatorios\|livre\|ausencia` | Dimensionamento |
| `profissionais[]` | `{profissional, especialidade, conselho, quando_cobra, participa, situacao: "temos\|depende\|sem saída\|não exige", falta}` | Dimensionamento |
| `temas[]` | os 14 temas de termo contra contrato: `{tema, termo, contrato, situacao: "igual\|diverge\|só um fala\|nenhum fala", efeito, uso}` | Pontos de atenção e relatório 20 |
| `contradicoes[]` | `{assunto, leitura_a, leitura_b, custo, conta_usa, fonte}` | Pontos de atenção |
| `cotacoes` | saída da skill `cotar-pecas-materiais-licitacoes` (`cotacoes.json`, ver SKILL dela) | Peças e materiais |
| `verba_pecas` | `{valor_anual, trocas:[{peca, quantidade}]}`: simulação de "quanto a verba compra" (as quantidades são exemplo quando o edital não traz histórico) | Peças e materiais e relatório 17 |
| `testes_equipe[]` | `[teste, precisa, tem, situacao: "cabe\|justo\|não cabe\|com condição", frase]` | Dimensionamento e relatório 15 |

Textos para quem decide: sem códigos internos (`R-01`, `hab-NNN`), sem nome de arquivo, sem sigla sem explicar, frases curtas com número.

## `planilha-modelo.json` (preço)

Escrito por `preencher_planilha.py` ao lado do `.xlsx`. O painel recalcula o lance com **o mesmo cálculo da planilha** (as fórmulas estão em `abas`, o calculador JS é o mesmo `XLCalc`), então não há duas contas.

```json
{
  "versao": 1, "empresa": "realmak", "gerado_em": "AAAA-MM-DD",
  "abas": {"Resumo Executivo": {"B9": 34979.86, "C9": "=...", "...": "..."}},
  "nomes": {"lance": "'Resumo Executivo'!$B$9", "...": "..."},
  "valores": {"lance": 0, "teto": 0, "meses": 12, "verba": 0, "trib.pct": 0, "marg.min": 0, "cont.pct": 0,
              "mo": 0, "opt": 0, "op.pec": 0, "cd": 0, "cont": 0, "custo": 0, "trib": 0, "lucro": 0,
              "margem": 0, "zero": 0, "piso": 0, "desc.max": 0, "h.tot": 0, "h.tem": 0, "cob": 0,
              "pessoas": 0, "cx.min": 0, "cx.mes": 0, "cx.fim": 0, "ini": 0, "caixa": 0, "glosa": 0},
  "entradas": [{"nome": "lance", "rotulo": "Lance por mês, em R$", "tipo": "numero", "valor": 0, "aba": "Resumo Executivo", "celula": "B9"}],
  "caixa": [[0, 0, 0, 0, 0]],
  "formacao": [{"parcela": "Equipe", "mensal": 0, "parte": 0}],
  "cenarios": [{"nome": "Difícil", "muda": "texto", "lance": 0, "margem": 0, "resultado": 0, "situacao": "texto"}],
  "sensibilidade": [{"rotulo": "Gás em dobro", "margem": 0}],
  "descontos": [{"desconto": 0, "lance": 0, "margem": 0, "lucro": 0}],
  "ferramentas": [{"opcao": "Comprar só para este contrato", "compra": 0, "custo_mes": 0}],
  "equipe": [{"funcao": "Técnico", "pessoas": 2, "minimo_edital": 0, "horas_necessarias": 0, "horas_tem": 0}],
  "parametros": [{"grupo": "Preventiva", "nome": "texto", "valor": "25", "unidade": "minutos por aparelho", "origem": "Ennio"}],
  "versoes": [{"o_que": "Skills de análise", "versao": "v0.45.0, registro abc1234", "situacao": "ok|al|ru"}],
  "verificacao": {"estado": "conferida|pendente|divergente", "formulas": 0, "erros": 0}
}
```

**Lance que soma a verba de peças** (`premissas.lance_inclui_pecas`, desde 0.48.0): o modelo traz `"inclui_pecas": true` e os nomes públicos `lance`, `teto`, `lucro`, `margem`, `zero` e `piso` (esse é só de conferência: fica na aba Checks e o painel não o mostra) valem o lance **total** do sistema do órgão (serviços + verba de peças ÷ meses); a entrada do painel é `lance.sis`. Os de serviços saem como `lance.srv`, `teto.srv`, `lucro.srv` e `margem.srv`, e `verba.m`, `vbc.m` (custo das peças da verba), `custo.sis`, `trib.sis` e `lim.sis` (limite do edital, único) completam a conta. O painel e o relatório mostram o total e deixam os serviços como detalhe.

Margem é fração (0,05 = 5%). Valores em reais por mês, salvo `cx.*` e `verba` (reais).

## Carga, agenda e base da análise (opcionais)

Saem da conta de carga (`calculo.calcular`) e do próprio `dados-analise.json`; sem eles, a seção some e nada quebra.

- **Horas por função, mês a mês, primeiro mês e agenda por profissional**: vêm do cálculo (`por_funcao`, `meses`, `mes_pesado`, `primeiro_ciclo`, `agenda`) quando o dado tem `aparelhos` e `calendario`. Aparecem em Dimensionamento (painel) e em Equipe (relatório).
- **Aparelhos por família e por tipo de visita** (quantidade, criticidade, quem faz, tempo, extra, vezes por ano, horas por ano, falhas por mês): vêm de `aparelhos[]`. Cada família aceita `criticidade`, `local`, `extra_h_visita`, `perfil`, `unidade`, `requisito` e `requisito_corretiva`.
- **Na conta?** em Requisitos: situação de cada exigência (`na conta`, `sem atividade`, `sem atividade, com motivo`, `em outra etapa`). `exigencias_sem_atividade` guarda o motivo. Com `custo_ref` (`{exigência: [linha de custo]}`, escrito pela precificação), exigência de execução, peça ou prazo sem linha de custo fica em vermelho.
- **`base_analise`**: `data_base` (AAAA-MM-DD), `processo`, `lote`, `versao_plugin`, `versao_instrucoes`, `versao_custos`, `versao_parametros`, `hashes_documentos`, `validade` (`sessao`, `proposta_dias`), `recalculado` (lista), `mudou_desde_anterior` (lista) e `adaptacoes_manuais` (lista). Tudo opcional: o que falta aparece como "sem registro". A revisão dos dados é calculada.
- **`carga.json`** (escrito por `gerar_analise.py` ao lado do painel): o que a precificação aproveita da carga.
