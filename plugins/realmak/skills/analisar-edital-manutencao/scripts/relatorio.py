"""Relatório da análise de manutenção: 24 seções em HTML (impressão e leitura) e o mesmo conteúdo em Markdown.

O HTML não tem script. Os dados vêm de `dados-analise.json` (D) e, depois da precificação, de
`planilha-modelo.json` (`preco`). Todo bloco novo é opcional: sem ele, a seção diz o que falta em uma frase.
Contrato dos campos: references/painel-relatorio-v3.md.
"""

import html
import json
import re
from html.parser import HTMLParser

import visao_carga as vc

MARCADOR_RE = re.compile(r"\{([a-zA-ZÀ-ÿ_][a-zA-ZÀ-ÿ0-9_.-]{0,40})\}")
DADOS_SCRIPT_RE = re.compile(r"\bconst\s+DADOS\s*=\s*")


def esc(s):
    s = html.escape(str(s if s is not None else ""))
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"==(.+?)==", r"<mark>\1</mark>", s)
    return s


def md_inline(s):
    return (
        re.sub(r"==(.+?)==", r"**\1**", str(s if s is not None else ""))
        .replace("|", "/")
        .replace("\n", " ")
    )


def fmt_num(x, casas=1):
    if isinstance(x, (int, float)):
        t = f"{x:,.{casas}f}"
        return t.replace(",", "X").replace(".", ",").replace("X", ".")
    return "" if x is None else str(x)


def br_money(x):
    return "R$ " + fmt_num(x, 2)


# ---------------------------------------------------------------- texto para quem decide
_COD = r"[RPD]-\d{1,3}"
_SEP = r"(?:\s*,\s*|\s+e\s+|\s+a\s+|\s+até\s+)"


def limpa(t):
    """Tira códigos internos (R-01, P-02, hab-003) e marcas (P), (C), (D), (R) do texto."""
    t = "" if t is None else str(t)
    t = re.sub(rf"\s*\((?:ver\s+)?{_COD}(?:{_SEP}{_COD})*\)", "", t)
    t = re.sub(rf"\b{_COD}(?:{_SEP}{_COD})*", "", t)
    t = re.sub(r"\bhab-\d+\b", "", t)
    t = re.sub(r"\s*\(([PCDR])\)", "", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r"\s+([,.;:)])", r"\1", t)
    t = re.sub(r"\(\s+", "(", t)
    return t.strip(" ,;")


def reais(v, casas=0):
    if not isinstance(v, (int, float)):
        return "sem valor"
    return ("−" if round(v, casas) < 0 else "") + "R$ " + fmt_num(abs(v), casas)


def pct(v, casas=1):
    if not isinstance(v, (int, float)):
        return "sem valor"
    return ("−" if round(v * 100, casas) < 0 else "") + fmt_num(abs(v) * 100, casas) + "%"


def _classe_situacao(t):
    s = str(t or "").strip().lower()
    if s.startswith("✓"):
        return "ok"
    if s.startswith("!"):
        return "al"
    if s.startswith("✕"):
        return "ru"
    if re.search(r"não cabe|nao cabe|diverge|prejuízo|falta|sem saída|alto|acima do teto|perde|não atende", s):
        return "ru"
    if re.search(r"justo|depende|condi|só um fala|nenhum fala|parcial|médio|abaixo|aperta|confer", s):
        return "al"
    if re.search(r"cabe|igual|temos|atinge|dentro|fecha|baixo|ganha|atende|ok\b|conferid|rastre", s):
        return "ok"
    return "nt"


def _sem_marca(t):
    return re.sub(r"^[✓!✕]\s*", "", str(t or ""))


class Raw:
    """Célula com HTML pronto e o texto equivalente para o Markdown."""

    def __init__(self, html_, md_):
        self.html, self.md = html_, md_


def chip(t, classe=None):
    texto = limpa(_sem_marca(t))
    return Raw(f'<span class="st {classe or _classe_situacao(t)}">{esc(texto)}</span>', texto)


TIPO_ORIGEM = {"D": ("edital", "d"), "P": ("estimativa", "e"), "C": ("cálculo", "b"), "R": ("referência", "b")}


def origem(t):
    m = re.match(r"\s*\(([PCDR])\)\s*(.*)", str(t or ""))
    if m:
        nome, cls = TIPO_ORIGEM[m.group(1)]
        return Raw(f'<span class="or {cls}">{nome}</span>', nome)
    texto = limpa(t)
    return Raw(f'<span class="or b">{esc(texto)}</span>', texto) if texto else ""


def _cel_html(c):
    return c.html if isinstance(c, Raw) else esc(limpa(c) if isinstance(c, str) else c)


def _cel_md(c):
    return c.md if isinstance(c, Raw) else md_inline(limpa(c) if isinstance(c, str) else ("" if c is None else c))


class Secao:
    def __init__(self, titulo):
        self.titulo = titulo
        self.blocos = []

    def add(self, *b):
        if b[0] == "table" and len(b) == 3:
            b = (*b, {})
        self.blocos.append(b)
        return self

    def vazio(self, frase):
        return self.add("nota", frase)


def tabela_html(cab, linhas, opt):
    """Tabela que vira lista de blocos no celular (cada célula leva o nome da coluna em data-r)."""
    num = set(opt.get("num", ()))
    t = [f'<div class="tw"><table class="rt {opt.get("cls", "")}">']
    larg = opt.get("larguras")
    if larg:
        t.append("<colgroup>" + "".join(f'<col style="width:{w}%">' for w in larg) + "</colgroup>")
    t.append("<thead><tr>" + "".join(f'<th scope="col"{" class=n" if i in num else ""}>{esc(h)}</th>' for i, h in enumerate(cab)) + "</tr></thead>")
    vinculos = {i for i, ln in enumerate(linhas[:-1]) if isinstance(ln, str)}
    if len(linhas) > 1 and opt.get("total"):
        vinculos.add(len(linhas) - 2)
    for n, ln in enumerate(linhas):
        if n - 1 not in vinculos:
            t.append('<tbody class="linhas-juntas">' if n in vinculos else "<tbody>")
        if isinstance(ln, str):
            t.append(f'<tr class="grupo"><th colspan="{len(cab)}" scope="colgroup">{esc(limpa(ln))}</th></tr>')
        else:
            cls = ' class="total"' if opt.get("total") and n == len(linhas) - 1 else ""
            tds = []
            for i, c in enumerate(ln):
                ro = esc(cab[i]) if i < len(cab) else ""
                vazio = c is None or c == ""
                kls = " ".join(x for x in (("n" if i in num else ""), ("vz" if vazio else "")) if x)
                attrs = f' data-r="{ro}"' + (f' class="{kls}"' if kls else "")
                if i == 0 and opt.get("cabeca", True):
                    tds.append(f'<th scope="row"{attrs}>{_cel_html(c)}</th>')
                else:
                    tds.append(f"<td{attrs}>{_cel_html(c)}</td>")
            t.append(f"<tr{cls}>" + "".join(tds) + "</tr>")
        if n not in vinculos:
            t.append("</tbody>")
    if opt.get("rodape"):
        t.append(f'<tfoot><tr class="total"><td colspan="{len(cab)}">{esc(limpa(opt["rodape"]))}</td></tr></tfoot>')
    t.append("</table></div>")
    return "".join(t)


