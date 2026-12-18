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

Regra única do custo da peça (0.50.0), a mesma em toda rodada:
- Com 3 anúncios do mesmo modelo e da mesma unidade, o custo parte da MEDIANA dos 3 preços; com 2, da média dos dois; com 1, desse.
  Mais de 3 anúncios por peça o script recusa: registre os 3 primeiros que a busca devolve para o mesmo modelo e unidade.
- `maximo_edital` é o preço unitário que o edital paga pela peça. Anúncio com preço unitário acima de 2× esse máximo só entra na mediana com
  conferência de produto e unidade (`conferencia` na peça ou na loja: pesquisado de novo, mesmo produto, mesma unidade e a base);
  sem ela o anúncio é descartado (fica em `descartadas`, com o motivo) e não puxa a mediana.
- Peça sem anúncio que entre na mediana: o custo é o `maximo_edital` + FRETE_PERDAS_PCT (regra única, origem "percentual").
  Sem `maximo_edital` (sigiloso), vale `estimativa_manual` com a base e, sem ela, a peça fica "a cotar".
- Frete e perdas: sobre o preço da mediana (ou do máximo) soma-se FRETE_PERDAS_PCT, salvo `frete` cotado pela loja, que o substitui.
- Peças fora da lista do edital: verba × (1 + FRETE_PERDAS_PCT/100); `custo_fora_da_lista(verba)`. Nunca custo de administração.
O custo posto é o preço da mediana mais impostos e frete, dividido pelas unidades do pacote.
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
LIMITE_MAXIMO_EDITAL = 2.0  # anúncio acima de 2× o máximo do edital só entra na mediana com conferência do produto e da unidade
MAX_ANUNCIOS = 3  # anúncios por peça: a mediana de 3 não muda de uma rodada para outra com um anúncio fora do comum
FRETE_PERDAS_PCT = 5.0  # frete e perdas sobre o custo da peça, da peça sem anúncio e da verba fora da lista; igual em validar_card.py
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


def custo_fora_da_lista(verba):
    """Peças fora da lista do edital: a verba mais frete e perdas, sempre o mesmo percentual e nunca custo de administração."""
    return round(verba * (1 + FRETE_PERDAS_PCT / 100), 2)


def conferencia_completa(c):
    return (isinstance(c, dict) and c.get("pesquisado_de_novo") is True and c.get("mesmo_produto") is True
            and c.get("mesma_unidade") is True and bool(str(c.get("base") or "").strip()))


