"""Calcula as fórmulas da planilha, para gravar o valor de cada célula junto da fórmula.

Mesma conta do `calc.js` que roda no painel: um só cálculo. Cobre só as funções que a planilha usa.
`abas` é `{aba: {celula: valor ou "=fórmula"}}`.
"""

from __future__ import annotations

import math
import re

__all__ = ["Calculo", "ErroCalculo"]


class ErroCalculo(Exception):
    pass


NOME_ABA = r"(?:'[^']+'|[A-Za-zÀ-ú_][\wÀ-ú]*)"
TOKEN = re.compile(
    r"\s*(?:"
    r'("(?:[^"]|"")*")'  # 1 texto
    r"|(\d+(?:\.\d+)?)"  # 2 número
    rf"|({NOME_ABA}!)?(\$?[A-Z]{{1,2}}\$?\d+)(?::(\$?[A-Z]{{1,2}}\$?\d+))?(?![A-Za-z(])"  # 3 aba, 4 célula, 5 fim do intervalo
    r"|([A-Z]+)(?=\()"  # 6 função
    r"|(TRUE|FALSE)"  # 7 lógico
    r"|(<=|>=|<>|[-+*/^&=<>(),%])"  # 8 operador
    r")"
)
CELULA = re.compile(r"([A-Z]+)(\d+)")


def _col(c):
    n = 0
    for x in c:
        n = n * 26 + ord(x) - 64
    return n


def _letras(i):
    s = ""
    while i:
        i, m = divmod(i - 1, 26)
        s = chr(65 + m) + s
    return s


def _plano(x):
    saida = []
    for v in x:
        if isinstance(v, list):
            saida.extend(_plano(v))
        else:
            saida.append(v)
    return saida


def _escalar(x):
    while isinstance(x, list):
        x = x[0] if x else None
    return x


def _n(x):
    x = _escalar(x)
    if x is None or x == "":
        return 0
    if isinstance(x, bool):
        return int(x)
    if isinstance(x, (int, float)):
        return x
    raise ErroCalculo("#VALUE!")


def _b(x):
    return x != "" if isinstance(x, str) else bool(x)


def _arred(v, d, modo):
    p = 10**d
    x = abs(v) * p
    s = -1 if v < 0 else 1
    if modo == 0:
        r = math.floor(x + 0.5 + 1e-9)
    elif modo > 0:
        r = math.ceil(x - 1e-9)
    else:
        r = math.floor(x + 1e-9)
    return s * r / p


def _igual(x, y):
    if isinstance(x, str) and isinstance(y, str):
        return x.lower() == y.lower()
    a = ("" if isinstance(y, str) else 0) if x is None else x
    b = ("" if isinstance(x, str) else 0) if y is None else y
    return a == b


def _criterio(c):
    if not isinstance(c, str):
        return lambda x: x == c
    m = re.match(r"^(<=|>=|<>|<|>|=)?(.*)$", c, re.S)
    op, t = m.group(1) or "=", m.group(2)
    try:
        v = float(t) if t != "" else t
    except ValueError:
        v = t
    padrao = None
    if isinstance(v, str) and re.search(r"[*?]", v):
        padrao = re.compile("^" + re.escape(v).replace(r"\*", ".*").replace(r"\?", ".") + "$", re.I)

    def teste(x):
        if padrao:
            return (isinstance(x, str) and bool(padrao.match(x))) == (op == "=")
        if op == "=":
            return _igual(x, v)
        if op == "<>":
            return not _igual(x, v)
        if not isinstance(x, (int, float)) or isinstance(x, bool):
            return False
        return {"<": x < v, ">": x > v, "<=": x <= v, ">=": x >= v}[op]

    return teste


def _texto(v):
    v = _escalar(v)
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        if float(v).is_integer():
            return str(int(v))
        return format(v, ".15g").replace(".", ",")
    return str(v)


def _fixed(a):
    d = int(_n(a[1])) if len(a) > 1 else 2
    v = _n(a[0])
    s = f"{_arred(v, d, 0):,.{d}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def _index(a):
    m = a[0]
    if isinstance(m, list) and m and isinstance(m[0], list):
        i = int(_n(a[1])) - 1
        if len(m) == 1:
            return m[0][i]
        return m[i][int(_n(a[2])) - 1 if len(a) > 2 else 0]
    return m


def _match(a):
    for i, x in enumerate(_plano([a[1]])):
        if _igual(x, a[0]):
            return i + 1
    raise ErroCalculo("#N/A")


def _numeros(a):
    return [x for x in _plano(a) if isinstance(x, (int, float)) and not isinstance(x, bool)]


