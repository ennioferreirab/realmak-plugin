#!/usr/bin/env python3
"""Lê a lista de itens que o órgão pôs numa planilha anexa (.xlsx), quando o termo de referência não a traz.

Uso:
  python3 ler_planilha_anexa.py --listar --mapa fontes/mapa_leitura.json
  python3 ler_planilha_anexa.py --planilha <arquivo.xlsx> [<outro.xlsx> ...] [--aba "Nome"] --saida analise/tr.json

`--listar` mostra as planilhas do card que têm itens com preço, com a soma, o rodapé (subtotal, BDI, total) e se o total
aparece no edital ou no termo. `--planilha` grava os itens em `tr.json`, sem mexer em título e condições já gravados, e sai
0 só quando tudo está conferido. Com mais de um arquivo, cada um vira um lote.
"""
from __future__ import annotations

import argparse
import json
import re
import runpy
import sys
from pathlib import Path

LEITOR = runpy.run_path(str(Path(__file__).with_name("ler_tabela_tr.py")))
CONFERIR, FOLGA_TOTAL, numero, resumir = (LEITOR[n] for n in ("CONFERIR", "FOLGA_TOTAL", "numero", "resumir"))
RODAPE = re.compile(r"\b(?:sub\s*-?\s*total|total|bdi|valor\s+global)\b", re.IGNORECASE)
MINIMO = 2  # itens com preço para a planilha contar como lista do órgão


def reais(valor: float) -> str:
    return f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def valor(celula: object) -> float | None:
    if isinstance(celula, bool):
        return None
    return float(celula) if isinstance(celula, (int, float)) else numero(celula) if isinstance(celula, str) else None


def texto(celula: object) -> str:
    if isinstance(celula, float) and celula.is_integer():
        celula = int(celula)
    return re.sub(r"\s+", " ", str(celula)).strip() if celula is not None else ""


def papel(titulo: str) -> str | None:
    """O papel da coluna; soma ao do leitor do termo os títulos que só as planilhas de orçamento usam."""
    t = re.sub(r"\s+", " ", titulo.lower()).strip()
    if re.fullmatch(r"parcela|valor da parcela", t):
        return "total"
    achado = LEITOR["papel"](titulo)
    if achado is None and re.fullmatch(r"(?:pre[çc]o|valor|custo)(?: \(?r\$\)?)?(?: \(?(?:c/|s/|com|sem) ?bdi\)?)?(?: \(?r\$\)?)?", t):
        return "unit"
    if achado is None and re.fullmatch(r"identifica[çc][ãa]o|c[óo]d(?:igo|\.)?", t):
        return "cod"
    return achado


def colunas(linhas: list[tuple], n: int) -> dict[str, list[int]] | None:
    """`{papel: [índices]}` do cabeçalho na linha `n`, completado pela linha de baixo (título em duas linhas)."""
    achados: dict[str, list[int]] = {}
    for fila in linhas[n:n + 2]:
        novos: dict[str, list[int]] = {}
        for i, c in enumerate(fila):
            p = papel(c) if isinstance(c, str) else None
            if p:
                novos.setdefault("qtd" if p == "qtd_total" else p, []).append(i)
        for p, ids in novos.items():
            achados.setdefault(p, ids)
        if not {"desc", "qtd"} & set(novos):
            break
    return achados if {"desc", "qtd"} <= set(achados) else None


