"""Painel HTML da análise de manutenção, em formato de planilha: 11 abas, busca, filtros, ordenação e totais.

Arquivo único e sem rede. Tem um só `<script>`, de código fixo, mais a linha `const DADOS=<json>;`: o que muda de uma
análise para outra vai nessa linha. A aba de preço usa o mesmo cálculo da planilha (as fórmulas vêm em `preco["abas"]`).
Contrato dos campos: references/painel-relatorio-v3.md.
"""

import html as _html
import json
import re

import visao_carga as vc
from painel_app import CSS, JS_APP, JS_CALC

html_esc = _html.escape

ABAS = (
    "Resumo", "Preço e cenários", "Dados do serviço", "Equipamentos", "Requisitos", "Escopo e carga",
    "Dimensionamento", "Peças e materiais", "Pontos de atenção", "Documentos", "Parâmetros e versões",
)
SEM_PRECO = "Ainda sem preço: a precificação não rodou."
TIPOS_PONTO = {
    "Levar à análise geral": "Proposta e preço", "Dado ausente": "Falta no edital",
    "Divergência": "Edital se contradiz", "Risco operacional": "Risco na execução",
}
TIPOS_DOC = {"TR": "Termo", "ETP": "Estudo técnico", "IMR": "Medição", "Metadados": "Cadastro"}
ORIGENS = {"(D)": ("edital", "d"), "(P)": ("estimativa", "e"), "(C)": ("cálculo", "b"), "(R)": ("regra do grupo", "b")}
SITUACOES = {
    "igual": ("ok", "igual"), "diverge": ("ru", "diverge"), "só um fala": ("al", "só um fala"),
    "nenhum fala": ("al", "nenhum fala"),
}
SIT_EQUIPE = {"cabe": "ok", "justo": "al", "não cabe": "ru", "com condição": "al"}
SIT_PROF = {"temos": "ok", "depende": "al", "sem saída": "ru", "não exige": "nt"}
SIT_VERSAO = {"ok": "rastreável", "al": "parcial", "ru": "falta"}
MOMENTOS = {
    "preventiva": ("Preventiva", "p1"), "corretiva": ("Corretiva", "p2"), "relatorios": ("Relatórios", "p3"),
    "livre": ("Livre para chamado", "p5"), "ausencia": ("Férias e treinamento", "p0"),
}


# ---------------------------------------------------------------- texto
def br(v, d=0):
    s = f"{abs(v):,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return ("\u2212" if round(v, d) < 0 else "") + s


def rs(v, d=0):
    return ("\u2212" if round(v, d) < 0 else "") + "R$\u00a0" + br(abs(v), d)


def pc(v, d=1):
    return br(v * 100, d) + "%"


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def limpa(texto, ref=False):
    """Texto para quem decide: sem códigos internos (R-01, P-02, hab-003) nem marcas (P), (C), (D)."""
    t = "" if texto is None else str(texto)

    def parenteses(m):
        resto = re.sub(r"\b(?:[RPD]-\d+|hab-\d+)\b|\bver( também)?\b|[\s,;ea]+", "", m.group(0).strip()[1:-1])
        return "" if not resto else m.group(0)

    t = re.sub(r"\s*\([^()]*\b(?:[RPD]-\d+|hab-\d+)\b[^()]*\)", parenteses, t)
    t = re.sub(r"(?:\s*(?:,|;|\be\b|\ba\b)\s*)?\b(?:[RPD]-\d+|hab-\d+)\b", "", t)
    t = re.sub(r"\s*\(([PCDR])\)(?: (?:premissa|dado do documento|cálculo))?", "", t)
    t = re.sub(r"\(([^()]*?)\b[\w-]+\.(?:pdf|xlsx?|docx?|zip|json)\b,?\s*", r"(\1", t)
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s+([,.;:])", r"\1", t)
    t = re.sub(r"([,;])\s*([,;])", r"\1", t)
    t = re.sub(r"\bTR (?=\d)", "Termo, " if ref else "item ", t)
    t = re.sub(r"\bETP (?=\d)", "Estudo técnico, " if ref else "estudo técnico, item ", t)
    t = t.replace("ETP", "estudo técnico")
    t = re.sub(r"^Idem(?=;|$)", "Mesma regra do item acima", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" ,;")
    t = html_esc(t, quote=False)
    return re.sub(r"==(.+?)==", r"<b>\1</b>", t)


def plural(unidade):
    """"unidade interna" vira "unidades internas"; para antes de "de", "do" e "da"."""
    out, parar = [], False
    for w in str(unidade).split():
        if parar or w in ("ou", "e", "com", "para", "em", "de", "do", "da"):
            parar = parar or w in ("de", "do", "da")
            out.append(w)
        elif w.endswith("s"):
            out.append(w)
        elif w.endswith(("r", "z")):
            out.append(w + "es")
        elif w.endswith("m"):
            out.append(w[:-1] + "ns")
        elif w.endswith("l"):
            out.append(w[:-1] + "is")
        else:
            out.append(w + "s")
    return " ".join(out)


def cap(t):
    return t[:1].upper() + t[1:]


def origem(rotulo):
    r = str(rotulo or "")
    for chave, (nome, cl) in ORIGENS.items():
        if r.startswith(chave):
            return f'<span class="or {cl}">{nome}</span>'
    return html_esc(re.sub(r"^\([A-Z]\)\s*", "", r))


def est(cl, t):
    return f'<span class="st {cl}">{html_esc(t)}</span>'


def dia_mes(d):
    m = re.match(r"\d{4}-(\d{2})-(\d{2})", str(d or ""))
    return f"{m[2]}/{m[1]}" if m else ""


def url_ok(u):
    return isinstance(u, str) and re.match(r"https?://[^\s\"'<>]+$", u) is not None


def link(u, t):
    return f'<a href="{html_esc(u)}" target="_blank" rel="noopener">{t}</a>' if url_ok(u) else t


# ---------------------------------------------------------------- peças de HTML
def th(i, titulo, larg, n):
    return (
        f'<th scope="col" style="width:{larg}"{" class=n" if n else ""}>'
        f'<button type="button" data-o="{i}">{titulo}<i aria-hidden="true">↕</i></button></th>'
    )


def pl(nome, cols, linhas, busca=True, filtros=(), soma=None, mw=900, dec=0):
    """cols: (título, largura %, numérica). Célula: texto HTML ou (html, valor para ordenar)."""
    par = [[c if isinstance(c, tuple) else (c, None) for c in lin] for lin in linhas]
    o = '<div class="pl">'
    if busca:
        o += (f'<div class="fe"><input type="search" placeholder="Buscar em {nome}" aria-label="Buscar em {nome}">')
        for i in filtros:
            vs = list(dict.fromkeys(_html.unescape(re.sub("<[^>]+>", "", lin[i][0])) for lin in par))
            vs = [v for v in (("Alto", "Médio", "Baixo") if set(vs) <= {"Alto", "Médio", "Baixo"} else sorted(vs)) if v]
            o += (f'<select data-c="{i + 1}" aria-label="Filtrar por {cols[i][0].lower()}">'
                  f'<option value="">{cols[i][0]}: todos</option>'
                  + "".join(f"<option>{html_esc(v)}</option>" for v in vs) + "</select>")
        o += f'<button type="button" data-limpa>Limpar</button><span class="ct" aria-live="polite">{len(par)} de {len(par)}</span></div>'
    o += (f'<div class="tw" tabindex="0" role="region" aria-label="Tabela: {nome}">'
          f'<table style="min-width:{mw}px"><thead><tr>' + th(0, "Nº", "54px", 0)
          + "".join(th(i + 1, t, f"{w}%", n) for i, (t, w, n) in enumerate(cols)) + "</tr></thead><tbody>")
    for k, lin in enumerate(par, 1):
        o += f'<tr><td class="no" data-v="{k}">{k}</td>' + "".join(
            f'<td data-l="{html_esc(c[0])}"{" class=n" if c[2] else ""}{"" if v is None else f" data-v={chr(34)}{v}{chr(34)}"}>{h}</td>'
            for c, (h, v) in zip(cols, lin, strict=False)) + "</tr>"
    o += f'<tr class="vz" hidden><td colspan="{len(cols) + 1}">Nada encontrado. Tente outra palavra ou clique em Limpar.</td></tr></tbody>'
    if soma is not None:
        t = sum(lin[soma][1] or 0 for lin in par)
        o += (f'<tfoot><tr><th colspan="{soma + 1}" scope="row">Total do que está na tela</th>'
              f'<td class="n" data-s="{soma + 1}" data-d="{dec}">{br(t, dec)}</td>' + "<td></td>" * (len(cols) - soma - 1) + "</tr></tfoot>")
    return o + "</table></div></div>"