def _extremo(f):
    def g(a):
        v = _numeros(a)
        return f(v) if v else 0

    return g


def _mediana(a):
    s = sorted(_numeros(a))
    if not s:
        raise ErroCalculo("#NUM!")
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2


def _sumif(a):
    k = _criterio(a[1])
    r = _plano([a[0]])
    s = _plano([a[2] if len(a) > 2 else a[0]])
    return sum(_n(s[i]) for i, x in enumerate(r) if k(x))


def _sumproduct(a):
    f = [_plano([x]) for x in a]
    total = 0
    for i in range(len(f[0])):
        p = 1
        for c in f:
            v = c[i]
            p *= v if isinstance(v, (int, float)) and not isinstance(v, bool) else (1 if v is True else 0)
        total += p
    return total


FN = {
    "SUM": lambda a: sum(_numeros(a)),
    "MAX": _extremo(max),
    "MIN": _extremo(min),
    "ABS": lambda a: abs(_n(a[0])),
    "ROUND": lambda a: _arred(_n(a[0]), int(_n(a[1])), 0),
    "ROUNDUP": lambda a: _arred(_n(a[0]), int(_n(a[1])), 1),
    "ROUNDDOWN": lambda a: _arred(_n(a[0]), int(_n(a[1])), -1),
    "INT": lambda a: math.floor(_n(a[0]) + 1e-9),
    "AND": lambda a: all(_b(x) for x in _plano(a)),
    "OR": lambda a: any(_b(x) for x in _plano(a)),
    "NOT": lambda a: not _b(a[0]),
    "COUNTIF": lambda a: sum(1 for x in _plano([a[0]]) if _criterio(a[1])(x)),
    "COUNTA": lambda a: sum(1 for x in _plano(a) if x is not None and x != ""),
    "COUNT": lambda a: len(_numeros(a)),
    "SUMIF": _sumif,
    "SUMPRODUCT": _sumproduct,
    "MEDIAN": _mediana,
    "INDEX": _index,
    "MATCH": _match,
    "FIXED": _fixed,
}


class Calculo:
    def __init__(self, abas):
        self.abas = abas
        self.mem = {}
        self.pilha = set()
        self.prog = {}
        for a, celulas in abas.items():
            for c, v in celulas.items():
                if isinstance(v, str) and v[:1] == "=":
                    self.prog[(a, c)] = self._compila(v, a)

    def muda(self, aba, celula, valor):
        self.abas[aba][celula] = valor
        if (aba, celula) in self.prog:
            del self.prog[(aba, celula)]
        if isinstance(valor, str) and valor[:1] == "=":
            self.prog[(aba, celula)] = self._compila(valor, aba)
        self.mem = {}

    def val(self, aba, celula):
        k = (aba, celula)
        if k in self.mem:
            return self.mem[k]
        p = self.prog.get(k)
        if p is None:
            v = self.abas[aba].get(celula)
            self.mem[k] = v
            return v
        if k in self.pilha:
            raise ErroCalculo(f"#CICLO {aba}!{celula}")
        self.pilha.add(k)
        try:
            v = p()
            if v is None:
                v = 0
            self.mem[k] = v
            return v
        finally:
            self.pilha.discard(k)

    def valor(self, aba, celula):
        """Valor da célula; erro vira texto `#ERRO ...` (a planilha acusa em Checks e na conferência)."""
        try:
            return self.val(aba, celula)
        except (ErroCalculo, ZeroDivisionError, IndexError, KeyError, ValueError, TypeError) as exc:
            self.pilha.clear()
            return f"#ERRO {exc}"

    def todos(self):
        return {a: {c: self.valor(a, c) for c in cel} for a, cel in self.abas.items()}

    # ------------------------------------------------------------------ compilação
    def _compila(self, f, aba):
        tokens = []
        pos = 1
        while pos < len(f):
            m = TOKEN.match(f, pos)
            if not m:
                raise ErroCalculo(f"fórmula: {f} @{pos}")
            pos = m.end()
            if m.group(1) is not None:
                tokens.append(("s", m.group(1)[1:-1].replace('""', '"')))
            elif m.group(2):
                tokens.append(("n", float(m.group(2))))
            elif m.group(4):
                a = m.group(3)[:-1].strip("'") if m.group(3) else aba
                tokens.append(("r", a, m.group(4).replace("$", ""), m.group(5).replace("$", "") if m.group(5) else None))
            elif m.group(6):
                tokens.append(("f", m.group(6)))
            elif m.group(7):
                tokens.append(("b", m.group(7) == "TRUE"))
            else:
                tokens.append(("o", m.group(8)))
        return _Parser(self, f, tokens).expressao()