def ler_aba(linhas: list[tuple]) -> dict | None:
    """Itens e rodapé de uma aba; `None` quando ela não tem cabeçalho de descrição e quantidade."""
    inicio = next((n for n in range(min(len(linhas), 60)) if colunas(linhas, n)), None)
    if inicio is None:
        return None
    col = colunas(linhas, inicio)

    def cel(fila, i):
        return fila[i] if i is not None and i < len(fila) else None

    corpo = linhas[inicio + 1:]
    com_qtd = [f for f in corpo if valor(cel(f, col["qtd"][0])) is not None and len(texto(cel(f, col["desc"][0]))) >= 3]

    def acertos(par):
        u, t = par
        contas = [(valor(cel(f, col["qtd"][0])), valor(cel(f, u)), valor(cel(f, t))) for f in com_qtd]
        return sum(1 for q, a, b in contas if q and a and b and abs(q * a - b) <= max(0.05, b * 0.005))

    # Preço sem e com BDI lado a lado: vale o par que fecha a conta em mais linhas e, no empate, o último (com BDI).
    pares = [(u, t) for u in col.get("unit", [None]) for t in col.get("total", [None])]
    unit, tot = max(pares, key=lambda p: (acertos(p) if None not in p else 0, pares.index(p)))
    itens, rodape = [], []
    for fila in corpo:
        q, desc = valor(cel(fila, col["qtd"][0])), texto(cel(fila, col["desc"][0]))
        t = valor(cel(fila, tot))
        if q is None or len(desc) < 3:
            rotulo = next((texto(c) for c in fila if isinstance(c, str) and RODAPE.search(c) and len(c) <= 60), None)
            if rotulo and t:
                rodape.append({"rotulo": rotulo, "valor": round(t, 2)})
            continue
        u = valor(cel(fila, unit))
        num = texto(cel(fila, (col.get("item") or col.get("cod") or [None])[0]))
        itens.append({"item": int(num) if num.isdigit() else num, "lote": None, "descricao": desc,
                      "unidade": texto(cel(fila, col["un"][0])) or None if "un" in col else None,
                      "quantidade": int(q) if q.is_integer() else round(q, 6), "preco_unitario": round(u, 4) if u else None,
                      "total": round(t, 2) if t else (round(q * u, 2) if q and u else None), "pagina": None})
    if not itens:
        return None
    return {"itens": itens, "rodape": rodape, "soma": round(sum(i["total"] or 0 for i in itens), 2),
            "com_preco": sum(1 for i in itens if i["preco_unitario"])}


def ler(arquivo: Path, so_aba: str | None = None) -> list[dict]:
    from openpyxl import load_workbook

    livro = load_workbook(arquivo, data_only=True)
    saida = []
    for aba in livro.worksheets:
        if aba.sheet_state != "visible" or (so_aba and aba.title.strip() != so_aba.strip()):
            continue
        lida = ler_aba(list(aba.iter_rows(values_only=True)))
        if lida:
            saida.append({"arquivo": str(arquivo), "aba": aba.title, **lida})
    return saida


def listar(mapa: dict) -> list[dict]:
    """Planilhas do card com itens e preço, primeiro a que tem o total escrito no edital ou no termo."""
    documentos = [d for d in mapa.get("documentos") or [] if isinstance(d, dict)]
    corpo = ""
    for d in documentos:
        if d.get("tipo") in ("edital", "termo_referencia") and d.get("texto") and Path(d["texto"]).is_file():
            corpo += Path(d["texto"]).read_text(encoding="utf-8", errors="replace")
    saida, vistos = [], set()
    for d in documentos:
        original = Path(str(d.get("original") or ""))
        if original.suffix.lower() not in (".xlsx", ".xlsm") or original in vistos or not original.is_file():
            continue
        vistos.add(original)
        try:
            abas = ler(original)
        except Exception:  # noqa: BLE001 - planilha corrompida ou protegida: não é candidata
            continue
        for a in abas:
            if a["com_preco"] >= MINIMO:
                totais = {a["soma"], *(r["valor"] for r in a["rodape"])}
                saida.append({"arquivo": a["arquivo"], "aba": a["aba"], "itens": len(a["itens"]), "soma": a["soma"],
                              "rodape": a["rodape"][-4:],
                              "total_citado_no_edital": any(v and reais(v) in corpo for v in totais)})
    return sorted(saida, key=lambda a: not a["total_citado_no_edital"])


