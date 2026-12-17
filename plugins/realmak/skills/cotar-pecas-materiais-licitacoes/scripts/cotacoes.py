"""Junta a pesquisa de preço de cada peça: lojas, link, data, menor preço, estimativa e se a peça é exata ou parecida.

Uso:
    python cotacoes.py pesquisa.json cotacoes.json [--fontes fontes/pecas.json]

`pesquisa.json` (o que a pesquisa achou, uma peça por vez):

    {"data": "AAAA-MM-DD", "observacao": "texto opcional",
     "pecas": [{"grupo": "Condensadora", "peca": "Placa principal EBR70130106", "serve_em": "ARUV160LT3",
                "quantidade": 1, "quem_paga": "verba|mensalidade|edital não diz", "tipo": "exata|parecida",
                "unidades_pacote": 1, "impostos_pct": 0, "frete": null, "maximo_edital": 720.43,
                "conferencia": {"pesquisado_de_novo": true, "mesmo_produto": true, "mesma_unidade": true, "base": "o que foi conferido"},
                "lojas": [{"loja": "Refriparts", "preco": 1122.68, "url": "https://...", "como": "página|busca",
                           "data": "AAAA-MM-DD", "frete": null, "prazo_dias": null}],
                "estimativa_manual": {"valor": 80, "base": "faixa de R$ 70 a R$ 90 em filtro análogo"}}]}

`maximo_edital` é o preço unitário que o edital paga pela peça. Custo posto acima de 2× esse máximo só é aceito com `conferencia`
(a peça foi pesquisada de novo e o produto e a unidade batem com os do edital); sem ela o script recusa, para a pesquisa não levar
ao preço um anúncio de outro produto, de outra capacidade ou de pacote.
Peça sem loja com preço entra como estimativa (`estimativa_manual`) e, sem ela, fica "a cotar", sem alarde.
A estimativa de peça com loja é o preço do meio entre as lojas (mediana), não o mais caro: a conta é realista.
O custo posto é o preço mais impostos e frete, dividido pelas unidades do pacote.
Só a biblioteca padrão do Python.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from statistics import median

TIPOS = ("exata", "parecida")
LIMITE_MAXIMO_EDITAL = 2.0  # custo acima de 2× o máximo do edital pede nova pesquisa e conferência do produto e da unidade
QUEM_PAGA = ("verba", "mensalidade", "edital não diz")
COMO = ("página", "busca")
# Página de resultado de busca ou de categoria não prova preço de um produto.
BUSCA = re.compile(r"/(busca|search|pesquisa|catalogsearch)\b|[?&](q|s|query|busca|search|keyword)=", re.I)


def numero(valor, onde, *, positivo=False):
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or valor < 0 or (positivo and valor == 0):
        raise ValueError(f"{onde}: esperado número {'maior que zero' if positivo else 'não negativo'} ou null.")
    return float(valor)


def custo_posto(preco, unidades, impostos, frete):
    return round((preco * (1 + impostos) + frete) / unidades, 2)


def normalizar_peca(p, i):
    nome = f"pecas[{i}]"
    if not isinstance(p, dict) or not str(p.get("peca") or "").strip():
        raise ValueError(f"{nome}: informe a peça.")
    lojas, vistas = [], set()
    for j, x in enumerate(p.get("lojas") or []):
        onde = f"{nome}.lojas[{j}]"
        preco = numero(x.get("preco"), f"{onde}.preco", positivo=True)
        url = str(x.get("url") or "").strip()
        if preco is None or not url.startswith("https://"):
            raise ValueError(f"{onde}: toda loja traz preço e o link https da página do produto.")
        if BUSCA.search(url):
            raise ValueError(f"{onde}: o link é de uma busca ou categoria, não da página do produto: {url[:80]}")
        como = x.get("como") or "página"
        if como not in COMO:
            raise ValueError(f"{onde}.como: use {' ou '.join(COMO)}.")
        if (x.get("loja"), url) in vistas:
            continue
        vistas.add((x.get("loja"), url))
        lojas.append({"loja": str(x.get("loja") or "").strip(), "preco": preco, "url": url, "como": como, "data": x.get("data"),
                      "frete": numero(x.get("frete"), f"{onde}.frete"), "prazo_dias": numero(x.get("prazo_dias"), f"{onde}.prazo_dias")})
    lojas.sort(key=lambda x: x["preco"])
    quem = p.get("quem_paga") or "edital não diz"
    if quem not in QUEM_PAGA:
        raise ValueError(f"{nome}.quem_paga: use {', '.join(QUEM_PAGA)}.")
    tipo = p.get("tipo")
    if lojas and tipo not in TIPOS:
        raise ValueError(f"{nome}.tipo: peça com loja precisa dizer se é exata ou parecida.")
    unidades = numero(p.get("unidades_pacote"), f"{nome}.unidades_pacote", positivo=True) or 1.0
    impostos = numero(p.get("impostos_pct"), f"{nome}.impostos_pct") or 0.0
    frete = numero(p.get("frete"), f"{nome}.frete") or 0.0
    manual = p.get("estimativa_manual") or None
    menor = lojas[0]["preco"] if lojas else None
    if lojas:
        estimativa, base = round(median(x["preco"] for x in lojas), 2), f"preço do meio entre {len(lojas)} loja{'s' if len(lojas) > 1 else ''}"
    elif manual:
        estimativa, base = numero(manual.get("valor"), f"{nome}.estimativa_manual.valor", positivo=True), str(manual.get("base") or "").strip()
        if not base:
            raise ValueError(f"{nome}.estimativa_manual: diga a base da estimativa.")
    else:
        estimativa, base = None, ""
    maximo = numero(p.get("maximo_edital"), f"{nome}.maximo_edital", positivo=True)
    custo = custo_posto(estimativa, unidades, impostos, frete) if estimativa else None
    conferencia = p.get("conferencia") if isinstance(p.get("conferencia"), dict) else None
    acima = bool(maximo and custo and custo > LIMITE_MAXIMO_EDITAL * maximo)
    if acima and not (conferencia and conferencia.get("pesquisado_de_novo") is True and conferencia.get("mesmo_produto") is True
                      and conferencia.get("mesma_unidade") is True and str(conferencia.get("base") or "").strip()):
        raise ValueError(f"{nome} ({p['peca'].strip()}): custo de R$ {custo:,.2f} é {custo / maximo:.1f}× o máximo do edital (R$ {maximo:,.2f}). "
                         "Pesquise de novo e confira se é o mesmo produto e a mesma unidade (kit, pacote, capacidade) antes de usar; "
                         "depois grave `conferencia` {pesquisado_de_novo, mesmo_produto, mesma_unidade, base}.")
    saida = {"grupo": p.get("grupo") or "", "peca": p["peca"].strip(), "serve_em": p.get("serve_em") or "", "quantidade": p.get("quantidade"),
             "tipo": tipo if lojas else "a_cotar", "quem_paga": quem, "lojas": lojas, "menor_preco": menor, "estimativa": estimativa,
             "estimativa_base": base, "unidades_pacote": unidades, "impostos_pct": impostos, "frete": frete,
             "custo_posto": custo}
    if maximo:
        saida["maximo_edital"] = maximo
        saida["acima_do_dobro_do_maximo"] = acima
    if conferencia:
        saida["conferencia"] = conferencia
    if "linha_planilha" in p:
        saida["linha_planilha"] = p["linha_planilha"]
    return saida


def cobertura(pecas):
    com_preco = [p for p in pecas if p["lojas"]]
    return {"total": len(pecas), "com_oferta": len(com_preco), "com_estimativa": sum(1 for p in pecas if not p["lojas"] and p["estimativa"]),
            "sem_referencia": sum(1 for p in pecas if not p["lojas"] and not p["estimativa"]), "exatas": sum(1 for p in com_preco if p["tipo"] == "exata"),
            "lojas": len({x["loja"].split(",")[0] for p in com_preco for x in p["lojas"]})}


def normalizar(entrada):
    if not isinstance(entrada, dict) or not isinstance(entrada.get("pecas"), list):
        raise ValueError("pesquisa: esperado um objeto com a lista `pecas`.")
    pecas = [normalizar_peca(p, i) for i, p in enumerate(entrada["pecas"])]
    return {"data": entrada.get("data") or date.today().isoformat(), "observacao": entrada.get("observacao") or "", "pecas": pecas,
            "cobertura": cobertura(pecas)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pesquisa", type=Path)
    ap.add_argument("saida", type=Path)
    ap.add_argument("--fontes", type=Path, help="fontes/pecas.json: grava nele `pecas` e `cobertura`, sem mexer no resto")
    args = ap.parse_args(argv)
    try:
        cot = normalizar(json.loads(args.pesquisa.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError) as exc:
        print(f"Erro na pesquisa de peças: {exc}", file=sys.stderr)
        return 2
    args.saida.write_text(json.dumps(cot, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.fontes:
        base = json.loads(args.fontes.read_text(encoding="utf-8")) if args.fontes.exists() else {"versao": 1}
        base.update({"pecas": cot["pecas"], "data_pesquisa": cot["data"], "observacao_pesquisa": cot["observacao"]})
        base["cobertura"] = {**(base.get("cobertura") or {}), **cot["cobertura"]}
        args.fontes.write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding="utf-8")
    c = cot["cobertura"]
    print(f"{c['total']} peças: {c['com_oferta']} com preço em loja ({c['exatas']} exatas, {c['lojas']} lojas), "
          f"{c['com_estimativa']} só com estimativa, {c['sem_referencia']} ainda a cotar")
    return 0


if __name__ == "__main__":
    sys.exit(main())
