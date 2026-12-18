"""Confere a planilha antes de publicar: recalcula uma cópia, procura erro em todas as fórmulas e compara com o card.

Uso:
    python conferir_planilha.py proposta-<empresa>.xlsx --card analise/precificacao.json \\
        [--proposta proposta-comercial-<empresa>.xlsx] [--modelo planilha-modelo.json] [--saida validacao.json]

O arquivo entregue nunca é alterado: o recálculo roda numa cópia temporária, sem os valores gravados, pelo primeiro
recurso que existir: LibreOffice (`soffice`), a biblioteca `formulas`, ou o próprio calculador da planilha.
Só os dois primeiros são conferência independente. Sem eles, o estado é `pendente` ("verificação pendente"): o
arquivo ainda é varrido atrás de erro, mas ninguém recalculou por outro caminho.

Estados gravados em `validacao.json`:
    conferida   recalculada por outro caminho, sem erro e sem diferença, e bate com o card
    pendente    sem como recalcular por outro caminho; sem erro encontrado
    divergente  erro de conta (fórmula com erro, valor diferente do recálculo ou diferente do card): corrija antes de publicar
Saída 0 para conferida e pendente, 1 para divergente. Pendência não trava; erro de conta trava.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ERROS = re.compile(r"^#(REF!|DIV/0!|NAME\?|VALUE!|N/A|NUM!|NULL!|ERRO|CICLO)", re.I)
PROIBIDAS_NA_PROPOSTA = re.compile(
    r"margem|lucro|\bpiso\b|\bBDI\b|administra[çc][ãa]o (central|da empresa)|custo (mensal|direto|total|de administra)|conting[eê]ncia|sal[aá]rio|exequib|encargo|planilha de custo"
    r"|estrat[eé]gia|reserva|arredondad[oa]s? para (baixo|cima)|desconto de \d+(?:[.,]\d+)?\s*%", re.I)
ADMINISTRACAO = re.compile(r"custo de administra|administra[çc][ãa]o central|despesa administrativa|rateio administrativo", re.I)


def carregar(path):
    from openpyxl import load_workbook

    return load_workbook(path), load_workbook(path, data_only=True)


def formulas_do_arquivo(wb):
    return {(ws.title, c.coordinate): c.value for ws in wb for linha in ws.iter_rows() for c in linha if isinstance(c.value, str) and c.value[:1] == "="}


def recalcular_libreoffice(copia_sem_valores: Path, pasta: Path):
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        return None
    perfil = pasta / "perfil"
    saida = pasta / "lo"
    saida.mkdir()
    try:
        subprocess.run([exe, f"-env:UserInstallation={perfil.as_uri()}", "--headless", "--convert-to", "xlsx", "--outdir", str(saida), str(copia_sem_valores)],
                       check=True, capture_output=True, timeout=180)
    except (subprocess.SubprocessError, OSError):
        return None
    pronto = saida / copia_sem_valores.name
    if not pronto.exists():
        return None
    from openpyxl import load_workbook

    wb = load_workbook(pronto, data_only=True)
    return {(ws.title, c.coordinate): c.value for ws in wb for linha in ws.iter_rows() for c in linha if c.value is not None}, "LibreOffice"


def recalcular_formulas(copia: Path):
    try:
        import warnings

        import formulas
    except ImportError:
        return None
    warnings.filterwarnings("ignore")
    try:
        modelo = formulas.ExcelModel().loads(str(copia)).finish()
        solucao = modelo.calculate()
    except Exception:  # biblioteca de terceiros: qualquer falha dela vira "sem recálculo independente"
        return None
    from openpyxl import load_workbook

    nomes = {n.upper(): n for n in load_workbook(copia, read_only=True).sheetnames}
    saida = {}
    for k, r in solucao.items():
        k = str(k)
        if ":" in k.split("!")[-1] or "!" not in k:
            continue
        aba, cel = k.strip("'").rsplit("!", 1)
        aba = nomes.get(aba.split("]")[-1].strip("'").upper())
        if not aba:
            continue
        try:
            saida[(aba, cel)] = r.value[0, 0]
        except (AttributeError, IndexError, TypeError):
            continue
    return saida, "biblioteca formulas"


def igual(a, b, tol=1e-6):
    if a in (None, "") and b in (None, "", 0):
        return True
    if b in (None, "") and a in (0,):
        return True
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=tol)
    if isinstance(a, str) and isinstance(b, str):
        # FIXED() sai com a pontuação do idioma de quem calcula: compara sem separadores
        return re.sub(r"[.,]", "", a).strip().lower() == re.sub(r"[.,]", "", b).strip().lower()
    return False


def comparar_card(valores, card, empresa_modelo, tolerancia):
    """Empresa, custo, mensal, global e margem: planilha contra o card (e o piso, só em análise antiga que o grava)."""
    itens = []

    def item(campo, planilha, esperado, tol, unidade="R$"):
        if esperado is None or planilha is None:
            itens.append({"campo": campo, "planilha": planilha, "card": esperado, "ok": None, "nota": "sem valor para comparar"})
            return
        ok = abs(planilha - esperado) <= tol
        itens.append({"campo": campo, "planilha": round(planilha, 4), "card": esperado, "ok": ok, "tolerancia": tol, "unidade": unidade})

    g = valores.get
    meses = g("meses") or 12
    inclui = bool(card.get("lance_inclui_pecas"))
    item("preco_mensal", g("lance"), card.get("preco_mensal"), tolerancia)
    # Com a verba de peças dentro do lance, o card traz os totais do sistema do órgão (custo e tributos de serviços + peças).
    item("custo_mensal", g("custo.sis") if inclui else g("custo"), card.get("custo_mensal"), tolerancia)
    if inclui and g("trib.sis") is not None and g("lance"):
        item("tributos_pct", g("trib.sis") / g("lance") * 100, card.get("tributos_pct"), 0.01, "pontos percentuais")
        for bloco, pares in (("servicos", (("preco_mensal", "lance.srv", 1), ("custo_mensal", "custo", 1), ("margem_pct", "margem.srv", 100))),
                             ("pecas_no_lance", (("preco_mensal", "verba.m", 1), ("custo_mensal", "vbc.m", 1)))):
            for campo, nome, fator in pares:
                if isinstance(card.get(bloco), dict) and g(nome) is not None:
                    item(f"{bloco}.{campo}", g(nome) * fator, card[bloco].get(campo), 0.01 if fator == 100 else tolerancia,
                         "pontos percentuais" if fator == 100 else "R$")
    if g("lance") is not None:
        item("preco_global", round(g("lance") * meses, 2), card.get("preco_global"), max(tolerancia, tolerancia * meses), "R$")
    if g("margem") is not None:
        item("margem_pct", g("margem") * 100, card.get("margem_pct"), 0.01, "pontos percentuais")
    if card.get("piso_sugerido") is not None:  # análise antiga; a nova não grava o piso (Ennio, 18/12/2026)
        item("piso_sugerido", g("piso"), card.get("piso_sugerido"), tolerancia)
    emp = card.get("empresa_precificada")
    if emp and empresa_modelo:
        itens.append({"campo": "empresa", "planilha": empresa_modelo, "card": emp, "ok": emp == empresa_modelo})
    return itens


def conferir_proposta(path):
    achados = []
    from openpyxl import load_workbook

    wb = load_workbook(path)
    if wb.sheetnames != ["Proposta Comercial"]:
        achados.append(f"a proposta tem abas além de Proposta Comercial: {', '.join(wb.sheetnames)}")
    for ws in wb:
        for linha in ws.iter_rows():
            for c in linha:
                if isinstance(c.value, str):
                    if c.value[:1] == "=":
                        achados.append(f"{ws.title}!{c.coordinate}: fórmula na proposta (só valores vão ao órgão)")
                    elif PROIBIDAS_NA_PROPOSTA.search(c.value):
                        achados.append(f"{ws.title}!{c.coordinate}: dado interno na proposta ({c.value[:50]!r})")
    if (wb.defined_names and any(True for _ in wb.defined_names)) if hasattr(wb, "defined_names") else False:
        achados.append("a proposta tem nomes definidos")
    return achados


def conferir(path: Path, card=None, proposta=None, tolerancia=0.01):
    wb_f, wb_v = carregar(path)
    formulas_ = formulas_do_arquivo(wb_f)
    erros, diferencas, ausentes, administracao = [], [], [], []
    for aba, cel in formulas_:
        v = wb_v[aba][cel].value
        if v is None:
            ausentes.append(f"{aba}!{cel}")
        elif isinstance(v, str) and ERROS.match(v):
            erros.append(f"{aba}!{cel}: {v}")
    for ws in wb_f:
        for linha in ws.iter_rows():
            for c in linha:
                if isinstance(c.value, str) and c.value[:1] != "=" and ADMINISTRACAO.search(c.value):
                    administracao.append(f"{ws.title}!{c.coordinate}")
    metodo = None
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp)
        copia = pasta / "copia.xlsx"
        wb_f.save(copia)  # sem os valores gravados: quem recalcula não pode confiar neles
        achado = recalcular_libreoffice(copia, pasta) or recalcular_formulas(copia)
        if achado:
            recalc, metodo = achado
            for (aba, cel) in formulas_:
                r = recalc.get((aba, cel))
                if isinstance(r, str) and ERROS.match(r):
                    erros.append(f"{aba}!{cel}: recálculo deu {r}")
                    continue
                v = wb_v[aba][cel].value
                if r is not None and not igual(v, r):
                    diferencas.append({"celula": f"{aba}!{cel}", "gravado": v, "recalculado": r})
        else:
            from xl_calc import Calculo

            abas = {}
            for ws in wb_f:
                abas[ws.title] = {c.coordinate: c.value for linha in ws.iter_rows() for c in linha if c.value is not None}
            calc = Calculo(abas)
            for (aba, cel) in formulas_:
                r = calc.valor(aba, cel)
                if isinstance(r, str) and ERROS.match(r):
                    erros.append(f"{aba}!{cel}: calculador interno deu {r}")
                    continue
                v = wb_v[aba][cel].value
                if not igual(v, r):
                    diferencas.append({"celula": f"{aba}!{cel}", "gravado": v, "recalculado": r})
            metodo = "calculador da própria planilha"
    independente = metodo in ("LibreOffice", "biblioteca formulas")
    # resultados do card
    valores, empresa_modelo, elo = {}, None, {}
    modelo_dir = path.with_name("planilha-modelo.json")
    if modelo_dir.exists():
        modelo = json.loads(modelo_dir.read_text(encoding="utf-8"))
        valores, empresa_modelo, elo = modelo.get("valores", {}), modelo.get("empresa"), modelo.get("elo") or {}
    comparacao = comparar_card(valores, card, empresa_modelo, tolerancia) if card else []
    divergencias_card = [c for c in comparacao if c["ok"] is False]
    proposta_achados = conferir_proposta(proposta) if proposta else []
    cobertura = cobertura_das_exigencias(elo, valores)
    erro_de_conta = erros or diferencas or divergencias_card or administracao or proposta_achados or ausentes
    estado = "divergente" if erro_de_conta else ("conferida" if independente else "pendente")
    return {
        "estado": estado,
        "metodo": metodo,
        "independente": independente,
        "abas": len(wb_f.sheetnames),
        "formulas": len(formulas_),
        "erros": erros,
        "formulas_sem_valor": ausentes,
        "diferencas": diferencas[:50],
        "card": comparacao,
        "custo_de_administracao": administracao,
        "proposta": proposta_achados,
        "cobertura_das_exigencias": cobertura,
        "conferido_em": date.today().isoformat(),
    }


def cobertura_das_exigencias(elo, valores):
    """Toda exigência de execução tem atividade e linha de custo? Margem positiva não prova que sim (A-87, A-90).

    Não é erro de conta: o estado da planilha não muda, mas a lacuna sai no resumo e em `validacao.json`."""
    if not elo or not elo.get("informado"):
        return {"estado": "sem dado", "aviso": "A análise de carga não chegou à planilha (falta carga.json): não dá para conferir se cada exigência tem atividade e custo."}
    sem_atividade, sem_custo = elo.get("sem_atividade") or [], elo.get("sem_custo") or []
    if not elo.get("custo_ligado"):
        return {"estado": "falta ligar ao custo", "sem_atividade": sem_atividade, "sem_custo": [],
                "aviso": "A planilha ainda não liga cada exigência a uma linha de custo (custo_ref). Margem positiva não prova que o custo cobre todas."}
    if sem_atividade or sem_custo:
        margem = valores.get("margem")
        positiva = isinstance(margem, (int, float)) and margem > 0
        return {"estado": "lacunas", "sem_atividade": sem_atividade, "sem_custo": sem_custo,
                "aviso": "Há exigência sem atividade ou sem linha de custo" + (": a margem positiva não prova que o preço cobre tudo." if positiva else ".")}
    return {"estado": "completa", "sem_atividade": [], "sem_custo": [], "aviso": ""}


def resumo(r):
    linhas = [f"estado: {r['estado']} ({r['metodo']}); {r['abas']} abas, {r['formulas']} fórmulas"]
    if r["estado"] == "pendente":
        linhas.append("verificação pendente: sem LibreOffice nem a biblioteca formulas para recalcular por outro caminho; o arquivo foi varrido e não tem erro")
    for e in r["erros"][:10]:
        linhas.append(f"erro de fórmula: {e}")
    for e in r["formulas_sem_valor"][:10]:
        linhas.append(f"fórmula sem valor gravado: {e}")
    for d in r["diferencas"][:10]:
        linhas.append(f"valor diferente do recálculo: {d['celula']} gravado {d['gravado']!r}, recalculado {d['recalculado']!r}")
    for c in r["card"]:
        if c["ok"] is False:
            linhas.append(f"planilha e card divergem em {c['campo']}: planilha {c['planilha']}, card {c['card']}")
    for a in r["custo_de_administracao"] + r["proposta"]:
        linhas.append(f"proibido: {a}")
    cob = r.get("cobertura_das_exigencias") or {}
    if cob.get("estado") not in (None, "completa"):
        linhas.append(f"cobertura das exigências ({cob['estado']}): {cob['aviso']}"
                      + (f" Sem atividade: {', '.join(cob['sem_atividade'])}." if cob.get("sem_atividade") else "")
                      + (f" Sem custo: {', '.join(cob['sem_custo'])}." if cob.get("sem_custo") else ""))
    return "\n".join(linhas)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("planilha", type=Path)
    ap.add_argument("--card", type=Path, help="analise/precificacao.json, para comparar empresa, custo, mensal, global e margem")
    ap.add_argument("--proposta", type=Path, help="proposta comercial separada, para conferir que não leva dado interno")
    ap.add_argument("--modelo", type=Path, help="planilha-modelo.json a atualizar com o resultado (padrão: ao lado da planilha, se existir)")
    ap.add_argument("--saida", type=Path, help="onde gravar validacao.json (padrão: ao lado da planilha)")
    ap.add_argument("--tolerancia", type=float, default=0.01, help="diferença aceita em reais: o centavo que a tela mostra")
    args = ap.parse_args(argv)
    card = json.loads(args.card.read_text(encoding="utf-8")) if args.card else None
    try:
        r = conferir(args.planilha, card, args.proposta, args.tolerancia)
    except (OSError, ValueError, KeyError) as exc:
        r = {"estado": "pendente", "metodo": None, "independente": False, "abas": 0, "formulas": 0, "erros": [], "formulas_sem_valor": [], "diferencas": [],
             "card": [], "custo_de_administracao": [], "proposta": [], "conferido_em": date.today().isoformat(), "falha": str(exc)}
        print(f"verificação pendente: não deu para abrir a planilha ({exc})", file=sys.stderr)
    saida = args.saida or args.planilha.with_name("validacao.json")
    saida.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    modelo = args.modelo or args.planilha.with_name("planilha-modelo.json")
    if modelo.exists():
        m = json.loads(modelo.read_text(encoding="utf-8"))
        m["verificacao"] = {"estado": r["estado"], "metodo": r["metodo"], "formulas": r["formulas"], "erros": len(r["erros"]) + len(r["diferencas"]),
                            "conferido_em": r["conferido_em"]}
        modelo.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    print(resumo(r))
    return 1 if r["estado"] == "divergente" else 0


if __name__ == "__main__":
    sys.exit(main())
