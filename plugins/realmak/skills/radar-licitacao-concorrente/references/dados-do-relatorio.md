# Contrato de dados do relatório (`dados.json`)

O relatório é montado por `scripts/montar_relatorio.py`, que lê um `dados.json` neste formato e escreve o HTML com o modelo fixo `assets/modelo-relatorio.html`. Quem roda a skill só preenche o JSON; não escreve HTML.

Um exemplo completo, com dados fictícios e todos os blocos e estados, está em `assets/dados-exemplo.json` (resultado em `assets/exemplo.html`, versão recolhida, e `assets/exemplo-expandido.html`, versão expandida).

## Como montar

```
python3 scripts/montar_relatorio.py --validar dados.json     # só confere
python3 scripts/montar_relatorio.py dados.json saida.html    # confere e monta (versão recolhida)
python3 scripts/montar_relatorio.py --expandido dados.json saida.html   # confere e monta a versão expandida
python3 scripts/montar_relatorio.py --versoes dados.json saida.html     # monta as duas: saida.html e saida-expandido.html
```

- Python 3.9 ou mais novo, só biblioteca padrão. Funciona em Windows, macOS e Linux. O JSON deve estar em UTF-8.
- Erros de validação impedem a montagem (saída 1). Avisos aparecem, mas não impedem (saída 0). Arquivo ausente ou JSON inválido dá saída 2.
- `--modelo caminho.html` troca o modelo; sem isso, usa `assets/modelo-relatorio.html`.
- O HTML sai único: CSS embutido, gráficos em SVG, sem script e sem nada da rede.
- Há duas versões do mesmo relatório, com os mesmos dados. A recolhida (padrão) abre com os blocos fechados. A expandida (`--expandido`) abre tudo e só deixa fechado o que não faz sentido ler de ponta a ponta (lista em "O que fica à vista"). Com `--versoes` saem os dois arquivos, lado a lado na mesma pasta, e cada um traz no cabeçalho um link discreto para o outro ("Ver versão expandida" / "Ver versão recolhida"). O link é relativo, pelo nome do arquivo: os dois precisam ser entregues juntos e sem renomear.

## Regras gerais

- Valores em reais são números (ex.: `19753081.48`). Percentuais são números de 0 a 100 (ex.: `25.4`). Datas são `AAAA-MM-DD`. O script formata.
- `fonte` é sempre uma lista de ids de `fontes[]` (ex.: `[1, 4]`). Todo número mostrado precisa de pelo menos uma fonte. O script mostra as fontes como marcas numeradas que levam à lista no fim.
- `status` de um dado: `"ok"` (lido na fonte), `"estimativa"` (calculado por nós; sempre rotulado na tela) ou `"lacuna"` (não foi possível levantar). Sem `status`, vale `"ok"`.
- Dado em lacuna nunca leva número inventado: use `valor: null`, `status: "lacuna"` e `nota` dizendo o que falta. A lacuna também entra em `lacunas[]` com o caminho para obter.
- Para ligar o dado à sua lacuna, dê um `id` à entrada de `lacunas[]` e repita esse id no campo `lacuna` do item (ex.: `"lacuna": "L2"`). O selo "não levantado" vira um link para aquela entrada. Vale para qualquer item ou bloco em lacuna.
- Campo opcional ausente ou `null` faz o bloco correspondente sumir ou mostrar o estado "não levantado". Listas vazias são aceitas.
- Campo que o script não conhece é ignorado, sem erro.
- Links só `http://` ou `https://`.
- Todos os campos marcados como "rodada 6" abaixo são opcionais: um `dados.json` antigo continua válido e monta igual.
- `uf` é sempre a sigla do estado, com duas letras (`"DF"`).
- Textos em português simples. Sem códigos internos. Termos de licitação explicados em poucas palavras na primeira vez.

### Citação da fonte (opcional)

Qualquer item com `fonte` dentro das ofertas (fatos da disputa, partes do custo, postos, parâmetros) e os itens de identidade aceitam dois campos opcionais:

- `pagina`: número da página (`12`, `"12 a 14"`) ou texto curto de localização (`"aba BDI, linhas 10 a 15"`). Número aparece como "p. 12" ao lado da marca da fonte; texto aparece como veio. Com mais de 30 letras, a referência vai para uma linha própria e quebra dentro da coluna.
- `trecho`: citação literal curta (até 300 letras). Aparece em linha pequena, entre aspas, abaixo do dado.

### Tamanho de `valor` e `nota`

- `valor` deve ser curto (um número, um nome, uma frase). Com mais de 90 letras ele perde o destaque e aparece como texto normal.
- `nota` pode ser longa, mas com mais de 220 letras só o começo fica à vista (a primeira frase, quando ela termina antes de 200 letras); o resto e o `trecho` ficam atrás de "Ver detalhe". O texto inteiro continua no HTML e sai na impressão. Vale para itens de identidade, fatos da disputa, partes do custo e parâmetros. Comece a nota pelo que importa.

### Bloco inteiro em lacuna

`exequibilidade`, `custo` e `carteira` podem vir inteiros como lacuna, no lugar dos campos normais:

```jsonc
{"status": "lacuna", "nota": "Por que não foi possível levantar.", "lacuna": "L3"}
```

