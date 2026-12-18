#!/usr/bin/env python3
"""Diz qual caminho da habilitação vale nesta rodada: `atual` (pesquisa e leitura como sempre) ou `ficha`.

Uso: python3 modo_ficha.py <pasta agents/analisador-edital da licitação>

Ordem (a primeira que existir e for válida):
  1. <pasta>/habilitacao_modo.json  {"modo": "ficha"|"atual"}   chave de UM card (teste)
  2. variável de ambiente REALMAK_HABILITACAO_MODO               chave do daemon
  3. ../modo-padrao.json (ao lado da skill)                      chave global, vem do repositório
Qualquer outro valor, arquivo ausente ou JSON quebrado vale `atual`. O deploy normal nunca liga a ficha:
o padrão do repositório é `atual`.

Saída: JSON `{"modo": "atual"|"ficha", "origem": "card"|"ambiente"|"padrao"|"padrao_ausente"}`.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

MODOS = ("atual", "ficha")
PADRAO = Path(__file__).resolve().parents[1] / "modo-padrao.json"


def _ler(caminho: Path):
    try:
        modo = json.loads(caminho.read_text(encoding="utf-8")).get("modo")
    except (OSError, ValueError, AttributeError):
        return None
    return modo if modo in MODOS else None


def resolver(pasta_agente: Path | None, ambiente: dict | None = None, padrao: Path | None = None) -> dict:
    ambiente = os.environ if ambiente is None else ambiente
    if pasta_agente is not None:
        modo = _ler(Path(pasta_agente) / "habilitacao_modo.json")
        if modo:
            return {"modo": modo, "origem": "card"}
    valor = (ambiente.get("REALMAK_HABILITACAO_MODO") or "").strip().lower()
    if valor in MODOS:
        return {"modo": valor, "origem": "ambiente"}
    modo = _ler(padrao or PADRAO)
    if modo:
        return {"modo": modo, "origem": "padrao"}
    return {"modo": "atual", "origem": "padrao_ausente"}


def main(argv: list[str]) -> int:
    pasta = Path(argv[1]) if len(argv) > 1 else None
    print(json.dumps(resolver(pasta), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
