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
                             porte_texto?: "até 45 letras, para quando o número sozinho engana (ex.: 3 resfriadores de 235 TR)",
                             fonte: {rotulo, url, pagina}, uf_origem, origem?: "cerebro"|"conlicitacao"}
                    O nível NÃO é escrito à mão: sai de provas.py (contrato com subcontratação não vira "Provado").
  conclusao.json    {"resposta": [até 3 frases], "pedido": "texto curto do pedido", "uso": "interno|externo",
                     "nome_curto": {"<cnpj>": "Lasant"}, "rotulos_curtos": {"<servico>": "Gases medicinais"},   (opcionais; sem eles, o nome sai sem LTDA/EPP/ME/SA e o serviço usa `rotulo_curto` do catálogo)
                     "empresas_comparadas": [{"cnpj": "...", "nome": "...", "nome_informado": "..."}],
                     "fichas": {"<cnpj>": {"o_que_prova": "...", "o_que_falta": "..."}},   (até 5; juntas viram o texto da empresa, até 4 frases)
                     "matriz": ["<cnpj>", ...], "matriz_motivo": "...",   (opcional: troca a tabela escolhida pela busca; só empresas de combinacao.json)
                     "completam_obs": {"<cnpjA>+<cnpjB>": "texto"}, "nao_confirmado": [{"item": "...", "caminho": "..."}]}  (até 5)

Fontes: cada fonte é identificada por endereço + rótulo (no Compras.gov.br todos os anexos de um pregão têm o mesmo link); páginas diferentes
do mesmo documento viram uma fonte só, com a lista de páginas; a validação recusa célula cuja fonte não seja a da prova que sustenta o nível.
Ordem da tabela: quem prova mais (Provado, Contratado, Indício) primeiro, a empresa comparada em seguida, as especialistas de um serviço no fim.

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
import dados_pessoais  # noqa: E402
import provas  # noqa: E402
import tamanho  # noqa: E402

PROIBIDAS = {"preco", "preço", "margem", "socios", "sócios", "custo", "custo_execucao", "desconto", "lance", "cpf", "endereco", "endereço"}
CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
CHAVE_NIVEL = {"Provado": "provado", "Contratado": "contratado", "Indício": "indicio", "Não achado": "nao"}  # como no JSON do montador
FONTES_INTERNAS = {"cerebro", "conlicitacao"}


def fmt_cnpj(c: str) -> str:
    c = re.sub(r"\D", "", c or "").zfill(14)
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"


ESTADOS = {"AC": "Acre", "AL": "Alagoas", "AM": "Amazonas", "AP": "Amapá", "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo",
           "GO": "Goiás", "MA": "Maranhão", "MG": "Minas Gerais", "MS": "Mato Grosso do Sul", "MT": "Mato Grosso", "PA": "Pará", "PB": "Paraíba",
           "PE": "Pernambuco", "PI": "Piauí", "PR": "Paraná", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RO": "Rondônia", "RR": "Roraima",
           "RS": "Rio Grande do Sul", "SC": "Santa Catarina", "SE": "Sergipe", "SP": "São Paulo", "TO": "Tocantins"}
MINUSCULAS = {"de", "da", "do", "das", "dos", "e", "em", "para", "a", "o"}
SUFIXO_SOCIETARIO = re.compile(r"[\s,\-–]+(ltda\.?|epp|eireli|mei|me|s\.?\s?a\.?|s/a)\s*$", re.I)


def titulo_pt(texto: str) -> str:
    """Maiúscula só na inicial de cada palavra; sigla (com ponto ou número) fica como está."""
    palavras = []
    for i, w in enumerate(texto.split()):
        if i and w.lower() in MINUSCULAS:
            palavras.append(w.lower())
        elif "." in w or any(ch.isdigit() for ch in w) or w == "&":
            palavras.append(w.upper() if w.isupper() else w)
        else:
            palavras.append(w[:1].upper() + w[1:].lower())
    return " ".join(palavras)


def nome_da_empresa(nome: str, curto: str | None = None) -> str:
    """`nome_curto` da conclusão manda; sem ele, tira LTDA, EPP, ME e SA e usa maiúscula só na inicial."""
    if curto and curto.strip():
        return curto.strip()
    n = (nome or "").strip()
    while True:
        novo = SUFIXO_SOCIETARIO.sub("", n)
        if novo == n:
            break
        n = novo
    return titulo_pt(n) if (n.isupper() or n.islower()) else n


