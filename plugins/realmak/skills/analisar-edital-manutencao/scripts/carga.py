"""Carga de manutenção por tipo de visita, falha e função (Análise de edital v3).

Só biblioteca padrão. As contas partem de parâmetros com chave estável (`regras_grupo.resolver`) e não de texto livre:

- a visita maior entra no lugar da mensal daquele mês (12 visitas por aparelho por ano);
- a conta usa aparelhos por dia por pessoa (já inclui o tempo que não é serviço); os minutos mostram só o serviço;
- falha vira taxa mensal sobre os aparelhos, com horas por corretiva;
- horas e pessoas saem por função, e o mês mais pesado é testado à parte;
- sem o edital fixar o mês de cada aparelho, as visitas maiores são escalonadas de forma uniforme pelos meses (anual em 12,
  semestral em 6, quadrimestral em 4: um grupo de aparelhos por mês). Só concentra tudo no mesmo mês quando o edital manda
  (`concentrar_visitas: true` na família, com `concentrar_fonte`); o caso concentrado fica como informação (`se_concentrado`).
"""

from __future__ import annotations

import math
import re
import runpy
import unicodedata
from pathlib import Path

JORNADA_H = 8.0
INTERVALO = {"mensal": 1, "bimestral": 2, "trimestral": 3, "quadrimestral": 4, "semestral": 6, "anual": 12}  # em meses
# A visita quadrimestral não tem número próprio no painel do CRM: vale o da trimestral (rotina). O mês fica no calendário.
PARAMETRO_DE = {"quadrimestral": "trimestral"}
PERFIL_PREVENTIVA = "Técnico ou ajudante"
PERFIL_CORRETIVA = "Técnico e ajudante (dupla)"
FUNCOES = ("Técnico", "Ajudante", "Engenheiro")
ORIGENS = ("edital", "card", "tipo_servico", "grupo", "reserva")
REGRAS_GRUPO = "precificar-proposta-exequibilidade/scripts/regras_grupo.py"
UNICO_NUM = re.compile(r"^\s*-?\d+(?:[.,]\d+)?\s*$")