def H(titulo, corpo, legenda=""):
    return f"<h2>{titulo}</h2>" + (f'<p class="lg">{legenda}</p>' if legenda else "") + corpo


def n_(v, d=0):
    return (br(v, d), v)


def mi(partes, total):
    total = total or 1
    return '<i class="mi" aria-hidden="true">' + "".join(
        f'<u class="{c}" style="width:{min(100, max(0, v) / total * 100):.1f}%"></u>' for v, c in partes) + "</i>"


def fita(itens):
    itens = list(itens)
    while len(itens) % 4:
        itens.append(None)
    return '<div class="kp">' + "".join(
        "<div></div>" if not it else f"<div><span>{it[1]}</span><b>{it[0]}</b>{it[3]}<small>{it[2]}</small></div>"
        for it in itens) + "</div>"


def hbar(itens, mx):
    mx = mx or 1
    return '<ul class="hz">' + "".join(
        f'<li><span>{n}</span><i><u class="{c}" style="width:{max(0, v) / mx * 100:.1f}%"></u></i><b>{rs(v)}</b></li>'
        for n, v, c in itens) + "</ul>"


def vazio(texto):
    return f'<p class="ph">{texto}</p>'


# ---------------------------------------------------------------- abas
def conta_preco(preco):
    """Números do preço que o painel mostra sem recalcular (`valores` da planilha)."""
    v = (preco or {}).get("valores") or {}
    return {k: v.get(k) for k in v}


def resposta(D, calc, preco):
    """Título, selos e linhas do cabeçalho."""
    n = calc["num"]
    pessoas = sum(q[1] for q in D.get("equipe", []) if num(q[1]) and num(q[2]) and q[2] > 0)
    locais = D.get("viabilidade") or []
    onde = ""
    if len(locais) == 1 and isinstance(locais[0], dict) and locais[0].get("local"):
        onde = " em " + str(locais[0]["local"]).split(",")[0]
    if n["disp"] <= 0:
        titulo = "A equipe ainda não está informada"
    elif n["folga"] >= 0:
        titulo = (f"Dá para executar com {br(pessoas) if pessoas else 'a equipe prevista'}"
                  + (" pessoas" if pessoas > 1 else " pessoa" if pessoas else "") + onde)
    else:
        titulo = f"A equipe prevista não cobre a carga: faltam {br(-n['folga'])} horas por mês"
    rot = D.get("conclusao", "")
    selos = [f'<span class="se {"ok" if rot == "Atende" else "ru" if rot == "Não atende" else ""}">Serviço: {html_esc(rot.lower())}</span>']
    v = (preco or {}).get("valores") or {}
    if v.get("lance") and num(v.get("margem")):
        mg, mm = v["margem"], v.get("marg.min") or 0
        lance = rs(v["lance"])
        if mg < 0:
            selos.append(f'<span class="se ru">Não disputar neste preço: prejuízo de {pc(-mg)} no lance de {lance}</span>')
        elif mg < mm:
            selos.append(f'<span class="se">Margem de {pc(mg)} no lance de {lance}, abaixo do mínimo</span>')
        else:
            selos.append(f'<span class="se ok">Dá para disputar: margem de {pc(mg)} no lance de {lance}</span>')
    else:
        selos.append('<span class="se nt">Sem preço ainda</span>')
    sub = D.get("pilulas") or []
    linha1 = " · ".join(html_esc(str(p)) for p in sub) if sub else limpa(D.get("subtitulo", ""))
    avisos = [limpa(a) for a in (preco or {}).get("avisos", []) if a]
    return titulo, "".join(selos), linha1, " ".join(avisos)


def frase_cenarios(cen):
    """Melhor e pior cenário pelo nome de cada um; margens iguais não têm melhor nem pior."""
    if not cen:
        return ""
    melhor, pior = max(cen, key=lambda c: c["margem"]), min(cen, key=lambda c: c["margem"])
    if abs(melhor["margem"] - pior["margem"]) < 5e-5:
        return f"Os {len(cen)} cenários testados dão a mesma margem, de {pc(melhor['margem'])}."
    return (f'Melhor cenário: {html_esc(melhor["nome"])}, margem de {pc(melhor["margem"])}. '
            f'Pior: {html_esc(pior["nome"])}, margem de {pc(pior["margem"])}.')


def aba_resumo(D, calc, preco):
    n, v = calc["num"], conta_preco(preco)
    eq = [q for q in D.get("equipe", []) if num(q[2]) and q[2] > 0]
    equipe = ", ".join(f"{html_esc(str(q[0]))}: {br(q[1], 0 if float(q[1]).is_integer() else 1)}" for q in eq[:3])
    pct = lambda a, b: f"{a / b * 100:.0f}% das horas da equipe" if b else "equipe não informada"  # noqa: E731
    cartoes = [
        (f"{br(n['req'])} h", "Horas necessárias por mês", pct(n["req"], n["disp"]), mi([(n["req"], "p1")], n["disp"] or n["req"])),
        (f"{br(n['disp'])} h", "Horas da equipe por mês", equipe or "equipe não informada", mi([(n["disp"], "p1")], n["disp"])),
        (f"{br(n['folga'])} h", "Folga por mês" if n["folga"] >= 0 else "Falta por mês",
         pct(abs(n["folga"]), n["disp"]), mi([(abs(n["folga"]), "p3" if n["folga"] >= 0 else "p4")], n["disp"] or 1)),
    ]
    misto = num(v.get("verba.m"))  # lance que soma serviços e verba de peças: teto e lance já são o total do sistema do órgão
    total = (v.get("teto") or 0) * (v.get("meses") or 12) + (0 if misto else (v.get("verba") or 0))
    if v.get("teto"):
        detalhe = (f"serviços {rs(v['teto.srv'])} + verba de peças {rs(v['verba.m'])}" if misto and num(v.get("teto.srv"))
                   else f"{(v['teto'] * (v.get('meses') or 12)) / total * 100:.0f}% do valor total" if total else "")
        cartoes.append((rs(v["teto"]), "Mensalidade máxima" + (" no sistema do órgão" if misto else ""), detalhe,
                        mi([(v["teto"] * (v.get("meses") or 12), "p1")], total)))
    for k in [] if v.get("teto") else D.get("kpis_extras", []):
        cartoes.append((html_esc(str(k[0])), html_esc(str(k[1])), html_esc(str(k[2])), ""))
    for t in calc["inventarios"]:
        if len(cartoes) >= 7:
            break
        rot, _, resto = t["titulo"].partition(" (")
        cartoes.append((br(t["total"]), html_esc(rot), html_esc(t.get("resumo") or resto.rstrip(")")), mi([(t["total"], "p1")], t["total"])))
    if v.get("verba"):
        cartoes.append((rs(v["verba"]), "Verba de peças por ano", f"{v['verba'] / total * 100:.0f}% do valor total" if total else "",
                        mi([(v["verba"], "p1")], total)))
    corpo = fita(cartoes[:8])
    if v.get("teto") and num(v.get("custo")):
        lu = v["lucro"]
        # A cor segue o sinal do valor: sobra é verde, falta é vermelha.
        frase = (f'Faltam <b class="ru">{rs(-lu)}</b> por mês no lance.' if lu < 0 else f'Sobram <b class="ok">{rs(lu)}</b> por mês no lance.')
        if misto and num(v.get("lance.srv")):
            frase += f' O lance soma serviços ({rs(v["lance.srv"])}) e verba de peças ({rs(v["verba.m"])}) por mês.'
        cen = [c for c in preco.get("cenarios", []) if num(c.get("margem"))]
        extra = frase_cenarios(cen)
        barras = hbar([("Valor máximo do edital", v["teto"], "p1"), ("Para não ter prejuízo", v["zero"], "p4"),
                       (f"Para ter {pc(v.get('marg.min') or 0, 0)} de margem", v["piso"], "p4")], max(v["teto"], v["zero"], v["piso"]))
        corpo += ('<div class="cx fx"><div><h3>O preço fecha?</h3><p class="gr">' + frase + f'</p><p class="lg">{extra}</p>'
                  '<button type="button" class="bt" data-ir="1">Abrir preço e cenários</button></div>' + barras + "</div>")
    else:
        corpo += (f'<div class="cx"><h3>O preço fecha?</h3><p class="lg">{SEM_PRECO}</p></div>')
    destaque = lambda t: re.sub(r"<b>(.+?)</b>", "<mark>\\1</mark>", t)  # noqa: E731
    leitura = '<ul class="lr">' + "".join(
        "<li><b>" + limpa(a) + ":</b> " + destaque(cap(limpa(b, True))) + "</li>"
        for a, b in D.get("leitura_rapida", [])) + "</ul>"
    cond = '<ul class="ck">' + "".join(
        f"<li><label><input type=\"checkbox\"><span>{limpa(c[0])}</span><small>{limpa(c[1], True)}</small></label></li>"
        for c in D.get("condicoes", [])) + "</ul>"
    cond_h = ('<h3>Para dar certo, precisa ter <span class="pc" data-ct aria-live="polite">0 de '
              f'{len(D.get("condicoes", []))} confirmadas</span></h3>' if D.get("condicoes") else "<h3>Para dar certo</h3>")
    corpo += (f'<div class="dois"><div class="cx"><h3>Leitura rápida</h3>{leitura}</div><div class="cx">{cond_h}{cond}'
              '<p class="lg">As marcações ficam salvas só neste navegador.</p></div></div>')
    riscos = D.get("riscos", [])
    if riscos:
        completo = any(len(r) > 4 for r in riscos)
        if completo:
            cols = (("Risco", 15, 0), ("Por quê", 24, 0), ("Como reduzir", 18, 0), ("Sinal de alerta", 14, 0),
                    ("Quem cuida", 11, 0), ("Custo do controle", 18, 0))
            lin = [[f"<b>{limpa(r[0])}</b>", limpa(r[2]), limpa(r[3]), limpa(r[4] if len(r) > 4 else ""),
                    limpa(r[5] if len(r) > 5 else ""), limpa(r[6] if len(r) > 6 else "")] for r in riscos]
            mw = 1080
        else:
            cols = (("Risco", 25, 0), ("Por quê", 40, 0), ("Como reduzir", 35, 0))
            lin = [[f"<b>{limpa(r[0])}</b>", limpa(r[2]), limpa(r[3])] for r in riscos]
            mw = 760
        corpo += H("O que pode dar errado", pl("riscos", cols, lin, busca=False, mw=mw),
                   "Sinal de alerta e responsável são sugestão." if completo else "")
    dec = D.get("decisoes", [])
    prazos = D.get("prazos", [])
    esq = H("Para decidir antes da sessão", pl("decisões", (("O que decidir", 70, 0), ("Até quando", 30, 0)),
            [[limpa(d[0]), limpa(d[1])] for d in dec], busca=False, mw=300)) if dec else ""
    dir_ = H("Prazos", pl("prazos", (("Prazo", 26, 0), ("O que acontece", 46, 0), ("Onde está", 28, 0)),
             [[limpa(a), limpa(b), limpa(c, True)] for a, b, c in prazos], busca=False, mw=460)) if prazos else ""
    if esq or dir_:
        corpo += f'<div class="dois meio"><div>{esq}</div><div>{dir_}</div></div>'
    return corpo + rodape_base(D, calc, preco)


