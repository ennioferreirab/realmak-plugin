#!/usr/bin/env python3
"""Confere se a parcial de uma empresa cobre a pauta do edital: toda linha de `habilitacao[]` (inteira ou desdobrada em
`hab-NNN-NN`) e toda declaração de `declaracoes[]` do `edital.json`.

Uso: python3 conferir_cobertura.py <pasta analise/> <alias>      (lê analise/habilitacao/<alias>.json)
Sai com 1 e lista a linha de `habilitacao[]` que falta; 0 quando cobre. Declaração de `declaracoes[]` sem linha vira só "aviso":
declaração que se anexa (documento) é uma linha própria; passo no portal (clicar, marcar) nunca vira exigência. Não julga o conteúdo.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ID = re.compile(r"^(hab-\d+)(?:-\d+)?$")


def _norm(texto) -> str:
    return re.sub(r"\W+", " ", str(texto or "").lower()).strip()


def conferir(edital: dict, parcial: dict) -> tuple[list[str], list[str]]:
    empresas = parcial.get("empresas") or [parcial]
    exigencias = [x for e in empresas for x in (e.get("exigencias") or [])]
    ids = {m.group(1) for x in exigencias if (m := ID.match(str(x.get("id", ""))))}
    erros = [f"falta a linha {h['id']} ({h.get('rotulo', '')[:60]}): grave a exigência, mesmo que seja só emitir"
             for h in edital.get("habilitacao") or [] if h.get("id") and h["id"] not in ids]
    textos = [_norm(f"{x.get('rotulo')} {x.get('exigencia')} {x.get('fonte')}") for x in exigencias]
    avisos = []
    for d in edital.get("declaracoes") or []:
        chave = _norm(d.get("declaracao"))[:60]
        fonte = _norm(d.get("fonte"))[:40]
        if not any(chave and chave[:40] in t or fonte and fonte in t for t in textos):
            avisos.append(f"aviso: declaração sem linha: {str(d.get('declaracao'))[:90]} ({d.get('fonte')}); se for documento a anexar, grave a linha; "
                          "se for passo no portal, deixe como está")
    return erros, avisos


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    pasta = Path(argv[1])
    edital = json.loads((pasta / "edital.json").read_text(encoding="utf-8"))
    parcial = json.loads((pasta / "habilitacao" / f"{argv[2]}.json").read_text(encoding="utf-8"))
    erros, avisos = conferir(edital, parcial)
    for e in [*erros, *avisos]:
        print(e)
    print("cobertura: OK" if not erros else f"cobertura: {len(erros)} pendência(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
