# Fragmento de ficha (`PASTA/fichas/<cnpj>.json`)

É o que o extrator da oferta entrega por empresa e o que o modelo principal completa. `scripts/juntar_fichas.py` encaixa cada fragmento no `dados.json` e troca as chaves de fonte por números.

```jsonc
{
  "cnpj": "02604476000167",
  "fontes": [   // toda fonte citada abaixo, com uma chave curta
    {"chave": "homologacao", "nome": "Senado Federal: termo de homologação do Pregão 90132/2025", "url": "https://...", "consultado_em": "2026-12-09"}
  ],
  "ofertas": [
    {
      "id_compra": "02000105901322025",      // casa com a oferta já preparada no dados.json
      "contrato": {"numero": "16/2026", "valor_inicial": 19753081.48, "valor_atual": 20474523.28, "inicio": "2026-01-26", "fim": "2028-07-26", "aditivos": 2, "nota": "", "link": "https://...", "fonte": ["contrato"]},
      "exequibilidade": {
        "itens": [   // sempre estes rótulos, nesta ordem; o que não achar fica em lacuna
          {"rotulo": "Participantes", "valor": "23 empresas", "status": "ok", "fonte": ["homologacao"], "pagina": 7, "trecho": "citação literal curta"},
          {"rotulo": "Segundo colocado", "valor": "Empresa B, R$ 19,94 mi (0,9% acima)", "status": "ok", "fonte": ["homologacao"], "pagina": 8, "trecho": "..."},
          {"rotulo": "Como venceu", "valor": "Melhor lance; ninguém à frente foi eliminado", "status": "ok", "fonte": ["homologacao"], "pagina": 10, "trecho": "..."},
          {"rotulo": "Comprovação de que o preço se sustenta", "valor": null, "status": "lacuna", "nota": "Ata não publicada.", "lacuna": "disputa", "fonte": []},
          {"rotulo": "Enquadramento no edital", "valor": "Serviço comum de engenharia", "status": "ok", "fonte": ["edital"], "pagina": 3, "trecho": "..."},
          {"rotulo": "Recursos", "valor": "1 recurso do 4º colocado, negado", "status": "ok", "fonte": ["homologacao"], "pagina": 17, "trecho": "..."}
        ]
      },
      "disputa": {   // como foram as outras propostas; uma linha por empresa que apresentou proposta
        "status": "ok",                        // "ok" | "parcial" (diga na nota o que falta) | "lacuna" (com "lacuna": "<id>")
        "resumo": "23 empresas; as 2 primeiras foram eliminadas e a 3ª venceu.",
        "nota": "",
        "estimado": 21630000.00,               // estimado do item ou grupo disputado; o script calcula o % de cada preço
        "participantes": [
          {"pos": 1, "empresa": "Empresa A", "cnpj": "00000000000000", "porte": "Pequeno porte", "proposta": 21000000.00, "lance_final": 17900000.00,
           "situacao": "Desclassificada", "motivo": "Não comprovou que o preço cobre os salários da convenção.", "fonte": ["homologacao"], "pagina": 9},
          {"pos": 3, "empresa": "Climática", "cnpj": "02604476000167", "proposta": 21500000.00, "lance_final": 19753081.48, "situacao": "Vencedora", "fonte": ["homologacao"], "pagina": 8}
        ],                                     // situacao: Vencedora | Classificada | Desclassificada | Inabilitada | Desistiu | Não analisada
        "planilhas": [{"empresa": "Empresa A", "o_que_mostra": "Lucro e despesas indiretas abaixo dos da vencedora.", "itens": [{"rotulo": "Lucro", "valor": "1,00%"}], "link": "https://...", "fonte": ["planilha-a"], "pagina": 2}],
        "eventos": [{"data": "2025-11-12", "texto": "O órgão pediu à 1ª colocada que comprovasse o preço; a resposta foi rejeitada.", "fonte": ["homologacao"]}],
        "fonte": ["homologacao"]
      },
      "custo": {
        "disponibilidade": "planilha",        // "planilha" | "parcial" | "so_preco"
        "nota": "De onde veio cada parte e para que período vale.",
        "composicao": [{"rubrica": "Equipe residente", "valor": 14057098.80, "pct": 71.2, "status": "ok", "fonte": ["aditivo2"], "pagina": 9, "trecho": "..."}],
        "postos": [{"funcao": "Eletromecânico de ar-condicionado", "quantidade": 22, "preco_posto": 6519.57, "salario": null, "jornada": "44 h", "fonte": ["aditivo2"], "pagina": 9}],
        "parametros": [{"rotulo": "Lucro declarado", "valor": "4,00%", "status": "ok", "fonte": ["aditivo2"], "pagina": 12, "trecho": "..."}]
      },
      "observacoes": ["Fatos úteis para a leitura que não cabem acima, cada um com (chave da fonte, página)."]
    }
  ],
  "lacunas": [{"id": "proposta-climatica", "tema": "...", "o_que_falta": "...", "como_obter": "..."}],

  // completado pelo modelo principal, nunca pelo extrator:
  "resumo": "Duas ou três frases, escritas pelo revisor de texto (Sonnet).",
  "nome_curto": "Climática",                  // como a empresa é chamada no texto; aparece no quadro lado a lado
  "ofertas_leitura": {"02000105901322025": {
      "exequibilidade_leitura": "...",
      "prazo_meses": 30,                       // período que o preço vencedor cobre (não é sempre a vigência do contrato); em obra, omita
      "orgao": "Senado Federal",               // opcional: nome usual do órgão, quando o do cadastro for sigla ou nome antigo
      "margem": {"status": "estimativa", "faixa": "4% previstos na mão de obra", "base": "...", "base_interna": false, "fonte": ["aditivo2"]}}},
  "disputas_extra": [{"compra": "Pregão 90011/2026", "orgao": "...", "uf": "GO", "data": "2026-03-10", "resultado": "Perdeu", "posicao": "4º de 9", "preco": 1200000.00, "vencedor": "Empresa X", "nota": "", "link": "https://...", "fonte": ["ata-x"]}],   // opcional: participações achadas fora das compras das fichas; resultado: Venceu | Perdeu | Desclassificada | Inabilitada | Desistiu
  "preco_leitura": "...",
  "outros_servicos": ["Manutenção predial"],
  "confronto": {"texto": "Se enfrentou empresas do grupo e com que resultado.", "status": "ok", "fonte": ["homologacao"]},
  "leitura": {"fortes": [], "fracos": [], "como_competir": []},
  "identidade_extra": [{"rotulo": "Regime tributário", "valor": "...", "status": "ok", "fonte": ["receita"]}]   // opcional: troca um item do cadastro
}
```

