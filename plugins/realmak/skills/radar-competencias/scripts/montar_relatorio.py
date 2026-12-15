#!/usr/bin/env python3
"""Consolida, valida e monta o relatório HTML da skill radar-competencias (só biblioteca padrão).

Uso:
  python3 montar_relatorio.py PASTA                  # consolida PASTA/*.json em dados.json, valida e grava PASTA/radar-competencias.html
  python3 montar_relatorio.py PASTA --validar        # só consolida e valida (dados.json)
  python3 montar_relatorio.py PASTA --saida arq.html [--uso interno|externo]

Entradas em PASTA:
  combinacao.json   saída de buscar_combinacao.py (empresas, contratos resumidos, região, período)
  evidencias.json   provas lidas e conferidas: {"<cnpj>": {"<servico>": [prova, ...], "_responsavel_tecnico": {"nome": "...", "registro": "..."}}}
                    prova = {tipo: atestado|cat|parecer_aceite|contrato|resumo_contrato, escopo: empresa|responsavel_tecnico,
                             subcontratado: bool, recusado: {motivo, pagina, trecho}|null, porte: {valor, unidade, pagina, trecho}|null,
                             fonte: {rotulo, url, pagina}, uf_origem, origem?: "cerebro"|"conlicitacao"}
                    O nível NÃO é escrito à mão: sai de provas.py (contrato com subcontratação não vira "Provado").
  conclusao.json    {"resposta": [até 3 frases], "pedido": "texto curto do pedido", "uso": "interno|externo",
                     "empresas_comparadas": [{"cnpj": "...", "nome": "...", "nome_informado": "..."}],
                     "fichas": {"<cnpj>": {"o_que_prova": "...", "o_que_falta": "...", "melhor_prova": {"rotulo": "...", "url": "..."}}},   (até 5)
                     "completam_obs": {"<cnpjA>+<cnpjB>": "texto"}, "nao_confirmado": [{"item": "...", "caminho": "..."}]}  (até 5)

Regras que a validação aplica (erro = o relatório não sai):
  - resposta de 1 a 3 frases; no máximo 10 empresas na matriz, 5 fichas e 5 linhas de "não deu para confirmar";
  - nenhuma célula da matriz sem fonte: nível acima de "Não achado" exige fonte com link; "Não achado" diz onde se buscou;
  - porte sempre com trecho (e página, quando vem de documento lido);
  - com região fechada em UF, só entra empresa que disputa nessas UFs;
  - fora do relatório: preço, margem, sócios, CPF, endereço, custo da execução. Uso externo não aceita fonte interna (Cérebro, ConLicitação).
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import provas  # noqa: E402

MODELO = os.path.join(AQUI, "..", "assets", "modelo-relatorio.html")
PROIBIDAS = {"preco", "preço", "margem", "socios", "sócios", "custo", "custo_execucao", "desconto", "lance", "cpf", "endereco", "endereço"}
CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
CLASSE = {"Provado": "n-provado", "Contratado": "n-contratado", "Indício": "n-indicio", "Não achado": "n-nao"}
FONTES_INTERNAS = {"cerebro", "conlicitacao"}
# Texto para quem lê o relatório (ver references/guia-de-texto.md): frase de até 25 palavras e sem jargão.
JARGAO = ["exequib", "diligência", "homologa", "adjudica", "habilitação", "inabilita", "atestado de capacidade", "acervo técnico",
          r"\bCAT\b", r"\bART\b", r"\bRT\b", "PNCP", r"\bAPI\b", "captcha", r"\bOCR\b", "gargalo", "player", "expertise",
          "ressalta-se", "supracitad", r"no âmbito d"]
MAX_PALAVRAS_FRASE = 25


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def fmt_cnpj(c: str) -> str:
    c = re.sub(r"\D", "", c or "").zfill(14)
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"


def ler(pasta: str, nome: str, obrigatorio=True):
    arq = os.path.join(pasta, nome)
    if not os.path.exists(arq):
        if obrigatorio:
            raise SystemExit(f"Falta {arq}")
        return None
    with open(arq, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- consolidação
def evidencia_do_resumo(c: dict) -> dict:
    """Contrato achado na busca: só o resumo do objeto, então vale Indício (ou subcontratado)."""
    porte = c.get("porte")
    return {
        "tipo": "resumo_contrato",
        "escopo": "empresa",
        "subcontratado": c.get("como") == "subcontratada" or bool(c.get("subcontratada_cnpj")),
        "porte": ({"valor": porte["valor"], "unidade": porte["unidade"], "trecho": porte["trecho"], "origem": "resumo"} if porte else None),
        "fonte": {"rotulo": f"Contrato {c.get('numero') or ''} do {c.get('orgao') or 'órgão'} ({c.get('uf') or '?'}), resumo no PNCP".replace("  ", " "), "url": c.get("link")},
        "uf_origem": c.get("uf"),
        "fora_da_regiao": bool(c.get("fora_da_regiao")),
    }


def consolidar(pasta: str, uso: str | None = None) -> dict:
    comb = ler(pasta, "combinacao.json")
    evid = ler(pasta, "evidencias.json", obrigatorio=False) or {}
    concl = ler(pasta, "conclusao.json")
    par = comb["parametros"]
    chaves = par["servicos"]
    regiao = set(par["regiao"]["ufs"]) if par["regiao"]["tipo"] == "uf" else None
    escolha = comb["escolha"]
    ordem = list(dict.fromkeys(escolha["matriz"] + escolha.get("comparadas", [])))
    buscado_em = (comb.get("gerado_em") or "")[:10]
    uso = uso or concl.get("uso") or "interno"

    empresas = []
    niveis_por_empresa: dict[str, dict[str, str]] = {}
    for cnpj in ordem:
        e = comb["empresas"].get(cnpj, {})
        celulas = {}
        for ch in chaves:
            ev = list((evid.get(cnpj) or {}).get(ch, []))
            resumo = [evidencia_do_resumo(c) for c in ((e.get("servicos") or {}).get(ch) or {}).get("contratos", [])]
            todas = ev + [r for r in resumo if r["fonte"]["url"]]
            cel = provas.celula(todas, None)
            cel["evidencias"] = todas
            if cel["nivel"] == "Não achado":
                cel["onde_buscou"] = f"PNCP, contratos, {par['periodo']['inicio']} a {par['periodo']['fim']}, consultado em {buscado_em}"
            origem_fora = next((x for x in todas if provas.nivel_da_evidencia(x) == cel["nivel"] and (x.get("fora_da_regiao"))), None)
            cel["fora_da_regiao"] = bool(origem_fora) and bool(regiao)
            cel["uf_origem"] = (origem_fora or {}).get("uf_origem") if origem_fora else None
            celulas[ch] = cel
        niveis_por_empresa[cnpj] = {ch: celulas[ch]["nivel"] for ch in chaves}
        empresas.append({
            "cnpj": cnpj, "nome": e.get("nome") or cnpj, "celulas": celulas,
            "ufs_atuacao": sorted((e.get("ufs") or {}).keys()), "disputa_na_regiao": e.get("disputa_na_regiao", True),
            "responsavel_tecnico": (evid.get(cnpj) or {}).get("_responsavel_tecnico"),
            "comparada": cnpj in escolha.get("comparadas", []) or cnpj in par.get("comparar", []),
            "recusas": [{"servico": ch, "motivo": m} for ch in chaves for m in celulas[ch]["recusas"]],
        })
    grupos = provas.completam(niveis_por_empresa, chaves, minimo="Contratado")
    forca_minima = "Contratado"
    if not grupos:
        grupos = provas.completam(niveis_por_empresa, chaves, minimo="Indício")
        forca_minima = "Indício"
    completam = [{"empresas": g["empresas"], "piso": forca_minima,
                  "obs": (concl.get("completam_obs") or {}).get("+".join(g["empresas"]))} for g in grupos]
    ficha_texto = concl.get("fichas") or {}
    fichas = [{"cnpj": c, **t} for c, t in ficha_texto.items()]
    return {
        "gerado_em": dt.date.today().isoformat(), "uso": uso,
        "titulo": concl.get("titulo") or "Radar de competências",
        "pedido": concl.get("pedido") or "",
        "regiao": par["regiao"], "periodo": par["periodo"], "exigir": par.get("exigir"),
        "servicos": [{"chave": c, "rotulo": par["rotulos"].get(c, c)} for c in chaves],
        "resposta": concl.get("resposta") or [],
        "empresas": empresas, "fichas": fichas, "completam": completam,
        "empresas_comparadas": concl.get("empresas_comparadas") or [],
        "nao_confirmado": concl.get("nao_confirmado") or [],
        "avisos": comb.get("avisos", []), "paginas_falhas": len(comb.get("busca", {}).get("paginas_falhas", [])),
    }


# ---------------------------------------------------------------- validação
def varrer_chaves(obj, caminho="", achados=None):
    achados = [] if achados is None else achados
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in PROIBIDAS:
                achados.append(f"{caminho}/{k}")
            varrer_chaves(v, f"{caminho}/{k}", achados)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            varrer_chaves(v, f"{caminho}[{i}]", achados)
    return achados


def checar_texto(onde: str, texto: str, max_frases: int | None = None) -> list[str]:
    erros = []
    frases = [f for f in re.split(r"(?<=[.!?])\s+", (texto or "").strip()) if f]
    if max_frases and len(frases) > max_frases:
        erros.append(f"{onde}: {len(frases)} frases; o máximo é {max_frases}.")
    for f in frases:
        if len(f.split()) > MAX_PALAVRAS_FRASE:
            erros.append(f"{onde}: frase com {len(f.split())} palavras (máximo {MAX_PALAVRAS_FRASE}): \"{f[:50]}...\"")
    for j in JARGAO:
        if re.search(j, texto or "", 0 if j.isupper() or r"\b" in j else re.I):
            erros.append(f"{onde}: troque o termo \"{j.replace(chr(92) + 'b', '')}\" (ver references/guia-de-texto.md).")
    return erros


def validar(d: dict) -> tuple[list[str], list[str]]:
    erros: list[str] = []
    avisos: list[str] = []
    for i, fr in enumerate(d.get("resposta") or [], 1):
        erros += checar_texto(f"Resposta, frase {i}", fr)
    for f in d.get("fichas") or []:
        for campo in ("o_que_prova", "o_que_falta"):
            erros += checar_texto(f"Ficha {f.get('cnpj')} ({campo})", f.get(campo), 4)
    for par in d.get("completam") or []:
        erros += checar_texto("Quem pode completar", par.get("obs"), 4)
    for i, x in enumerate(d.get("nao_confirmado") or [], 1):
        erros += checar_texto(f"Não deu para confirmar {i}", f"{x.get('item', '')}. {x.get('caminho', '')}", 3)
    resp = d.get("resposta") or []
    if not (1 <= len(resp) <= 3) or not all(isinstance(x, str) and x.strip() for x in resp):
        erros.append("A resposta precisa ter de 1 a 3 frases.")
    elif sum(len(x.split()) for x in resp) > 90:
        avisos.append("A resposta passa de 90 palavras: encurte para caber nas duas primeiras telas.")
    emp = d.get("empresas") or []
    if not emp:
        erros.append("A matriz está vazia.")
    n_competidoras = [e for e in emp if not e.get("comparada")]
    if len(n_competidoras) > 10:
        erros.append(f"A matriz tem {len(n_competidoras)} empresas; o máximo é 10 (a empresa comparada fica à parte).")
    cnpjs = [e["cnpj"] for e in emp]
    if len(set(cnpjs)) != len(cnpjs):
        erros.append("Empresa repetida na matriz.")
    regiao = d.get("regiao") or {}
    ufs = set(regiao.get("ufs") or [])
    for e in emp:
        nome = f"{e['nome']} ({fmt_cnpj(e['cnpj'])})"
        if regiao.get("tipo") == "uf" and not e.get("comparada") and not e.get("disputa_na_regiao"):
            erros.append(f"{nome}: não disputa nas UFs pedidas ({', '.join(sorted(ufs))}).")
        for ch, c in e["celulas"].items():
            rot = f"{nome} × {ch}"
            if c["nivel"] not in provas.NIVEIS:
                erros.append(f"{rot}: nível inválido.")
            elif c["nivel"] == "Não achado":
                if not (c.get("onde_buscou") or "").strip():
                    erros.append(f"{rot}: 'Não achado' precisa dizer onde se buscou.")
            else:
                f = c.get("fonte") or {}
                if not str(f.get("url") or "").startswith("http") or not (f.get("rotulo") or "").strip():
                    erros.append(f"{rot}: célula sem fonte com link.")
            p = c.get("porte")
            if p:
                if not (p.get("trecho") or "").strip():
                    erros.append(f"{rot}: porte sem trecho.")
                if p.get("origem") != "resumo" and p.get("pagina") in (None, ""):
                    erros.append(f"{rot}: porte de documento lido sem página.")
            for ev in c.get("evidencias", []):
                if d.get("uso") == "externo" and ev.get("origem") in FONTES_INTERNAS:
                    erros.append(f"{rot}: fonte interna ({ev['origem']}) em relatório de uso externo.")
                if ev.get("recusado") and not (ev["recusado"].get("motivo") or "").strip():
                    erros.append(f"{rot}: atestado recusado sem motivo.")
    if len(d.get("fichas") or []) > 5:
        erros.append("Mais de 5 fichas.")
    for f in d.get("fichas") or []:
        if f["cnpj"] not in cnpjs:
            erros.append(f"Ficha de empresa fora da matriz: {f['cnpj']}.")
        for campo in ("o_que_prova", "o_que_falta"):
            if not (f.get(campo) or "").strip():
                erros.append(f"Ficha {f['cnpj']}: falta '{campo}'.")
        mp = f.get("melhor_prova") or {}
        if not str(mp.get("url") or "").startswith("http"):
            erros.append(f"Ficha {f['cnpj']}: falta o link da melhor prova.")
    nc = d.get("nao_confirmado") or []
    if len(nc) > 5:
        erros.append("'O que falta confirmar' passa de 5 linhas.")
    for i, x in enumerate(nc):
        if not (x.get("item") or "").strip() or not (x.get("caminho") or "").strip():
            erros.append(f"'Não deu para confirmar' linha {i + 1}: precisa de item e caminho.")
    proib = varrer_chaves({k: v for k, v in d.items() if k != "empresas"}) + varrer_chaves([{k: v for k, v in e.items() if k != "celulas"} for e in emp])
    if proib:
        erros.append("Campo que não entra no relatório: " + ", ".join(proib[:5]))
    for e in emp:
        for c in e["celulas"].values():
            proib = varrer_chaves({k: v for k, v in c.items() if k != "evidencias"})
            if proib:
                erros.append("Campo que não entra no relatório: " + ", ".join(proib[:3]))
    if CPF.search(json.dumps(d, ensure_ascii=False)):
        erros.append("Há um CPF no texto; só nome e registro do responsável técnico entram.")
    if d.get("paginas_falhas"):
        avisos.append(f"{d['paginas_falhas']} página(s) da busca não vieram; o resultado pode estar incompleto.")
    return erros, avisos


# ---------------------------------------------------------------- HTML
class Fontes:
    def __init__(self):
        self.itens: list[tuple[str, str]] = []

    def ref(self, f: dict | None) -> str:
        if not f or not f.get("url"):
            return ""
        urls = [u for u, _ in self.itens]
        if f["url"] not in urls:
            self.itens.append((f["url"], f.get("rotulo") or f["url"]))
        n = [u for u, _ in self.itens].index(f["url"]) + 1
        return f'<a class="ref" href="#f{n}">[{n}]</a>'


def porte_txt(p: dict | None) -> str:
    if not p:
        return ""
    v = p.get("valor")
    v = int(v) if isinstance(v, (int, float)) and float(v).is_integer() else v
    return f"até {v} {p.get('unidade') or ''}".strip()


def render(d: dict, modelo: str) -> str:
    fontes = Fontes()
    reg = d["regiao"]
    reg_txt = "todo o Brasil" if reg["tipo"] == "nacional" else "só " + ", ".join(reg["ufs"])
    per = d["periodo"]
    pedido = f"{esc(d.get('pedido'))} · Região: {esc(reg_txt)} · Período: {esc(per['inicio'])} a {esc(per['fim'])} · {esc(d['gerado_em'])}".strip(" ·")

    resposta = "".join(f"<p>{esc(x)}</p>" for x in d["resposta"])

    cab = "".join(f"<th>{esc(s['rotulo'])}</th>" for s in d["servicos"])
    linhas = []
    for e in d["empresas"]:
        tds = []
        for s in d["servicos"]:
            c = e["celulas"][s["chave"]]
            extra = []
            if c["nivel"] == "Não achado":
                extra.append(f"<small>Busca: {esc(c['onde_buscou'])}</small>")
            else:
                pt = porte_txt(c.get("porte"))
                if pt:
                    extra.append(f"<small>{esc(pt)}</small>")
                if c.get("fora_da_regiao") and c.get("uf_origem"):
                    extra.append(f"<small>Prova de {esc(c['uf_origem'])}, fora da região pedida</small>")
                for m in c.get("recusas") or []:
                    extra.append(f"<small>Atestado recusado: {esc(m)}</small>")
            if c.get("rt"):
                extra.append("<small>Experiência do responsável técnico, não da empresa</small>" if c["nivel"] == "Não achado" else "<small>Também comprovado pelo responsável técnico</small>")
            ref = fontes.ref(c.get("fonte")) if c["nivel"] != "Não achado" else ""
            tds.append(f'<td class="c"><span class="n {CLASSE[c["nivel"]]}">{esc(c["nivel"])}</span>{ref}{"".join(extra)}</td>')
        comp = " · empresa comparada" if e.get("comparada") else ""
        linhas.append(f'<tr><td class="emp"><strong>{esc(e["nome"])}</strong><small>{esc(fmt_cnpj(e["cnpj"]))}{comp}</small></td>{"".join(tds)}</tr>')
    matriz = f"<table><thead><tr><th>Empresa</th>{cab}</tr></thead><tbody>{''.join(linhas)}</tbody></table>"

    nomes = {e["cnpj"]: e["nome"] for e in d["empresas"]}
    fichas = []
    for f in d["fichas"]:
        e = next(x for x in d["empresas"] if x["cnpj"] == f["cnpj"])
        rt = e.get("responsavel_tecnico")
        rt_txt = f"{esc(rt.get('nome'))}, {esc(rt.get('registro'))}" if rt and rt.get("nome") else "não localizado nos documentos lidos"
        recusas = "".join(f"<li>{esc(r['servico'])}: {esc(r['motivo'])}</li>" for r in e.get("recusas") or [])
        mp = f["melhor_prova"]
        fichas.append(
            f'<article class="ficha"><h3>{esc(e["nome"])} <small>{esc(fmt_cnpj(e["cnpj"]))}</small></h3><dl>'
            f'<dt>O que prova</dt><dd>{esc(f["o_que_prova"])}</dd>'
            f'<dt>O que falta</dt><dd>{esc(f["o_que_falta"])}</dd>'
            f'<dt>Responsável técnico</dt><dd>{rt_txt}</dd>'
            f'<dt>Estados onde atua</dt><dd>{esc(", ".join(e["ufs_atuacao"]) or "não levantado")}</dd>'
            + (f"<dt>Atestados recusados</dt><dd><ul>{recusas}</ul></dd>" if recusas else "")
            + f'<dt>Melhor prova</dt><dd>{fontes.ref(mp)} <a href="{esc(mp.get("url"))}">{esc(mp.get("rotulo") or "abrir")}</a></dd></dl></article>'
        )
    fichas_html = "".join(fichas) or "<p>Nenhuma empresa tem prova lida ainda.</p>"

    if d["completam"]:
        li = []
        for g in d["completam"]:
            nomes_g = " + ".join(esc(nomes.get(c, c)) for c in g["empresas"])
            piso = "com prova de contrato ou atestado" if g["piso"] == "Contratado" else "só com indício (nenhuma prova lida cobre tudo)"
            obs = f" {esc(g['obs'])}" if g.get("obs") else ""
            li.append(f"<li><strong>{nomes_g}</strong> cobrem todos os serviços, {piso}. Serve para consórcio ou subcontratação, se o edital permitir.{obs}</li>")
        completam = f"<ul>{''.join(li)}</ul>"
    else:
        completam = "<p>Nenhum grupo de até 3 empresas da matriz cobre todos os serviços.</p>"

    nc = d["nao_confirmado"]
    nao_conf = ("<ul>" + "".join(f"<li>{esc(x['item'])} <em>Caminho: {esc(x['caminho'])}</em></li>" for x in nc) + "</ul>") if nc else "<p>Nada pendente além das provas já marcadas como indício.</p>"

    fontes_html = "".join(f'<li id="f{i + 1}">{esc(rot)} — <a href="{esc(url)}">{esc(url)}</a></li>' for i, (url, rot) in enumerate(fontes.itens))
    avisos = " ".join(esc(a) for a in d["avisos"])
    rodape = "Nível de prova: Provado (atestado ou acervo lido, ou aceite do órgão), Contratado (contrato lido inclui o serviço), Indício (só resumo do contrato, subcontratação ou atestado recusado), Não achado (nada público achado; não quer dizer que a empresa não faça). Experiência do responsável técnico não conta como da empresa."
    uso = "Uso interno" if d["uso"] == "interno" else "Uso externo"
    out = modelo
    for k, v in {"TITULO": esc(d["titulo"]), "PEDIDO": pedido, "USO": esc(uso), "RESPOSTA": resposta, "MATRIZ": matriz, "AVISOS": avisos,
                 "FICHAS": fichas_html, "COMPLETAM": completam, "NAO_CONFIRMADO": nao_conf, "FONTES": fontes_html, "RODAPE": esc(rodape)}.items():
        out = out.replace("{{" + k + "}}", v)
    return out


def checar_html(texto: str) -> list[str]:
    problemas = []
    if re.search(r"<script|<iframe|<link|<img|@import|url\(", texto, re.I):
        problemas.append("O HTML tem script, imagem ou recurso externo.")
    if "{{" in texto:
        problemas.append("Sobrou marcador sem preencher.")
    if re.search(r'\ssrc\s*=', texto, re.I):
        problemas.append("O HTML carrega recurso por src.")
    return problemas


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pasta")
    ap.add_argument("--validar", action="store_true")
    ap.add_argument("--saida")
    ap.add_argument("--uso", choices=["interno", "externo"])
    a = ap.parse_args(argv)
    dados = consolidar(a.pasta, a.uso)
    with open(os.path.join(a.pasta, "dados.json"), "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    erros, avisos = validar(dados)
    for w in avisos:
        print("aviso:", w)
    if erros:
        print(f"{len(erros)} erro(s):")
        for e in erros:
            print(" -", e)
        return 1
    print("validação: 0 erros")
    if a.validar:
        return 0
    with open(MODELO, encoding="utf-8") as f:
        modelo = f.read()
    saida = a.saida or os.path.join(a.pasta, "radar-competencias.html")
    texto = render(dados, modelo)
    problemas = checar_html(texto)
    if problemas:
        print("erro no HTML:", *problemas, sep="\n - ")
        return 1
    with open(saida, "w", encoding="utf-8") as f:
        f.write(texto)
    print(saida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