O bloco aparece com o estado "não levantado" e o motivo. Bloco essencial ausente (`exequibilidade`, `custo`, `margem`, `carteira`) também aparece como "não levantado", mas sem motivo, e a validação avisa.

## Estrutura

```jsonc
{
  "meta": {
    "titulo": "Radar de competidores",
    "ramo": "Manutenção de ar-condicionado",      // ou o nome da empresa, no modo CNPJ
    "modo": "ramo",                                // "ramo" | "cnpj"
    "uso": "interno",                              // opcional: "interno" | "externo". "interno" mostra o selo "Uso interno" no cabeçalho e no rodapé
    "regiao": "Distrito Federal",
    "periodo_inicio": "2025-12-09",
    "periodo_fim": "2026-12-09",
    "gerado_em": "2026-12-09",
    "filtros": ["Serviços de manutenção de ar-condicionado (3 códigos do catálogo federal)", "Compras federais com unidade compradora no DF"],
    "recorte_nota": "Uma frase sobre o que entra e o que fica fora."
  },

  "resumo": {
    "indicadores": [                               // 4 a 6 cartões
      {"rotulo": "Valor homologado", "valor": "R$ 53,1 mi", "detalhe": "51 compras", "fonte": [1]}
      // aceita também "status" ("estimativa" | "lacuna"), "nota" e "lacuna" (id)
    ],
    "achados": [                                   // 3 a 6 frases de destaque
      {"titulo": "Mercado concentrado", "texto": "Os 5 maiores ficaram com 76% do valor.", "tom": "alerta"}   // tom: "alerta" | "oportunidade" | "neutro"; "fonte" opcional
    ]
  },

  "ranking": {
    "total": 53100000.0,
    "linhas": [
      {"pos": 1, "nome": "Empresa", "cnpj": "00.000.000/0001-00", "valor": 19753081.48, "participacao_pct": 37.2,
       "compras": 1, "desconto_pct": 12.0, "ultima_vitoria": "2026-01-12", "porte": "Médio ou grande",
       "grupo": false, "fonte": [1],
       "nota": "Uma compra só, com contrato de 60 meses.",   // opcional: linha pequena abaixo do nome, só nesta linha
       "ufs": ["DF", "GO", "MG"]}                             // opcional (rodada 6): estados onde venceu. Sai em linha pequena: "Venceu em DF, GO e MG"
    ],
    "nota": "Texto curto opcional.",
    "fonte": [1]                                   // opcional: vale para as linhas que não trouxerem "fonte"
  },

  "mercado": {
    "compradores": [{"nome": "Senado Federal", "valor": 19753081.48, "compras": 1, "principal_fornecedor": "Empresa", "participacao_principal_pct": 100.0,
                     "unidade": "Diretoria-Geral",     // "unidade" é opcional: subtítulo pequeno abaixo do nome do órgão
                     "uf": "DF"}],                     // opcional (rodada 6): quando algum comprador traz "uf", a tabela ganha a coluna "Estado"
    "modalidades": [{"nome": "Pregão eletrônico", "compras": 30, "valor": 50000000.0}],
    "descontos": {"mediana_pct": 25.0, "maximo_pct": 62.0, "faixas": [{"faixa": "0 a 10%", "compras": 8}], "nota": "Sobre o valor estimado pelo órgão, só pregões com estimado público."},
    "mensal": [{"mes": "2026-01", "valor": 21000000.0, "compras": 4}],
    // "Ritmo das compras" mostra dois gráficos juntos: valor homologado por mês e quantidade de compras por mês
    // (lado a lado na tela larga, um sobre o outro no celular), e a tabela com os números. Mês sem compra pode vir com zeros ou faltar.

    "estados": {                                   // opcional (rodada 6): quadro por estado, para rodada em mais de um estado. Sem o campo, o quadro não aparece
      "nota": "Texto curto opcional, acima da tabela.",
      "linhas": [                                  // até 5 estados detalhados, do maior para o menor
        {"uf": "SP", "nome": "São Paulo", "valor": 184500000.0, "compras": 212, "empresas": 96,
         "participacao_pct": 31.4,                 // parte do total do recorte
         "concentracao_top5_pct": 38.0,            // quanto do valor do estado ficou com as 5 maiores dali
         "desconto_mediano_pct": 28.5,             // null quando não há estimado público ("sem estimado")
         "maiores": [                              // as 5 que mais venceram no estado; "grupo": true destaca a linha
           {"nome": "Empresa", "cnpj": "00.000.000/0001-00", "valor": 24300000.0, "compras": 9, "participacao_pct": 13.2, "grupo": false}
         ]}
      ],
      "outros": [{"uf": "PR", "nome": "Paraná", "valor": 28400000.0, "compras": 71}],   // demais estados: só valor e compras, atrás de "Ver mais N estados"
      "outros_nota": "Os demais estados entram só com valor e número de compras.",
      "fonte": [1]                                 // sem ela, vale a de mercado
    },
    "fonte": [1]
  },

  "fichas": [                                      // os 5 maiores, na ordem do ranking
    {
      "pos": 1, "nome": "Empresa Engenharia Ltda", "cnpj": "00.000.000/0001-00", "grupo": false,
      "nome_curto": "Empresa",                      // opcional: nome curto, usado no quadro lado a lado, na legenda do ranking e nos
                                                    // títulos dos grupos de "O que faltou" e "Fontes". O cartão segue com a razão social.
      "valor": 19753081.48, "compras": 1, "participacao_pct": 37.2,
      "fonte": [1],                                 // opcional: sem ela, vale a fonte da linha do ranking com o mesmo CNPJ
      "resumo": "Duas ou três frases: quem é e como ganha.",

      "identidade": {
        "itens": [                                  // pares rótulo/valor; qualquer item pode estar em lacuna
          {"rotulo": "Porte", "valor": "Médio ou grande (sem benefício de pequena empresa)", "status": "ok", "fonte": [5]},
          {"rotulo": "Abertura", "valor": "1998 (28 anos)", "status": "ok", "fonte": [6]},
          {"rotulo": "Atividade principal", "valor": "Instalação e manutenção de ar-condicionado", "status": "ok", "fonte": [6]},
          {"rotulo": "Sede", "valor": "Brasília/DF", "status": "ok", "fonte": [6]},
          {"rotulo": "Capital social", "valor": "R$ 5,0 mi", "status": "ok", "fonte": [6]},
          {"rotulo": "Sócios", "valor": null, "status": "lacuna", "nota": "Cadastro nacional fora do ar no dia da consulta.", "lacuna": "L1", "fonte": []},
          // com "socios" (abaixo) preenchido, não mande o item "Sócios" aqui: a tabela o substitui
          {"rotulo": "Regime tributário", "valor": "Não optante do Simples", "status": "ok", "fonte": [6]}
        ],
        "socios": [                                 // opcional (rodada 6): tabela pequena "Sócios e administradores"
          {"nome": "Fulano de Tal",
           "tipo": "Pessoa física",                 // "Pessoa física" | "Empresa"
           "papel": "Sócio-administrador",
           "desde": "2008-05-12",
           "documento": "***.123.456-**",           // CPF com parte oculta, como a Receita publica; CNPJ inteiro quando o sócio é empresa
           "faixa_etaria": "51 a 60 anos",          // ou null ("não consta")
           "estado": {"valor": "DF", "status": "ok"},
           // estado não levantado: {"valor": null, "status": "lacuna", "nota": "Por quê.", "lacuna": "L9"}
           "fonte": [6]}
          // só "nome" e "fonte" são obrigatórios; coluna sem dado em nenhum sócio some
        ],
        "socios_nota": "O CPF aparece como a Receita Federal publica, com parte oculta.",   // opcional: linha pequena abaixo da tabela
        "sancoes": {"situacao": "nenhuma", "texto": "Nenhum registro nos cadastros federais de empresas punidas em 09/12/2026.", "fonte": [7]}
        // situacao: "nenhuma" | "ha" | "nao_verificado" ("nao_verificado" é lacuna: aceita "lacuna": id e dispensa fonte)
      },

      "atuacao": {                                  // opcional (rodada 6): bloco "Atuação no período", entre identidade e presença
        "periodo": "09/12/2025 a 09/12/2026",       // texto livre, mostrado como veio
        "indicadores": [                            // 3 ou 4 números-chave; cada um aceita "ok", "estimativa" ou "lacuna"
          {"rotulo": "Vitórias no período", "valor": "4", "detalhe": "R$ 32,0 mi", "status": "ok", "fonte": [3]},
          {"rotulo": "Participações conhecidas", "valor": "9", "detalhe": "só as compras com lista de participantes pública", "status": "estimativa", "fonte": [3]},
          {"rotulo": "Taxa de vitória", "valor": null, "status": "lacuna", "nota": "Depende do número de participações.", "lacuna": "L3"}
        ],
        "estados": [{"uf": "DF", "nome": "Distrito Federal", "vitorias": 2, "valor": 27893081.48, "contratos_vigentes": 7}],   // contratos_vigentes pode ser null
        // com "estados" preenchido, a lista de estados de "presenca" (ufs) deixa de aparecer: fica só esta
        "por_mes": [{"mes": "2026-01", "vitorias": 1, "valor": 19753081.48}],   // dois gráficos: valor ganho e vitórias por mês
        "disputas": [                               // disputas em que a empresa entrou, vencidas ou não
          {"compra": "Pregão eletrônico 90013/2026", "orgao": "Tribunal", "uf": "DF", "data": "2026-02-20",
           "resultado": "Perdeu",                   // "Venceu" | "Perdeu" | "Desclassificada" | "Inabilitada" | "Desistiu"
           "posicao": "2º de 8",                    // texto livre
           "preco": 3830000.0,                      // preço da empresa; null vira "não levantado"
           "vencedor": "Outra Empresa Ltda",        // null quando a própria empresa venceu
           "nota": "Texto curto opcional.", "link": "https://...", "fonte": [3]}   // sem "fonte", vale a de atuacao
        ],
        "disputas_nota": "São as disputas com lista de participantes pública; a empresa pode ter entrado em outras.",
        "fonte": [3]                                // obrigatória quando há "estados", "por_mes" ou disputa sem fonte própria
      },

      "presenca": {
        "brasil_valor": 26053081.48, "brasil_compras": 2,
        "ufs": [{"uf": "DF", "valor": 26053081.48}],
        "orgaos_recorrentes": ["Senado Federal"],
        "outros_servicos": ["Manutenção predial"],
        "maiores_compras": [                        // opcional: maiores vitórias da empresa no país no período (tabela curta)
          {"compra": "Pregão eletrônico 90132/2025", "orgao": "Senado Federal", "objeto": "Manutenção de ar-condicionado",
           "valor": 19753081.48, "link": "https://..."}   // "fonte" opcional; sem ela, vale a de presenca
        ],
        "nota": "Vitórias em compras federais no período.", "fonte": [3]
      },

      "ofertas": [                                  // 1 a 3 compras mais relevantes da empresa no recorte (obrigatório ter ao menos 1)
        {
          "compra": "Pregão eletrônico 90132/2025", "orgao": "Senado Federal",
          "objeto": "Operação e manutenção do sistema de ar-condicionado central.",
          "link": "https://pncp.gov.br/app/editais/00530279000115/2025/325", "data": "2026-01-12",
          "uf": "DF",                               // opcional (rodada 6): etiqueta com o estado ao lado do título da compra
          "estimado": 22500000.0, "vencedor": 19753081.48, "desconto_pct": 12.2, "fonte": [2],
          "prazo_meses": 30,                        // opcional: duração do contrato desta compra. Com ele, o quadro lado a lado e o cabeçalho
                                                    // da oferta mostram "R$ 19,8 mi em 30 meses" e "cerca de R$ 7,9 mi por ano"
                                                    // (vencedor / prazo_meses × 12). Sem ele, aparece só o valor.
          "registro_de_precos": false,              // opcional: true mostra o selo "registro de preços: teto, não gasto"
          "id_compra": "00530279000115-1-000325/2025",   // opcional: não é exibido
          "contrato": {                             // opcional: o contrato que saiu desta compra, em uma linha no cabeçalho da oferta
            "numero": "16/2026", "valor_inicial": 19753081.48, "valor_atual": 20468000.0,
            "inicio": "2026-07-27", "fim": "2028-07-26", "aditivos": 2,
            "nota": "Texto curto opcional.", "link": "https://...", "fonte": [11]
            // todos os campos são opcionais; sem "fonte", vale a da oferta
            // sai como: Contrato 16/2026 · R$ 19,75 mi → R$ 20,47 mi após 2 aditivos · de 27/07/2026 até 26/07/2028
          },

          "exequibilidade": {
            // régua: onde o preço vencedor ficou em relação ao estimado e às linhas da lei
            "limites": [                            // três linhas; cada uma com explicação
              {"rotulo": "50% do estimado", "pct": 50, "explicacao": "Abaixo disso, a regra federal já trata o preço como indício de que não cobre o serviço, em qualquer tipo de compra."},
              {"rotulo": "75% do estimado", "pct": 75, "explicacao": "Abaixo disso, a lei presume que o preço não cobre o serviço em obras e serviços de engenharia."},
              {"rotulo": "85% do estimado", "pct": 85, "explicacao": "Abaixo disso, o órgão pode exigir garantia adicional."}
            ],
            "preco_pct_do_estimado": 87.8,          // se faltar, o script calcula com vencedor/estimado
            "situacao": "acima",                    // "acima" | "zona_de_atencao" | "abaixo" | "sem_estimado"
            "leitura": "Uma ou duas frases.",
            "nota": "Motivo, quando a situação for sem_estimado.",   // opcional; com "sem_estimado" aceita também "lacuna": id
            "itens": [                              // fatos da disputa, cada um com status e fonte
              {"rotulo": "Participantes", "valor": "6 empresas", "status": "ok", "fonte": [8]},
              {"rotulo": "Segundo colocado", "valor": "Empresa B, R$ 19,9 mi (0,8% acima)", "status": "ok", "fonte": [8], "pagina": 14},
              {"rotulo": "Como venceu", "valor": "Melhor lance; ninguém à frente foi eliminado", "status": "ok", "fonte": [8],
               "pagina": 15, "trecho": "Encerrada a etapa de lances, a proposta de menor valor foi aceita."},
              {"rotulo": "Prova de que o preço cobre o serviço", "valor": null, "status": "lacuna", "nota": "Ata não publicada no portal nacional.", "lacuna": "L2", "fonte": []}
            ]
          },

          "custo": {
            "disponibilidade": "parcial",           // "planilha" | "parcial" | "so_preco"
            "nota": "De onde veio cada parte.",
            // "so_preco" sem nenhum dado vira estado "não levantado": aceita "lacuna": id
            "composicao": [                         // partes do preço; soma pode não fechar 100% quando parcial
              {"rubrica": "Mão de obra", "valor": 9800000.0, "pct": 49.6, "status": "ok", "fonte": [9]},
              {"rubrica": "Lucro declarado", "valor": 1165432.0, "pct": 5.9, "status": "ok", "fonte": [9], "pagina": 11, "trecho": "Lucro: 5,90% sobre o custo total."},
              {"rubrica": "Peças e materiais", "valor": null, "pct": null, "status": "lacuna", "nota": "Planilha do vencedor não publicada.", "lacuna": "L2", "fonte": []}
            ],
            "postos": [                             // equipe, quando houver
              {"funcao": "Técnico em refrigeração", "quantidade": 12, "salario": 3200.0, "preco_posto": 9400.0, "jornada": "44 h", "fonte": [9], "pagina": 5}
              // "salario": o que o trabalhador recebe por mês. "preco_posto": o que o órgão paga por mês por posto,
              // com encargos, benefícios, lucro e tributos. Os dois são opcionais, assim como "quantidade" e "jornada".
              // Coluna sem valor em nenhuma linha some; com "preco_posto", sai uma legenda explicando a diferença.
            ],
            "parametros": [                         // BDI, encargos, tributos, lucro, convenção coletiva
              {"rotulo": "Despesas indiretas e lucro (BDI)", "valor": "22,5%", "status": "ok", "fonte": [9], "pagina": 9,
               "destaque": true}                    // opcional (true | false): os itens com destaque ficam à vista, na ordem
                                                    // em que vierem; os demais ficam atrás de "Mais N itens".
                                                    // Sem nenhum destaque, ficam à vista os 6 primeiros.
            ]
          },

          "disputa": {                              // opcional (rodada 6): painel "Como foram as outras propostas", logo depois de "O preço se sustenta?"
            "status": "ok",                         // obrigatório: "ok" (lista completa) | "parcial" (lista ou preços incompletos) | "lacuna"
            // em lacuna, mande só: {"status": "lacuna", "nota": "O que falta e como obter.", "lacuna": "L3"} (sai em uma linha)
            "resumo": "Uma ou duas frases sobre como foi a disputa.",
            "nota": "Ressalva curta opcional, abaixo da tabela.",
            "participantes": [                      // todos, na ordem de classificação; podem ser 20 a 40
              {"pos": 1, "empresa": "Empresa Ltda", "cnpj": "00.000.000/0001-00", "porte": "Médio ou grande",
               "proposta": 21800000.0,              // proposta inicial; null quando não publicada
               "lance_final": 19753081.48,          // último lance; null quando não publicado
               "pct_estimado": null,                // opcional: se faltar, o script calcula com o último preço sobre "estimado" da oferta
               "situacao": "Vencedora",             // "Vencedora" | "Classificada" | "Desclassificada" | "Inabilitada" | "Desistiu" | "Não analisada"
               "motivo": "Por que foi eliminada, em uma frase.",   // esperado em "Desclassificada" e "Inabilitada"; sem ele sai "motivo não informado"
               "grupo": false,                      // true: empresa do grupo (linha verde-água)
               "alvo": true,                        // true: a empresa desta ficha (linha azul, selo "Esta empresa"); só uma por compra
               "fonte": [8], "pagina": 4}           // sem "fonte", vale a de disputa e, na falta dela, a da oferta
              // só "empresa" é obrigatório. Ficam à vista os 10 primeiros, a empresa da ficha, as do grupo e todas as
              // eliminadas (com o motivo); o resto vai para "Ver mais N participantes". Coluna sem dado em nenhuma linha some.
            ],
            "planilhas": [                          // planilhas de preço de concorrentes, lado a lado quando há mais de uma
              {"empresa": "Empresa B Ltda (2º lugar)", "o_que_mostra": "Planilha completa, entregue com a proposta ajustada.",
               "itens": [{"rotulo": "Lucro", "valor": "5,00%"}, {"rotulo": "Despesas indiretas", "valor": "4,50%"}],   // valor null vira "não consta"
               "link": "https://...", "fonte": [21], "pagina": 12}   // sem "fonte", vale a de disputa e, na falta dela, a da oferta
              // para a comparação funcionar, use os mesmos rótulos, na mesma ordem, em todas as planilhas da compra
            ],
            "eventos": [{"data": "2026-01-09", "texto": "Pregoeiro pede a correção da planilha; a empresa não responde.", "fonte": [8]}],   // linha do tempo curta
            "fonte": [8]
          },

          "margem": {"status": "estimativa", "faixa": "8% a 12%", "base": "Como foi calculada, em uma frase.", "fonte": [10],
                     "base_interna": false}          // opcional: true quando a estimativa usou a base de custos do grupo (proibido com meta.uso "externo")
          // status "lacuna" quando não der para estimar: faixa null e base explicando o que falta (aceita "lacuna": id)
        }
      ],

      "carteira": {
        "vigentes": 14, "valor_vigente": 88000000.0, "vencem_12m": 5,
        "do_ramo": 6,                               // opcional: quantos dos contratos em vigor são do ramo ("14 · 6 do ramo")
        "contratos": [
          {"orgao": "Senado Federal", "objeto": "Manutenção de ar-condicionado", "valor": 19753081.48,
           "inicio": "2026-01-20", "fim": "2027-01-19", "aditivos": 0,
           "empenhado": 9000000.0, "pago": 7100000.0,
           "faturado": 8200000.0, "ultima_fatura": "2026-11-28",   // opcionais
           "link": "https://...", "fonte": [11]}
          // com "faturado", a barra de execução mostra faturado contra o valor do contrato, e
          // empenhado/pago ficam em linha menor; sem "faturado", a barra mostra empenhado e pago
          // sem nenhum dos três, a linha mostra "execução não informada"
          // contrato sem "fonte" usa a fonte da carteira
        ],
        "nota": "Cobertura da busca.", "fonte": [11]
        // pode vir vazia: "vigentes": null e "contratos": [] mostram o estado vazio com a "nota" (aceita "lacuna": id)
      },

      "preco": {
        "linhas": [{"recorte": "Pregões em órgãos do Legislativo", "compras": 3, "desconto_mediano_pct": 11.0}],
        "leitura": "Onde ganha com desconto baixo.", "fonte": [1]
      },

      "confronto": {"texto": "Se enfrentou empresas do grupo e com que resultado.", "status": "ok", "fonte": [1]},

      "leitura": {
        "fortes": ["Frase curta"], "fracos": ["Frase curta"], "como_competir": ["Frase curta"]
      }
    }
  ],

  "grupo": {                                       // empresas do grupo no mesmo recorte, por CNPJ
    "empresas": [{"nome": "Nortfort", "cnpj": "00.000.000/0001-00", "pos": 7, "valor": 3100000.0, "compras": 4}],
    "disputas": [{"compra": "Pregão 90010/2026", "orgao": "Órgão", "empresa_grupo": "Nortfort", "resultado_grupo": "Venceu", "competidor": "Empresa", "nota": ""}],
    "nota": "Texto curto.", "fonte": [1]
  },

  "oportunidades": {
    "contratos_nota": "Lista completa dos contratos do ramo que terminam em 12 meses.",   // opcional: parágrafo curto acima da tabela
    "atas_nota": "Só atas ainda dentro da validade.",                                       // opcional: idem, para as atas
    // Mande TODAS as linhas de contratos_vencendo e de atas: as 6 primeiras ficam à vista e o resto vai para "Ver mais".
    // "tipo" (opcional, texto curto) vira uma etiqueta discreta na linha, em coluna própria: "Só ar-condicionado", "Predial, com ar incluso". Até 30 letras cabe em uma linha; acima disso a etiqueta quebra.
    // "uf" (opcional, rodada 6) em contratos_vencendo e atas: quando alguma linha traz, a tabela ganha a coluna "Estado".
    "contratos_vencendo": [
      {"orgao": "Órgão", "uf": "DF", "objeto": "Objeto", "tipo": "Só ar-condicionado", "fornecedor": "Empresa", "valor": 1200000.0, "fim": "2027-03-31", "link": "https://...", "fonte": [12]}
    ],
    "atas": [{"orgao": "Órgão", "objeto": "Objeto", "tipo": "Só ar-condicionado", "fornecedor": "Empresa", "valor": 800000.0, "fim": "2027-05-10", "link": "https://...", "nota": "Aceita adesão de outros órgãos.", "fonte": [13]}],
    "espacos": [{"titulo": "Órgão dependente de um só fornecedor", "texto": "Frase curta.", "fonte": [1]}]
  },

  "lacunas": [
    {"id": "L2", "tema": "Proposta e planilha do vencedor", "o_que_falta": "Planilha de custos da Empresa no Pregão 90132/2025.", "como_obter": "Pedir pelo canal de acesso à informação do órgão ou abrir a compra no Compras.gov.br (exige confirmação humana)."}
    // "id" é opcional, mas é ele que liga o selo "não levantado" de um dado a esta entrada
  ],

  "fontes": [
    {"id": 1, "nome": "Compras.gov.br, dados abertos: preços praticados por serviço", "url": "https://dadosabertos.compras.gov.br/...", "consultado_em": "2026-12-09", "nota": "Opcional."}
  ],

  "execucao": {                                    // opcional (rodada 6): última seção, "Custo da execução". Sem o campo, a seção não aparece
    "nota": "Texto curto opcional.",
    "inicio": "2026-12-10T05:00", "fim": "2026-12-10T08:10",   // AAAA-MM-DDTHH:MM
    "duracao_min": 190,
    "totais": {"chamadas": 1284, "entrada": 6420000, "saida": 912000, "cache_leitura": 48300000, "cache_escrita": 5150000},   // tokens, números inteiros
    "modelos": [{"modelo": "nome-do-modelo", "papel": "Agente principal e subagentes", "chamadas": 1012, "entrada": 5310000, "saida": 778000, "cache_leitura": 43100000, "cache_escrita": 4420000}],
    "agentes": [{"nome": "Agente principal", "modelo": "nome-do-modelo", "esforco": "alto", "chamadas": 318, "entrada": 1640000, "saida": 236000,
                 "cache_leitura": 15900000, "cache_escrita": 1310000, "duracao_min": 190}],   // "esforco" pode ser null
    "etapas": [{"nome": "Garimpo das compras (subagentes)", "duracao_min": 127}],
    "custo_nota": "Texto curto opcional, no fim do bloco."
    // Os tokens saem em formato curto (1,2 mi; 340 mil), com o número inteiro na dica do mouse. Não há coluna de dinheiro.
    // Este bloco não pede fonte e pode usar termos técnicos (modelo, token, cache): a seção traz uma legenda de uma linha.
  }
}
```

