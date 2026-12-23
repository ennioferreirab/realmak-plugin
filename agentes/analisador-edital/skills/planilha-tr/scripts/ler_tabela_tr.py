#!/usr/bin/env python3
"""Lê a tabela de itens do termo de referência pelas linhas desenhadas no PDF e confere o que leu.

Uso:
  python3 ler_tabela_tr.py --pdf <arquivo.pdf> [--inicio N] [--fim N] --saida analise/tr.json [--texto fontes/tr_condicoes.txt]
  python3 ler_tabela_tr.py --completar <ajustes.json> --saida analise/tr.json

Grava o rascunho de `tr.json` e imprime um diagnóstico curto. Sai 0 quando tudo está conferido (numeração inteira,
quantidade × unitário = total, soma igual ao total impresso, texto limpo) e 1 quando há dúvida: o diagnóstico diz o quê e
em que páginas. `--texto` grava o resto do termo sem cabeçalho nem rodapé, para as condições. Nunca declara conferido sem total impresso no documento. Só biblioteca padrão e poppler-utils.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import runpy
import subprocess
import sys
from collections import Counter
from pathlib import Path

_PLANILHA_TR = runpy.run_path(str(Path(__file__).with_name("planilha_tr.py")))
CONFERIR, PLANILHAS_DO_ORGAO, FOLGA_TOTAL = (_PLANILHA_TR[n] for n in ("conferir_tr", "planilhas_do_orgao", "folga_total"))
POUCOS = 3  # até aqui o termo só traz itens globais, e a lista de serviços costuma estar num anexo
FOLGA = 1.5  # pontos: diferença aceita entre bordas da mesma linha
NUM = re.compile(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?|-?\d+(?:,\d+)?")
DINHEIRO = re.compile(r"\d{1,3}(?:\.\d{3})*,\d{2,4}|\d+,\d{2,4}")
TITULO = re.compile(r"\s*(?:valor\s+)?(?:sub)?(?:total|lote|grupo)\b", re.IGNORECASE)
SIGILO = re.compile(r"sigilos", re.IGNORECASE)


def rodar(*cmd: str) -> str:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, errors="replace").stdout


def palavras(pdf: Path, inicio: int, fim: int) -> dict[int, list[tuple]]:
    """`{página: [(x0, y0, x1, y1, texto)]}`."""
    saida, pagina = {}, inicio - 1
    for linha in rodar("pdftotext", "-bbox", "-f", str(inicio), "-l", str(fim), str(pdf), "-").splitlines():
        if "<page " in linha:
            pagina += 1
            saida[pagina] = []
            continue
        m = re.search(r'xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">(.*?)</word>', linha)
        if m:
            saida[pagina].append((*map(float, m.groups()[:4]), html.unescape(m[5])))
    return saida


def sem_margens(texto: dict[int, list[tuple]]) -> dict[int, list[tuple]]:
    """Tira cabeçalho e rodapé: palavras da mesma linha que se repetem no mesmo lugar em 3 páginas ou mais, perto da
    borda da folha. Vai palavra a palavra porque o rodapé pode cair por cima da última linha da tabela."""
    altura = max((w[3] for ws in texto.values() for w in ws), default=0)

    def lugar(w):
        return round(w[0] / 2), round(w[1] / 2), re.sub(r"\d+", "#", w[4])

    vistos = Counter(lugar(w) for ws in texto.values() for w in ws)

    def repete(w):
        x, y, t = lugar(w)
        return max(vistos[(x + a, y + b, t)] for a in (-1, 0, 1) for b in (-1, 0, 1)) >= 3

    saida = {}
    for p, ws in texto.items():
        fora: set[int] = set()
        borda = [i for i, w in enumerate(ws) if (w[1] < altura * 0.10 or w[1] > altura * 0.86) and repete(w)]
        filas: dict[int, list[int]] = {}
        for i in borda:
            chave = next((k for k in filas if abs(k - ws[i][1]) <= 2), ws[i][1])
            filas.setdefault(chave, []).append(i)
        for ids in filas.values():
            if len(ids) >= 2 and not any(re.fullmatch(r"itens?|item", ws[i][4].lower()) for i in ids):
                fora.update(ids)
        saida[p] = [w for i, w in enumerate(ws) if i not in fora]
    return saida


def _matriz(texto: str | None) -> tuple:
    m = re.search(r"matrix\(([^)]*)\)", texto or "")
    return tuple(float(v) for v in re.split(r"[ ,]+", m[1].strip())) if m else (1, 0, 0, 1, 0, 0)


def linhas(pdf: Path, pagina: int) -> tuple[list, list]:
    """Traços horizontais `(y, x0, x1)` e verticais `(x, y0, y1)` da página, inclusive os feitos com retângulo fino."""
    svg = rodar("pdftocairo", "-svg", "-f", str(pagina), "-l", str(pagina), str(pdf), "-")
    corpo = re.sub(r"<defs>.*?</defs>", "", svg, flags=re.S)
    h, v = [], []

    def segmento(xa, ya, xb, yb):
        if abs(ya - yb) <= FOLGA and abs(xa - xb) > 4:
            h.append(((ya + yb) / 2, min(xa, xb), max(xa, xb)))
        elif abs(xa - xb) <= FOLGA and abs(ya - yb) > 4:
            v.append(((xa + xb) / 2, min(ya, yb), max(ya, yb)))

    for tag in re.findall(r"<(?:path|rect)\b[^>]*>", corpo):
        attr = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        a, b, c, d, e, f = _matriz(attr.get("transform"))
        if tag.startswith("<rect"):
            x, y, w, t = (float(attr.get(k, 0) or 0) for k in ("x", "y", "width", "height"))
            caminhos = [[(x, y), (x + w, y), (x + w, y + t), (x, y + t), (x, y)]]
        else:
            if "C" in attr.get("d", ""):
                continue
            caminhos, atual = [], []
            for cmd, xs, ys in re.findall(r"([MLZ])\s*(?:([-\d.]+)\s+([-\d.]+))?", attr.get("d", "")):
                if cmd == "M":
                    if len(atual) > 1:
                        caminhos.append(atual)
                    atual = [(float(xs), float(ys))]
                elif cmd == "L":
                    atual.append((float(xs), float(ys)))
                elif atual:
                    atual.append(atual[0])
            if len(atual) > 1:
                caminhos.append(atual)
        for pontos in caminhos:
            pontos = [(a * x + c * y + e, b * x + d * y + f) for x, y in pontos]
            for (xa, ya), (xb, yb) in zip(pontos, pontos[1:], strict=False):
                segmento(xa, ya, xb, yb)
    return h, v


def celulas(texto: list[tuple], h: list, v: list) -> list[dict]:
    """Junta as palavras pela célula que as cerca. Palavra sem as quatro bordas fica fora da tabela."""
    grupos: dict[tuple, list] = {}
    for x0, y0, x1, y1, t in texto:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        esq = max((x for x, a, b in v if x <= cx and a - FOLGA <= cy <= b + FOLGA), default=None)
        dir_ = min((x for x, a, b in v if x > cx and a - FOLGA <= cy <= b + FOLGA), default=None)
        topo = max((y for y, a, b in h if y <= cy and a - FOLGA <= cx <= b + FOLGA), default=None)
        base = min((y for y, a, b in h if y > cy and a - FOLGA <= cx <= b + FOLGA), default=None)
        if dir_ is None or (topo is None and base is None):
            continue
        esq = -1 if esq is None else esq  # a borda esquerda da tabela às vezes não é desenhada em todas as páginas
        # Célula cortada pela quebra de página não tem uma das bordas horizontais.
        grupos.setdefault((round(esq), round(topo if topo is not None else -1), round(dir_), round(base if base is not None else 9999)),
                          []).append((x0, y0, x1, y1, t))
    saida = []
    for (esq, topo, dir_, base), ws in grupos.items():
        ws.sort(key=lambda w: (w[1], w[0]))
        filas: list[list] = []
        for w in ws:
            if filas and abs((w[1] + w[3]) / 2 - (filas[-1][0][1] + filas[-1][0][3]) / 2) <= (w[3] - w[1]) * 0.5:
                filas[-1].append(w)
            else:
                filas.append([w])
        texto_cel = " ".join(" ".join(w[4] for w in sorted(f)) for f in filas)
        saida.append({"x0": esq, "x1": dir_, "y0": topo, "y1": base, "t": re.sub(r"\s+", " ", texto_cel).strip(),
                      "meio": (min(w[1] for w in ws) + max(w[3] for w in ws)) / 2})
    return saida


def papel(texto: str) -> str | None:
    t = re.sub(r"[^a-zà-ú0-9º° ]", " ", texto.lower())
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 60:
        return None
    if re.fullmatch(r"(item|itens|it|n[º°o]?|nº item|número|ordem|seq)", t):
        return "item"
    if re.search(r"\b(qtde?|qtd|quant\w*)\b", t):
        return "qtd_total" if "total" in t else "qtd"
    if re.search(r"unit[áa]ri|\bunit\b", t):
        return "unit"
    if re.search(r"\b(total|global)\b", t):
        return "total"
    if re.search(r"descri[çc]|especifica|discrimina|objeto|^servi[çc]os?$|^produto$|^material$", t):
        return "desc"
    if re.fullmatch(r"(un|und|unid|unidade|unidade de medida|unid medida|u m|medida|unidade de fornecimento)", t):
        return "un"
    if re.search(r"\b(lote|grupo)\b", t):
        return "lote"
    return None


def numero(texto: str) -> float | None:
    achados = NUM.findall(re.sub(r"R\$", " ", texto or ""))
    if len(achados) != 1:
        # "R$ 1.188,00" quebrado em duas linhas vira "1.188,0 0": só junta quando não sobra outra coisa.
        junto = re.sub(r"[R$\s]", "", texto or "")
        if not re.fullmatch(r"\d{1,3}(?:\.\d{3})*(?:,\d+)?|\d+(?:,\d+)?", junto):
            return None
        achados = [junto]
    return float(achados[0].replace(".", "").replace(",", "."))


def cabecalho(cels: list[dict]) -> dict[str, tuple] | None:
    """Colunas pela linha de cabeçalho: `{papel: (x0, x1)}`, com item, descrição e quantidade no mínimo."""
    achados: dict[str, dict] = {}
    for c in sorted(cels, key=lambda c: (c["y0"], c["x0"])):
        p = papel(c["t"])
        if p and p not in achados:
            achados[p] = c
    if "qtd_total" in achados:
        achados["qtd"] = achados.pop("qtd_total")
    if not {"item", "desc", "qtd"} <= set(achados):
        return None
    y = achados["item"]["meio"]
    if any(abs(c["meio"] - y) > 60 for k, c in achados.items() if k in ("desc", "qtd", "un", "unit", "total")):
        return None
    usadas = {(c["x0"], c["x1"]) for c in achados.values()}
    outras = [c["t"] for c in cels if abs(c["meio"] - y) <= 25 and (c["x0"], c["x1"]) not in usadas and len(c["t"]) < 40]
    return {k: (c["x0"], c["x1"]) for k, c in achados.items()} | {
        "_y": max(c["y1"] for k, c in achados.items() if k != "lote"), "_outras": outras}


def na_coluna(c: dict, faixa: tuple) -> bool:
    return (abs(c["x0"] - faixa[0]) <= 4 or c["x0"] < 0) and abs(c["x1"] - faixa[1]) <= 4


def ler(pdf: Path, inicio: int, fim: int) -> dict:
    texto = sem_margens(palavras(pdf, inicio, fim))
    colunas, itens, duvidas, paginas_lidas = None, [], [], []
    outras: list[str] = []
    aberto, cortado = None, False  # último item da página e se a linha dele ficou sem a borda de baixo
    for pag in range(inicio, fim + 1):
        ws = texto.get(pag) or []
        if not ws:
            continue
        tracos = linhas(pdf, pag)
        cels = celulas(ws, *tracos)
        novo = cabecalho(cels)
        y_min = -1
        if novo:
            y_min = novo.pop("_y")
            outras += [t for t in novo.pop("_outras") if t not in outras]
            if itens and colunas and not all(k in novo and na_coluna({"x0": novo[k][0], "x1": novo[k][1]}, colunas[k])
                                             for k in ("item", "desc", "qtd")):
                duvidas.append((pag, "outra tabela com colunas diferentes"))
            colunas = novo
        if not colunas:
            continue
        # A coluna do número às vezes vem sem as próprias bordas e emenda na descrição: a borda conhecida separa as duas.
        borda = colunas["item"][1]
        if any(c["x0"] < colunas["item"][0] - 4 and abs(c["x1"] - colunas["desc"][1]) <= 4 for c in cels):
            alto = max(w[3] for w in ws)
            cels = celulas(ws, tracos[0], [*tracos[1], (borda, 0, alto)])
        por = {k: sorted((c for c in cels if na_coluna(c, f) and c["y0"] >= y_min - FOLGA), key=lambda c: c["y0"])
               for k, f in colunas.items()}
        if not por["desc"] and not por["item"]:
            if itens:
                aberto = None
            continue
        # Uma linha por célula de descrição; número e quantidade só criam linha onde não há descrição.
        linhas_tab = sorted({(c["y0"], c["y1"]) for c in por["desc"]})
        for c in por["item"] + por["qtd"]:
            if not any(min(c["y1"], b) - max(c["y0"], a) > FOLGA for a, b in linhas_tab):
                linhas_tab.append((c["y0"], c["y1"]))
        linhas_tab.sort()
        for n, (y0, y1) in enumerate(linhas_tab):
            campo = {k: " ".join(c["t"] for c in por[k] if y0 - FOLGA <= c["meio"] <= y1 + FOLGA) for k in por if k != "lote"}
            if not re.fullmatch(r"[\d.]+", campo["item"]):  # coluna do número sem bordas próprias: vale o que está na altura da linha
                a, b = colunas["item"]
                campo["item"] = " ".join(w[4] for w in sorted(ws, key=lambda w: (w[1], w[0]))
                                         if a - FOLGA <= (w[0] + w[2]) / 2 <= b + FOLGA and y0 <= (w[1] + w[3]) / 2 <= y1)
            num = campo["item"].strip(" .")
            completa = num and campo["desc"] and numero(campo["qtd"]) is not None
            if n == 0 and aberto is not None and ((cortado and (y0 < 0 or not aberto["item"])) or not completa):
                # Continuação da linha anterior: cada campo recebe o pedaço que faltava.
                for k, t in campo.items():
                    aberto[k] = (aberto.get(k, "") + " " + t).strip()
                continue
            if not re.fullmatch(r"\d{1,4}(?:\.\d{1,3})*", num) and not (campo["desc"] and numero(campo["qtd"]) is not None):
                # Só descrição: no fim da página é um item que continua na outra; título de grupo e total saem; o resto
                # vira dúvida, para nada sumir calado.
                ultima = n == len(linhas_tab) - 1
                if not campo["desc"] and not any(numero(campo.get(k, "")) is not None for k in ("qtd", "unit", "total")):
                    continue
                if TITULO.match(campo["desc"]) or (not campo["desc"] and "total" in " ".join(campo.values()).lower()):
                    continue
                if not (ultima and campo["desc"]):
                    duvidas.append((pag, f"linha fora da numeração: {(campo['desc'] or ' '.join(campo.values())).strip()[:60]}"))
                    continue
            itens.append({**campo, "item": num, "pagina": pag})
        aberto = itens[-1] if itens and linhas_tab else None
        cortado = bool(linhas_tab) and (linhas_tab[-1][1] >= 9999 or (itens and itens[-1]["pagina"] == pag and not itens[-1]["item"]))
        paginas_lidas.append(pag)
    return {"itens": itens, "colunas": colunas, "duvidas": duvidas, "paginas": paginas_lidas, "texto": texto,
            "outras": outras}


def montar(lido: dict) -> tuple[dict, list[tuple]]:
    duvidas = list(lido["duvidas"])
    # Rodapé e cabeçalho que se repetem nas páginas não podem estar dentro de uma descrição.
    filas = Counter()
    for ws in lido["texto"].values():
        linhas_pag: dict[int, list] = {}
        for w in ws:
            linhas_pag.setdefault(round(w[1] / 3), []).append(w)
        filas.update({" ".join(w[4] for w in sorted(f)) for f in linhas_pag.values()})
    repetidas = [t for t, n in filas.items() if n >= 3 and len(t) >= 25]
    dentro = " ".join(i["desc"] for i in lido["itens"])
    repetidas = [t for t in repetidas if dentro.count(t) < 3]  # texto comum às próprias descrições não é rodapé
    itens = []
    for bruto in lido["itens"]:
        num = bruto["item"]
        item = {
            "item": int(num) if num.isdigit() else num, "lote": None, "descricao": bruto["desc"], "unidade": bruto.get("un") or None,
            "quantidade": numero(bruto["qtd"]), "preco_unitario": numero(bruto.get("unit", "")), "total": numero(bruto.get("total", "")),
            "pagina": bruto["pagina"]}
        q = item["quantidade"]
        if isinstance(q, float) and q.is_integer():
            item["quantidade"] = int(q)
        itens.append(item)
        p = bruto["pagina"]
        if not num:
            duvidas.append((p, "linha sem número de item"))
        if q is None:
            duvidas.append((p, f"item {num}: quantidade não lida"))
        if len(item["descricao"]) < 5:
            duvidas.append((p, f"item {num}: descrição vazia ou curta"))
        if "total" not in lido["colunas"] and q is not None and item["preco_unitario"] is not None:
            item["total"] = round(q * item["preco_unitario"], 2)  # o termo não traz a coluna: é conta, não leitura
        if item["preco_unitario"] is None or item["total"] is None:
            duvidas.append((p, f"item {num}: preço não lido"))
        if not item["unidade"]:
            duvidas.append((p, f"item {num}: unidade não lida"))
        if any(t in item["descricao"] for t in repetidas) or re.search(r"\bP[áa]gina \d+ de \d+\b", item["descricao"]):
            duvidas.append((p, f"item {num}: rodapé ou cabeçalho dentro da descrição"))
    tudo = " ".join(w[4] for ws in lido["texto"].values() for w in ws)
    soma = round(sum(i["total"] or 0 for i in itens), 2)
    impressos = {round(float(v.replace(".", "").replace(",", ".")), 2) for v in DINHEIRO.findall(tudo)}
    # O total é o valor impresso no documento mais perto da soma (o do órgão pode vir arredondado) e não é o de um item.
    perto = min(impressos - {i["total"] for i in itens}, key=lambda v: abs(v - soma), default=None)
    total = perto if itens and perto is not None and abs(perto - soma) <= FOLGA_TOTAL(soma) else None
    dados = {"versao": 1, "titulo": None, "fonte": None, "sigiloso": False, "sem_tabela": not itens, "observacao": None,
             "total_tr": total, "itens": itens, "condicoes": []}
    if not itens:
        return dados, [(0, "nenhuma tabela com linhas desenhadas e colunas de item, descrição e quantidade")]
    if total is None:
        duvidas.append((itens[-1]["pagina"], "a soma lida não aparece impressa: confira o total do termo"))
    if SIGILO.search(tudo) and any(i["preco_unitario"] is None for i in itens):
        duvidas.append((0, "o documento fala em orçamento sigiloso"))
    if lido["colunas"] and "lote" in lido["colunas"] or re.search(r"\b(?:lote|grupo)\s+(?:0?2|II)\b", tudo, re.IGNORECASE):
        duvidas.append((0, "o documento tem lote ou grupo: preencha o campo lote"))
    conf = CONFERIR(dados)
    for aviso in conf["avisos"]:
        duvidas.append((0, aviso))
    return dados, duvidas


def resumir(duvidas: list[tuple]) -> list[dict]:
    """Junta a mesma dúvida de vários itens numa linha só."""
    grupos: dict[str, dict] = {}
    for pagina, motivo in duvidas:
        m = re.match(r"item (\S+): (.+)", motivo)
        g = grupos.setdefault(m[2] if m else motivo, {"motivo": m[2] if m else motivo, "itens": [], "paginas": []})
        if m and m[1] not in g["itens"]:
            g["itens"].append(m[1])
        if pagina and pagina not in g["paginas"]:
            g["paginas"].append(pagina)
    for g in grupos.values():
        if len(g["itens"]) > 15:
            g["itens"] = [f"{len(g['itens'])} itens, do {g['itens'][0]} ao {g['itens'][-1]}"]
    return list(grupos.values())


def texto_corrido(texto: dict[int, list[tuple]], depois_de: int) -> str:
    """Páginas do termo a partir do fim da tabela, sem cabeçalho nem rodapé, com a página marcada."""
    saida = []
    for pag, ws in texto.items():
        if pag < depois_de:
            continue
        filas: list[list] = []
        for w in ws:
            if filas and abs(w[1] - filas[-1][-1][1]) <= 2 and w[0] >= filas[-1][-1][0]:
                filas[-1].append(w)
            else:
                filas.append([w])
        saida.append(f"--- Página {pag} ---\n" + "\n".join(" ".join(w[4] for w in f) for f in filas))
    return "\n".join(saida) + "\n"


def completar(dados: dict, ajustes: dict) -> dict:
    """Aplica só o que a leitura não trouxe. `itens`: campos por número de item; `lotes`: `{"de", "ate", "lote"}`."""
    for chave in ("titulo", "fonte", "sigiloso", "observacao", "total_tr", "condicoes", "conferencia"):
        if chave in ajustes:
            dados[chave] = ajustes[chave]
    por_numero = {str(i["item"]): i for i in dados["itens"]}
    for mudanca in ajustes.get("itens") or []:
        alvo = por_numero.get(str(mudanca.get("item")))
        if alvo is None:
            dados["itens"].append({"lote": None, "unidade": None, "quantidade": None, "preco_unitario": None, "total": None,
                                   "pagina": None, **mudanca})
        else:
            alvo.update(mudanca)
    for faixa in ajustes.get("lotes") or []:
        for i in dados["itens"]:
            if isinstance(i["item"], int) and faixa["de"] <= i["item"] <= faixa["ate"]:
                i["lote"] = faixa["lote"]
    dados["itens"].sort(key=lambda i: (not isinstance(i["item"], int), i["item"] if isinstance(i["item"], int) else 0))
    dados["sem_tabela"] = not dados["itens"]
    return dados


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--inicio", type=int, default=1)
    ap.add_argument("--fim", type=int)
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--texto", type=Path)
    ap.add_argument("--completar", type=Path)
    args = ap.parse_args(argv)
    if args.completar:
        dados = completar(json.loads(args.saida.read_text(encoding="utf-8")), json.loads(args.completar.read_text(encoding="utf-8")))
        args.saida.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        conf = CONFERIR(dados, PLANILHAS_DO_ORGAO(args.saida))
        print(json.dumps({"ok": conf["ok"], "itens": conf["itens"], "soma": conf["soma_calculada"], "total_tr": conf["total_tr"],
                          "avisos": conf["avisos"][:20], "planilhas_do_orgao": conf["planilhas_do_orgao"]}, ensure_ascii=False, indent=1))
        return 0 if conf["ok"] else 1
    if not args.pdf:
        ap.error("informe --pdf ou --completar")
    paginas = int(re.search(r"Pages:\s+(\d+)", rodar("pdfinfo", str(args.pdf)))[1])
    lido = ler(args.pdf, args.inicio, min(args.fim or paginas, paginas))
    dados, duvidas = montar(lido)
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if args.texto:
        args.texto.parent.mkdir(parents=True, exist_ok=True)
        args.texto.write_text(texto_corrido(lido["texto"], lido["paginas"][-1] if lido["paginas"] else args.inicio), encoding="utf-8")
    curto = len(dados["itens"]) <= POUCOS or all(i["preco_unitario"] is None for i in dados["itens"])
    print(json.dumps({"conferido": not duvidas, "itens": len(dados["itens"]), "total_tr": dados["total_tr"],
                      "planilhas_do_orgao": PLANILHAS_DO_ORGAO(args.saida)[:4] if curto else [],
                      "paginas_da_tabela": lido["paginas"], "colunas_nao_usadas": lido["outras"], "duvidas": resumir(duvidas)[:25]},
                     ensure_ascii=False, indent=1))
    return 1 if duvidas else 0


if __name__ == "__main__":
    sys.exit(main())