def render_secao_html(s, n):
    out = [f'<section id="s{n}" class="sec"><h2><span>{n}</span>{esc(s.titulo)}</h2>']
    for b in s.blocos:
        k = b[0]
        if k == "nota":
            out.append(f'<p class="nota">{esc(limpa(b[1]))}</p>')
        elif k == "p":
            out.append(f"<p>{esc(limpa(b[1]))}</p>")
        elif k == "h3":
            out.append(f"<h3>{esc(b[1])}</h3>")
        elif k == "dl":
            out.append('<dl class="lr">' + "".join(f"<div><dt>{esc(limpa(a))}</dt><dd>{esc(limpa(t))}</dd></div>" for a, t in b[1]) + "</dl>")
        elif k == "ol":
            out.append('<ol class="lista">' + "".join(f"<li>{esc(limpa(t))}{f'<small>{esc(limpa(r))}</small>' if r else ''}</li>" for t, r in b[1]) + "</ol>")
        elif k == "ul":
            out.append('<ul class="lista">' + "".join(f"<li>{esc(limpa(t))}</li>" for t in b[1]) + "</ul>")
        elif k == "cards":
            out.append('<div class="cards">' + "".join(
                f'<div class="card"><span>{esc(r)}</span><b>{esc(v)}</b><small>{esc(limpa(nt))}</small></div>' for r, v, nt in b[1]) + "</div>")
        elif k == "bars":
            mx = max([abs(v) for _, v, _, _ in b[1] if isinstance(v, (int, float))] or [1]) or 1
            out.append('<ul class="hz">' + "".join(
                f'<li><span>{esc(r)}</span><i><u class="{c}" style="width:{abs(v) / mx * 100:.1f}%"></u></i><b>{esc(tx)}</b></li>'
                for r, v, c, tx in b[1]) + "</ul>")
        elif k == "stack":
            total, partes = b[1], b[2]
            out.append('<div class="empilha" role="img" aria-label="' + esc("; ".join(f"{r}: {tx}" for r, v, c, tx in partes)) + '">'
                       + "".join(f'<i class="{c}" style="width:{max(v, 0) / total * 100:.2f}%"></i>' for r, v, c, tx in partes if v > 0) + "</div>"
                       '<ul class="leg">' + "".join(f'<li><i class="{c}"></i>{esc(r)} <b>{esc(tx)}</b></li>' for r, v, c, tx in partes) + "</ul>")
        elif k == "duo":
            out.append('<div class="duo">' + "".join(
                f"<div><b>{esc(t)}</b><ul>" + "".join(f"<li>{esc(limpa(i))}</li>" for i in itens) + "</ul></div>" for t, itens in b[1]) + "</div>")
        elif k == "table":
            out.append(tabela_html(b[1], b[2], b[3]))
        elif k == "raw":
            out.append(b[1])
    out.append("</section>")
    return "".join(out)


def render_secao_md(s, n):
    out = [f"## {n}. {s.titulo}", ""]
    for b in s.blocos:
        k = b[0]
        if k in ("nota", "p"):
            out += [md_inline(limpa(b[1])), ""]
        elif k == "h3":
            out += [f"### {b[1]}", ""]
        elif k == "dl":
            out += [f"- **{limpa(a)}:** {md_inline(limpa(t))}" for a, t in b[1]] + [""]
        elif k == "ol":
            out += [f"{i}. {md_inline(limpa(t))}" + (f" ({md_inline(limpa(r))})" if r else "") for i, (t, r) in enumerate(b[1], 1)] + [""]
        elif k == "ul":
            out += [f"- {md_inline(limpa(t))}" for t in b[1]] + [""]
        elif k == "cards":
            out += ["| Indicador | Valor | Nota |", "| --- | --- | --- |"] + [f"| {r} | {v} | {md_inline(limpa(nt))} |" for r, v, nt in b[1]] + [""]
        elif k == "bars":
            out += ["| Item | Valor |", "| --- | --- |"] + [f"| {r} | {tx} |" for r, v, c, tx in b[1]] + [""]
        elif k == "stack":
            out += ["| Parte | Horas |", "| --- | --- |"] + [f"| {r} | {tx} |" for r, v, c, tx in b[2]] + [""]
        elif k == "duo":
            for t, itens in b[1]:
                out += [f"**{t}**"] + [f"- {md_inline(limpa(i))}" for i in itens] + [""]
        elif k == "table":
            cab, linhas, opt = b[1], b[2], b[3]
            out.append("| " + " | ".join(cab) + " |")
            out.append("| " + " | ".join("---" for _ in cab) + " |")
            for ln in linhas:
                if isinstance(ln, str):
                    out.append("| **" + md_inline(limpa(ln)) + "** |" + " |" * (len(cab) - 1))
                else:
                    out.append("| " + " | ".join(str(_cel_md(c)) for c in ln) + " |")
            out.append("")
            if opt.get("rodape"):
                out += [md_inline(limpa(opt["rodape"])), ""]
    return out