def rodape_base(D, calc, preco):
    """Linha curta com a base da análise (data-base, versões, validade). O quadro completo fica em Parâmetros e versões."""
    b = dict(vc.base_analise(D, calc, preco))
    partes = [f"data-base {b['Data-base']}", f"regras do plugin {b['Regras do plugin']}", b["Dados desta análise"].replace("Dados", "dados"),
              "vale: " + b["Vale até"]]
    return (f'<p class="lg">Base desta análise: {limpa(" · ".join(partes))}. Refeito nesta rodada: {limpa(b["Refeito nesta rodada"])}. '
            'O quadro completo está em Parâmetros e versões.</p>')


def entradas_html(preco):
    controles, sims = "", ""
    for i, e in enumerate(preco.get("entradas") or []):
        rot = html_esc(e.get("rotulo", e.get("nome", "")))
        if e.get("tipo") == "simnao":
            marcado = " checked" if e.get("valor") in (True, "Sim") else ""
            ajuda = f"<em>{html_esc(e['ajuda'])}</em>" if e.get("ajuda") else ""
            sims += (f'<li class="nv"><label><input type="checkbox" class="ent" data-e="{i}"{marcado}>'
                     f"<span>{rot}{ajuda}</span></label></li>")
        else:
            v = e.get("valor")
            controles += (f'<label>{rot}<input inputmode="decimal" class="ent" data-e="{i}" '
                          f'value="{br(v, 2) if num(v) else ""}"></label>')
    return controles, sims


def tabela_cenarios(preco):
    cen = preco.get("cenarios") or []
    out = ""

    def dif(m):
        cl = "ok" if m >= 0.05 else "al" if m >= 0 else "ru"
        return (f'<span class="st {cl}">{pc(m)}</span>', round(m, 6))

    if cen:
        out += H("Cenários", pl("cenários", (("Cenário", 22, 0), ("O que muda", 38, 0), ("Lance por mês", 14, 1),
                 ("Margem", 12, 1), ("Resultado por mês", 14, 1)),
                 [[f'<b>{limpa(c["nome"])}</b>', limpa(c.get("muda", "")), (rs(c["lance"]), c["lance"]), dif(c["margem"]),
                   (rs(c["resultado"], 2), c["resultado"])] for c in cen if num(c.get("lance")) and num(c.get("margem"))],
                 busca=False, mw=820))
    sen, des = preco.get("sensibilidade") or [], preco.get("descontos") or []
    base = (preco.get("valores") or {}).get("margem")
    esq = dir_ = ""
    if sen and num(base):
        def barra(m):
            d = m - base
            w = min(50, abs(d) / (max(abs(s["margem"] - base) for s in sen) or 1) * 50)
            return (f'<i class="dv"><u class="{"ok" if d > 0 else "ru"}" style="{"left" if d > 0 else "right"}:50%;width:{w:.1f}%"></u></i>', round(d, 6))
        esq = H("O que mais mexe na margem", pl("sensibilidade", (("Se mudar só isto", 44, 0), ("Margem fica em", 22, 1), ("Piora ou melhora", 34, 0)),
                [[limpa(s["rotulo"]), dif(s["margem"]), barra(s["margem"])] for s in sen if num(s.get("margem"))], busca=False, mw=440),
                f"Hoje a margem é {pc(base)}. Cada linha muda um item e mantém o resto.")
    if des:
        dir_ = H("Até onde dá para descer", pl("descontos", (("Desconto", 20, 1), ("Lance por mês", 28, 1), ("Margem", 22, 1), ("Resultado por mês", 30, 1)),
                 [[(pc(d["desconto"], 0), d["desconto"]), (rs(d["lance"]), d["lance"]), dif(d["margem"]), (rs(d["lucro"]), d["lucro"])]
                  for d in des if num(d.get("lance")) and num(d.get("margem"))], busca=False, mw=460), "A margem já desconta os tributos.")
    if esq or dir_:
        out += f'<div class="dois meio"><div>{esq}</div><div>{dir_}</div></div>'
    return out


def aba_preco(D, preco):
    if not preco or not (preco.get("valores") or {}).get("teto"):
        return vazio(SEM_PRECO)
    controles, sims = entradas_html(preco)
    tem_sim = bool(sims)
    botoes = ('<button type="button" class="bt" data-ce="0" aria-pressed="true">Como está hoje</button>'
              + ('<button type="button" class="bt" data-ce="1" aria-pressed="false">Com todas as respostas sim</button>' if tem_sim else "")
              + '<button type="button" class="bt" data-ce="2" aria-pressed="false">20% abaixo do máximo</button>')
    kv = lambda k, t, s="": f'<div><span>{t}</span><b data-k="{k}"></b><small data-kn="{k}">{s}</small></div>'  # noqa: E731
    sim = ('<div class="dois sim"><div class="cx"><h3>Teste um lance</h3><div class="ch">' + botoes + "</div>"
           f'<div class="cp">{controles}</div>'
           '<label class="ra">Desconto sobre o máximo <output data-dv>0%</output>'
           '<input type="range" min="0" max="40" step="0.5" value="0" data-desc aria-label="Desconto sobre o valor máximo"></label>'
           + (f'<ul class="ck sn">{sims}</ul>' if tem_sim else "")
           + '<button type="button" class="bt" data-volta>Voltar ao valor máximo</button></div>'
           '<div class="cx"><h3>Resultado <span class="pc" data-es aria-live="polite"></span></h3><div class="kv">'
           + kv("margem", "Margem") + kv("lucro", "Resultado por mês") + kv("ano", "Resultado no contrato") + kv("desc", "Desconto")
           + kv("zero", "Para não ter prejuízo", "por mês") + kv("piso", "Para ter a margem mínima", "por mês")
           + kv("caixa", "Dinheiro necessário") + kv("trib", "Tributos por mês")
           + '</div><h4>Para onde vai o dinheiro, por mês</h4><ul class="hz" data-bar></ul></div></div>')
    cx = ('<div class="cx"><h3>Caixa mês a mês, acumulado, em R$ mil</h3><div class="cm" data-cx></div>'
          '<p class="lg">Mês 0 é a implantação e a compra das ferramentas. O órgão paga depois do serviço, no prazo da planilha.</p></div>')
    ferr = preco.get("ferramentas") or []
    ft = H("Ferramentas: comprar, alugar ou dividir", pl("ferramentas", (("Opção", 50, 0), ("Compra", 25, 1), ("Custo por mês", 25, 1)),
           [[limpa(f["opcao"]), (rs(f["compra"]) if num(f.get("compra")) else "", f.get("compra") or 0),
             (rs(f["custo_mes"]) if num(f.get("custo_mes")) else "", f.get("custo_mes") or 0)] for f in ferr], busca=False, mw=520),
           "A conta usa a opção mais barata que atende.") if ferr else ""
    return sim + cx + tabela_cenarios(preco) + ft


