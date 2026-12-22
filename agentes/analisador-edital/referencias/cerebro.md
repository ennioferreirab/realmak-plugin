# Triagem estruturada no Cérebro (fluxo de edital v9)

Use a skill [cerebro](../../../plugins/realmak/skills/cerebro/SKILL.md). Identifique a empresa de origem, cite a fonte e preserve sempre a diferença entre **prova própria**, **documento de terceiro** e **pista**. A saída `fontes/triagem_cerebro.json` serve de base ao portão GE (Escolha das empresas) e ao aprofundamento dirigido em E2.

## Escopo de empresas (regra estrita)

Consulte **apenas as 4 empresas ativas**: `realmak`, `nortfort`, `aforca` e `una`. **Nunca consulte `sublime`.** Cruze os resultados com os perfis de `agentes/contexto/empresas.json`.

## Item `triagem-cerebro` (EC, primeiro passo após aprofundar)

Leia `analise/edital.json`, o manifesto, o resumo disponível e o mapa de leitura. Use **exclusivamente** as ferramentas **v2** (`cerebro_habilitacao`, `cerebro_buscar_fichas`, `cerebro_buscar_texto`, `cerebro_buscar_entidades`, `cerebro_provar`, `cerebro_mapa`, `cerebro_rt_comprovado`, `cerebro_relacoes`, `cerebro_documentos_da_entidade`, `cerebro_documentos_ligados`), sempre com `empresa` explícita para cada uma das 4 empresas ativas — sem recorrer ao v1 (se a v2 não cobrir algo, registre a lacuna):

1. **Capacidade econômico-financeira:** use `cerebro_habilitacao(empresa, data)` e `cerebro_buscar_fichas(empresa, tipo="balanco")` (e `cerebro_provar` no documento decisivo) para verificar CCL, PL e índices aplicáveis comparando com a **base financeira correta do edital** (valor global vs por item/lote).
2. **Qualificação técnica eliminatória:** use `cerebro_buscar_fichas` (por `tipo="atestado"` / `"cat"`, `servico`, `capacidade_tr_min`), `cerebro_buscar_texto`, `cerebro_documentos_ligados` e `cerebro_rt_comprovado` para localizar a melhor prova de cada exigência eliminatória ou lote e **distinguir explicitamente titularidade própria vs documento de terceiro** (por exemplo, um acervo de terceiro como EBLOC 12.159 m² jamais conta como prova própria da empresa).
3. **Certidões e sanções:** use `cerebro_habilitacao(empresa, data)` e `cerebro_buscar_fichas(empresa, tipo="certidao", validade_em=...)` para verificar certidões recentes e eventual sanção ou impedimento vigente.
4. **Histórico no órgão e objeto semelhante:** use `cerebro_buscar_entidades`, `cerebro_documentos_da_entidade`, `cerebro_buscar_fichas` e `cerebro_buscar_texto` para registrar contratos ou atas anteriores relevantes no mesmo órgão ou objeto.

## Modo ficha (padrão do fluxo)

**Antes da triagem**, leia `edital.json.bases_habilitacao` e as ressalvas de `atencao`. Em edital antigo com atestado percentual sem essa chave, faça a conferência uma vez pelo formato de analisar-edital/SKILL.md e grave apenas o mapa de IDs em `fontes/bases_habilitacao.json` antes de comparar as empresas. Confira com `python3 /plugin-realmak/skills/analisar-habilitacao/scripts/calcular_ficha.py bases agents/analisador-edital`. Use os IDs, mínimos, fontes e divergências retornados em `minimo_exigido` para todas as empresas. Não substitua a planilha pelo total do inventário. Se a alternativa mudar a seleção, mantenha a empresa para verificação.

Antes de pesquisar, rode `python3 /plugin-realmak/skills/analisar-habilitacao/scripts/modo_ficha.py agents/analisador-edital`. Com `"modo": "ficha"`, a triagem usa a ficha de habilitação de cada empresa (`cerebro_ficha(empresa, data)`, 1 a 3 chamadas por empresa) em vez dos 4 passos de pesquisa acima, e as contas de quantidade vêm de `calcular_ficha.py`: veja [references/ficha.md](../../../plugins/realmak/skills/analisar-habilitacao/references/ficha.md). A saída é a mesma. Com `"atual"` (o padrão), nada muda.

## Saída (`fontes/triagem_cerebro.json`)

Grave `fontes/triagem_cerebro.json` com:
- `exigencias[]`: para cada exigência eliminatória/lote: `clausula`, `minimo_exigido`, `base_financeira` (`"global"` | `"por_item"` | `null`), `melhor_prova_propria` (`empresa`, `titularidade: "propria"|"terceiro"|"nenhuma"`, `quantidade`, `fonte`), `lacuna`.
- `empresas_alvo`: recomendação para o GE com 1 empresa principal + no máximo 1 reserva (somente se prova ou custo puder inverter o resultado), com `motivo`.
- `sem_prova_propria`: sinalização booleana clara quando nenhuma das 4 empresas tem prova própria plausível para exigência eliminatória pesada, acompanhada de `pistas_diligencia[]` (melhores pistas concretas para diligência ou abertura dirigida).
- `pistas[]`: números de CAT, atestado ou contrato com `empresa` titular confirmada (preservando zeros iniciais e grafia da fonte) para guiar `pesquisa-habilitacao-<alias>` em E2.
- `perguntas`: objeto com as três chaves `orgao`, `objeto` e `sancoes`, cada valor como **uma única string não vazia** (nunca objeto aninhado `{...}` ou lista).

```json
{
  "consultado_em": "AAAA-MM-DD",
  "disponivel": true,
  "erro": null,
  "empresas_consultadas": ["realmak", "nortfort", "aforca", "una"],
  "perguntas": {
    "orgao": "Realmak: contrato 10/2024 de manutenção predial no órgão; nenhuma ocorrência em AForça/UNA/Nortfort.",
    "objeto": "Realmak: CAT TJMA 1.140 TR (própria); AForça: atestado VRF 150 TR (própria).",
    "sancoes": "Nenhuma sanção ou impedimento vigente localizado nas 4 empresas ativas."
  },
  "exigencias": [
    {
      "clausula": "TR 8.3 (p. 14)",
      "minimo_exigido": "Manutenção VRF >= 120 TR",
      "base_financeira": "global",
      "melhor_prova_propria": {
        "empresa": "realmak",
        "titularidade": "propria",
        "quantidade": "1.140 TR",
        "fonte": "Realmak · CAT TJMA 2024"
      },
      "lacuna": null
    }
  ],
  "empresas_alvo": [
    {"empresa": "realmak", "papel": "principal", "motivo": "Melhor prova própria técnica e PL compatível com base global."}
  ],
  "sem_prova_propria": false,
  "pistas_diligencia": [],
  "pistas": [
    {"empresa": "realmak", "tipo": "cat", "numero": "00123/2024", "referencia": "cerebro_buscar_fichas"}
  ],
  "achados": []
}
```

Se nada puder ser consultado após as tentativas aplicáveis, grave `disponivel: false`, `erro` com o impedimento e `exigencias: []`, `achados: []`. Nenhum desses estados prova ausência de documento.