Regras: `valor` de item é texto curto (até uns 80 caracteres) e pronto para leitura; explicação, conta e ressalva vão em `nota`; números de composição e postos são números. `pct` é a parte do preço vencedor. `trecho` tem até 200 caracteres e é cópia literal. Fonte é sempre a chave de uma entrada de `fontes` do próprio fragmento. Também vale a chave completa de uma fonte que já está no relatório, como `receita`, `3_consultarServico` ou `<cnpj>:<chave>` de outra ficha.

O script marca sozinho, pelo CNPJ, a linha da empresa da ficha e as das empresas do grupo no quadro da disputa, e usa os participantes de todas as fichas para montar as participações conhecidas de cada empresa (em quantas disputas lidas ela aparece e com que resultado). Por isso o CNPJ de cada participante importa: copie como está no documento.

Margem em lacuna: `{"status": "lacuna", "faixa": null, "base": "por que não dá para estimar", "lacuna": "<id>", "fonte": []}`.

## Parte geral (`PASTA/geral.json`)

Escrita pelo modelo principal. Todas as chaves são opcionais.

```jsonc
{
  "fontes": [{"chave": "x", "nome": "...", "url": "https://...", "consultado_em": "AAAA-MM-DD"}],   // só se citar fonte que ainda não está no relatório
  "achados": [{"titulo": "...", "texto": "...", "tom": "alerta|oportunidade|neutro", "fonte": ["3_consultarServico"]}],   // de 3 a 6
  "grupo_nota": "O que as empresas do grupo fizeram neste recorte.",
  "ranking_notas": {"02604476000167": "Contrato de 30 meses: cerca de R$ 7,9 mi por ano."},   // linha curta abaixo da empresa no ranking: prazo, valor por ano, parte que não é do ramo
  "orgaos_nomes": {"Ministério da Cidadania": "Ministério do Desenvolvimento Social"},        // nome do cadastro -> nome atual conferido no edital; a chave pode ser "UF|nome" quando o cadastro traz o órgão superior (ex.: "RJ|Tribunal Superior do Trabalho")
  "disputas_do_grupo": [{"compra": "Pregão 90010/2026", "orgao": "...", "empresa_grupo": "Nortfort", "resultado_grupo": "Venceu", "competidor": null, "nota": ""}],
  "espacos": [{"titulo": "...", "texto": "...", "fonte": ["pncp-busca"]}],   // substitui os espaços automáticos
  "recorte_nota": "Troca o texto do recorte no cabeçalho.",
  "lacunas": [{"id": "...", "tema": "...", "o_que_falta": "...", "como_obter": "..."}]
}
```

Chaves de fonte que já existem depois de `preparar_dados.py` e `juntar_fichas.py`: `3_consultarServico` (ranking), `2.1_consultarItensContratacoes_PNCP_14133_Id` (estimado e resultado), `lei14133`, `in73`, `receita` e `fornecedor` (valem para a empresa da ficha), `pncp-busca` (oportunidades), `carteira:<nome da fonte>` e `<cnpj>:<chave>` de cada ficha.