def aba_servico(D, calc):
    corpo = ""
    sv, g = [], ""
    for x in D.get("dados_servico", []):
        if isinstance(x, str):
            g = re.sub(r"^[A-Z]\.\s*", "", x)
        else:
            sv.append([limpa(g), f"<b>{cap(limpa(x[0]))}</b>", limpa(x[1]), limpa(x[2], True)])
    corpo += H("Dados do serviço", pl("dados do serviço", (("Grupo", 15, 0), ("Assunto", 18, 0), ("O que o edital diz", 47, 0), ("Onde está", 20, 0)),
               sv, filtros=(0,)))
    via = [x for x in D.get("viabilidade", []) if isinstance(x, dict)]
    if via:
        lin = []
        for x in via:
            sit = str(x.get("situacao", ""))
            cl = "ok" if sit in ("cabe", "dá") else "ru" if sit.startswith(("não", "nao")) else "al"
            lin.append([f"<b>{limpa(x.get('local', ''))}</b>", n_(x["aparelhos"]) if num(x.get("aparelhos")) else ("", 0),
                        n_(x["capacidade_tr"], 0) if num(x.get("capacidade_tr")) else ("", 0),
                        n_(x["horas_mes"]) if num(x.get("horas_mes")) else ("", 0), n_(x["pessoas"]) if num(x.get("pessoas")) else ("", 0),
                        n_(x["km_mes"]) if num(x.get("km_mes")) else ("", 0), n_(x["litros"]) if num(x.get("litros")) else ("", 0),
                        (rs(x["gasolina"]), x["gasolina"]) if num(x.get("gasolina")) else ("", 0), est(cl, sit) if sit else ""])
        corpo += H("Conta básica de viabilidade", pl("viabilidade", (("Local", 20, 0), ("Aparelhos", 10, 1), ("Capacidade, TR", 11, 1),
                   ("Horas por mês", 11, 1), ("Pessoas", 9, 1), ("Km por mês", 10, 1), ("Litros", 9, 1), ("Gasolina", 10, 1), ("Dá?", 10, 0)),
                   lin, busca=False, mw=860),
                   "Uma linha por local de atendimento. Quilômetros a 12 km por litro.")
    ds = D.get("deslocamento")
    if isinstance(ds, dict):
        corpo += deslocamento(ds, via)
    return corpo


def modos_deslocamento(ds, via):
    atual = [[str(x.get("local", "Local do serviço")), x.get("km_mes") or 0, 1, 0] for x in via] or [["Local do serviço", 0, 1, 0]]
    cid = [[c["nome"], 2 * (c.get("km_ida") or 0), 1, 0] for c in ds.get("cidades", []) if isinstance(c, dict)]
    modos, titulos = [atual], ["Como está no edital"]
    if cid:
        modos.append(cid)
        titulos.append("Exemplo, não é este edital")
    return modos, titulos


def deslocamento(ds, via):
    modos, titulos = modos_deslocamento(ds, via)
    g, kml, vel = ds.get("gasolina_litro") or 0, ds.get("km_litro") or 12, ds.get("velocidade_kmh") or 70
    campo = lambda t, k, v: f'<label>{t}<input inputmode="decimal" data-g="{k}" value="{br(v, 2 if k == "l" else 0)}"></label>'  # noqa: E731
    botoes = "".join(f'<button type="button" class="bt" data-rt="{i}" aria-pressed="{"true" if i == 0 else "false"}">{html_esc(t)}</button>'
                     for i, t in enumerate(titulos)) if len(modos) > 1 else ""
    cab = "".join(f'<th scope="col" class="pd{" n" if n else ""}" style="width:{w}%">{t}</th>' for t, w, n in (
        ("Destino", 24, 0), ("Km ida e volta", 12, 1), ("Viagens por mês", 12, 1), ("Pedágio e diária por viagem", 15, 1),
        ("Km por mês", 9, 1), ("Litros", 8, 1), ("Horas na estrada", 9, 1), ("Custo por mês", 11, 1)))
    calc_ = ('<div class="cx ds"><h3>Calculadora <span class="pc nt" data-dm>Como está no edital</span></h3>'
             f'<div class="ch">{botoes}</div><div class="cp">' + campo("Gasolina, R$ por litro", "l", g) + campo("Consumo, km por litro", "c", kml)
             + campo("Velocidade média, km/h", "v", vel) + '</div><div class="tw" tabindex="0" role="region" aria-label="Deslocamento">'
             f'<table style="min-width:860px"><thead><tr>{cab}</tr></thead><tbody data-rotas></tbody><tfoot><tr><th scope="row">Total</th>'
             '<td></td><td></td><td></td><td class="n" data-rk></td><td class="n" data-rl></td><td class="n" data-rh></td><td class="n" data-rc></td></tr></tfoot></table></div>'
             + (f'<p class="lg">{limpa(ds["nota"])}</p>' if ds.get("nota") else "") + "</div>")
    cid = [c for c in ds.get("cidades", []) if isinstance(c, dict)]
    dist = ""
    if cid:
        lin = [[f"<b>{limpa(c['nome'])}</b>", n_(c["km_ida"]), n_(2 * c["km_ida"]), n_(2 * c["km_ida"] / kml),
                (rs(2 * c["km_ida"] / kml * g), round(2 * c["km_ida"] / kml * g, 2)), (br(2 * c["km_ida"] / vel, 1) + " h", round(2 * c["km_ida"] / vel, 2)),
                link(c.get("fonte"), "Ver rota") if c.get("fonte") else ""] for c in cid if num(c.get("km_ida"))]
        dist = H("Distâncias", pl("distâncias", (("Cidade", 20, 0), ("Km só ida", 13, 1), ("Km ida e volta", 14, 1), ("Litros", 12, 1),
                 ("Gasolina por viagem", 17, 1), ("Estrada, ida e volta", 14, 1), ("Fonte", 10, 0)), lin, busca=False, mw=760),
                 f"Conta com {br(kml)} km por litro, gasolina a {rs(g, 2)} e média de {br(vel)} km/h.")
    return H("Deslocamento e gasolina", calc_) + dist


def aparelhos_html(calc):
    """Famílias de aparelhos (quantidade, criticidade, quem faz) e, por tipo de visita, tempo, extra e horas por ano."""
    familias, tipos = vc.aparelhos(calc)
    if not familias:
        return ""
    h = lambda v, d=1: n_(v, d) if num(v) else ("", 0)  # noqa: E731
    lin = [[f"<b>{limpa(f['grupo'])}</b>", h(f["quantidade"], 0), limpa(f["criticidade"]).capitalize(), limpa(f["local"]), limpa(f["quem"]),
            h(f["preventiva_ano"], 0), h(f["corretiva_ano"], 0),
            (f"{br(f['falhas_mes'], 1)} ({f['falhas_faixa'][0]} a {f['falhas_faixa'][1]})", f["falhas_mes"]) if f.get("falhas_mes") is not None else ("", 0)]
           for f in familias]
    corpo = H("Aparelhos por família", pl("famílias de aparelhos", (("Família", 18, 0), ("Quantidade", 9, 1), ("Criticidade", 10, 0), ("Local", 13, 0),
              ("Quem faz", 18, 0), ("Preventiva, h por ano", 11, 1), ("Corretiva, h por ano", 11, 1), ("Falhas por mês", 10, 1)), lin, busca=False, mw=980),
              "Criticidade vem do edital e ajuda a priorizar o prazo de atendimento.")
    lin = []
    for x in tipos:
        lin.append([limpa(x["familia"]), limpa(x["quem"]), f"<b>{x['visita']}</b>", h(x["quantidade"], 0), h(x["vezes"], 1 if x["corretiva"] else 0),
                    h(x["por_dia"], 0), h(x["tempo"], 2), h(x["extra"], 2), h(x["horas_aparelho"], 2), h(x["horas_ano"], 0), h(x["dias_equipe"], 1)])
    corpo += H("Horas por tipo de visita", pl("tipos de visita", (("Família", 13, 0), ("Quem faz", 14, 0), ("Visita", 12, 0), ("Quantidade", 8, 1),
               ("Vezes por ano", 8, 1), ("Aparelhos por dia, por pessoa", 9, 1), ("Tempo, h por vez", 8, 1), ("Extra, h por vez", 8, 1),
               ("Horas por aparelho", 8, 1), ("Horas por ano", 7, 1), ("Dias de uma dupla", 8, 1)), lin, busca=False, mw=1180),
               "Horas por ano = quantidade × vezes por ano × (tempo + extra). Na corretiva, as vezes por ano são as falhas por aparelho. "
               "A visita maior entra no lugar da mensal daquele mês.")
    return corpo


