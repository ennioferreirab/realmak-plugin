#!/usr/bin/env python3
"""Conta dias úteis para trás ou para frente, com os feriados nacionais (sem internet, sem conta de cabeça).

Uso:
  python3 dias_uteis.py --antes 2026-12-18 --dias 3            # 3º dia útil anterior à data -> 2026-12-15
  python3 dias_uteis.py --depois 2026-12-18 --dias 2           # 2º dia útil seguinte à data
  python3 dias_uteis.py --antes 2026-12-18 --dias 3 --corridos # dias corridos, sem pular fim de semana nem feriado
  python3 dias_uteis.py --antes 2026-12-18 --dias 3 --feriado 2026-12-14   # feriado local confirmado (repetível)

Dia útil = segunda a sexta que não seja feriado. A contagem não inclui a data de partida: o "3º dia útil
anterior a 18/12" conta 17, 16 e 15. Feriados nacionais: 1/1, Sexta-feira Santa, 21/4, 1/5, 7/9, 12/10, 2/11,
15/11, 20/11 (a partir de 2024) e 25/12. Carnaval, Corpus Christi e feriado estadual ou municipal NÃO entram:
quando um deles cai na janela contada, a saída lista em `facultativos_na_janela` e o analista decide (confere o
calendário do órgão, repete com --feriado e diz na `regra` do cadastro prévio o que valeu).

Saída: JSON com `data_limite` (AAAA-MM-DD), `feriados_na_janela` e `facultativos_na_janela`.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta

FIXOS = ((1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (12, 25))


def pascoa(ano: int) -> date:
    """Domingo de Páscoa (algoritmo gregoriano de Meeus/Jones/Butcher)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    mes = (h + el - 7 * m + 114) // 31
    dia = (h + el - 7 * m + 114) % 31 + 1
    return date(ano, mes, dia)


def feriados_nacionais(ano: int) -> set[date]:
    dias = {date(ano, m, d) for m, d in FIXOS}
    if ano >= 2024:
        dias.add(date(ano, 11, 20))
    dias.add(pascoa(ano) - timedelta(days=2))  # Sexta-feira Santa
    return dias


def facultativos(ano: int) -> set[date]:
    """Carnaval (segunda e terça) e Corpus Christi: ponto facultativo, não feriado nacional."""
    p = pascoa(ano)
    return {p - timedelta(days=48), p - timedelta(days=47), p + timedelta(days=60)}


def dia_util(dia: date, extras: set[date]) -> bool:
    return dia.weekday() < 5 and dia not in feriados_nacionais(dia.year) and dia not in extras


def deslocar(partida: date, dias: int, sentido: int, corridos: bool = False, extras: set[date] | None = None) -> date:
    """`dias` dias úteis (ou corridos) a partir de `partida`, para trás (sentido -1) ou para frente (+1)."""
    extras = extras or set()
    if dias < 0:
        raise ValueError("dias deve ser zero ou positivo")
    if corridos:
        return partida + timedelta(days=sentido * dias)
    atual, contados = partida, 0
    while contados < dias:
        atual += timedelta(days=sentido)
        if dia_util(atual, extras):
            contados += 1
    return atual


def calcular(partida: date, dias: int, sentido: int, corridos: bool = False, extras: set[date] | None = None) -> dict:
    extras = extras or set()
    limite = deslocar(partida, dias, sentido, corridos, extras)
    inicio, fim = sorted((partida, limite))
    janela = [inicio + timedelta(days=n) for n in range((fim - inicio).days + 1)]
    nacionais = sorted(d for d in janela if d in feriados_nacionais(d.year))
    facult = sorted(d for d in janela if d in facultativos(d.year))
    return {
        "partida": partida.isoformat(),
        "dias": dias,
        "tipo": "corridos" if corridos else "uteis",
        "sentido": "antes" if sentido < 0 else "depois",
        "data_limite": limite.isoformat(),
        "feriados_na_janela": [d.isoformat() for d in nacionais],
        "facultativos_na_janela": [d.isoformat() for d in facult],
        "feriados_extras_usados": sorted(d.isoformat() for d in extras),
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sentido = ap.add_mutually_exclusive_group(required=True)
    sentido.add_argument("--antes", metavar="AAAA-MM-DD", help="data de partida; conta para trás")
    sentido.add_argument("--depois", metavar="AAAA-MM-DD", help="data de partida; conta para frente")
    ap.add_argument("--dias", type=int, required=True, help="quantos dias contar (3 = 3º dia útil)")
    ap.add_argument("--corridos", action="store_true", help="dias corridos em vez de úteis")
    ap.add_argument("--feriado", action="append", default=[], metavar="AAAA-MM-DD", help="feriado local confirmado")
    args = ap.parse_args(argv)
    try:
        partida = date.fromisoformat(args.antes or args.depois)
        extras = {date.fromisoformat(f) for f in args.feriado}
        saida = calcular(partida, args.dias, -1 if args.antes else 1, args.corridos, extras)
    except ValueError as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    print(json.dumps(saida, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