## O que fica à vista e o que abre com um clique

Na versão recolhida (padrão), o relatório abre fechado; nada some do HTML e todo dado fica a no máximo dois cliques (a continuação de uma nota longa, atrás de "Ver detalhe", pode pedir um terceiro). Quem preenche o JSON não controla isso, mas convém saber o que aparece primeiro:

- Topo: a legenda "Como ler os números" é uma faixa de uma linha com os quatro sinais; a explicação de cada um abre com um clique.
- Ranking: 10 linhas. Contratos que terminam em breve e atas: 6 linhas cada. O resto fica atrás de "Ver mais".
- Mercado: quatro blocos fechados (quem mais compra, formas de contratação, descontos, ritmo mês a mês). O título de cada um já traz o principal. Com `mercado.estados`, o quadro "Por estado" vem antes deles, com a tabela à vista e "As 5 maiores de cada estado" atrás de um clique.
- Os 5 maiores: primeiro um quadro lado a lado, com os dados da maior compra (`vencedor`) de cada ficha: empresa (`nome_curto`, se houver), compra e órgão, valor com duração e valor por ano (`prazo_meses`), desconto e preço sobre o estimado na mesma coluna, margem, custo da oferta e contratos em vigor. Depois, um cartão por empresa com `resumo`, os números-chave e a `leitura`. Identidade e riscos, atuação no período, presença, oferta, carteira, preço e confronto abrem com um clique, e o título de cada parte resume o conteúdo.
- Dentro da oferta: a régua do preço e a sua leitura, a tabela de classificação das outras propostas, a barra de composição do custo e a margem ficam à vista; os fatos da disputa, as planilhas dos concorrentes, a linha do tempo da disputa, a equipe prevista e os parâmetros sem `destaque` ficam recolhidos. Com `disputa`, os painéis da oferta passam a ser A (o preço se sustenta?), B (como foram as outras propostas), C (custo) e D (margem).
- "Custo da execução" é a última seção e fica sempre fechada, nas duas versões.
- "O que faltou" com 6 itens ou mais é agrupado pela ficha que cita cada lacuna (campo `lacuna`); o que nenhuma ficha cita, ou que mais de uma cita, vai para "Geral".
- "Fontes" é agrupada pelo uso: bases do recorte (citadas no resumo, ranking, mercado, grupo ou em mais de uma ficha), leis e normas (pelo nome da fonte), uma lista por empresa (fonte citada só naquela ficha) e carteira e oportunidades.
- Um link interno (marca de fonte, selo "não levantado") abre sozinho o bloco fechado onde está o destino, nos navegadores atuais.