def aba_equipamentos(calc):
    inv = calc["inventarios"]
    extra = aparelhos_html(calc)
    if not inv:
        return extra or vazio("Nenhum equipamento foi listado nesta análise.")
    corpo = fita([(br(t["total"]), html_esc(t["titulo"].partition(" (")[0]), html_esc(t.get("resumo") or t["titulo"].partition(" (")[2].rstrip(")")),
                   mi([(t["total"], "p1")], t["total"])) for t in inv[:4]])
    corpo += extra
    for t in inv:
        cols, n = t["cols"], len(t["cols"])
        pesos = [8 if tp == "num" else 14 if tp in ("chip", "filtro") else 30 for _, tp in cols]
        k = 100 / sum(pesos)
        larg = [round(p * k) for p in pesos]
        cs = tuple((nome, larg[i], 1 if tp == "num" else 0) for i, (nome, tp) in enumerate(cols))
        dest = t.get("destaque")
        lin = []
        for r in t["linhas"]:
            cel = []
            for i, x in enumerate(r[:n]):
                if cols[i][1] == "num" and num(x):
                    cel.append(n_(x, 0 if float(x).is_integer() else 1))
                else:
                    cel.append(limpa(x, True))
            if dest and num(r[dest["col"]]) and r[dest["col"]] >= dest["min"]:
                cel[dest["col"]] = (f"<b>{cel[dest['col']][0]}</b>", cel[dest["col"]][1])
            lin.append(cel)
        filtros = tuple(i for i, (_, tp) in enumerate(cols) if tp in ("filtro", "chip"))[:2]
        corpo += H(html_esc(t["titulo"]), pl(t["titulo"].lower(), cs, lin, filtros=filtros, soma=t["soma"][0] if t.get("soma") else None,
                   mw=max(620, 150 * n)), html_esc(t.get("resumo") or ""))
    return corpo


def horas_por_requisito(D, calc):
    hr = {}
    for e, h in zip(D.get("escopo", []), calc["horas"], strict=False):
        hr[e[3]] = hr.get(e[3], 0) + h / 12
    return hr


def aba_requisitos(D, calc):
    req = D.get("requisitos", [])
    if not req:
        return vazio("Nenhum requisito foi listado nesta análise.")
    hr = horas_por_requisito(D, calc)
    nr = {"Alto": 3, "Médio": 2, "Baixo": 1}
    cl = {"Alto": "ru", "Médio": "al", "Baixo": "ok"}
    ex = vc.exigencias_por_id(calc)
    lin = []
    for r in req:
        x = ex.get(r[0])
        sit = vc.exigencia(x) if x else ("", "nt")
        custos = ", ".join(limpa(c) for c in (x or {}).get("custos") or [])
        lin.append([limpa(r[1]), limpa(r[2]), limpa(r[6]), limpa(r[7]), (br(hr[r[0]], 1), round(hr[r[0]], 2)) if r[0] in hr else ("", 0),
                    (est(sit[1], sit[0]) if sit[0] else "") + (f'<br><small>{custos}</small>' if custos else ""),
                    limpa(r[3], True), (est(cl.get(r[8], "nt"), r[8]), nr.get(r[8], 0))])
    return H("Requisitos", pl("requisitos", (("Grupo", 9, 0), ("O que o edital pede", 28, 0), ("Quando", 9, 0), ("Precisa de", 12, 0),
             ("Horas por mês", 7, 1), ("Na conta?", 17, 0), ("Onde está", 12, 0), ("Risco", 6, 0)), lin, filtros=(0, 7), soma=4, mw=1300, dec=1),
             "Cada exigência ligada às horas por mês das atividades que a cumprem. "
             "Exigência de execução sem atividade e sem linha de custo aparece em vermelho: margem positiva não prova que ela está paga.")


def aba_escopo(D, calc):
    esc = D.get("escopo", [])
    if not esc:
        return vazio("Nenhuma atividade foi listada nesta análise.")
    horas = calc["horas"]
    mx = max(horas) or 1
    un_ = lambda q, u: f"{br(q, 0 if float(q).is_integer() else 1)} {limpa(u if q == 1 else plural(u))}" if num(q) else ""  # noqa: E731
    lin = []
    for e, h in zip(esc, horas, strict=False):
        lin.append([e[1], limpa(e[2]), n_(e[4]) if num(e[4]) else ("", 0), (un_(e[5], e[6]), e[5] if num(e[5]) else 0),
                    n_(e[7], 2 if num(e[7]) and e[7] % 1 else 0) if num(e[7]) else ("", 0),
                    (f'<i class="hb" style="width:{h / mx * 54:.0f}px"></i>{br(h)}', round(h, 2)), limpa(e[8] if len(e) > 8 else ""),
                    limpa(e[9] if len(e) > 9 else "")])
    corpo = H("Escopo e carga", pl("atividades", (("Tipo", 10, 0), ("Atividade", 27, 0), ("Vezes por ano", 7, 1), ("Quantidade", 10, 1),
              ("Horas cada vez", 7, 1), ("Horas por ano", 11, 1), ("Quem faz", 12, 0), ("Instrumentos", 16, 0)), lin, filtros=(0, 6), soma=5, mw=1180),
              "Horas por ano = vezes por ano × quantidade × horas cada vez. O total acompanha a busca e os filtros.")
    if D.get("escopo_na"):
        corpo += f'<p class="lg">Fora do escopo: {limpa(D["escopo_na"])}</p>'
    return corpo


