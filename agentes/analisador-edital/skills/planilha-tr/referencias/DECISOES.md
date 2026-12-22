# Decisões — planilha-tr

| # | Data | Decisão | Motivo | Quem | Estado |
|---|---|---|---|---|---|
| 1 | 2026-12-22 | Extração fiel do TR em E1 (`tr-itens`, T1, após `mapa`, em paralelo com `edital`) + geração em T0 (`planilha-tr`, `planilha_tr.py` com `openpyxl`) produzindo `analise/termo-de-referencia.xlsx`. | Entregar na triagem automática uma planilha fiel ao TR em Arial 14, sem colunas extras, pronta para cálculo manual; `tecnica.json.itens` resume itens e não serve de base. | Plano P1 (2026-12-22) | vigente |
| 2 | 2026-12-22 | Conferência obrigatória feita pela própria skill (`planilha_tr.py --conferir`) até 3 voltas antes de concluir; divergência persistente fica em `tr.json` e aparece como aviso no topo da planilha. | Itens desaparecem principalmente na virada de página; quem gera o JSON relê e corrige na origem, sem nunca inventar preço ou quantidade para fechar a soma. | Ennio (2026-12-22) | vigente |
| 3 | 2026-12-22 | Seis colunas em `Itens do TR` (sete com `Lote` apenas quando houver mais de um lote), sem colunas extras, sem bloqueio, sem célula mesclada, preço ausente sempre `null` (nunca `0`) e sanitização de texto contra fórmulas do Excel. | Visual aprovado para leitura confortável e contas manuais à direita da tabela, mantendo segurança contra injeção de fórmula. | Ennio (2026-12-22) | vigente |
