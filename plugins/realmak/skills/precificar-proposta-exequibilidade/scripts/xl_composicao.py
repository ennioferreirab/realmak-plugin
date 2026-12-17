"""Planilha de composição de custos que acompanha a proposta: só valores, sem fórmula, sem margem mínima, sem piso, sem lances.

Sai da mesma conta da planilha interna (`planilha-modelo.json`), para o preço e a composição serem os mesmos.
Mostra equipe, custos operacionais e a formação do preço (custos, tributos, lucro e lance).
"""

from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xl_base  # noqa: E402
from xl_calc import Calculo  # noqa: E402


def _num(c):
    n = 0
    for x in c:
        n = n * 26 + ord(x) - 64
    return n


def _faixa(nomes, valores, nome):
    ref = nomes.get(nome)
    if not ref or ":" not in ref:
        return []
    aba, intervalo = ref.split("!")
    (c0, r0), (c1, r1) = [re.match(r"\$?([A-Z]+)\$?(\d+)", x).groups() for x in intervalo.split(":")]
    cols = [xl_base.col(i) for i in range(_num(c0), _num(c1) + 1)]
    v = valores[aba.strip("'")]
    return [[v.get(f"{c}{r}") for c in cols] for r in range(int(r0), int(r1) + 1)]


def _n(x):
    return x if isinstance(x, (int, float)) else 0


def recalcular(modelo, lance=None):
    """Valores de todas as células do modelo, com o lance trocado quando informado."""
    calc = Calculo({a: dict(c) for a, c in modelo["abas"].items()})
    if lance is not None:
        aba, cel = modelo["nomes"]["lance"].replace("$", "").split("!")
        calc.muda(aba.strip("'"), cel, float(lance))
    return calc.todos()


def montar(modelo, valores, titulo):
    nomes = modelo["nomes"]
    abas = []

    def nova(nome, larg):
        a = xl_base.Aba(nome, "con", larg, f"{nome}: {titulo}", "Valores por mês, em reais")
        abas.append(a)
        return a

    mo = nova("Custos MO", [34, 11, 16, 16, 16, 16, 16])
    linhas = [[x[0], x[1], x[3], x[5], x[6], x[7], x[8]] for x in _faixa(nomes, valores, "mo.tab") if _n(x[8]) or _n(x[7])]
    mo.tab(["Função", "Pessoas", "Salário", "Encargos", "Benefícios", "Por pessoa", "Por mês"], "t022222", linhas or [["Sem equipe", 0, 0, 0, 0, 0, 0]],
           ["Equipe por mês", None, None, None, None, None, sum(_n(x[6]) for x in linhas)])
    op = nova("Custos Operacionais", [40, 18, 18, 18])
    linhas = [[x[0], x[1], x[2], x[3]] for x in _faixa(nomes, valores, "op.tab") if _n(x[1]) or _n(x[2]) or _n(x[3])]
    op.tab(["Custo", "Pago no início", "Gasto por mês", "Custo por mês"], "t222", linhas or [["Sem custo operacional", 0, 0, 0]],
           ["Total", sum(_n(x[1]) for x in linhas), sum(_n(x[2]) for x in linhas), sum(_n(x[3]) for x in linhas)])
    bdi = nova("BDI e Preço", [40, 18, 16])
    bdi.tab(["Parcela", "Por mês", "Do lance"], "t2p", [[x[0], _n(x[1]), _n(x[2])] for x in _faixa(nomes, valores, "form.tab")])
    return abas


def gravar(modelo, saida, titulo, lance=None):
    valores = recalcular(modelo, lance)
    abas = montar(modelo, valores, titulo)
    xl_base.grava(abas, {a.nome: {k: d["v"] for k, d in a.c.items()} for a in abas}, str(saida), titulo="Composição de custos", autor="Proponente", estatico=True)
    return valores