def aba_dimensionamento(D, calc):
    n = calc["num"]
    cores = {"Programada": ("Preventiva", "p1"), "Não programada": ("Corretiva", "p2"), "Indireta": ("Gestão, relatórios e outras", "p3")}
    partes = [(cores[k][0], calc["carga"][k][1], cores[k][1]) for k in cores if calc["carga"].get(k, [0, 0])[1] > 0]
    if n["folga"] > 0:
        partes.append(("Folga", n["folga"], "p5"))
    total = max(n["disp"], n["req"]) or 1
    barra = ('<div class="cx"><div class="ba" role="img" aria-label="Horas por mês: '
             + ", ".join(f"{a} {br(v, 1)}" for a, v, _ in partes) + '.">'
             + "".join(f'<i class="{c}" style="width:{v / total * 100:.2f}%"></i>' for _, v, c in partes)
             + '</div><ul class="le">' + "".join(f'<li><i class="{c}"></i>{a} <b>{br(v, 1)} h</b></li>' for a, v, c in partes) + "</ul></div>")
    corpo = H("Horas por mês", barra)
    funcoes = vc.por_funcao(calc)
    cf = [] if funcoes else (D.get("carga_funcao") or [])
    if funcoes:
        lin = []
        for f in funcoes:
            uso = (f'<i class="uso"><u class="p1" style="width:{min(100, f["precisa"] / f["tem"] * 100):.0f}%"></u></i>{f["precisa"] / f["tem"] * 100:.0f}%',
                   round(f["precisa"] / f["tem"], 3)) if f["tem"] else ("", 0)
            lin.append([f"<b>{limpa(f['funcao'])}</b>", n_(f["pessoas"], 0 if float(f["pessoas"]).is_integer() else 1), n_(f["precisa"], 1), n_(f["tem"], 1), uso,
                        n_(f["pessoas_pede"], 0) if f["pessoas_pede"] is not None else ("", 0),
                        n_(f["minimo"], 0) if f["minimo"] is not None else ("", 0), est(f["classe"], f["texto"])])
        corpo += H("Horas por função", pl("horas por função", (("Função", 14, 0), ("Pessoas", 8, 1), ("Precisa por mês, h", 12, 1), ("Tem por mês, h", 12, 1),
                   ("Uso", 18, 0), ("Pessoas que a carga pede", 10, 1), ("Mínimo do edital", 8, 1), ("Situação", 18, 0)), lin, busca=False, mw=860),
                   "Horas que cada função faz por mês contra o que a equipe dá. O trabalho de 'técnico ou ajudante' se divide entre os dois, "
                   "e tarefa em dupla conta as horas das duas pessoas. " + limpa(vc.explicacao_funcoes(funcoes)) + " " + vc.limita(calc))
    mes_lin, mes_txt = vc.meses(calc)
    if mes_lin:
        mx = max(m["horas"] for m in mes_lin) or 1
        lin = []
        for m in mes_lin:
            barra_h = f'<i class="hb" style="width:{m["horas"] / mx * 54:.0f}px"></i>{br(m["horas"])}'
            lin.append([(f"<b>Mês {m['mes']}</b>" if m["pesado"] else f"Mês {m['mes']}", m["mes"]), ", ".join(m["visitas"]) or "só a rotina",
                        n_(m["preventiva"], 0), (barra_h, m["horas"]), n_(m["tem"], 0), n_(m["folga"], 0), est(m["classe"], m["texto"])])
        corpo += H("Mês a mês", pl("meses do ano", (("Mês", 9, 1), ("Visita do mês", 18, 0), ("Preventiva, h", 13, 1), ("Horas do mês", 20, 1),
                   ("Horas da equipe", 14, 1), ("Folga, h", 12, 1), ("Situação", 14, 0)), lin, busca=False, mw=720),
                   limpa(mes_txt) + " " + limpa(vc.primeiro_ciclo(calc)))
    elif vc.primeiro_ciclo(calc):
        corpo += f'<p class="lg">{limpa(vc.primeiro_ciclo(calc))}</p>'
    ag_lin, ag_txt = vc.agenda(calc)
    if ag_lin:
        lin = [[f"<b>{limpa(p['profissional'])}</b>", limpa(p["funcao"]), n_(p["horas"], 0), n_(p["dias"], 0), p["ultimo"],
                est("al", "trava a agenda") if p["trava"] else (est("nt", "plantão") if p["plantao"] else "")] for p in ag_lin]
        corpo += H("Agenda por profissional, primeiro mês", pl("agenda do primeiro mês", (("Profissional", 22, 0), ("Função", 16, 0), ("Horas no mês", 14, 1),
                   ("Dias com serviço", 14, 1), ("Último dia", 16, 0), ("Obs.", 18, 0)), lin, busca=False, mw=640),
                   " ".join(limpa(f) for f in ag_txt))
    if cf:
        lin = []
        for x in cf:
            nec, tem = x.get("horas_necessarias"), x.get("horas_tem")
            uso = (f'<i class="uso"><u class="p1" style="width:{min(100, nec / tem * 100):.0f}%"></u></i>{nec / tem * 100:.0f}%', round(nec / tem, 3)) \
                if num(nec) and num(tem) and tem else (limpa(x.get("papel", "")) if not num(nec) else "sem horas de campo", 0)
            lin.append([f"<b>{limpa(x['funcao'])}</b>", (br(nec) + " h", nec) if num(nec) else ("", 0),
                        (br(tem) + " h", tem) if num(tem) else ("", 0), uso])
        corpo += H("Horas por função", pl("horas por função", (("Função", 26, 0), ("Precisa por mês", 16, 1), ("Tem por mês", 16, 1), ("Uso", 42, 0)),
                   lin, busca=False, mw=620), "Nas tarefas em dupla, as horas se dividem entre as duas pessoas.")
    corpo += semana(D.get("semana_tipica"))
    eq = D.get("equipe", [])
    if eq:
        lin = [[f"<b>{limpa(q[0])}</b>", n_(q[1], 0 if float(q[1]).is_integer() else 1) if num(q[1]) else ("", 0),
                n_(q[1] * (q[2] - q[3])) if num(q[1]) and num(q[2]) and num(q[3]) and q[2] else ("", 0), limpa(q[4] if len(q) > 4 else "")] for q in eq]
        corpo += H("Equipe", pl("equipe", (("Função", 24, 0), ("Pessoas", 12, 1), ("Horas úteis por mês", 16, 1), ("Papel", 48, 0)), lin,
                   busca=False, mw=680), limpa(D.get("conclusao_equipe", ["", "", ""])[2] if len(D.get("conclusao_equipe", [])) > 2 else ""))
    corpo += testes(D, calc)
    prof = D.get("profissionais") or []
    if prof:
        corpo += H("Profissionais que o edital exige", pl("profissionais", (("Profissional", 16, 0), ("Especialidade", 13, 0), ("Conselho", 8, 0),
                   ("Quando cobra", 13, 0), ("Participa do serviço?", 17, 0), ("Situação", 12, 0), ("O que falta", 21, 0)),
                   [[f"<b>{limpa(x.get('profissional', ''))}</b>", limpa(x.get("especialidade", "")), limpa(x.get("conselho", "")),
                     limpa(x.get("quando_cobra", "")), limpa(x.get("participa", "")), est(SIT_PROF.get(x.get("situacao"), "nt"), x.get("situacao", "")),
                     limpa(x.get("falta", ""))] for x in prof], busca=False, mw=900),
                   "Quando o edital fixa a equipe mínima, ela vale no lugar da estimativa, e a conta mostra se dá conta.")
    pr = D.get("premissas", [])
    if pr:
        corpo += H("O que foi considerado", pl("o que foi considerado", (("O que foi considerado", 38, 0), ("Valor", 17, 0), ("Origem", 19, 0), ("Quanto pesa", 26, 0)),
                   [[limpa(a), limpa(b), origem(c), limpa(d)] for a, b, c, d in (p[:4] for p in pr)], filtros=(2,)))
    return corpo


def semana(s):
    if not isinstance(s, dict) or not s.get("equipes"):
        return ""
    cel = lambda k: f'<td><i class="{MOMENTOS.get(k, ("", "p0"))[1]}"></i>{MOMENTOS.get(k, (html_esc(str(k)), ""))[0]}</td>'  # noqa: E731
    linhas = "".join(
        f'<tr><th scope="rowgroup" rowspan="2">{limpa(e["nome"])}</th><th scope="row">Manhã</th>' + "".join(cel(d[0]) for d in e["dias"])
        + '</tr><tr><th scope="row">Tarde</th>' + "".join(cel(d[1]) for d in e["dias"]) + "</tr>" for e in s["equipes"])
    return H("Uma semana típica", '<div class="tw"><table class="ag" style="min-width:720px"><thead><tr><th class="pd" scope="col" colspan="2" style="width:20%">Equipe</th>'
             + "".join(f'<th class="pd" scope="col">{d}</th>' for d in ("Segunda", "Terça", "Quarta", "Quinta", "Sexta"))
             + f"</tr></thead><tbody>{linhas}</tbody></table></div>", limpa(s.get("nota", "")))


def testes(D, calc):
    te = D.get("testes_equipe") or []
    if te:
        lin = [[limpa(t[0]), limpa(t[1]), limpa(t[2]), f'{est(SIT_EQUIPE.get(t[3], "nt"), t[3])} {limpa(t[4] if len(t) > 4 else "")}'] for t in te]
        return H("A equipe aguenta?", pl("testes", (("Teste", 32, 0), ("Precisa", 14, 1), ("Tem", 12, 1), ("Resultado", 42, 0)), lin, busca=False, mw=680))
    t = D.get("testes") or {}
    lin = []
    ciclo = t.get("ciclo")
    if ciclo and len(ciclo) >= 3 and num(ciclo[1]) and num(ciclo[2]):
        lin.append([limpa(ciclo[0]), f"{br(ciclo[1])} h", f"{br(ciclo[2])} h", est("ok" if ciclo[2] >= ciclo[1] else "ru", "cabe" if ciclo[2] >= ciclo[1] else "não cabe")])
    sla = t.get("sla")
    if sla and len(sla) >= 4 and sla[3]:
        lin.append([limpa(sla[0]), limpa(sla[1]), limpa(sla[2]), f'{est("ok" if sla[3] == "Atende" else "al", sla[3])} {limpa(sla[4] if len(sla) > 4 else "")}'])
    return H("A equipe aguenta?", pl("testes", (("Teste", 32, 0), ("Precisa", 14, 0), ("Tem", 12, 0), ("Resultado", 42, 0)), lin, busca=False, mw=680)) if lin else ""