def montar(lidas: list[dict]) -> tuple[dict, list[tuple]]:
    """`tr.json` a partir das abas lidas, uma por arquivo, e o que ficou em dúvida."""
    duvidas: list[tuple] = []
    itens, partes = [], []
    for a in lidas:
        nome = Path(a["arquivo"]).name
        if len(lidas) > 1:
            m = re.search(r"\b(?:lote|grupo)\s*0*\d+", nome, re.IGNORECASE)
            for i in a["itens"]:
                i["lote"] = m[0] if m else Path(nome).stem
        itens += a["itens"]
        folga = FOLGA_TOTAL(a["soma"])
        zerados = sum(1 for i in a["itens"] if not i["quantidade"])
        a["fecha"] = any(abs(r["valor"] - a["soma"]) <= folga for r in a["rodape"]) or zerados == len(a["itens"])
        if not a["fecha"]:
            duvidas.append((0, f"{nome}: a soma dos itens (R$ {reais(a['soma'])}) não aparece no rodapé da planilha"))
        extras = [r for r in a["rodape"] if abs(r["valor"] - a["soma"]) > folga][-3:]
        partes.append(f"{nome}: os itens somam R$ {reais(a['soma'])}"
                      + "".join(f"; {r['rotulo']} R$ {reais(r['valor'])}" for r in extras if r["valor"] > a["soma"] or "bdi" in r["rotulo"].lower()))
        if zerados:
            partes[-1] += f"; {zerados} de {len(a['itens'])} itens com quantidade zero na planilha do órgão"
    for i in itens:
        if i["item"] == "":
            duvidas.append((0, f"linha sem número de item: {i['descricao'][:50]}"))
        if i["quantidade"] and i["preco_unitario"] is None:
            duvidas.append((0, f"item {i['item']}: preço não lido"))
    fonte = "; ".join(f"{Path(a['arquivo']).name} (aba {a['aba']})" for a in lidas)
    fecha = bool(lidas) and all(a["fecha"] for a in lidas)
    dados = {"versao": 1, "titulo": None, "fonte": fonte, "origem": "planilha_anexa", "sigiloso": False, "sem_tabela": not itens,
             "observacao": "Itens e preços da planilha anexa do órgão, porque o TR não traz a lista. " + ". ".join(partes) + ".",
             "total_tr": round(sum(a["soma"] for a in lidas), 2) or None if fecha else None,
             "itens": itens, "condicoes": []}
    return dados, duvidas + [(0, aviso) for aviso in CONFERIR(dados)["avisos"]]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--listar", action="store_true")
    ap.add_argument("--mapa", type=Path)
    ap.add_argument("--planilha", type=Path, nargs="+")
    ap.add_argument("--aba")
    ap.add_argument("--saida", type=Path)
    args = ap.parse_args(argv)
    if args.listar and args.mapa:
        print(json.dumps(listar(json.loads(args.mapa.read_text(encoding="utf-8"))), ensure_ascii=False, indent=1))
        return 0
    if not (args.planilha and args.saida):
        ap.error("informe --listar com --mapa, ou --planilha com --saida")
    lidas, duvidas = [], []
    for arquivo in args.planilha:
        abas = ler(arquivo, args.aba)
        if not abas:
            duvidas.append((0, f"{arquivo.name}: nenhuma aba com descrição e quantidade"))
            continue
        lidas.append(max(abas, key=lambda a: (a["com_preco"] >= MINIMO, any(abs(r["valor"] - a["soma"]) <= FOLGA_TOTAL(a["soma"]) for r in a["rodape"]))))
        if len(abas) > 1:
            outras = ", ".join(f"{a['aba']} ({len(a['itens'])} itens)" for a in abas if a is not lidas[-1])
            duvidas.append((0, f"{arquivo.name}: li a aba {lidas[-1]['aba']}; também têm itens: {outras}. Confirme com --aba"))
    dados, outras_duvidas = montar(lidas)
    duvidas += outras_duvidas
    if args.saida.is_file():
        antes = json.loads(args.saida.read_text(encoding="utf-8"))
        dados.update({k: antes[k] for k in ("titulo", "condicoes") if antes.get(k)})
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"conferido": not duvidas, "itens": len(dados["itens"]), "total_tr": dados["total_tr"], "fonte": dados["fonte"],
                      "observacao": dados["observacao"], "duvidas": resumir(duvidas)[:25]}, ensure_ascii=False, indent=1))
    return 1 if duvidas else 0


if __name__ == "__main__":
    sys.exit(main())