### Versão expandida

Com `--expandido` (ou no segundo arquivo de `--versoes`), tudo o que a versão recolhida esconde atrás de um clique já vem aberto: os blocos do mercado, as partes de cada ficha, os fatos da disputa, as planilhas dos concorrentes, a linha do tempo, a equipe, todos os parâmetros, os grupos de "O que faltou" e as notas longas inteiras. Continuam fechados, por não fazerem sentido em leitura corrida:

- as listas de fontes (seção "Fontes");
- o trecho citado das notas longas ("Ver trecho citado");
- "Como ler os números" e a legenda da régua do preço;
- "Custo da execução";
- o resto das tabelas longas: cada tabela mostra até 15 linhas (ranking, compradores, contratos, oportunidades, participantes, disputas) e o que passar disso fica em "Ver mais N".

A versão expandida é a indicada para imprimir ou salvar em PDF com tudo. Ela fica de três a quatro vezes mais alta que a recolhida.

## Palavras do leitor nos rótulos fixos

O leitor é dono de empresa, não é da área de licitações. O bloco `exequibilidade` (o nome do campo não mudou) aparece na tela como "O preço se sustenta?", e a palavra "exequibilidade" só aparece uma vez, explicada, na legenda da régua. Os selos de `situacao` foram escritos para fazer sentido fora da régua, no quadro e no cartão:

