"""Agenda do primeiro ciclo por profissional (visita, dia, hora e quem trava).

Só biblioteca padrão. Parte da agenda da V2 do William com cinco correções:

1. O expediente tem a jornada inteira. A produtividade ("16 por dia") já está nas horas de cada visita; encurtar o dia
   por ela contaria duas vezes. Férias, treinamento e feriados tiram dias da pessoa, não minutos de cada dia.
2. Plantão: pessoas reservadas para chamado ficam fora da preventiva, e a corretiva do mês reserva horas das demais.
3. Serviço maior que um dia (vistoria de 60 h) é partido em dias, em vez de dar "sem vaga".
4. Dupla sem sincronia: o serviço marcado como dupla só anda nos dias em que as duas pessoas estão livres. Na preventiva
   de aparelhos cada pessoa faz o seu aparelho, em paralelo, e não depende da outra.
5. O expediente começa no horário do edital (padrão 08:00), não fixo às 8h; o almoço não é descontado do horário.

Uma falha aqui é ponto a verificar, não prova de inviabilidade: a agenda é uma proposta de encaixe, não o cronograma.
"""

from __future__ import annotations

from datetime import date, timedelta

SEMANA_UTIL = (0, 1, 2, 3, 4)  # segunda a sexta


def pascoa(ano):
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    mes, dia = divmod(h + ell - 7 * m + 114, 31)
    return date(ano, mes, dia + 1)


def feriados_nacionais(ano):
    fixos = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)]
    return {date(ano, m, d) for m, d in fixos} | {pascoa(ano) - timedelta(days=2)}


def dias_uteis(inicio, dias_corridos, semana=SEMANA_UTIL, feriados_extras=()):
    """Dias úteis a partir de `inicio`, sem os feriados nacionais e os que o edital ou a cidade acrescentam."""
    extras = {date.fromisoformat(f) if isinstance(f, str) else f for f in feriados_extras}
    anos = {inicio.year + k for k in range(0, 3)}
    feriados = extras.union(*(feriados_nacionais(a) for a in anos))
    todos = (inicio + timedelta(days=i) for i in range(dias_corridos))
    return [d for d in todos if d.weekday() in semana and d not in feriados]


def calendario(config, hoje=None):
    """(dias úteis do primeiro mês, dias úteis do ano, início) pelo `calendario` do arquivo de dados."""
    config = config or {}
    texto = config.get("inicio")
    inicio = date.fromisoformat(texto) if texto else (hoje or date.today())
    semana = tuple(config.get("semana") or SEMANA_UTIL)
    extras = config.get("feriados_extras") or []
    ano = dias_uteis(inicio, 365, semana, extras)
    mes = dias_uteis(inicio, 30, semana, extras)
    return mes, ano, inicio


def _horario(inicio_expediente, horas):
    h, m = (int(x) for x in inicio_expediente.split(":"))
    minutos = h * 60 + m + round(horas * 60)
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


def _dias_da_pessoa(n_dias, horas_disponiveis, jornada):
    """Dias em que a pessoa trabalha: os que sobram depois de férias, treinamento e corretiva, espalhados no mês."""
    quantos = min(n_dias, max(0, round(horas_disponiveis / jornada)))
    escolhidos, acumulado = set(), 0.0
    passo = quantos / n_dias if n_dias else 0
    for i in range(n_dias):
        antes = int(acumulado + 1e-9)
        acumulado += passo
        if int(acumulado + 1e-9) > antes:
            escolhidos.add(i)
    return escolhidos


