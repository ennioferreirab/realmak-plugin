# Decisões — analise-tecnica

Registro das regras decididas com o usuário. A mais recente vale; decisões substituídas ficam marcadas, não apagadas. O motivo cita a fonte (plano, mensagem, caso real); sem registro, "Motivo não registrado".

| # | Data | Decisão | Motivo | Decidido por | Situação |
|---|---|---|---|---|---|
| 1 | 2026-11-16 | Um único item `tecnica` com esta skill de roteamento, que lê `tipo_objeto` e segue `analisar-edital-manutencao` ou `analisar-edital-fornecimento`. Substitui a adequação técnica (seção 4). | O `se` do `fluxo.json` só condiciona por decisão de portão (`services/agentes/src/analise/fluxo.ts`), não por campo de arquivo; dois itens condicionais exigiriam mudar o daemon. Pedido de Ennio, skills do realmak-plugin#16. | Desenvolvedor | vigente |
| 2 | 2026-11-28 | A conclusão técnica não cita a rodada, a herança da habilitação nem `empresa_avaliada`; ressalva em uma frase curta do que importa para executar. | A seção Habilitação já mostra quais empresas foram analisadas; bastidor da rodada confunde o analista. | Desenvolvedor | vigente |
| 3 | 2026-12-04 | Toda análise técnica (manutenção, `outro_servico`/obra ou fornecimento) gera obrigatoriamente os relatórios HTML da skill e os lista em `tecnica.json.arquivos`; `fluxo.json` não usa campo `passos` no item `tecnica` para não limitar o prompt à herança da habilitação. | Evidência no Stage (`19590193`, `19644327`, `19653010`): `item.passos` fazia o daemon enviar "Faça só esta parte da skill", pulando `gerar_analise.py` e deixando `arquivos: []`. | Líder Realmak | vigente |
| 4 | 2026-12-05 | `conclusao.ressalvas[]` passa a ser gravado como objetos `{"texto", "o_que_fazer", "fonte"}` (aceitando string legada por compatibilidade; posição 0 mantida como ressalva principal) e `entrega` ganha os campos planos `vigencia` e `vigencia_fonte` (sempre preenchida quando houver vigência, mesmo igual a `entrega.fonte`). | Reorganização aprovada da seção "Análise técnica" no card (`relatorios-ia-topo-v2`, opção Proposta); formato fechado com `realmak-crm`. | Líder Realmak / realmak-crm | vigente |

## Perguntas em aberto

- [ ] Se o daemon ganhar condição por campo de saída, trocar este roteador por dois itens condicionais.