| `situacao` | No painel da oferta | No quadro e no cartão |
|---|---|---|
| `acima` | Sem alerta de preço baixo | Sem alerta de preço |
| `zona_de_atencao` | Perto do limite da lei | Perto do limite da lei |
| `abaixo` | Abaixo do limite da lei | Abaixo do limite da lei |
| `sem_estimado` | Sem valor estimado público | Sem estimado público |

`presenca.orgaos_recorrentes` aparece como "Órgãos onde mais venceu" (a lista não prova repetição). Nos textos do JSON, evite os mesmos jargões: escreva "prova de que o preço cobre o serviço", não "comprovação de exequibilidade".

## Como a régua do preço é desenhada

- A escala vai de um piso arredondado (no máximo 50%, para caber preço de 30% em diante) até pelo menos 110%, e se estende quando o preço passa disso.
- As linhas de `limites` com `pct` entre 0 e 100 viram marcas tracejadas. As cores seguem a ordem das linhas, não o texto: abaixo da linha mais baixa é risco; entre as linhas do meio, alerta; abaixo da linha mais alta, atenção; daí até 100%, sem alerta; acima de 100%, neutro.
- O selo do bloco vem de `situacao`, não da posição do preço: quem preenche o JSON decide a situação.

## O que a validação confere

Erros (impedem a montagem):