def agendar(tarefas, pessoas, dias, jornada=8.0, inicio_expediente="08:00"):
    """Encaixa as tarefas nas pessoas, dia a dia.

    `tarefas`: [{id, descricao, funcoes: {função: fração}, horas (pessoa-horas), dupla}], na ordem de prioridade.
    `pessoas`: [{nome, funcao, horas_mes (para planejado), plantao}]. `dias`: dias úteis do ciclo (date)."""
    ativas = [p for p in pessoas if not p.get("plantao")]
    livre = {}  # (nome, i_dia) -> horas livres no dia
    for p in pessoas:
        disponiveis = _dias_da_pessoa(len(dias), p["horas_mes"], jornada)
        for i in range(len(dias)):
            livre[(p["nome"], i)] = jornada if (i in disponiveis and not p.get("plantao")) else 0.0
    usado = {k: 0.0 for k in livre}
    eventos, resumo_tarefas, sem_agenda = [], [], {}

    def lancar(tarefa, pessoa, i, horas):
        inicio = _horario(inicio_expediente, usado[(pessoa["nome"], i)])
        usado[(pessoa["nome"], i)] += horas
        livre[(pessoa["nome"], i)] -= horas
        eventos.append({"tarefa": tarefa["id"], "descricao": tarefa["descricao"], "profissional": pessoa["nome"],
                        "funcao": pessoa["funcao"], "dia": dias[i].isoformat(), "inicio": inicio,
                        "fim": _horario(inicio_expediente, usado[(pessoa["nome"], i)]), "horas": round(horas, 2)})

    for t in tarefas:
        funcoes = [f for f in t["funcoes"] if any(p["funcao"] == f for p in ativas)] or list(t["funcoes"])
        pendente = 0.0
        if t.get("dupla") and len(funcoes) >= 2:
            falta = t["horas"] / 2  # horas de cada um dos dois
            escolha = [[p for p in ativas if p["funcao"] == f] for f in funcoes[:2]]
            if not all(escolha):
                pendente = t["horas"]
            else:
                for i in range(len(dias)):
                    if falta <= 1e-9:
                        break
                    par = [max(grupo, key=lambda p, i=i: livre[(p["nome"], i)]) for grupo in escolha]
                    corte = min(min(livre[(p["nome"], i)] for p in par), falta)
                    if corte > 1e-9:
                        for p in par:
                            lancar(t, p, i, corte)
                        falta -= corte
                pendente = max(0.0, falta) * 2
        else:
            for f, fracao in t["funcoes"].items():
                falta = t["horas"] * fracao
                grupo = [p for p in ativas if p["funcao"] == f]
                if not grupo:  # função sem horas declaradas (engenheiro rateado): fica fora da agenda, não vira "sem vaga"
                    sem_agenda[f] = sem_agenda.get(f, 0) + falta
                    continue
                for i in range(len(dias)):
                    if falta <= 1e-9 or not grupo:
                        break
                    for p in sorted(grupo, key=lambda p, i=i: -livre[(p["nome"], i)]):
                        corte = min(livre[(p["nome"], i)], falta)
                        if corte > 1e-9:
                            lancar(t, p, i, corte)
                            falta -= corte
                        if falta <= 1e-9:
                            break
                pendente += max(0.0, falta)
        feitos = [e for e in eventos if e["tarefa"] == t["id"]]
        resumo_tarefas.append({"tarefa": t["id"], "descricao": t["descricao"], "horas": round(t["horas"], 2),
                               "primeiro_dia": feitos[0]["dia"] if feitos else None,
                               "ultimo_dia": max(e["dia"] for e in feitos) if feitos else None,
                               "dias": len({e["dia"] for e in feitos}), "uma_vez": bool(t.get("uma_vez")), "pendente_h": round(pendente, 2)})

    por_pessoa = []
    for p in pessoas:
        meus = [e for e in eventos if e["profissional"] == p["nome"]]
        por_pessoa.append({"profissional": p["nome"], "funcao": p["funcao"], "plantao": bool(p.get("plantao")),
                           "horas": round(sum(e["horas"] for e in meus), 2), "dias": len({e["dia"] for e in meus}),
                           "ultimo_dia": max((e["dia"] for e in meus), default=None),
                           "horas_do_mes": round(p["horas_mes"], 2)})
    trabalhando = [p for p in por_pessoa if p["ultimo_dia"]]
    trava = max(trabalhando, key=lambda p: (p["ultimo_dia"], p["horas"]), default=None)
    livres = []  # pessoas com pelo menos 1 h livre em cada dia, mais o plantão: quem atende uma emergência
    for i in range(len(dias)):
        livres.append(sum(1 for p in ativas if livre[(p["nome"], i)] >= 1) + sum(1 for p in pessoas if p.get("plantao")))
    pontos = []
    pendente = round(sum(t["pendente_h"] for t in resumo_tarefas), 2)
    if pendente:
        pontos.append(f"{pendente:g} h não couberam nos dias úteis do ciclo: há tarefa que passa do mês ou falta gente da função.")
    if livres and min(livres) == 0:
        pontos.append("Há dia do ciclo em que ninguém fica livre para uma emergência: precisa de plantão ou de escalonar a preventiva.")
    longas = [t["descricao"] for t in resumo_tarefas if t["uma_vez"] and t["dias"] > 1]
    if longas:
        pontos.append("Serviço pontual de mais de um dia, partido em dias: " + "; ".join(longas) + ".")
    return {"dias_uteis": len(dias), "inicio": dias[0].isoformat() if dias else None,
            "expediente": {"inicio": inicio_expediente, "jornada_h": jornada},
            "tarefas": resumo_tarefas, "profissionais": por_pessoa,
            "trava": trava, "termina_em": max((e["dia"] for e in eventos), default=None),
            "cabe": pendente == 0, "minimo_livres_por_dia": min(livres) if livres else None,
            "sem_agenda_h": {f: round(h, 2) for f, h in sem_agenda.items()},
            "pontos_a_verificar": pontos, "eventos": eventos}