CSS = """
:root{--pr:#71639E;--pd:#514279;--ti:#F1EFF5;--fu:#F8F9FA;--bo:#DEE2E6;--tx:#212529;--t2:#495057;--t3:#5F6870;--p5:#E1E5EA;
--okf:#F1F8F4;--okb:#CDE6D8;--ok:#1E6B45;--okp:#2F9E6A;--alf:#FEF7E8;--alb:#F3DDAE;--al:#7D5200;--alp:#C08008;--ruf:#FDF0F1;--rub:#F3C9CE;--ru:#A92638;--rup:#D63A4E;--ntf:#F5F6F8;--nt:#4A5560;--p2:#3F7FCB;--p3:#1F8A7B;--p4:#C2701F}
*{box-sizing:border-box}
html{background:var(--fu)}
body{margin:0;color:var(--tx);font:15px/1.5 Roboto,"Segoe UI",system-ui,-apple-system,Arial,sans-serif;overflow-wrap:break-word}
.pagina{max-width:1080px;margin:0 auto;padding:28px 32px 48px;background:#fff;min-height:100vh}
a{color:var(--pd)}
.topo{border-bottom:1px solid var(--bo);padding-bottom:18px}
.id{margin:0 0 6px;color:var(--t3);font-size:13.5px}
.topo h1{margin:0 0 10px;font-size:26px;line-height:1.25;color:var(--pd)}
.lead{margin:0 0 10px;max-width:78ch;font-size:16px}
.aviso{margin:8px 0 0;color:var(--t3);font-size:13px}
.selos{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 0}
.selo{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--alb);border-radius:4px;background:var(--alf);color:var(--al);padding:2px 10px;font-size:13px;font-weight:500}
.selo:before,.st:before{content:"";flex:none;width:7px;height:7px;border-radius:50%;background:var(--alp)}
.selo.ok{background:var(--okf);border-color:var(--okb);color:var(--ok)}.selo.ok:before,.st.ok:before{background:var(--okp)}
.selo.ru{background:var(--ruf);border-color:var(--rub);color:var(--ru)}.selo.ru:before,.st.ru:before{background:var(--rup)}
.st.nt:before{background:#8A94A0}
nav.indice{margin:18px 0 6px}
nav.indice h2{margin:0 0 6px;font-size:14px;color:var(--t3);text-transform:uppercase;letter-spacing:.4px}
nav.indice ol{columns:3;column-gap:32px;margin:0;padding:12px 0 12px 26px;border-top:1px solid var(--bo);border-bottom:1px solid var(--bo);font-size:14.5px}
nav.indice li{padding:2px 0;break-inside:avoid}
section.sec{margin-top:30px}
section.sec h2{display:flex;gap:10px;align-items:baseline;margin:0 0 12px;padding-bottom:6px;border-bottom:2px solid var(--pd);font-size:19px;color:var(--pd);break-after:avoid}
section.sec h2 span{flex:none;display:inline-block;min-width:28px;color:var(--pr);font-weight:400}
h3{margin:18px 0 6px;font-size:15.5px;color:var(--pd);break-after:avoid}
p{margin:6px 0}p.nota{color:var(--t2)}
mark{background:#fff3a3;padding:0 1px}
small{display:block;color:var(--t3);font-size:13px}
.lr{margin:0}.lr div{display:grid;grid-template-columns:190px minmax(0,1fr);gap:20px;border-top:1px solid var(--bo);padding:9px 0}.lr dt{font-weight:700}.lr dd{margin:0;max-width:80ch}
ol.lista,ul.lista{margin:0;padding-left:22px;max-width:84ch}ol.lista li,ul.lista li{margin:8px 0}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:8px 0 14px}
.card{border:1px solid var(--bo);border-radius:6px;padding:10px 12px;background:var(--fu);break-inside:avoid}
.card span{display:block;color:var(--t2);font-size:13px}.card b{display:block;font-size:22px;color:var(--tx);margin:2px 0}.card small{font-size:12.5px}
.hz{list-style:none;margin:8px 0 14px;padding:0}.hz li{display:grid;grid-template-columns:minmax(150px,230px) minmax(0,1fr) 110px;gap:12px;align-items:center;padding:5px 0;break-inside:avoid}
.hz i{display:block;height:14px;background:var(--ntf);border-radius:2px;overflow:hidden}.hz u{display:block;height:100%;text-decoration:none}.hz b{text-align:right;font-variant-numeric:tabular-nums}
.p1{background:var(--pr)}.p2{background:var(--p2)}.p3{background:var(--p3)}.p4{background:var(--p4)}.p5{background:#C9CED4}.pr{background:var(--rup)}.po{background:var(--okp)}
.empilha{display:flex;height:22px;border-radius:4px;overflow:hidden;background:var(--ntf);margin:8px 0}.empilha i{display:block;height:100%}
.leg{list-style:none;margin:4px 0 12px;padding:0;display:flex;flex-wrap:wrap;gap:6px 18px;font-size:14px}.leg i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px}
.cx{display:inline-block;width:90px;height:8px;background:var(--ntf);vertical-align:middle;margin-right:8px;border-radius:2px;overflow:hidden}.cx i{display:block;height:100%}
.duo{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:20px}.duo ul{margin:6px 0 0;padding-left:20px}
.tw{max-width:100%;margin:6px 0 12px}
table.rt{width:100%;border-collapse:collapse;font-size:14px}
table.rt th,table.rt td{padding:8px 12px 8px 0;border-bottom:1px solid var(--bo);vertical-align:top;text-align:left}
table.rt thead th{border-bottom:2px solid #ADB5BD;font-size:13px;color:var(--t2);vertical-align:bottom}
table.rt tbody th[scope=row]{font-weight:700}
table.rt th.n,table.rt td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
table.rt tr.grupo th{padding-top:18px;color:var(--pd);font-size:15px;border-bottom:1px solid var(--pr)}
table.rt tr.total td,table.rt tr.total th{font-weight:700;background:var(--ti)}
.st{display:inline-flex;align-items:center;gap:6px;font-weight:500}.st.ok{color:var(--ok)}.st.al{color:var(--al)}.st.ru{color:var(--ru)}.st.nt{color:var(--nt)}
.or{display:inline-block;border:1px solid var(--bo);border-radius:4px;padding:0 7px;font-size:12.5px;background:#fff}.or.d{border-color:var(--okb);color:var(--ok)}.or.e{border-color:var(--alb);color:var(--al)}.or.b{border-color:var(--pr);color:var(--pd)}
@media(max-width:860px){
 .pagina{padding:18px 16px 40px}.topo h1{font-size:22px}
 nav.indice ol{columns:1}nav.indice a{display:inline-block;min-height:32px;padding:4px 0}
 .lr div{grid-template-columns:1fr;gap:2px}
 .hz li{grid-template-columns:1fr auto;gap:2px 12px}.hz i{grid-column:1/3;grid-row:2;height:10px}
 table.rt,table.rt tbody,table.rt tfoot,table.rt tr,table.rt th,table.rt td{display:block;width:auto!important}
 table.rt colgroup{display:none}
 table.rt thead{position:absolute;left:-9999px}
 table.rt tr{padding:10px 0;border-bottom:1px solid var(--bo)}
 table.rt th,table.rt td{border:0;padding:0 0 6px;text-align:left!important;white-space:normal!important}
 table.rt td:before,table.rt th[scope=row]:before{content:attr(data-r);display:block;color:var(--t3);font-size:12px;text-transform:none}
 table.rt th[scope=row]{font-size:15px}
 table.rt td.vz{display:none}
 table.rt tr.grupo{padding:14px 0 4px}table.rt tr.grupo th:before{content:none}
}
@page{size:A4;margin:14mm 12mm 16mm}
@media print{
 html{background:#fff}.pagina{max-width:none;padding:0;min-height:0}
 body{font-size:10.5pt}
 section.sec{break-inside:auto}section.sec h2,h3,thead{break-after:avoid}
 tr,.linhas-juntas,.card,.hz li,.lr div{break-inside:avoid}thead{display:table-header-group}
 nav.indice{break-after:page}
 .selo,.st:before,.selo:before,.hz u,.empilha i,.leg i,mark,tr.total td,tr.total th,.card{-webkit-print-color-adjust:exact;print-color-adjust:exact}
 a{color:inherit;text-decoration:none}
}
"""

