#!/usr/bin/env python3
"""Confere se a parcial de uma empresa cobre a pauta do edital: toda linha de `habilitacao[]` (inteira ou desdobrada em
`hab-NNN-NN`) e toda declaração de `declaracoes[]` do `edital.json`.

Uso: python3 conferir_cobertura.py <pasta analise/> <alias>      (lê analise/habilitacao/<alias>.json)
Sai com 1 e lista a linha de `habilitacao[]` que falta, a linha `atende` com ação pendente (cautela.py) e, no modo ficha, a linha da
pesquisa que sumiu do arquivo; 0 quando cobre. Declaração de `declaracoes[]` sem linha vira só "aviso":
declaração que se anexa (documento) é uma linha própria; passo no portal (clicar, marcar) nunca vira exigência. Não julga o conteúdo.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import calcular_ficha  # noqa: E402
import cautela  # noqa: E402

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
    erros += cautela.linhas_fora_da_regra(parcial)  # linha com ação pendente não fica "atende"
    comparacao = pasta.parent / "fontes" / "habilitacao" / argv[2] / "comparacao.json"
    if comparacao.exists():  # modo ficha: nenhuma linha da pesquisa some nem se funde com outra
        ids = {x.get("id") for e in parcial.get("empresas") or [parcial] for x in e.get("exigencias") or []}
        arquivo = comparacao.with_name("calculos.json")
        dados = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
        quant = dados.get("quantidades") or {}
        contas = {c["id"]: c for c in (quant.get("calculos", []) if isinstance(quant, dict) else quant)}
        linhas = {x.get("id"): x for e in parcial.get("empresas") or [parcial] for x in e.get("exigencias") or []}
        for chave, regra in calcular_ficha.bases_do_edital(pasta.parent).items():
            ref = calcular_ficha.referencia(chave, regra)
            conta, linha = contas.get(chave, {}), linhas.get(chave, {})
            if conta.get("referencia_edital") != ref or conta.get("requerido") != calcular_ficha.requerido(ref):
                erros.append(f"{chave}: refaça a conta com a base do edital")
            elif calcular_ficha.texto_minimo(conta) not in linha.get("exigencia", ""):
                erros.append(f"{chave}: preserve o mínimo da montagem")
            elif conta.get("depende_interpretacao") and linha.get("situacao") != "verificar":
                erros.append(f"{chave}: a divergência muda o resultado, mantenha verificar")
        pesquisa = json.loads(comparacao.read_text(encoding="utf-8")).get("linhas") or []
        erros += [f"a linha {x.get('id')} da pesquisa sumiu do arquivo: não funda linhas, cada uma tem o seu nível e a sua pendência"
                  for x in pesquisa if x.get("id") and x["id"] not in ids]
    for e in [*erros, *avisos]:
        print(e)
    print("cobertura: OK" if not erros else f"cobertura: {len(erros)} pendência(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