class _Parser:
    def __init__(self, calc, f, tokens):
        self.c, self.f, self.t, self.p = calc, f, tokens, 0

    def op(self, *ops):
        if self.p < len(self.t) and self.t[self.p][0] == "o" and self.t[self.p][1] in ops:
            self.p += 1
            return self.t[self.p - 1][1]
        return None

    def espera(self, o):
        if not self.op(o):
            raise ErroCalculo(f"esperava {o} em {self.f}")

    def expressao(self):
        r = self.cmp()
        if self.p < len(self.t):
            raise ErroCalculo(f"sobra em {self.f}")
        return lambda: _escalar(r())

    def cmp(self):
        a = self.cat()
        while (o := self.op("=", "<>", "<", ">", "<=", ">=")) is not None:
            a = self._compara(a, self.cat(), o)
        return a

    @staticmethod
    def _compara(x, y, q):
        def f():
            u, v = _escalar(x()), _escalar(y())
            if q == "=":
                return _igual(u, v)
            if q == "<>":
                return not _igual(u, v)
            i = 0 if u is None else u
            j = 0 if v is None else v
            if isinstance(i, str) != isinstance(j, str):
                return isinstance(j, str)  # texto é maior que número, como no Excel
            return {"<": i < j, ">": i > j, "<=": i <= j, ">=": i >= j}[q]

        return f

    @staticmethod
    def _junta(x, y):
        return lambda: _texto(x()) + _texto(y())

    @staticmethod
    def _soma(x, y, o):
        if o == "+":
            return lambda: _n(x()) + _n(y())
        return lambda: _n(x()) - _n(y())

    @staticmethod
    def _potencia(x, y):
        return lambda: _n(x()) ** _n(y())

    def cat(self):
        a = self.add()
        while self.op("&"):
            a = self._junta(a, self.add())
        return a

    def add(self):
        a = self.mul()
        while (o := self.op("+", "-")) is not None:
            a = self._soma(a, self.mul(), o)
        return a

    def mul(self):
        a = self.pot()
        while (o := self.op("*", "/")) is not None:
            x, y = a, self.pot()

            def f(x=x, y=y, o=o):
                d = _n(y())
                if o == "/" and d == 0:
                    raise ErroCalculo("#DIV/0!")
                return _n(x()) * d if o == "*" else _n(x()) / d

            a = f
        return a

    def pot(self):
        a = self.un()
        while self.op("^"):
            a = self._potencia(a, self.un())
        return a

    def un(self):
        if self.op("-"):
            x = self.un()
            return lambda: -_n(x())
        if self.op("+"):
            return self.un()
        a = self.atomo()
        while self.op("%"):
            a = (lambda x: lambda: _n(x()) / 100)(a)
        return a

    def atomo(self):
        if self.p >= len(self.t):
            raise ErroCalculo(f"fim: {self.f}")
        t = self.t[self.p]
        self.p += 1
        k = t[0]
        if k in ("s", "n", "b"):
            return lambda: t[1]
        if k == "r":
            _, a, ini, fim = t
            if a not in self.c.abas:
                raise ErroCalculo(f"aba {a}")
            if not fim:
                return lambda: self.c.val(a, ini)
            A, B = CELULA.match(ini), CELULA.match(fim)

            def faixa():
                return [
                    [self.c.val(a, _letras(c) + str(r)) for c in range(_col(A.group(1)), _col(B.group(1)) + 1)]
                    for r in range(int(A.group(2)), int(B.group(2)) + 1)
                ]

            return faixa
        if k == "f":
            self.espera("(")
            args = []
            if not self.op(")"):
                while True:
                    args.append(self.cmp())
                    if not self.op(","):
                        break
                self.espera(")")
            nome = t[1]
            if nome == "IF":
                return lambda: (args[1]() if _b(_escalar(args[0]())) else (args[2]() if len(args) > 2 else False))
            if nome == "IFERROR":

                def tenta():
                    try:
                        return _escalar(args[0]())
                    except (ErroCalculo, ZeroDivisionError, IndexError, KeyError, ValueError, TypeError):
                        return args[1]()

                return tenta
            if nome not in FN:
                raise ErroCalculo(f"função {nome}")
            return lambda: FN[nome]([x() for x in args])
        if t[1] == "(":
            x = self.cmp()
            self.espera(")")
            return x
        raise ErroCalculo(f"símbolo em {self.f}")