- Número ou estimativa exibido sem fonte: indicadores, linhas do ranking, mercado, topo da ficha, punições, presença, ofertas, contrato da oferta, fatos da disputa, partes do custo, postos, parâmetros, margem, carteira e contratos, preço, confronto, empresas do grupo e oportunidades.
- Fonte citada que não existe em `fontes[]`; id de fonte repetido.
- Fonte sem nome, sem `url`, sem `consultado_em` ou com endereço que não seja http/https.
- `status: "lacuna"` com valor preenchido (inclusive bloco inteiro em lacuna com dados).
- Valor vazio sem `status: "lacuna"`.
- Margem com `faixa` sem `status: "estimativa"`; margem `"estimativa"` sem `faixa`.
- Ficha sem `ofertas`.
- Campo `lacuna` com id que não existe em `lacunas[]`; id de lacuna repetido; lacuna sem `tema`.
- `meta.uso` diferente de "interno"/"externo"; `meta.uso: "externo"` com alguma margem `base_interna: true`.
- `meta` ausente, sem `ramo` ou sem as três datas; datas fora de `AAAA-MM-DD`; mês fora de `AAAA-MM`.
- Link que não começa com http/https.
- Tipo errado (texto onde deveria haver número, objeto onde deveria haver lista, e assim por diante). Vale para os campos opcionais de texto (`nome_curto`, `nota` da linha do ranking, `unidade`, `tipo`, `contratos_nota`, `atas_nota`) e para `prazo_meses` (número).
- `status`, `situacao` (exequibilidade e punições) ou `disponibilidade` fora dos valores aceitos; `destaque` de parâmetro que não seja `true` ou `false`.
- Régua sem dados para calcular (sem `preco_pct_do_estimado` e sem `estimado`/`vencedor`); `sem_estimado` com percentual preenchido.
- Campos da rodada 6:
  - `uf` e `ufs` com tipo errado (`ufs` é lista de siglas).
  - `mercado.estados`: linha sem `uf` nem `nome`; número com tipo errado; empresa de `maiores` sem `nome`; quadro sem fonte (nem a de `mercado`).
  - `socios`: sócio sem `nome` ou sem `fonte`; `desde` fora de `AAAA-MM-DD`; `estado` que não seja objeto; `estado.status` fora de "ok"/"lacuna"; estado em lacuna com `valor` preenchido ou com `lacuna` que não existe.
  - `atuacao`: indicador com as mesmas regras dos itens de identidade (fonte, status, lacuna); número com tipo errado em `estados` e `por_mes`; mês fora de `AAAA-MM`; `estados` ou `por_mes` sem `atuacao.fonte`; disputa sem `compra`, com `resultado` fora da lista, com `data` fora de `AAAA-MM-DD`, com link inválido ou sem fonte (nem a de `atuacao`).
  - `disputa`: `status` ausente ou fora de "ok"/"parcial"/"lacuna"; em lacuna, dados preenchidos ou `lacuna` que não existe; participante sem `empresa`, com `situacao` fora da lista, com `grupo`/`alvo` que não seja `true`/`false`, com número de tipo errado ou sem fonte; planilha sem `empresa` ou sem fonte (participante e planilha sem `fonte` própria usam a de `disputa` e, na falta dela, a da oferta); evento sem `texto` ou com `data` fora de `AAAA-MM-DD`.
  - `execucao`: número com tipo errado; `inicio`/`fim` fora de `AAAA-MM-DDTHH:MM`; modelo sem `modelo`; agente ou etapa sem `nome`.