HTML = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{TITULO}}</title>
<style>{{CSS}}</style>
</head>
<body><main class="pagina">
{{CORPO}}
</main></body></html>
"""

class _TextoVisivel(HTMLParser):
    """Coleta texto fora de <style> e <script> e o conteúdo bruto de <script> para checar const DADOS."""

    def __init__(self):
        super().__init__()
        self._ignorar = []
        self.partes = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t in ("style", "script"):
            self._ignorar.append(t)

    def handle_endtag(self, tag):
        t = tag.lower()
        if self._ignorar and self._ignorar[-1] == t:
            self._ignorar.pop()

    def handle_data(self, data):
        if not self._ignorar:
            self.partes.append(data)
        elif self._ignorar[-1] == "script":
            self.scripts.append(data)


def encontrar_marcadores_texto(texto):
    return sorted({m.group(0) for m in MARCADOR_RE.finditer(str(texto or ""))})


def encontrar_marcadores_html(html_texto):
    achados = set()
    parser = _TextoVisivel()
    parser.feed(html_texto)
    parser.close()
    achados.update(encontrar_marcadores_texto("".join(parser.partes)))
    decoder = json.JSONDecoder()
    script_texto = "\n".join(parser.scripts)
    for m in DADOS_SCRIPT_RE.finditer(script_texto):
        try:
            dados, _ = decoder.raw_decode(script_texto, m.end())
        except json.JSONDecodeError:
            continue

        def _percorrer(valor):
            if isinstance(valor, dict):
                for v in valor.values():
                    _percorrer(v)
            elif isinstance(valor, list):
                for v in valor:
                    _percorrer(v)
            elif isinstance(valor, str):
                achados.update(encontrar_marcadores_texto(valor))

        _percorrer(dados)
    return sorted(achados)


def _campos_calculados(calc):
    n = calc["num"]
    return {
        "req": fmt_num(n["req"]),
        "disp": fmt_num(n["disp"]),
        "cob": fmt_num(n["cob"] * 100) + "%",
        "folga": fmt_num(n["folga"]),
        "nb_ok": str(calc["nb_ok"]),
        "gr_ok": str(calc["gr_ok"]),
        "n_nobreaks": str(calc["nNb"]),
        "n_geradores": str(calc["nGr"]),
        "lim_nobreak": str(calc["limites"].get("nobreak", "não informado")),
        "lim_gerador": str(calc["limites"].get("gerador", "não informado")),
    }


def _fmt_campos(texto, calc):
    campos = _campos_calculados(calc)
    return MARCADOR_RE.sub(
        lambda m: campos[m.group(1)] if m.group(1) in campos else m.group(0),
        str(texto),
    )


def formatar_estrutura(valor, calc):
    if isinstance(valor, str):
        return _fmt_campos(valor, calc)
    if isinstance(valor, list):
        return [formatar_estrutura(v, calc) for v in valor]
    if isinstance(valor, tuple):
        return tuple(formatar_estrutura(v, calc) for v in valor)
    if isinstance(valor, dict):
        return {k: formatar_estrutura(v, calc) for k, v in valor.items()}
    return valor




# ---------------------------------------------------------------- seções
def _v(preco, chave):
    valores = (preco or {}).get("valores") or {}
    x = valores.get(chave)
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


SEM_PRECO = "Ainda sem preço: a precificação não rodou. Esta seção aparece depois dela."


def _grupos(linhas, chave):
    out = {}
    for ln in linhas:
        out.setdefault(ln[chave], []).append(ln)
    return out


def decisao_do_preco(preco):
    lance, teto, lucro, margem, minimo = (_v(preco, k) for k in ("lance", "teto", "lucro", "margem", "marg.min"))
    if lance is None or lucro is None:
        return None, None
    if teto and lance > teto + 0.005:
        return "O lance passa do teto do edital", "ru"
    if lucro < 0:
        return "Não disputar neste preço", "ru"
    if minimo is not None and margem is not None and margem < minimo:
        return "Abaixo da margem mínima", "al"
    return "Dá para disputar neste preço", "ok"


def frase_do_preco(preco):
    lance, lucro, margem = _v(preco, "lance"), _v(preco, "lucro"), _v(preco, "margem")
    if lance is None or lucro is None:
        return ""
    t = f"No lance de {reais(lance)}, o contrato {'perde' if lucro < 0 else 'ganha'} {reais(abs(lucro))} por mês"
    if margem is not None:
        t += f", margem de {pct(margem)}"
    t += "."
    piso, teto = _v(preco, "piso"), _v(preco, "teto")
    if piso is not None and teto is not None:
        t += f" O menor lance com a margem mínima é {reais(piso)}; o teto do edital é {reais(teto)}."
    return t


def s_leitura(D):
    s = Secao("Leitura rápida")
    if D.get("justificativa"):
        s.add("p", D["justificativa"])
    s.add("dl", [(a, t) for a, t in D.get("leitura_rapida") or []])
    return s


def s_preco(D, calc, preco):
    s = Secao("Preço e margem")
    if not preco or _v(preco, "lance") is None:
        return s.vazio(SEM_PRECO)
    lance, teto, zero, piso = (_v(preco, k) for k in ("lance", "teto", "zero", "piso"))
    lucro, margem, minimo = _v(preco, "lucro"), _v(preco, "margem"), _v(preco, "marg.min")
    s.add("cards", [
        ("Resultado por mês", reais(lucro), "prejuízo neste lance" if (lucro or 0) < 0 else "sobra depois de custos e tributos"),
        ("Margem", pct(margem), f"mínimo do grupo: {pct(minimo, 0)}" if minimo is not None else ""),
        ("Menor lance com a margem mínima", reais(piso), f"teto do edital: {reais(teto)}" if teto is not None else ""),
        ("Lance testado", reais(lance), ""),
    ])
    barras = [(r, v, c, reais(v)) for r, v, c in (
        ("Teto do edital", teto, "p5"), ("Sem lucro nem prejuízo", zero, "p4"), ("Piso com a margem mínima", piso, "p1"),
        ("Lance testado", lance, "po" if (lucro or 0) >= 0 else "pr")) if v is not None]
    s.add("h3", "Três preços para comparar, por mês")
    s.add("bars", barras)
    if _v(preco, "verba.m") is not None and _v(preco, "lance.srv") is not None:
        s.add("nota", f"O lance do sistema do órgão soma os serviços ({reais(_v(preco, 'lance.srv'))}) e a verba de peças ({reais(_v(preco, 'verba.m'))} por mês); "
                      "a margem e o teto são do lance total.")
    formacao = preco.get("formacao") or []
    if formacao:
        s.add("h3", "Para onde vai o dinheiro, por mês")
        s.add("table", ["Parcela", "Por mês", "Do lance"], [
            [f.get("parcela"), reais(f.get("mensal"), 2), pct(f.get("parte"))] for f in formacao], {"num": [1, 2]})
    s.add("nota", "A margem é o que sobra de cada R$ 100 recebidos, depois de custos e tributos.")
    return s


def s_cenarios(D, calc, preco):
    s = Secao("Cenários")
    cen = (preco or {}).get("cenarios") or []
    if not cen:
        return s.vazio(SEM_PRECO)
    s.add("table", ["Cenário", "O que muda", "Lance por mês", "Margem", "Resultado por mês", "Situação"], [
        [c.get("nome"), c.get("muda"), reais(c.get("lance")), pct(c.get("margem")), reais(c.get("resultado")),
         chip(c.get("situacao")) if c.get("situacao") else ""] for c in cen], {"num": [2, 3, 4]})
    sens = preco.get("sensibilidade") or []
    if sens:
        base = _v(preco, "margem")
        s.add("h3", "O que mais mexe na margem")
        s.add("table", ["Se mudar só isto", "Margem fica em", "Piora ou melhora"], [
            [x.get("rotulo"), pct(x.get("margem")),
             ("+" if x.get("margem", 0) >= (base or 0) else "−") + fmt_num(abs((x.get("margem") or 0) - (base or 0)) * 100, 1) + " pontos"
             if base is not None and isinstance(x.get("margem"), (int, float)) else ""] for x in sens], {"num": [1, 2]})
    desc = preco.get("descontos") or []
    if desc:
        s.add("h3", "Até onde dá para descer")
        s.add("table", ["Desconto sobre o teto", "Lance por mês", "Margem", "Resultado por mês"], [
            [pct(d.get("desconto")), reais(d.get("lance")), pct(d.get("margem")), reais(d.get("lucro"))] for d in desc], {"num": [0, 1, 2, 3], "cabeca": False})
    return s


def s_caixa(D, calc, preco):
    s = Secao("Caixa")
    caixa = (preco or {}).get("caixa") or []
    if not caixa:
        return s.vazio(SEM_PRECO)
    minimo, mes, livre = _v(preco, "cx.min"), _v(preco, "cx.mes"), _v(preco, "caixa")
    if minimo is not None:
        t = f"No pior momento, o caixa fica em {reais(minimo)}" + (f", no mês {int(mes)}." if mes is not None else ".")
        if minimo < 0:
            t += f" É o dinheiro que a empresa precisa ter antes de receber{'' if not livre else f' (caixa livre informado: {reais(livre)})'}."
        s.add("p", t)
    mx = max((abs(r[4]) for r in caixa if isinstance(r[4], (int, float))), default=0) or 1

    def barra(v):
        w = abs(v) / mx * 100
        return Raw(f'<span class="cx"><i class="{"pr" if v < 0 else "po"}" style="width:{w:.0f}%"></i></span> {esc(reais(v))}', reais(v))
    s.add("table", ["Mês", "Entra", "Sai", "Saldo do mês", "Saldo acumulado"],
          [[("Antes do início" if r[0] == 0 else str(r[0])), reais(r[1]), reais(r[2]), reais(r[3]), barra(r[4])] for r in caixa],
          {"num": [1, 2, 3, 4], "cls": "caixa"})
    s.add("nota", "O órgão paga no prazo informado nas premissas. Caução devolvida pesa no caixa, não no preço.")
    return s


def s_horas(D, calc):
    s = Secao("Horas por mês")
    n, carga = calc["num"], calc["carga"]
    s.add("cards", [("Horas necessárias", fmt_num(n["req"]) + " h", ""), ("Horas da equipe", fmt_num(n["disp"]) + " h", ""),
                    ("Folga", fmt_num(n["folga"]) + " h", f"{fmt_num(n['cob'] * 100, 0)}% de cobertura")])
    total = max(n["req"], n["disp"]) or 1
    partes = [(r, carga[k][1], c, fmt_num(carga[k][1]) + " h") for r, k, c in (
        ("Rotina programada", "Programada", "p1"), ("Chamados e corretivas", "Não programada", "p2"), ("Gestão e relatórios", "Indireta", "p3"))
        if k in carga]
    if n["folga"] > 0:
        partes.append(("Folga", n["folga"], "p5", fmt_num(n["folga"]) + " h"))
    s.add("stack", total, partes)
    return s


def s_condicoes(D):
    s = Secao("Para dar certo, precisa ter")
    conds = D.get("condicoes") or []
    if not conds:
        return s.vazio("O edital não traz condição a cumprir além das do próprio contrato.")
    s.add("ol", [(c[0], c[1] if len(c) > 1 else "") for c in conds])
    s.add("nota", "Responsáveis e prazos de cada condição são sugestão.")
    return s


def s_riscos(D):
    s = Secao("O que pode dar errado")
    riscos = D.get("riscos") or []
    if not riscos:
        return s.vazio("Nenhum risco registrado nesta análise.")
    tem = any(len(r) > 4 for r in riscos)
    cab = ["Risco", "Por quê", "Como reduzir"] + (["Sinal de alerta", "Quem cuida", "Custo do controle"] if tem else [])
    linhas = []
    for r in riscos:
        base = [r[0], r[2], r[3]]
        if tem:
            base += [(r[i] if len(r) > i else "") for i in (4, 5, 6)]
        linhas.append(base)
    s.add("table", cab, linhas, {"cls": "riscos", "larguras": [15, 23, 18, 14, 12, 18] if tem else [24, 40, 36]})
    if tem:
        s.add("nota", "Sinal de alerta e responsável são sugestão.")
    return s


def s_prazos(D):
    s = Secao("Prazos depois da ordem de início")
    pr = D.get("prazos") or []
    if not pr:
        return s.vazio("O edital não traz prazo de execução além dos de atendimento.")
    s.add("table", ["Prazo", "O que acontece", "Onde está"], [list(p[:3]) for p in pr], {"larguras": [18, 60, 22]})
    return s


def s_quem_paga(D, preco):
    s = Secao("Quem paga o quê")
    pecas = D.get("pecas") or []
    if not pecas:
        return s.vazio("Nenhuma peça ou material ficou registrado.")
    verba = (D.get("verba_pecas") or {}).get("valor_anual") or _v(preco, "verba")
    lance = _v(preco, "lance")
    blocos = []
    for chave, titulo in (("Incluído no preço", "Na mensalidade" + (f", {reais(lance)}" if lance else "")),
                          ("Cobrado à parte", "Na verba de peças" + (f", {reais(verba)} por ano" if verba else "")),
                          ("Edital não diz", "O edital não diz")):
        itens = [p[0] for p in pecas if len(p) > 3 and p[3] == chave]
        if itens:
            blocos.append((titulo, itens))
    outros = [p[0] for p in pecas if len(p) > 3 and p[3] not in ("Incluído no preço", "Cobrado à parte", "Edital não diz")]
    if outros:
        blocos.append(("Outras formas de pagamento", outros))
    s.add("duo", blocos)
    return s


def s_dados_servico(D):
    s = Secao("Dados do serviço")
    linhas = []
    for x in D.get("dados_servico") or []:
        linhas.append(re.sub(r"^[A-Z]\.\s*", "", x) if isinstance(x, str) else list(x))
    if not linhas:
        return s.vazio("Sem dados do serviço registrados.")
    s.add("table", ["Assunto", "O que o edital diz", "Onde está"], linhas, {"larguras": [20, 58, 22]})
    return s


def s_deslocamento(D):
    s = Secao("Deslocamento e gasolina")
    via, des = D.get("viabilidade") or [], D.get("deslocamento") or {}
    if not via and not des:
        return s.vazio("Sem deslocamento calculado nesta análise.")
    if via:
        s.add("h3", "Conta básica de viabilidade, por local")
        s.add("table", ["Local", "Aparelhos", "Capacidade, TR", "Horas por mês", "Pessoas", "Km por mês", "Litros", "Gasolina", "Situação"], [
            [v.get("local"), fmt_num(v.get("aparelhos"), 0), fmt_num(v.get("capacidade_tr"), 0), fmt_num(v.get("horas_mes"), 0),
             fmt_num(v.get("pessoas"), 0), fmt_num(v.get("km_mes"), 0), fmt_num(v.get("litros"), 0),
             reais(v.get("gasolina")) if v.get("gasolina") is not None else "", chip(v["situacao"]) if v.get("situacao") else ""] for v in via],
              {"num": [1, 2, 3, 4, 5, 6, 7]})
    cidades = des.get("cidades") or []
    kml, gas, vel = des.get("km_litro") or 12, des.get("gasolina_litro"), des.get("velocidade_kmh")
    if cidades:
        s.add("h3", "Cada viagem a partir da base")
        linhas = []
        for c in cidades:
            km = (c.get("km_ida") or 0) * 2
            litros = km / kml
            linhas.append([c.get("nome"), fmt_num(km, 0), fmt_num(litros, 0), reais(litros * gas) if gas else "",
                           (fmt_num(km / vel, 1) + " h") if vel else ""])
        s.add("table", ["Destino", "Km ida e volta", "Litros", "Gasolina", "Estrada"], linhas, {"num": [1, 2, 3, 4]})
        partes = [f"Conta com {fmt_num(kml, 0)} km por litro"]
        if gas:
            partes.append(f"gasolina a {reais(gas, 2)} o litro")
        if vel:
            partes.append(f"média de {fmt_num(vel, 0)} km/h")
        s.add("nota", ", ".join(partes) + ". " + (des.get("nota") or ""))
    elif des.get("nota"):
        s.add("nota", des["nota"])
    return s


def s_equipamentos(D, calc):
    s = Secao("Equipamentos")
    inv = formatar_estrutura(calc.get("inventarios") or [], calc)
    familias, tipos = vc.aparelhos(calc)
    if not inv and not familias:
        return s.vazio("Sem inventário de equipamentos registrado.")
    f = lambda v, d=1: fmt_num(v, d) if isinstance(v, (int, float)) else ""  # noqa: E731
    if familias:
        s.add("h3", "Aparelhos por família")
        s.add("table", ["Família", "Quantidade", "Criticidade", "Quem faz", "Preventiva, h por ano", "Corretiva, h por ano", "Falhas por mês"],
              [[x["grupo"], f(x["quantidade"], 0), (x["criticidade"] or "").capitalize(), x["quem"], f(x["preventiva_ano"], 0), f(x["corretiva_ano"], 0),
                (f"{fmt_num(x['falhas_mes'], 1)} ({x['falhas_faixa'][0]} a {x['falhas_faixa'][1]})" if x.get("falhas_mes") is not None else "")] for x in familias],
              {"num": [1, 4, 5, 6]})
        s.add("h3", "Horas por tipo de visita")
        s.add("table", ["Família", "Visita", "Vezes por ano", "Tempo, h por vez", "Extra, h por vez", "Horas por ano", "Dias de uma dupla"],
              [[x["familia"], x["visita"], f(x["vezes"], 1 if x["corretiva"] else 0), f(x["tempo"], 2), f(x["extra"], 2), f(x["horas_ano"], 0), f(x["dias_equipe"], 1)]
               for x in tipos], {"num": [2, 3, 4, 5, 6]})
        s.add("nota", "Horas por ano = quantidade × vezes por ano × (tempo + extra). Na corretiva, as vezes por ano são as falhas por aparelho. "
                      "A visita maior entra no lugar da mensal daquele mês.")
    for t in inv:
        s.add("h3", t["titulo"])
        resumo = f"Total: {t['total']}." + (f" {t['resumo']}." if t["resumo"] else "")
        s.add("table", [nome for nome, _ in t["cols"]], t["linhas"], {
            "num": [i for i, (_, tipo) in enumerate(t["cols"]) if tipo == "num"], "rodape": resumo, "cabeca": False})
    return s


def s_escopo(D, calc):
    s = Secao("Escopo e carga")
    linhas, total = [], 0
    for tipo, titulo in (("Programada", "Rotina programada"), ("Não programada", "Chamados e corretivas"), ("Indireta", "Gestão, relatórios e vistoria")):
        sel = [(e, h) for e, h in zip(D.get("escopo") or [], calc["horas"], strict=False) if e[1] == tipo]
        if not sel:
            continue
        sub = sum(h for _, h in sel)
        total += sub
        linhas.append(f"{titulo}: {fmt_num(sub / 12)} h por mês")
        for e, h in sel:
            linhas.append([e[2], fmt_num(e[4], 0), f"{fmt_num(e[5], 0)} {e[6]}", fmt_num(e[7], 2 if e[7] % 1 else 0) + " h",
                           fmt_num(h, 0) + " h", e[8] if len(e) > 8 else ""])
    if not linhas:
        return s.vazio("Sem atividades registradas.")
    linhas.append(["Total", "", "", "", fmt_num(total, 0) + " h", ""])
    s.add("table", ["Atividade", "Vezes por ano", "Quantidade", "Cada vez", "Por ano", "Quem faz"], linhas,
          {"num": [1, 3, 4], "total": True, "larguras": [38, 9, 15, 9, 11, 18]})
    s.add("nota", f"Total: {fmt_num(total / 12)} horas por mês." + (f" Fora do escopo: {D['escopo_na']}" if D.get("escopo_na") else ""))
    return s


def s_equipe(D, calc):
    s = Secao("Equipe")
    funcoes = vc.por_funcao(calc)
    cf = [] if funcoes else (D.get("carga_funcao") or [])
    if funcoes:
        g = lambda v, d=1: fmt_num(v, d) if isinstance(v, (int, float)) else ""  # noqa: E731
        s.add("table", ["Função", "Pessoas", "Precisa por mês, h", "Tem por mês, h", "Uso", "Pessoas que a carga pede", "Situação"], [
            [f["funcao"], g(f["pessoas"], 0 if float(f["pessoas"]).is_integer() else 1), g(f["precisa"]), g(f["tem"]),
             (f"{fmt_num(f['precisa'] / f['tem'] * 100, 0)}%" if f["tem"] else ""), g(f["pessoas_pede"], 0), chip(f["texto"], f["classe"])] for f in funcoes],
            {"num": [1, 2, 3, 4, 5]})
        if vc.explicacao_funcoes(funcoes):
            s.add("nota", vc.explicacao_funcoes(funcoes))
        if vc.limita(calc):
            s.add("nota", vc.limita(calc))
    mes_lin, mes_txt = vc.meses(calc)
    if mes_lin:
        s.add("h3", "Mês a mês")
        s.add("table", ["Mês", "Visita do mês", "Preventiva, h", "Horas do mês", "Horas da equipe", "Folga, h", "Situação"], [
            [("Mês " + str(m["mes"])) + (" (o mais pesado)" if m["pesado"] else ""), ", ".join(m["visitas"]) or "só a rotina", fmt_num(m["preventiva"], 0),
             fmt_num(m["horas"], 0), fmt_num(m["tem"], 0), fmt_num(m["folga"], 0), chip(m["texto"], m["classe"])] for m in mes_lin], {"num": [2, 3, 4, 5]})
        s.add("nota", mes_txt)
    if vc.primeiro_ciclo(calc):
        s.add("nota", vc.primeiro_ciclo(calc))
    ag_lin, ag_txt = vc.agenda(calc)
    if ag_lin:
        s.add("h3", "Agenda por profissional, primeiro mês")
        s.add("table", ["Profissional", "Função", "Horas no mês", "Dias com serviço", "Último dia", "Obs."], [
            [p["profissional"], p["funcao"], fmt_num(p["horas"], 0), fmt_num(p["dias"], 0), p["ultimo"], "trava a agenda" if p["trava"] else ("plantão" if p["plantao"] else "")]
            for p in ag_lin], {"num": [2, 3]})
        for frase in ag_txt:
            s.add("nota", frase)
    if cf:
        def uso(f):
            n, t = f.get("horas_necessarias"), f.get("horas_tem")
            return f"{fmt_num(n / t * 100, 0)}%" if isinstance(n, (int, float)) and t else ""
        s.add("table", ["Função", "Pessoas", "Horas necessárias", "Horas que tem", "Uso", "Papel"], [
            [f.get("funcao"), fmt_num(f.get("pessoas"), 0), (fmt_num(f["horas_necessarias"]) + " h") if f.get("horas_necessarias") is not None else "",
             (fmt_num(f["horas_tem"], 0) + " h") if f.get("horas_tem") else "", uso(f), f.get("papel")] for f in cf], {"num": [1, 2, 3, 4]})
    elif D.get("equipe") and not funcoes:
        s.add("table", ["Função", "Pessoas", "Horas úteis por mês, cada", "Observação"], [
            [q[0], fmt_num(q[1], 0), fmt_num((q[2] or 0) - (q[3] or 0), 0) + " h", q[4] if len(q) > 4 else ""] for q in D["equipe"]], {"num": [1, 2]})
    elif not funcoes:
        return s.vazio("Sem equipe registrada.")
    ce = D.get("conclusao_equipe") or []
    if len(ce) == 3 and any(ce):
        s.add("dl", [("Mínimo exigido", ce[0]), ("Necessária pelo cálculo", ce[1]), ("Conclusão", ce[2])])
    return s


def s_aguenta(D, calc):
    s = Secao("A equipe aguenta?")
    te = D.get("testes_equipe") or []
    if te:
        s.add("table", ["Teste", "Precisa", "Tem", "Resultado"], [
            [t[0], t[1], t[2], chip((t[3] + (": " + t[4] if len(t) > 4 and t[4] else "")), _classe_situacao(t[3]))] for t in te], {"num": [1, 2]})
        return s
    t = D.get("testes") or {}
    ciclo, sla = t.get("ciclo") or [], t.get("sla") or []
    linhas = []
    if ciclo:
        linhas.append(["Primeiro ciclo: " + str(ciclo[0]), f"{fmt_num(ciclo[1])} h", f"{fmt_num(ciclo[2])} h", chip(calc.get("ciclo", ""), "ok" if calc.get("ciclo") == "Atende" else "ru")])
    if sla:
        linhas.append(["Pior prazo de atendimento: " + str(sla[0]), sla[1], sla[2], chip(f"{sla[3]}: {sla[4]}" if len(sla) > 4 and sla[4] else sla[3])])
    if not linhas:
        return s.vazio("Sem testes de equipe registrados.")
    s.add("table", ["Teste", "Precisa", "Tem", "Resultado"], linhas, {"num": [1, 2]})
    return s


def s_consideradas(D):
    s = Secao("O que foi considerado")
    pr = D.get("premissas") or []
    if not pr:
        return s.vazio("Sem premissas registradas.")
    s.add("table", ["O que foi considerado", "Valor", "Origem", "Quanto pesa"], [[p[0], p[1], origem(p[2]), p[3]] for p in pr],
          {"larguras": [36, 14, 14, 36]})
    return s


def _resumo_cotacoes(cot):
    pecas = cot.get("pecas") or []
    com = [p for p in pecas if p.get("lojas")]
    lojas = {str(x.get("loja", "")).split(",")[0].strip() for p in com for x in p["lojas"]}
    exatas = sum(1 for p in com if p.get("tipo") == "exata")
    return pecas, com, lojas, exatas


def s_pecas(D, preco):
    s = Secao("Peças e materiais")
    pecas = D.get("pecas") or []
    cot = D.get("cotacoes") or {}
    cpecas, com, lojas, exatas = _resumo_cotacoes(cot)
    if cpecas:
        s.add("p", f"{len(cpecas)} peças pesquisadas em lojas na internet"
                   + (f" em {cot['data'][8:10]}/{cot['data'][5:7]}/{cot['data'][:4]}" if re.match(r"\d{4}-\d\d-\d\d", str(cot.get("data", ""))) else "")
                   + f": {len(com)} com preço em {len(lojas)} lojas, {exatas} com a peça exata. Peça sem cotação entra na conta como estimativa. "
                     "A lista com lojas e links está no painel.")
    if pecas:
        s.add("table", ["Peça ou material", "Quem paga", "Como funciona", "Atenção"],
              [[p[0], p[3], p[7] if len(p) > 7 else "", p[8] if len(p) > 8 else ""] for p in pecas], {"larguras": [26, 14, 36, 24]})
    vb = D.get("verba_pecas") or {}
    if vb.get("trocas") and cpecas:
        est = {p.get("peca"): p.get("estimativa") for p in cpecas}
        linhas, soma = [], 0
        for t in vb["trocas"]:
            e = est.get(t.get("peca"))
            if e is None:
                continue
            tot = e * (t.get("quantidade") or 0)
            soma += tot
            linhas.append([t["peca"], reais(e, 2), fmt_num(t.get("quantidade"), 0), reais(tot)])
        if linhas:
            linhas.append(["Total no ano", "", "", reais(soma)])
            s.add("h3", "O que a verba de um ano compra")
            s.add("table", ["Peça", "Estimativa", "Trocas no ano", "Total"], linhas, {"num": [1, 2, 3], "total": True})
            if vb.get("valor_anual"):
                s.add("nota", f"Uso da verba no exemplo: {pct(soma / vb['valor_anual'], 0)} de {reais(vb['valor_anual'])}. "
                      + (vb.get("nota") or "As quantidades são exemplo quando o edital não traz histórico."))
    if not pecas and not cpecas:
        return s.vazio("Nenhuma peça ou material ficou registrado.")
    return s


def s_requisitos(D, calc):
    s = Secao("Requisitos")
    reqs = D.get("requisitos") or []
    if not reqs:
        return s.vazio("Sem requisitos registrados.")
    linhas = []
    ex = vc.exigencias_por_id(calc)
    for g in dict.fromkeys(r[1] for r in reqs):
        linhas.append(g)
        for r in reqs:
            if r[1] == g:
                x = ex.get(r[0])
                sit = vc.exigencia(x) if x else ("", "nt")
                linhas.append([r[2], r[6], r[7], chip(sit[0], sit[1]) if sit[0] else "", r[3], chip(r[8]) if r[8] else ""])
    s.add("table", ["O que o edital pede", "Quando", "Precisa de", "Na conta?", "Onde está", "Risco"], linhas, {"larguras": [34, 10, 15, 19, 12, 10]})
    s.add("nota", "Exigência de execução sem atividade e sem linha de custo está em vermelho: margem positiva não prova que ela está paga.")
    return s


def s_pontos(D):
    s = Secao("Pontos de atenção")
    pontos = D.get("pontos") or []
    if not pontos and not D.get("contradicoes"):
        return s.vazio("Nenhum ponto de atenção registrado.")
    if pontos:
        s.add("table", ["O que está em aberto", "O que afeta", "O que fazer", "Até quando", "Onde está"],
              [[p[2], p[4], p[5], p[6], p[3]] for p in pontos], {"larguras": [34, 16, 24, 10, 16]})
    cs = D.get("contradicoes") or []
    if cs:
        s.add("h3", "Onde o edital se contradiz")
        s.add("table", ["Assunto", "Uma leitura", "Outra leitura", "Diferença no custo", "O que a conta usa", "Onde está"],
              [[c.get("assunto"), c.get("leitura_a"), c.get("leitura_b"), c.get("custo"), c.get("conta_usa"), c.get("fonte")] for c in cs])
    return s


SIT_TEMA = {"igual": ("ok", "igual"), "diverge": ("ru", "diverge"), "só um fala": ("al", "só um fala"), "nenhum fala": ("al", "nenhum fala")}


def s_temas(D):
    s = Secao("Termo e contrato, tema por tema")
    temas = D.get("temas") or []
    if not temas:
        return s.vazio("O cruzamento do termo com a minuta do contrato não foi registrado nesta análise.")
    div = sum(1 for t in temas if t.get("situacao") == "diverge")
    s.add("p", f"{len(temas)} temas conferidos nos textos do edital; {div} divergem. Onde os dois documentos divergem, a conta usa uma leitura e mostra a outra.")
    s.add("table", ["Tema", "O termo diz", "O contrato diz", "Situação", "O que muda", "O que a conta usa"], [
        [t.get("tema"), t.get("termo"), t.get("contrato"), chip(SIT_TEMA.get(t.get("situacao"), ("nt", t.get("situacao") or ""))[1],
                                                           SIT_TEMA.get(t.get("situacao"), ("nt", ""))[0]), t.get("efeito"), t.get("uso")] for t in temas],
          {"cls": "temas"})
    return s


def s_passos(D):
    s = Secao("Próximos passos")
    passos = D.get("proximos_passos") or []
    if passos:
        s.add("ol", [(p, "") for p in passos])
    else:
        s.vazio("Sem próximos passos registrados.")
    dec = D.get("decisoes") or []
    if dec:
        s.add("h3", "Para decidir antes da sessão")
        s.add("table", ["O que decidir", "Até quando"], [[d[0], d[1] if len(d) > 1 else ""] for d in dec], {"larguras": [78, 22]})
    return s


def s_parametros(D, preco):
    s = Secao("Parâmetros usados")
    ps = (preco or {}).get("parametros") or []
    if not ps:
        return s.vazio("Sem registro dos parâmetros usados nesta análise. Aparecem depois da precificação.")
    s.add("table", ["Grupo", "Parâmetro", "Valor usado", "Origem"], [
        [p.get("grupo"), p.get("nome"), f"{p.get('valor', '')} {p.get('unidade') or ''}".strip(), origem(p.get("origem") or "sem registro")] for p in ps])
    s.add("nota", "Ordem de quem vale mais: edital, ajuste neste card, tipo de serviço, padrão do grupo.")
    return s


def s_versoes(D, preco, calc=None):
    s = Secao("Versões para refazer a análise")
    s.add("h3", "Base desta análise")
    s.add("table", ["Item", "Valor"], [[k, v] for k, v in vc.base_analise(D, calc or {}, preco)], {"larguras": [28, 72]})
    vs = (preco or {}).get("versoes") or []
    if not vs:
        s.add("nota", "Sem registro das versões da planilha. Aparecem depois da precificação.")
        return s
    s.add("table", ["O que foi usado", "Versão nesta análise", "Dá para refazer?"], [
        [v.get("o_que"), v.get("versao") or "sem registro",
         chip({"ok": "rastreável", "al": "parcial", "ru": "sem registro"}.get(v.get("situacao"), "sem registro"), v.get("situacao") or "ru")] for v in vs])
    s.add("nota", "A análise aponta o número de cada versão; o conteúdo fica guardado na origem. O texto da IA sai parecido, não idêntico.")
    return s


def s_documentos(D):
    s = Secao("Documentos lidos")
    docs = D.get("documentos") or []
    if not docs:
        return s.vazio("Nenhum documento registrado.")
    tem_pag = any(len(d) > 5 and d[5] for d in docs)
    cab = ["Documento", "Tipo"] + (["Páginas lidas"] if tem_pag else []) + ["De onde veio", "Data"]
    linhas = []
    for d in docs:
        ln = [d[1], d[2]]
        if tem_pag:
            ln.append(fmt_num(d[5], 0) if len(d) > 5 and d[5] else "")
        linhas.append(ln + [d[3], d[4]])
    s.add("table", cab, linhas, {"num": [2] if tem_pag else []})
    falta = D.get("documentos_faltam") or []
    if falta:
        s.add("h3", "Citados e não publicados")
        s.add("table", ["Documento", "Quem cita", "Como a conta resolveu"], [list(f[:3]) for f in falta])
    return s


def montar_secoes(D, calc, preco):
    return [
        s_leitura(D), s_preco(D, calc, preco), s_cenarios(D, calc, preco), s_caixa(D, calc, preco), s_horas(D, calc),
        s_condicoes(D), s_riscos(D), s_prazos(D), s_quem_paga(D, preco), s_dados_servico(D), s_deslocamento(D),
        s_equipamentos(D, calc), s_escopo(D, calc), s_equipe(D, calc), s_aguenta(D, calc), s_consideradas(D),
        s_pecas(D, preco), s_requisitos(D, calc), s_pontos(D), s_temas(D), s_passos(D), s_parametros(D, preco),
        s_versoes(D, preco, calc), s_documentos(D),
    ]


def _selos(D, preco):
    out = []
    conc = D.get("conclusao") or ""
    out.append((f"Conclusão: {conc}", {"Atende": "ok", "Atende com condições": "al", "Não atende": "ru"}.get(conc, "al")))
    texto, cls = decisao_do_preco(preco)
    if texto:
        out.append((texto, cls))
    ver = ((preco or {}).get("verificacao") or {}).get("estado")
    if ver:
        out.append(({"conferida": "Planilha recalculada e conferida", "pendente": "Planilha com verificação pendente",
                     "divergente": "Planilha com conta divergente"}.get(ver, "Planilha: " + str(ver)), {"conferida": "ok", "pendente": "al"}.get(ver, "ru")))
    return out


def _manchete(calc):
    n = calc.get("num") or {}
    if not n or not n.get("req"):
        return None
    if n["folga"] >= 0:
        return f"A equipe cobre a carga: sobram {fmt_num(n['folga'], 0)} horas por mês"
    return f"A equipe não cobre a carga: faltam {fmt_num(-n['folga'], 0)} horas por mês"


def render(D, calc, *, rota="", preco=None):
    from fontes import vincular_html

    D = formatar_estrutura(D, calc)
    cp = D["capa"]
    secoes = montar_secoes(D, calc, preco)
    pilulas = " · ".join(limpa(p) for p in D.get("pilulas") or []) or limpa(cp.get("linha2", ""))
    manchete = _manchete(calc) or limpa(cp["titulo"])
    lead = frase_do_preco(preco)
    if not lead:
        primeira = re.split(r"(?<=[.!?])\s+", limpa(D.get("justificativa") or ""))[0]
        lead = primeira[:300]
    aviso = cp.get("aviso", "Este documento é um resumo de apoio. Confira o texto oficial antes de decidir e de montar a proposta.")
    selos = _selos(D, preco)

    topo = ['<header class="topo">', f'<p class="id">{esc(pilulas)}</p>', f"<h1>{esc(manchete)}</h1>"]
    if lead:
        topo.append(f'<p class="lead">{esc(lead)}</p>')
    topo.append('<div class="selos">' + "".join(f'<span class="selo {c}">{esc(t)}</span>' for t, c in selos) + "</div>")
    topo.append(f'<p class="aviso">{esc(limpa(aviso))}</p></header>')
    indice = ('<nav class="indice" aria-label="Índice do relatório"><h2>Neste relatório</h2><ol>'
              + "".join(f'<li><a href="#s{i}">{esc(s.titulo)}</a></li>' for i, s in enumerate(secoes, 1)) + "</ol></nav>")
    corpo = "\n".join(topo) + indice + "\n".join(render_secao_html(s, i) for i, s in enumerate(secoes, 1))
    titulo = D.get("titulo_pagina", cp["titulo"])
    html_final = vincular_html(
        HTML.replace("{{TITULO}}", esc(titulo)).replace("{{CSS}}", CSS).replace("{{CORPO}}", corpo), rota)

    md = [f"# {cp['titulo']}", "", f"**{cp['linha2']}**", "", cp["linha3"], "", f"_{limpa(aviso)}_", "",
          f"**Conclusão: {str(D.get('conclusao', '')).upper()}**", ""]
    if lead:
        md += [md_inline(lead), ""]
    for i, s in enumerate(secoes, 1):
        md += render_secao_md(s, i)
    md_final = "\n".join(md)

    sobrando = sorted(set(encontrar_marcadores_html(html_final)) | set(encontrar_marcadores_texto(md_final)))
    if sobrando:
        raise ValueError(f"Marcadores não preenchidos no relatório: {', '.join(sobrando)}")
    return html_final, md_final


def build(D, calc, destino_html, destino_md, *, rota="", preco=None):
    html_final, md_final = render(D, calc, rota=rota, preco=preco)
    with open(destino_html, "w", encoding="utf-8") as arq:
        arq.write(html_final)
    with open(destino_md, "w", encoding="utf-8") as arq:
        arq.write(md_final)