def cotacoes_html(D):
    cot = D.get("cotacoes")
    pecas = (cot or {}).get("pecas") or []
    if not pecas:
        return "", {}
    conf = {"exata": ("ok", "Peça exata"), "parecida": ("al", "Parecida"), "a_cotar": ("nt", "Estimativa"), "estimativa": ("nt", "Estimativa")}
    quem = {"verba": "verba de peças", "mensalidade": "mensalidade", "edital não diz": "edital não diz"}
    qc = {"verba": "d", "mensalidade": "b", "edital não diz": "p"}

    def menor(p):
        ps = [x["preco"] for x in p.get("lojas") or [] if num(x.get("preco"))]
        return p["menor_preco"] if num(p.get("menor_preco")) else (min(ps) if ps else None)

    def lojas(p):
        ls = sorted([x for x in p.get("lojas") or [] if num(x.get("preco"))], key=lambda x: x["preco"])
        if not ls:
            return "Sem loja com preço aberto. Entra pela estimativa."
        itens = ""
        for x in ls:
            nota = [s for s in (x.get("como") if x.get("como") == "busca" else "", f"frete {rs(x['frete'], 2)}" if num(x.get("frete")) else "",
                                f"prazo {br(x['prazo_dias'])} dias" if num(x.get("prazo_dias")) else "", dia_mes(x.get("data"))) if s]
            itens += f'<li>{link(x.get("url"), html_esc(str(x.get("loja", "loja"))))} <b>{rs(x["preco"], 2)}</b>' + (f' <small>{html_esc(" · ".join(nota))}</small>' if nota else "") + "</li>"
        return f'<ul class="lj">{itens}</ul>'

    lin, est_por_peca = [], {}
    for p in pecas:
        m, e = menor(p), p.get("estimativa")
        est_por_peca[p["peca"]] = e if num(e) else m
        tipo = conf.get(p.get("tipo"), ("nt", "Estimativa"))
        lin.append([html_esc(str(p.get("grupo", ""))), f"<b>{limpa(p['peca'])}</b>", limpa(p.get("serve_em", "")),
                    (str(p["quantidade"]), p["quantidade"]) if num(p.get("quantidade")) else ("", 0),
                    (rs(m, 2), m) if m else ("", 0), (f"<b>{rs(e, 2)}</b>", e) if num(e) else ("", 0), lojas(p),
                    f'<span class="st {tipo[0]}">{tipo[1]}</span>',
                    f'<span class="or {qc.get(p.get("quem_paga"), "p")}">{quem.get(p.get("quem_paga"), html_esc(str(p.get("quem_paga") or "")))}</span>'])
    com = [p for p in pecas if menor(p)]
    lojas_n = len({str(x.get("loja", "")).split(",")[0] for p in com for x in p.get("lojas") or [] if num(x.get("preco"))})
    exatas = sum(1 for p in com if p.get("tipo") == "exata")
    return (lin, (len(pecas), len(com), lojas_n, exatas, cot.get("observacao"), cot.get("data"))), est_por_peca


def aba_pecas(D, preco):
    corpo = ""
    res, est_por_peca = cotacoes_html(D)
    v = conta_preco(preco)
    verba_v = (D.get("verba_pecas") or {}).get("valor_anual") or v.get("verba")
    if res:
        lin, (n, com, lj, ex, obs, data) = res
        cart = [(str(n), "Peças pesquisadas", "com loja, link e data", ""),
                (str(com), "Com preço em loja", f"{lj} lojas, {ex} com a peça exata", mi([(com, "p1")], n)),
                (str(n - com), "Entram como estimativa", "sem loja com preço aberto", mi([(n - com, "p0")], n))]
        mais = max(est_por_peca.items(), key=lambda kv: kv[1] or 0, default=None)
        if verba_v and mais and mais[1]:
            cart.append((rs(verba_v), "Verba de peças por ano", f"a mais cara ({limpa(mais[0])}) leva {mais[1] / verba_v * 100:.0f}% dela", mi([(mais[1], "p4")], verba_v)))
        corpo += fita(cart)
        data_t = f"Consulta em {str(data)[8:10]}/{str(data)[5:7]}/{str(data)[:4]}. " if data and re.match(r"\d{4}-\d{2}-\d{2}", str(data)) else ""
        corpo += H("Preços pesquisados na internet", pl("preços de peças", (("Grupo", 9, 0), ("Peça", 15, 0), ("Serve em", 12, 0), ("Qtd.", 6, 1),
                   ("Menor preço", 8, 1), ("Estimativa", 8, 1), ("Lojas e preços", 24, 0), ("Confiança", 8, 0), ("Quem paga", 10, 0)), lin,
                   filtros=(0, 7, 8), mw=1340), data_t + limpa(obs or "") + ' "Parecida" pede confirmar o modelo na placa do equipamento.')
    vb = D.get("verba_pecas") or {}
    trocas = [t for t in vb.get("trocas", []) if isinstance(t, dict) and (num(t.get("estimativa")) or num(est_por_peca.get(t.get("peca"))))]
    if verba_v and trocas:
        lin = ""
        for t in trocas:
            e = t["estimativa"] if num(t.get("estimativa")) else est_por_peca[t["peca"]]
            lin += (f'<tr><td>{limpa(t["peca"])}</td><td class="n">{rs(e, 2)}</td><td class="n"><input type="number" min="0" max="99" value="{int(t.get("quantidade") or 0)}" '
                    f'data-vb="{e:.2f}" aria-label="Quantidade: {html_esc(str(t["peca"]))}"></td><td class="n"></td></tr>')
        corpo += H("O que a verba de um ano compra", '<div class="cx vb"><div class="tw"><table style="min-width:560px"><thead><tr><th class="pd" style="width:50%">Peça</th>'
                   '<th class="pd n">Estimativa</th><th class="pd n">Quantidade</th><th class="pd n">Total</th></tr></thead><tbody>' + lin + "</tbody></table></div>"
                   '<div class="vs"><span>Uso da verba</span><b data-vp></b><i class="mi"><u class="p1" data-vw></u></i><small data-vr></small></div></div>',
                   limpa(vb.get("nota") or "As quantidades são um exemplo quando o edital não traz histórico de trocas. Mude para testar."))
    pecas = D.get("pecas", [])
    if pecas:
        pg = {"Cobrado à parte": '<span class="or d">verba de peças</span>', "Incluído no preço": '<span class="or b">mensalidade</span>',
              "Edital não diz": '<span class="or p">edital não diz</span>'}
        corpo += H("Quem paga o quê", pl("peças e materiais", (("Peça ou material", 21, 0), ("Tipo", 8, 0), ("Quem paga", 12, 0), ("Como funciona", 36, 0), ("Atenção", 23, 0)),
                   [[limpa(p[0]), html_esc(str(p[1])), pg.get(p[3], limpa(p[3])), limpa(p[7], True), limpa(p[8])] for p in pecas], filtros=(1, 2), mw=1000))
    return corpo or vazio("Nenhuma peça ou material foi listado nesta análise.")


def aba_pontos(D):
    corpo = ""
    pts = D.get("pontos", [])
    if pts:
        corpo += H("Pontos de atenção", pl("pontos de atenção", (("Tipo", 13, 0), ("O que está em aberto", 33, 0), ("O que afeta", 15, 0),
                   ("O que fazer", 18, 0), ("Até quando", 9, 0), ("Onde está", 12, 0)),
                   [[TIPOS_PONTO.get(p[1], limpa(p[1])), limpa(p[2]), limpa(p[4]), limpa(p[5]), limpa(p[6]), limpa(p[3], True)] for p in pts],
                   filtros=(0,), mw=1040))
    ct = [c for c in D.get("contradicoes", []) if isinstance(c, dict)]
    if ct:
        corpo += H("Onde o edital se contradiz", pl("contradições", (("Assunto", 11, 0), ("Uma leitura", 18, 0), ("Outra leitura", 18, 0), ("Diferença no custo", 21, 0),
                   ("O que a conta usa", 15, 0), ("Onde está", 17, 0)),
                   [[f"<b>{limpa(c.get('assunto', ''))}</b>", limpa(c.get("leitura_a", "")), limpa(c.get("leitura_b", "")), limpa(c.get("custo", "")),
                     limpa(c.get("conta_usa", "")), limpa(c.get("fonte", ""), True)] for c in ct], busca=False, mw=1040))
    tm = [t for t in D.get("temas", []) if isinstance(t, dict)]
    if tm:
        corpo += H("Termo de referência contra minuta do contrato: 14 temas", pl("temas", (("Tema", 12, 0), ("O termo diz", 22, 0), ("O contrato diz", 18, 0),
                   ("Situação", 10, 0), ("O que muda", 20, 0), ("O que a conta usa", 18, 0)),
                   [[f"<b>{limpa(t.get('tema', ''))}</b>", limpa(t.get("termo", t.get("tr", ""))), limpa(t.get("contrato", t.get("min", ""))),
                     est(*SITUACOES.get(t.get("situacao"), ("nt", t.get("situacao", "")))), limpa(t.get("efeito", "")), limpa(t.get("uso", ""))] for t in tm],
                   filtros=(3,), mw=1100), "Onde os dois documentos divergem, a conta usa uma leitura e mostra a outra.")
    return corpo or vazio("Nenhum ponto de atenção foi listado nesta análise.")