def num(valor):
    """Número de verdade: int, float ou texto só com número ("8", "1,5"). Qualquer outra coisa é None, nunca zero."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return valor if math.isfinite(valor) else None
    if isinstance(valor, str) and UNICO_NUM.match(valor):
        return float(valor.strip().replace(",", "."))
    return None


def sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", str(texto or "")) if not unicodedata.combining(c)).lower()


# ------------------------------------------------------------------ parâmetros


def _regras_grupo():
    aqui = Path(__file__).resolve()
    for base in (aqui.parents[2], aqui.parents[4] / "skills", aqui.parents[4] / "plugins/realmak/skills"):
        arquivo = base / REGRAS_GRUPO
        if arquivo.is_file():
            return runpy.run_path(str(arquivo))
    raise ValueError(f"{REGRAS_GRUPO} não encontrado: sem ele não há como resolver os parâmetros de negócio.")


def resolver_parametros(D, pasta_agente=None, instrucoes=None):
    """({chave: {valor, unidade, rotulo, origem, fonte?, aviso?}}, versões) na ordem edital > card > tipo > grupo > reserva.

    `D["parametros_edital"]` ({chave: {valor, fonte}}) é o que o edital fixa; `D["parametros_card"]`, o ajuste pedido no card.
    `instrucoes` é o `instrucoes_ia.json` (ou o JSON da ferramenta regras_grupo); sem ele, o da pasta do agente."""
    regras = _regras_grupo()
    origem = instrucoes or pasta_agente
    tipo = D.get("tipo_servico") or regras["TIPO_PADRAO"]
    parametros = regras["resolver"](tipo, origem, D.get("parametros_edital"), D.get("parametros_card"))
    return parametros, regras["versoes"](origem)


def valor(P, chave):
    item = P.get(chave)
    return item["valor"] if item else None


def _rank(P, chave):
    item = P.get(chave)
    return ORIGENS.index(item["origem"]) if item else len(ORIGENS)


# ------------------------------------------------------------------ visitas


def calendario_visitas(frequencias, substitui=True):
    """Para cada um dos 12 meses, o tipo de visita preventiva. A maior que cai no mês entra no lugar da mensal.

    Mês 12 é a anual; 6 e 12 são semestrais (a de 12 vira anual); 3, 6, 9 e 12 são trimestrais, e assim por diante.
    Sem `substitui`, as visitas de tipos diferentes no mesmo mês se somam."""
    desconhecidas = [f for f in frequencias if f not in INTERVALO]
    if desconhecidas:
        raise ValueError(f"frequência desconhecida: {', '.join(map(str, desconhecidas))} (use {', '.join(INTERVALO)}).")
    ordem = sorted(set(frequencias), key=lambda f: -INTERVALO[f])
    meses = []
    for mes in range(1, 13):
        achados = [f for f in ordem if mes % INTERVALO[f] == 0]
        meses.append(achados[:1] if substitui else achados)
    return meses


def visitas_por_mes(calendario, qtd, horas=None, concentrada=False):
    """Para cada um dos 12 meses, {tipo de visita: aparelhos visitados}.

    Concentrada: todos os aparelhos seguem o mesmo calendário (a visita anual de todos no mesmo mês).
    Escalonada (padrão): os aparelhos se dividem em tantos grupos quantos meses tem o ciclo do calendário (1, 2, 3, 4, 6 ou 12);
    cada grupo começa num mês diferente. Com número inteiro de aparelhos, o resto da divisão vai para os grupos que deixam o mês
    mais pesado o mais leve possível (`horas`: horas de jornada por aparelho de cada tipo). O mês mais leve da família vira o mês 1."""
    horas = horas or {}
    periodo = next((p for p in (1, 2, 3, 4, 6, 12) if all(calendario[i] == calendario[(i + p) % 12] for i in range(12))), 12)
    peso = [sum(horas.get(t) or 0 for t in calendario[i]) for i in range(12)]
    if concentrada or periodo == 1:
        tamanhos = [qtd]
    elif float(qtd).is_integer():
        base, resto = divmod(int(qtd), periodo)
        tamanhos = [base] * periodo

        def mais_pesado(t):
            return max(sum(t[c] * peso[(m - c) % 12] for c in range(periodo)) for m in range(12))

        for _ in range(resto):
            melhor = min((c for c in range(periodo)), key=lambda c: (mais_pesado([n + (i == c) for i, n in enumerate(tamanhos)]), c))
            tamanhos[melhor] += 1
    else:
        tamanhos = [qtd / periodo] * periodo
    meses = []
    for m in range(12):
        achados = {}
        for c, n in enumerate(tamanhos):
            for t in calendario[(m - c) % 12]:
                achados[t] = achados.get(t, 0) + n
        meses.append({t: n for t, n in achados.items() if n})
    if not concentrada:
        # O primeiro mês já pesa com plano, inventário e levantamento: o plano põe nele o mês mais leve da família.
        carga_do_mes = [sum(n * (horas.get(t) or 0) for t, n in m.items()) for m in meses]
        inicio = min(range(12), key=lambda m: (round(carga_do_mes[m], 6), m))
        meses = meses[inicio:] + meses[:inicio]
    return meses


def horas_por_visita(tipo, P, jornada=JORNADA_H):
    """(horas de jornada por aparelho, base) de uma visita. None quando o tipo não tem número: nunca vira zero.

    Normal: jornada ÷ aparelhos por dia por pessoa. Se o edital (ou o card) fixa o tempo por aparelho e não o ritmo
    por dia, vale o tempo: minutos ÷ 60, sem folga de deslocamento."""
    tipo = PARAMETRO_DE.get(tipo, tipo)
    dia, minutos = valor(P, f"preventiva.{tipo}_dia_pessoa"), valor(P, f"preventiva.{tipo}_min")
    usa_minutos = minutos is not None and (dia is None or _rank(P, f"preventiva.{tipo}_min") < _rank(P, f"preventiva.{tipo}_dia_pessoa"))
    if usa_minutos:
        return minutos / 60, "minutos"
    if dia:
        return jornada / dia, "dia"
    return None, ""


# ------------------------------------------------------------------ funções


def funcao(texto):
    """Função de campo de um nome de cargo ou de um perfil: Técnico, Ajudante, Engenheiro ou Outros."""
    achadas = funcoes_do_perfil(texto)
    return achadas[0] if achadas else "Outros"


def funcoes_do_perfil(texto):
    t = sem_acento(texto)
    achadas = []
    for nome, padrao in (("Engenheiro", r"engenheir"), ("Técnico", r"tecnic|eletric|mecanic|operador|eletronic"),
                         ("Ajudante", r"ajudante|auxiliar|servente")):
        m = re.search(padrao, t)
        if m:
            achadas.append((m.start(), nome))
    return [nome for _, nome in sorted(achadas)]


def e_flexivel(perfil):
    """"Técnico ou ajudante": quem estiver livre faz, em paralelo."""
    return len(funcoes_do_perfil(perfil)) > 1 and bool(re.search(r"\bou\b", sem_acento(perfil)))


def repartir(perfil, flex=None):
    """{função: fração} das horas de uma atividade.

    "Técnico e ajudante (dupla)" e "Técnico, motorista" dividem por igual entre as funções de campo citadas.
    "Técnico ou ajudante" (quem estiver livre faz) usa a divisão de `distribuir_flexivel`; sem ela, por igual."""
    achadas = funcoes_do_perfil(perfil) or ["Outros"]
    if len(achadas) == 1:
        return {achadas[0]: 1.0}
    if e_flexivel(perfil) and flex and frozenset(achadas) in flex:
        return dict(flex[frozenset(achadas)])
    return {f: 1 / len(achadas) for f in achadas}


def distribuir_flexivel(fixa, pools, oferta):
    """Divide as horas "técnico ou ajudante" entre as funções, igualando o uso (demanda ÷ horas da equipe).

    `fixa`: {função: horas já atribuídas}; `pools`: {frozenset(funções): horas}; `oferta`: {função: horas da equipe}.
    Devolve ({função: demanda total}, {frozenset: {função: fração}})."""
    demanda, fracoes = dict(fixa), {}
    for funcoes, horas in pools.items():
        ativas = [f for f in funcoes if oferta.get(f, 0) > 0]
        if not ativas:
            fracoes[funcoes] = {f: 1 / len(funcoes) for f in funcoes}
            for f in funcoes:
                demanda[f] = demanda.get(f, 0) + horas / len(funcoes)
            continue
        while True:
            nivel = (horas + sum(demanda.get(f, 0) for f in ativas)) / sum(oferta[f] for f in ativas)
            cheias = [f for f in ativas if demanda.get(f, 0) / oferta[f] >= nivel and len(ativas) > 1]
            if not cheias:
                break
            ativas.remove(max(cheias, key=lambda f: demanda.get(f, 0) / oferta[f]))
        partes = {f: max(0.0, nivel * oferta[f] - demanda.get(f, 0)) for f in ativas}
        soma = sum(partes.values()) or 1
        fracoes[funcoes] = {f: partes.get(f, 0) / soma for f in funcoes}
        for f, h in partes.items():
            demanda[f] = demanda.get(f, 0) + h
    return demanda, fracoes


# ------------------------------------------------------------------ aparelhos


def _ids(valor):
    """Requisito de origem: um id ("R-01") ou uma lista deles."""
    return ", ".join(map(str, valor)) if isinstance(valor, list) else str(valor or "")


def expandir_aparelhos(D, P, jornada=JORNADA_H):
    """(linhas de `escopo`, detalhes) das famílias de aparelhos de `D["aparelhos"]`.

    Uma linha por tipo de visita (vezes por ano, aparelhos, horas de jornada por aparelho) e uma de corretiva por taxa
    de falha. O ritmo (aparelhos por dia por pessoa) e os dias da equipe saem em `detalhes`."""
    linhas, detalhes = [], []
    substitui = valor(P, "preventiva.visita_maior_substitui_mensal") != "nao"
    pct, horas_corretiva = valor(P, "corretiva.falha_mensal_pct"), valor(P, "corretiva.horas")
    for i, g in enumerate(D.get("aparelhos") or []):
        nome, qtd = g.get("grupo", f"família {i + 1}"), num(g.get("quantidade"))
        pessoas = num(g.get("pessoas")) or valor(P, "equipe.dupla") or 2
        calendario = calendario_visitas(g.get("frequencias") or [], substitui)
        vezes = {t: sum(t in m for m in calendario) for t in INTERVALO}
        req, perfil = _ids(g.get("requisito", "")), g.get("perfil") or PERFIL_PREVENTIVA
        det = {"grupo": nome, "quantidade": qtd, "pessoas": pessoas, "calendario": calendario,
               "visitas_ano": {t: n for t, n in vezes.items() if n}, "horas_visita": {}, "minutos": {},
               "servico_h_dia": {}, "dias_equipe": {}, "base": {}, "local": g.get("local", ""),
               "capacidade_tr_total": num(g.get("capacidade_tr_total")), "capacidade": g.get("capacidade", ""),
               "criticidade": g.get("criticidade", ""), "perfil": perfil, "extra_h": num(g.get("extra_h_visita")) or 0,
               "concentrada": g.get("concentrar_visitas") is True, "concentrada_fonte": str(g.get("concentrar_fonte") or ""),
               "unidade": g.get("unidade", "aparelho"), "requisito": req}
        for tipo in INTERVALO:
            if not vezes[tipo]:
                continue
            horas, base = horas_por_visita(tipo, P, jornada)
            informada = num((g.get("horas_visita") or {}).get(tipo))  # horas de jornada por aparelho que o edital fixa, sem parâmetro do grupo
            if informada is not None:
                horas, base = informada, "informada"
            extra = num(g.get("extra_h_visita")) or 0  # só o que o ritmo por dia não cobre (acesso, deslocamento interno)
            if horas is not None:
                horas += extra
            tipo_p = PARAMETRO_DE.get(tipo, tipo)
            dia = valor(P, f"preventiva.{tipo_p}_dia_pessoa") if informada is None else (jornada / informada if informada else None)
            minutos = valor(P, f"preventiva.{tipo_p}_min") if informada is None else None
            det["horas_visita"][tipo], det["base"][tipo], det["minutos"][tipo] = horas, base, minutos
            if dia and minutos:
                det["servico_h_dia"][tipo] = round(dia * minutos / 60, 2)
            if qtd is not None and dia:
                det["dias_equipe"][tipo] = round(qtd / (dia * pessoas), 2)
            complemento = ", no lugar da mensal" if (substitui and tipo != "mensal" and "mensal" in (g.get("frequencias") or [])) else ""
            linhas.append(["Preventiva", "Programada", f"Preventiva {tipo} de {nome}{complemento}", req, vezes[tipo], qtd,
                           g.get("unidade", "aparelho"), horas, perfil, g.get("instrumentos", "")])
        det["visitas_mes"] = visitas_por_mes(calendario, qtd or 0, det["horas_visita"], det["concentrada"])
        if g.get("corretiva", True) and qtd is not None and pct is not None and horas_corretiva is not None:
            falhas = qtd * pct / 100
            det["corretiva"] = {"pct": pct, "horas": horas_corretiva, "perfil": g.get("perfil_corretiva") or PERFIL_CORRETIVA}
            det["falhas_mes"] = round(falhas, 2)
            det["falhas_faixa"] = [math.floor(falhas), math.ceil(falhas)]
            linhas.append(["Corretiva", "Não programada",
                           f"Corretivas por falha de {nome}: {pct:g}% dos {qtd:g} aparelhos por mês",
                           _ids(g.get("requisito_corretiva", req)), 12, round(falhas, 4), "falha", horas_corretiva,
                           g.get("perfil_corretiva") or PERFIL_CORRETIVA, g.get("instrumentos", "")])
        detalhes.append(det)
    return linhas, detalhes


def meses_do_ano(detalhes, total_ano, preventiva_ano, concentrado=False):
    """Horas dos 12 meses: a preventiva das famílias segue o calendário de visitas; o resto do escopo é o mesmo todo mês.

    Cada família segue o escalonamento dos seus aparelhos (`visitas_mes`). Com `concentrado`, todas as famílias com a visita
    maior no mesmo mês (o caso mais pesado, só para comparar)."""
    resto = (total_ano - preventiva_ano) / 12
    meses = []
    for mes in range(12):
        preventiva, tipos = 0.0, set()
        for d in detalhes:
            visitas = ({t: d["quantidade"] for t in d["calendario"][mes]} if concentrado else d["visitas_mes"][mes])
            for tipo, n in visitas.items():
                h = d["horas_visita"].get(tipo)
                if h is not None and n is not None:
                    preventiva += n * h
                tipos.add(tipo)
        meses.append({"mes": mes + 1, "visitas": sorted(tipos, key=lambda t: INTERVALO[t]),
                      "preventiva_h": round(preventiva, 2), "horas": round(preventiva + resto, 2)})
    return meses


def pessoas_para(horas, por_pessoa):
    return math.ceil(horas / por_pessoa - 1e-9) if por_pessoa and por_pessoa > 0 else None