def nome_do_orgao(orgao: str | None) -> str:
    o = (orgao or "").strip()
    return titulo_pt(o) if (o.isupper() or o.islower()) else o


def numero_br(v) -> str:
    """1350 -> 1.350; 1.5 -> 1,5."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    t = f"{f:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return t[:-3] if t.endswith(",00") else t.rstrip("0")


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
        "fonte": {"rotulo": f"Contrato com {nome_do_orgao(c.get('orgao')) or 'órgão público'} ({c.get('uf') or '?'}), só o resumo", "url": c.get("link")},
        "uf_origem": c.get("uf"),
        "fora_da_regiao": bool(c.get("fora_da_regiao")),
    }


def catalogo_curto() -> dict:
    with open(os.path.join(AQUI, "..", "references", "servicos.json"), encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if isinstance(v, dict) and not k.startswith("_")}


def ordenar_linhas(empresas: list[dict], especialistas: set[str]) -> list[dict]:
    """Depois das provas lidas: quem prova mais primeiro (provado, contratado, indício); a empresa comparada em seguida;
    as especialistas de um serviço só no fim."""
    def chave(e):
        n = [sum(1 for c in e["celulas"].values() if c["nivel"] == nv) for nv in ("Provado", "Contratado", "Indício")]
        return (-n[0], -n[1], -n[2])
    frente = sorted([e for e in empresas if e["cnpj"] not in especialistas and not e.get("comparada")], key=chave)
    comparadas = [e for e in empresas if e.get("comparada")]
    final = sorted([e for e in empresas if e["cnpj"] in especialistas and not e.get("comparada")], key=chave)
    return frente + comparadas + final


def consolidar(pasta: str, uso: str | None = None) -> dict:
    comb = ler(pasta, "combinacao.json")
    evid = ler(pasta, "evidencias.json", obrigatorio=False) or {}
    concl = ler(pasta, "conclusao.json")
    par = comb["parametros"]
    chaves = par["servicos"]
    regiao = set(par["regiao"]["ufs"]) if par["regiao"]["tipo"] == "uf" else None
    escolha = comb["escolha"]
    nomes_curtos = concl.get("nome_curto") or {}
    curtos = {k: v.get("rotulo_curto") for k, v in catalogo_curto().items()}
    curtos.update(concl.get("rotulos_curtos") or {})
    especialistas = {c for v in (escolha.get("especialistas") or {}).values() for c in v}
    matriz, matriz_motivo = escolha["matriz"], None
    if concl.get("matriz"):  # tabela escolhida à mão, com o motivo registrado em dados.json
        matriz = [re.sub(r"\D", "", c) for c in concl["matriz"]]
        matriz_motivo = (concl.get("matriz_motivo") or "").strip()
        if not matriz_motivo:
            raise SystemExit('conclusao.json: "matriz" precisa de "matriz_motivo" (por que a tabela foi trocada).')
        fora = [c for c in matriz if c not in comb["empresas"]]
        if fora:
            raise SystemExit(f"conclusao.json: empresa(s) da \"matriz\" fora de combinacao.json: {', '.join(fmt_cnpj(c) for c in fora)}. Rode a busca com --comparar.")
    ordem = list(dict.fromkeys(matriz + escolha.get("comparadas", [])))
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
            "cnpj": cnpj, "nome": nome_da_empresa(dados_pessoais.limpar_nome(e.get("nome")) or cnpj, nomes_curtos.get(cnpj)), "celulas": celulas,
            "especialista": cnpj in especialistas,
            "ufs_atuacao": sorted((e.get("ufs") or {}).keys()), "disputa_na_regiao": e.get("disputa_na_regiao", True),
            "responsavel_tecnico": (evid.get(cnpj) or {}).get("_responsavel_tecnico"),
            "comparada": cnpj in escolha.get("comparadas", []) or cnpj in par.get("comparar", []),
            "recusas": [{"servico": ch, "motivo": m} for ch in chaves for m in celulas[ch]["recusas"]],
        })
    empresas = ordenar_linhas(empresas, especialistas)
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
        "servicos": [{"chave": c, "rotulo": curtos.get(c) or par["rotulos"].get(c, c)} for c in chaves],
        "resposta": concl.get("resposta") or [],
        "empresas": empresas, "fichas": fichas, "completam": completam, "matriz_motivo": matriz_motivo,
        "lotes_a_confirmar": comb.get("lotes_a_confirmar") or [],
        "empresas_comparadas": [dict(c, nome=nome_da_empresa(c.get("nome") or "", nomes_curtos.get(c.get("cnpj")))) for c in concl.get("empresas_comparadas") or []],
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
    if CPF.search(json.dumps(d, ensure_ascii=False)) or dados_pessoais.varrer_cpf(d):
        onde = ", ".join(dados_pessoais.varrer_cpf(d)[:3]) or "o texto"
        erros.append(f"Há um CPF em {onde}; só nome e registro do responsável técnico entram.")
    for e in emp:
        if dados_pessoais.eh_cpf(e["cnpj"]):
            erros.append(f"{e['nome']}: o identificador tem 11 dígitos (CPF de pessoa física); não é empresa.")
    if d.get("paginas_falhas"):
        avisos.append(f"{d['paginas_falhas']} página(s) da busca não vieram; o resultado pode estar incompleto.")
    return erros, avisos


MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def data_por_extenso(iso: str) -> str:
    a, m, d = (int(x) for x in iso.split("-"))
    return f"{d} de {MESES[m - 1]} de {a}"


def lista_pt(itens: list[str]) -> str:
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


def sustentam(cel: dict) -> list[dict]:
    """Provas da célula que sustentam o nível dela."""
    return [x for x in cel["evidencias"] if cel["nivel"] != "Não achado" and provas.nivel_da_evidencia(x) == cel["nivel"]]


def lotes_sem_resposta(d: dict) -> str | None:
    """Empresa da tabela que venceu compra dividida em lotes e cujo serviço ficou sem prova: o lote não se conhece."""
    por_cnpj = {e["cnpj"]: e for e in d["empresas"]}
    rotulo = {x["chave"]: x["rotulo"] for x in d["servicos"]}
    casos: dict[str, list[str]] = {}
    for item in d.get("lotes_a_confirmar") or []:
        e = por_cnpj.get(item["cnpj"])
        if e and item["servico"] in rotulo and e["celulas"][item["servico"]]["nivel"] == "Não achado":
            nome = rotulo[item["servico"]].lower()
            if nome not in casos.setdefault(e["nome"], []):
                casos[e["nome"]].append(nome)
    if not casos:
        return None
    quem = [f"{n} ({', '.join(v[:2])})" for n, v in list(casos.items())[:2]]
    if len(casos) > 2:
        quem.append("outras")
    return f"Não sabemos o lote de {lista_pt(quem)}. Ler o contrato e a ata de cada compra."


def desenho_da_combinacao(d: dict) -> dict | None:
    """Os grupos que se completam, no formato do desenho: uma parte por papel, com todas as empresas que servem nele.

    O molde é o primeiro grupo (o mais forte); entram só as empresas de grupos que dividem os serviços do mesmo jeito,
    então qualquer escolha de uma empresa por parte cobre a combinação. Sem grupo, não há desenho.
    """
    grupos = d.get("completam") or []
    if not grupos:
        return None
    chaves = [s["chave"] for s in d["servicos"]]
    rotulos = {s["chave"]: s["rotulo"] for s in d["servicos"]}
    piso = provas.FORCA[grupos[0]["piso"]]
    nomes = {e["cnpj"]: e["nome"] for e in d["empresas"]}
    posicao = {c: i for i, c in enumerate(nomes)}
    cobre = {e["cnpj"]: [ch for ch in chaves if provas.FORCA[e["celulas"][ch]["nivel"]] >= piso] for e in d["empresas"]}

    def partes(grupo):
        feito, saida = set(), []
        for c in sorted(grupo["empresas"], key=lambda c: (-len(cobre[c]), posicao[c])):
            saida.append((c, tuple(ch for ch in cobre[c] if ch not in feito)))
            feito.update(cobre[c])
        return saida

    molde = [novos for _, novos in partes(grupos[0])]
    empresas = [{} for _ in molde]
    for grupo in grupos:
        p = partes(grupo)
        if [novos for _, novos in p] == molde:
            for i, (c, _) in enumerate(p):
                empresas[i][c] = nomes[c]
    return {"parcelas": [{"servicos": [rotulos[ch] for ch in novos], "empresas": [empresas[i][c] for c in sorted(empresas[i], key=posicao.get)]}
                         for i, novos in enumerate(molde)],
            "total": len(chaves), "so_pistas": grupos[0]["piso"] == "Indício"}


def glossario(chaves: list[str]) -> list[list[str]]:
    """Explicação de cada serviço pesquisado e das unidades que eles usam, na ordem: serviços primeiro."""
    catalogo = catalogo_curto()
    termos = [catalogo.get(ch, {}).get("glossario") or [] for ch in chaves]
    saida = dict(t[0] for t in termos if t)
    for t in termos:
        saida.update(t[1:])
    return [[k, v] for k, v in saida.items()]


def para_formato_radar(d: dict) -> tuple[dict, dict]:
    """Converte para o formato de assets/dados-exemplo-rj.json (o do montar_relatorio.py).

    Devolve (relatório, origem). A fonte é identificada por endereço + rótulo, nunca só pelo endereço: no Compras.gov.br
    todos os anexos de um pregão têm o mesmo link. Páginas diferentes do mesmo documento viram uma fonte só, com a lista
    de páginas. `origem` guarda (endereço, rótulo) de cada fonte para a conferência `conferir_fontes`."""
    rotulos = [x["rotulo"] for x in d["servicos"]]
    ids: dict[tuple, str] = {}
    paginas: dict[tuple, set] = {}

    def fontes_da_celula(cel: dict) -> list[tuple]:
        """Até 3 fontes distintas (endereço + rótulo) das provas que sustentam o nível; as páginas de cada documento se juntam."""
        escolhidas = []
        prova = sustentam(cel)
        if all(x.get("tipo") == "resumo_contrato" for x in prova):
            prova = prova[:1]  # só resumos: uma fonte basta, as outras só poluem a lista
        for ev in prova:
            f = ev.get("fonte") or {}
            if not f.get("url"):
                continue
            k = (f["url"], f.get("rotulo") or f["url"])
            if k not in escolhidas and len(escolhidas) >= 3:
                continue
            if k not in escolhidas:
                escolhidas.append(k)
            if f.get("pagina") not in (None, ""):
                paginas.setdefault(k, set()).add(int(f["pagina"]))
        for k in escolhidas:
            ids.setdefault(k, f"f{len(ids) + 1}")
            paginas.setdefault(k, set())
        return escolhidas

    por_celula = {(e["cnpj"], sv["chave"]): fontes_da_celula(e["celulas"][sv["chave"]]) for e in d["empresas"] for sv in d["servicos"]}
    fontes = []
    for (url, rotulo), fid in ids.items():
        pgs = sorted(paginas[(url, rotulo)])
        pg = "" if not pgs else (f", página {pgs[0]}" if len(pgs) == 1 else f", páginas {lista_pt([str(x) for x in pgs])}")
        fontes.append({"id": fid, "texto": f"{rotulo}{pg}", "url": url})

    empresas = []
    for e in d["empresas"]:
        celulas = {}
        for sv in d["servicos"]:
            c = e["celulas"][sv["chave"]]
            cel = {"nivel": CHAVE_NIVEL[c["nivel"]]}
            if c["nivel"] != "Não achado":
                cel["fontes"] = [ids[k] for k in por_celula[(e["cnpj"], sv["chave"])]]
                p = c.get("porte") or {}
                texto_livre = p.get("porte_texto") or next((x.get("porte_texto") for x in sustentam(c) if x.get("porte_texto")), None)
                if c.get("so_rt"):
                    porte = "engenheiro, por outra empresa"
                elif texto_livre:
                    porte = texto_livre.strip()
                elif p:
                    porte = f"{numero_br(p['valor'])} {p.get('unidade', '')}".strip()
                else:
                    porte = ""
                if c.get("fora_da_regiao") and c.get("uf_origem"):
                    porte = f"{porte} ({c['uf_origem']})" if porte else f"contrato em {c['uf_origem']}"
                if porte:
                    cel["porte"] = porte
            celulas[sv["rotulo"]] = cel
        empresas.append({"nome": e["nome"], "cnpj": fmt_cnpj(e["cnpj"]), "servicos": celulas, "_bruto": e["cnpj"]})
    for f in d["fichas"]:
        alvo = next((x for x in empresas if x["_bruto"] == f["cnpj"]), None)
        if alvo:
            alvo["texto"] = f"{f['o_que_prova'].strip()} {f['o_que_falta'].strip()}"
    for x in empresas:
        del x["_bruto"]
    reg = d["regiao"]
    onde = "todo o Brasil" if reg["tipo"] == "nacional" else lista_pt([ESTADOS.get(u, u) for u in reg["ufs"]])
    linha = [d.get("pedido") or "", f"{onde[:1].upper() + onde[1:]}.", f"{data_por_extenso(d['gerado_em'])}."]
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
    lote = lotes_sem_resposta(d)
    if lote and len(faltou) < 5:
        faltou.insert(len(d["nao_confirmado"]), lote)
    completar = " ".join(p["obs"].strip() for p in d["completam"] if p.get("obs"))
    out = {
        "titulo": d["titulo"], "linha_data": " ".join(x for x in linha if x.strip(" .")),
        "resposta": " ".join(d["resposta"]), "servicos": rotulos, "empresas": empresas,
        "faltou": faltou, "fontes": fontes,
    }
    if completar:
        out["completar"] = completar
    combinacao = desenho_da_combinacao(d)
    if combinacao:
        out["combinacao"] = combinacao
    out["glossario"] = glossario([s["chave"] for s in d["servicos"]])
    return out, {fid: k for k, fid in ids.items()}


def conferir_fontes(d: dict, relatorio: dict, origem: dict) -> list[str]:
    """Cada fonte de uma célula tem de ser a de uma prova que sustenta o nível dessa célula (mesmo endereço E mesmo rótulo)."""
    erros = []
    por_cnpj = {fmt_cnpj(e["cnpj"]): e for e in d["empresas"]}
    for linha in relatorio["empresas"]:
        e = por_cnpj[linha["cnpj"]]
        for sv in d["servicos"]:
            cel = linha["servicos"][sv["rotulo"]]
            c = e["celulas"][sv["chave"]]
            validas = {(x["fonte"]["url"], x["fonte"].get("rotulo") or x["fonte"]["url"]) for x in sustentam(c) if (x.get("fonte") or {}).get("url")}
            for fid in cel.get("fontes", []):
                if origem.get(fid) not in validas:
                    erros.append(f"{linha['nome']} / {sv['rotulo']}: a fonte {fid} não é a da prova que sustenta o nível.")
            if cel["nivel"] != "nao" and not cel.get("fontes"):
                erros.append(f"{linha['nome']} / {sv['rotulo']}: célula marcada sem fonte.")
    return erros


def tamanho_da_pesquisa(pasta: str, encerrar: bool) -> dict | None:
    """O bloco final do relatório. `encerrar` grava a hora de fim da rodada (só quando o relatório vai ser montado)."""
    comb = ler(pasta, "combinacao.json")
    if not comb.get("tamanho"):
        return None
    par = comb["parametros"]
    onde = None if par["regiao"]["tipo"] == "nacional" else [ESTADOS.get(u, u) for u in par["regiao"]["ufs"]]
    rodada = tamanho.marcar_fim(pasta) if encerrar else {}
    abertos = tamanho.documentos_abertos(pasta, ler(pasta, "evidencias.json", obrigatorio=False) or {})
    return tamanho.bloco(comb["tamanho"], onde, (par["periodo"]["inicio"], par["periodo"]["fim"]), tamanho.duracao(rodada), abertos)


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

    relatorio, origem = para_formato_radar(dados)
    bloco = tamanho_da_pesquisa(a.pasta, encerrar=not a.validar)
    if bloco:
        relatorio["tamanho"] = bloco
    else:
        print("aviso: combinacao.json sem contagens (busca antiga): o relatório sai sem \"Tamanho da pesquisa\". Rode a busca de novo.")
    with open(os.path.join(a.pasta, "dados-relatorio.json"), "w", encoding="utf-8") as f:
        json.dump(relatorio, f, ensure_ascii=False, indent=1)
    erros = conferir_fontes(dados, relatorio, origem) + montar_relatorio.conferir(relatorio)
    erros += [f"CPF em {c}: tire os 11 dígitos do texto." for c in dados_pessoais.varrer_cpf(relatorio)]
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