Avisos (não impedem):

- Item em lacuna na ficha sem o campo `lacuna` apontando para `lacunas[]`.
- Lacuna sem motivo, sem dizer o que falta ou sem caminho para obter.
- Bloco essencial ausente (`exequibilidade`, `custo`, `margem`, `carteira`) ou carteira vazia sem `nota`.
- Quantidades fora do esperado: indicadores (4 a 6), achados (3 a 6), ofertas (mais de 3), fichas (mais de 5).
- Percentual fora de 0 a 100, valor negativo, partes do custo somando mais de 100%.
- Na carteira, faturado, empenhado ou pago acima de 105% do valor do contrato (sinal de que `valor` não inclui os aditivos).
- Linha da régua sem explicação ou fora da escala; régua sem linhas.
- Estimativa de margem sem `base`; espaço de mercado sem fonte; `trecho` com mais de 300 letras.
- Link exibido (`link` de oferta, contrato, carteira, maior compra ou oportunidade) com "/api/": abre dados brutos, não a página que o leitor lê.
- Ficha que cita fonte cuja URL traz o CNPJ de outra empresa. Só vale quando o CNPJ da URL é de uma empresa do relatório (fichas, ranking ou grupo) ou quando a URL é uma consulta por empresa (contém "cnpj" ou "fornecedor"); CNPJ de órgão em endereço de compra não gera aviso.
- Texto exibido com termo de bastidor da coleta: "API", "endpoint", "JSON", "204", "captcha", "decodifica" (lista em `TERMOS_DE_BASTIDOR`, sem diferenciar maiúsculas; não olha `url`, `link`, ids nem datas).
- `prazo_meses` igual a zero.
- Fonte listada e não usada; blocos `resumo`, `ranking`, `mercado`, `grupo` ou `oportunidades` ausentes.
- Campos da rodada 6: mais de 5 estados em `mercado.estados.linhas`; `tipo` de sócio fora de "Pessoa física"/"Empresa"; `documento` de sócio com CPF inteiro, sem a parte oculta; `disputa` sem participantes, planilhas nem eventos e sem `status: "lacuna"`; mais de um participante com `alvo: true`; `execucao` sem nenhum número.
- Dois avisos antigos não olham os campos novos: o de CNPJ de outra empresa em URL ignora `ofertas[].disputa` (ali as fontes são mesmo de outras empresas), e o de termo de bastidor ignora `execucao`.