def aba_documentos(D):
    docs = D.get("documentos", [])
    if not docs:
        return vazio("Nenhum documento foi listado nesta análise.")
    req = D.get("requisitos", [])
    lin = []
    for d in docs:
        tipo = str(d[2] or "")
        qtd = sum(1 for r in req if tipo and re.search(rf"\b{re.escape(tipo)}\b", str(r[3]))) if tipo else 0
        pag = d[5] if len(d) > 5 and num(d[5]) else None
        lin.append([limpa(d[1]), html_esc(TIPOS_DOC.get(tipo, tipo)), (str(int(pag)), pag) if pag else ("", 0), (str(qtd), qtd) if qtd else ("", 0), limpa(d[3], True), limpa(d[4])])
    corpo = H("Documentos lidos", pl("documentos", (("Documento", 38, 0), ("Tipo", 12, 0), ("Páginas lidas", 10, 1), ("Requisitos que saíram dele", 14, 1),
              ("De onde veio", 15, 0), ("Data", 11, 0)), lin, busca=False, soma=2, mw=820), "Um requisito pode sair de mais de um documento.")
    fal = D.get("documentos_faltam") or []
    if fal:
        corpo += H("Citados e não publicados", pl("documentos que faltam", (("Documento", 40, 0), ("Quem cita", 22, 0), ("Como a conta resolveu", 38, 0)),
                   [[limpa(x[0]), limpa(x[1]), limpa(x[2])] for x in fal], busca=False, mw=680))
    return corpo


def aba_parametros(D, calc, preco):
    base = vc.base_analise(D, calc, preco)
    corpo = H("Base desta análise", pl("base da análise", (("Item", 26, 0), ("Valor", 74, 0)), [[f"<b>{limpa(k)}</b>", limpa(v)] for k, v in base],
              busca=False, mw=560), "Até quando a análise vale, com que versões foi feita, o que foi refeito e o que mudou desde a rodada anterior.")
    pcarga = calc.get("parametros") or {}
    if pcarga:
        lin = [[limpa(p.get("rotulo") or c), n_(p["valor"], 2 if isinstance(p["valor"], float) and p["valor"] % 1 else 0) if num(p["valor"]) else limpa(p["valor"]),
                limpa(p.get("unidade", "")), limpa({"edital": "edital", "card": "ajuste neste card", "tipo_servico": "tipo de serviço", "grupo": "padrão do grupo",
                                                     "reserva": "reserva da skill (a confirmar)"}.get(p.get("origem"), p.get("origem", "")))] for c, p in sorted(pcarga.items()) if c.startswith(("preventiva.", "corretiva.", "equipe."))]
        corpo += H("Parâmetros da conta de carga", pl("parâmetros da carga", (("Parâmetro", 44, 0), ("Valor", 14, 1), ("Unidade", 24, 0), ("De onde veio", 18, 0)),
                   lin, filtros=(3,), mw=760), "Ordem de quem vale mais: edital, ajuste neste card, tipo de serviço, padrão do grupo e, por último, a reserva da skill.")
    par = (preco or {}).get("parametros") or []
    if par:
        corpo += H("Parâmetros usados", pl("parâmetros", (("Grupo", 14, 0), ("Parâmetro", 30, 0), ("Valor usado", 16, 1), ("Unidade", 20, 0), ("De onde veio", 20, 0)),
                   [[limpa(p.get("grupo", "")), f"<b>{limpa(p.get('nome', ''))}</b>", limpa(p.get("valor", "")), limpa(p.get("unidade", "")), limpa(p.get("origem", ""))]
                    for p in par], filtros=(0, 4), mw=900), "Ordem de quem vale mais: edital, ajuste neste card, tipo de serviço, padrão do grupo.")
    else:
        corpo += H("Parâmetros usados", vazio("Sem registro dos parâmetros nesta análise."))
    ver = (preco or {}).get("versoes") or []
    if ver:
        corpo += H("Versões usadas", pl("versões", (("O que foi usado", 24, 0), ("Versão nesta análise", 34, 0), ("Dá para refazer?", 14, 0), ("O que falta", 28, 0)),
                   [[f"<b>{limpa(x.get('o_que', ''))}</b>", limpa(x.get("versao") or "sem registro"),
                     est(x.get("situacao") if x.get("situacao") in SIT_VERSAO else "ru", SIT_VERSAO.get(x.get("situacao"), "falta")), limpa(x.get("falta", ""))] for x in ver],
                   busca=False, mw=820), "A análise aponta o número da versão, e o conteúdo fica guardado na origem. O texto da IA sai parecido, não idêntico.")
    else:
        corpo += H("Versões usadas", vazio("Sem registro das versões nesta análise."))
    corpo += H("Controles de integridade", pl("controles", (("Verificação", 66, 0), ("Ocorrências", 14, 1), ("Situação", 20, 0)),
               [[limpa(c[0]), n_(c[1]), est("ok" if c[2] == "OK" else "al", "tudo certo" if c[2] == "OK" else "conferir")] for c in calc["checks"]], busca=False, mw=560))
    return corpo


# ---------------------------------------------------------------- página
def dados_da_pagina(D, calc, inventarios, preco, rota_chave):
    chaves = ("ident", "conclusao", "justificativa", "condicoes", "riscos", "decisoes", "conclusao_equipe", "testes", "base_carga", "equipe",
              "escopo_na", "pilulas", "prazos", "kpis_extras")
    dados = {
        "D": {k: D.get(k) for k in chaves}, "num": calc["num"], "carga": calc["carga"], "ciclo": calc["ciclo"], "inventarios": inventarios,
        "chave": rota_chave, "preco": None, "desloc": None, "verba": None,
    }
    if preco and (preco.get("valores") or {}).get("teto"):
        dados["preco"] = {k: preco.get(k) for k in ("abas", "nomes", "valores", "entradas", "caixa")}
    ds = D.get("deslocamento")
    if isinstance(ds, dict):
        via = [x for x in D.get("viabilidade", []) if isinstance(x, dict)]
        modos, titulos = modos_deslocamento(ds, via)
        dados["desloc"] = {"modos": modos, "titulos": titulos}
    vb = D.get("verba_pecas")
    if isinstance(vb, dict) and num(vb.get("valor_anual")):
        dados["verba"] = {"valor": vb["valor_anual"]}
    elif preco and num((preco.get("valores") or {}).get("verba")) and (D.get("verba_pecas") or {}).get("trocas"):
        dados["verba"] = {"valor": preco["valores"]["verba"]}
    return dados


def render(D, calc, *, rota="", preco=None):
    from fontes import fontes_do_painel
    from relatorio import encontrar_marcadores_html, formatar_estrutura

    D = formatar_estrutura(D, calc)
    calc = {**calc, "inventarios": formatar_estrutura(calc["inventarios"], calc)}
    preco = preco if isinstance(preco, dict) else None
    titulo, selos, linha1, linha2 = resposta(D, calc, preco)
    ncot = len((D.get("cotacoes") or {}).get("pecas") or []) or len(D.get("pecas", []))
    contagens = {3: sum(t["total"] for t in calc["inventarios"]), 4: len(D.get("requisitos", [])), 5: len(D.get("escopo", [])),
                 7: ncot, 8: len(D.get("pontos", [])), 9: len(D.get("documentos", []))}
    corpo = (aba_resumo(D, calc, preco), aba_preco(D, preco), aba_servico(D, calc), aba_equipamentos(calc), aba_requisitos(D, calc),
             aba_escopo(D, calc), aba_dimensionamento(D, calc), aba_pecas(D, preco), aba_pontos(D), aba_documentos(D), aba_parametros(D, calc, preco))
    navegacao = "".join(
        f'<button type="button" data-pa="{i}" aria-pressed="{"true" if i == 0 else "false"}">{t}'
        + (f"<span>{br(contagens[i])}</span>" if contagens.get(i) else "") + "</button>" for i, t in enumerate(ABAS))
    paineis = "".join(f'<div class="pa" data-p="{i}"{"" if i == 0 else " hidden"}>{c}</div>' for i, c in enumerate(corpo))
    dados = dados_da_pagina(D, calc, calc["inventarios"], preco, D.get("id", "analise"))
    codigo = ("const DADOS=" + json.dumps(dados, ensure_ascii=False).replace("</", "<\\/") + ";\n" + JS_CALC + "\n" + JS_APP)
    pagina = (
        '<!doctype html><html lang="pt-BR" data-tema="claro"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html_esc(D.get('titulo_pagina', 'Análise de manutenção'))}</title><style>{CSS}</style></head><body>"
        f'<header><div class="in"><h1>{html_esc(titulo)}</h1>{selos}<button type="button" class="te">Modo escuro</button>'
        f"<p>{linha1}</p>" + (f"<p>{linha2}</p>" if linha2 else "") + "</div></header>"
        f'<nav aria-label="Abas do painel"><div class="in">{navegacao}</div></nav>'
        f'<main id="painel">{paineis}</main><script>\n{codigo}</script></body></html>')
    pagina = pagina.replace('<main id="painel">', fontes_do_painel(dados, rota) + '<main id="painel">', 1)
    sobrando = encontrar_marcadores_html(pagina)
    if sobrando:
        raise ValueError(f"Marcadores não preenchidos no painel HTML: {', '.join(sobrando)}")
    return pagina


def build(D, calc, destino, *, rota="", preco=None):
    html = render(D, calc, rota=rota, preco=preco)
    with open(destino, "w", encoding="utf-8") as arq:
        arq.write(html)