def normalizar_peca(p, i):
    nome = f"pecas[{i}]"
    if not isinstance(p, dict) or not str(p.get("peca") or "").strip():
        raise ValueError(f"{nome}: informe a peça.")
    unidades = numero(p.get("unidades_pacote"), f"{nome}.unidades_pacote", positivo=True) or 1.0
    impostos = numero(p.get("impostos_pct"), f"{nome}.impostos_pct") or 0.0
    frete = numero(p.get("frete"), f"{nome}.frete") or 0.0
    maximo = numero(p.get("maximo_edital"), f"{nome}.maximo_edital", positivo=True)
    conferencia = p.get("conferencia") if isinstance(p.get("conferencia"), dict) else None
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
        loja = {"loja": str(x.get("loja") or "").strip(), "preco": preco, "url": url, "como": como, "data": x.get("data"),
                "frete": numero(x.get("frete"), f"{onde}.frete"), "prazo_dias": numero(x.get("prazo_dias"), f"{onde}.prazo_dias")}
        # Anúncio com preço unitário acima de 2× o máximo do edital só entra com a conferência de produto e unidade.
        acima_loja = bool(maximo and preco / unidades > LIMITE_MAXIMO_EDITAL * maximo)
        if acima_loja and not (conferencia_completa(conferencia) or conferencia_completa(x.get("conferencia"))):
            loja["na_mediana"] = False
            loja["motivo_fora"] = (f"preço unitário de R$ {preco / unidades:,.2f} é {preco / unidades / maximo:.1f}× o máximo do edital "
                                   f"(R$ {maximo:,.2f}) sem conferência de produto e unidade")
        else:
            loja["na_mediana"] = True
        if isinstance(x.get("conferencia"), dict):
            loja["conferencia"] = x["conferencia"]
        lojas.append(loja)
    if len(lojas) > MAX_ANUNCIOS:
        raise ValueError(f"{nome} ({p['peca'].strip()}): {len(lojas)} anúncios. Registre no máximo {MAX_ANUNCIOS} por peça, os primeiros que a busca "
                         "devolve para o mesmo modelo e a mesma unidade: com a mesma regra a mediana não muda de uma rodada para outra.")
    lojas.sort(key=lambda x: x["preco"])
    quem = p.get("quem_paga") or "edital não diz"
    if quem not in QUEM_PAGA:
        raise ValueError(f"{nome}.quem_paga: use {', '.join(QUEM_PAGA)}.")
    tipo = p.get("tipo")
    if lojas and tipo not in TIPOS:
        raise ValueError(f"{nome}.tipo: peça com loja precisa dizer se é exata ou parecida.")
    usadas = [x for x in lojas if x["na_mediana"]]
    manual = p.get("estimativa_manual") or None
    menor = usadas[0]["preco"] if usadas else None
    mediana, regra = None, "a_cotar"
    if usadas:
        mediana = round(median(x["preco"] for x in usadas), 2)
        regra = {1: "anuncio_unico", 2: "media_de_2"}.get(len(usadas), "mediana")
        estimativa = mediana
        base = {"mediana": "mediana de 3 anúncios", "media_de_2": "média de 2 anúncios", "anuncio_unico": "único anúncio"}[regra]
        # Frete cotado substitui o percentual; sem ele, soma-se o percentual fixo de frete e perdas.
        custo = custo_posto(mediana, unidades, impostos, frete) if frete else round(mediana * (1 + impostos) * (1 + FRETE_PERDAS_PCT / 100) / unidades, 2)
    elif maximo:
        regra = "sem_anuncio"
        custo = round(maximo * (1 + FRETE_PERDAS_PCT / 100), 2)
        estimativa, base = custo, f"sem anúncio: máximo do edital mais {FRETE_PERDAS_PCT:g}% de frete e perdas"
    elif manual:
        regra = "manual"
        estimativa, base = numero(manual.get("valor"), f"{nome}.estimativa_manual.valor", positivo=True), str(manual.get("base") or "").strip()
        if not base:
            raise ValueError(f"{nome}.estimativa_manual: diga a base da estimativa.")
        custo = custo_posto(estimativa, unidades, impostos, frete)
    else:
        estimativa, base, custo = None, "", None
    acima = bool(maximo and custo and custo > LIMITE_MAXIMO_EDITAL * maximo)
    saida = {"grupo": p.get("grupo") or "", "peca": p["peca"].strip(), "serve_em": p.get("serve_em") or "", "quantidade": p.get("quantidade"),
             "tipo": tipo if usadas else "a_cotar", "quem_paga": quem, "lojas": lojas, "menor_preco": menor, "estimativa": estimativa,
             "estimativa_base": base, "unidades_pacote": unidades, "impostos_pct": impostos, "frete": frete,
             "custo_posto": custo, "regra_custo": regra, "mediana": mediana, "anuncios_na_mediana": len(usadas)}
    if len(usadas) < len(lojas):
        saida["descartadas"] = [{"loja": x["loja"], "preco": x["preco"], "motivo": x["motivo_fora"]} for x in lojas if not x["na_mediana"]]
    if maximo:
        saida["maximo_edital"] = maximo
        saida["acima_do_dobro_do_maximo"] = acima
    if conferencia:
        saida["conferencia"] = conferencia
    if "linha_planilha" in p:
        saida["linha_planilha"] = p["linha_planilha"]
    return saida


def cobertura(pecas):
    com_preco = [p for p in pecas if p["anuncios_na_mediana"]]
    return {"total": len(pecas), "com_oferta": len(com_preco), "com_estimativa": sum(1 for p in pecas if not p["anuncios_na_mediana"] and p["estimativa"]),
            "sem_referencia": sum(1 for p in pecas if not p["anuncios_na_mediana"] and not p["estimativa"]), "exatas": sum(1 for p in com_preco if p["tipo"] == "exata"),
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
    for p in cot["pecas"]:
        for d in p.get("descartadas", []):
            print(f"  fora da mediana: {p['peca']} / {d['loja']}: {d['motivo']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
