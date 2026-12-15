#!/usr/bin/env python3
"""Junta o que a busca e a leitura de documentos acharam, confere e entrega ao montador do relatório (só biblioteca padrão).

Uso:
  python3 consolidar_relatorio.py PASTA                  # consolida PASTA/*.json, valida, grava dados.json, dados-relatorio.json e radar-competencias.html
  python3 consolidar_relatorio.py PASTA --validar        # só consolida e valida
  python3 consolidar_relatorio.py PASTA --saida arq.html [--uso interno|externo]

Este script NÃO desenha o HTML: ele grava `dados-relatorio.json` no formato de `assets/dados-exemplo-rj.json`
e chama `montar_relatorio.py`, que recusa frase longa, jargão, célula sem fonte e CPF e monta o HTML a partir
de `assets/modelo-relatorio.html`. Aqui ficam as conferências de origem da prova: região, porte com trecho e
página, "Não achado" com o lugar buscado, fonte interna em uso externo.

Entradas em PASTA:
  combinacao.json   saída de buscar_combinacao.py (empresas, contratos resumidos, região, período)
  evidencias.json   provas lidas e conferidas: {"<cnpj>": {"<servico>": [prova, ...], "_responsavel_tecnico": {"nome": "...", "registro": "..."}}}
                    prova = {tipo: atestado|cat|parecer_aceite|contrato|resumo_contrato, escopo: empresa|responsavel_tecnico,
                             subcontratado: bool, recusado: {motivo, pagina, trecho}|null, porte: {valor, unidade, pagina, trecho}|null,
                             fonte: {rotulo, url, pagina}, uf_origem, origem?: "cerebro"|"conlicitacao"}
                    O nível NÃO é escrito à mão: sai de provas.py (contrato com subcontratação não vira "Provado").
  conclusao.json    {"resposta": [até 3 frases], "pedido": "texto curto do pedido", "uso": "interno|externo",
                     "empresas_comparadas": [{"cnpj": "...", "nome": "...", "nome_informado": "..."}],
                     "fichas": {"<cnpj>": {"o_que_prova": "...", "o_que_falta": "..."}},   (até 5; juntas viram o texto da empresa, até 4 frases)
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
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import provas  # noqa: E402

PROIBIDAS = {"preco", "preço", "margem", "socios", "sócios", "custo", "custo_execucao", "desconto", "lance", "cpf", "endereco", "endereço"}
CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
CHAVE_NIVEL = {"Provado": "provado", "Contratado": "contratado", "Indício": "indicio", "Não achado": "nao"}  # como no JSON do montador
FONTES_INTERNAS = {"cerebro", "conlicitacao"}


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


def validar(d: dict) -> tuple[list[str], list[str]]:
    erros: list[str] = []
    avisos: list[str] = []
    resp = d.get("resposta") or []
    if not (1 <= len(resp) <= 3) or not all(isinstance(x, str) and x.strip() for x in resp):
        erros.append("A resposta precisa ter de 1 a 3 frases.")
    emp = d.get("empresas") or []
    if not emp:
        erros.append("A matriz está vazia.")
    if len(emp) > 10:
        erros.append(f"A matriz tem {len(emp)} empresas, contando a comparada; o máximo é 10.")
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


MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def data_por_extenso(iso: str) -> str:
    a, m, d = (int(x) for x in iso.split("-"))
    return f"{d} de {MESES[m - 1]} de {a}"


def para_formato_radar(d: dict) -> dict:
    """Converte os dados consolidados para o formato de assets/dados-exemplo-rj.json (o do montar_relatorio.py)."""
    rotulos = [x["rotulo"] for x in d["servicos"]]
    fontes: list[dict] = []
    ids: dict[str, str] = {}

    def id_da_fonte(f: dict) -> str:
        url = f["url"]
        if url not in ids:
            ids[url] = f"f{len(ids) + 1}"
            pg = f", página {f['pagina']}" if f.get("pagina") else ""
            fontes.append({"id": ids[url], "texto": f"{f.get('rotulo') or url}{pg}", "url": url})
        return ids[url]

    empresas = []
    for e in d["empresas"]:
        celulas = {}
        for sv in d["servicos"]:
            c = e["celulas"][sv["chave"]]
            cel = {"nivel": CHAVE_NIVEL[c["nivel"]]}
            if c["nivel"] != "Não achado":
                cel["fontes"] = [id_da_fonte(c["fonte"])]
                p = c.get("porte")
                if c.get("so_rt"):
                    porte = "engenheiro, por outra empresa"
                elif p:
                    porte = f"{p['valor']:g} {p['unidade']}" if isinstance(p.get("valor"), (int, float)) else f"{p.get('valor')} {p.get('unidade', '')}".strip()
                else:
                    porte = ""
                if c.get("fora_da_regiao") and c.get("uf_origem"):
                    porte = f"{porte} ({c['uf_origem']})".strip()
                if porte:
                    cel["porte"] = porte
            celulas[sv["rotulo"]] = cel
        item = {"nome": e["nome"], "cnpj": fmt_cnpj(e["cnpj"]), "servicos": celulas}
        item["_cnpj_bruto"] = e["cnpj"]
        empresas.append(item)
    for f in d["fichas"]:
        alvo = next((x for x in empresas if x["_cnpj_bruto"] == f["cnpj"]), None)
        if alvo:
            alvo["texto"] = f"{f['o_que_prova'].strip()} {f['o_que_falta'].strip()}"
    for x in empresas:
        del x["_cnpj_bruto"]
    # fonte que nenhuma célula usa (não há) fica fora; as usadas já estão em `fontes`
    reg = d["regiao"]
    onde = "todo o Brasil" if reg["tipo"] == "nacional" else "UF: " + ", ".join(reg["ufs"])
    linha = [d.get("pedido") or "", f"{onde}.", f"{data_por_extenso(d['gerado_em'])}."]
    comp = d.get("empresas_comparadas") or []
    if comp:
        linha.append("Comparada com " + "; ".join(f"{c.get('nome') or c['cnpj']} (CNPJ {fmt_cnpj(c['cnpj'])})" for c in comp) + ".")
    if d["uso"] == "interno":
        linha.append("Uso interno.")
    faltou = [f"{x['item'].strip().rstrip('.')}. {x['caminho'].strip()}" for x in d["nao_confirmado"]]
    if d.get("paginas_falhas") and len(faltou) < 5:
        faltou.append(f"A busca perdeu {d['paginas_falhas']} página(s) de resultado e pode haver empresa que não vimos. Rodar de novo completa.")
    if any("antes de 2023" in x for x in d.get("avisos", [])) and len(faltou) < 5:
        faltou.append("O portal nacional tem poucos contratos de antes de 2023. O período mais antigo pode estar incompleto.")
    completar = " ".join(p["obs"].strip() for p in d["completam"] if p.get("obs"))
    out = {
        "titulo": d["titulo"], "linha_data": " ".join(x for x in linha if x.strip(" .")),
        "resposta": " ".join(d["resposta"]), "servicos": rotulos, "empresas": empresas,
        "faltou": faltou,
        "fontes": fontes,
    }
    if completar:
        out["completar"] = completar
    return out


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
    import montar_relatorio  # o montador do relatório (recusa frase longa, jargão, célula sem fonte e CPF)

    relatorio = para_formato_radar(dados)
    with open(os.path.join(a.pasta, "dados-relatorio.json"), "w", encoding="utf-8") as f:
        json.dump(relatorio, f, ensure_ascii=False, indent=1)
    erros = montar_relatorio.conferir(relatorio)
    if erros:
        print(f"{len(erros)} erro(s) no texto do relatório:")
        for e in erros:
            print(" -", e)
        return 1
    print("validação: 0 erros")
    if a.validar:
        return 0
    modelo = os.path.join(AQUI, "..", "assets", "modelo-relatorio.html")
    with open(modelo, encoding="utf-8") as f:
        texto = montar_relatorio.montar(relatorio, f.read())
    saida = a.saida or os.path.join(a.pasta, "radar-competencias.html")
    with open(saida, "w", encoding="utf-8") as f:
        f.write(texto)
    print(saida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
