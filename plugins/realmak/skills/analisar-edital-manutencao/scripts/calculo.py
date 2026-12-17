"""Contas da análise de manutenção.

O relatório e o painel usam estes valores. Número que não é número (texto, vazio, ausente) nunca vira zero: a conta
sai parcial e diz qual atividade ficou sem duração.
"""

import re
from datetime import date

import agenda
import carga
from carga import num


def _n(x):
    """Número para somar; o que não é número entra como 0, mas quem chama sabe o que faltou (ver `num`)."""
    v = num(x)
    return v if v is not None else 0


UMA_VEZ = re.compile(r"mobiliza|implanta|inicial|vistoria|cadastr|transi", re.I)
DEPOIS = re.compile(r"aprova|depois|ap[oó]s|do relat[oó]rio", re.I)  # pontual que vem depois de outra coisa: não é do mês 1
IDS = re.compile(r"[A-Za-z]{1,4}-\d+")
GRUPOS_COM_CUSTO = ("Execução", "SLA e penalidades", "Peças e materiais")  # exigência de habilitação não tem linha de custo
APARELHO_UNICO = re.compile(r"aparelho|unidade|condensadora|evaporadora|ventilador|filtro|split|cassete|equipamento", re.I)


def inventarios(D):
    tabelas = []
    limites = D.get("limites", {})
    for campo, chave, titulo in (
        ("nobreaks", "nobreak", "Nobreaks"),
        ("geradores", "gerador", "Grupos geradores"),
    ):
        linhas = [list(linha[:5]) for linha in D.get(campo, [])]
        if not linhas:
            continue
        tabela = {
            "titulo": titulo,
            "cols": [["Qtd", "num"], ["Potência (kVA)", "num"], ["Fabricante", "filtro"],
                     ["Localização", "filtro"], ["Faixa", "chip"]],
            "linhas": linhas,
            "soma": [0],
            "total": sum(_n(linha[0]) for linha in linhas),
            "resumo": "",
        }
        limite = limites.get(chave)
        if isinstance(limite, (int, float)):
            quantidade = sum(_n(q) for q, potencia, *_ in linhas
                             if isinstance(potencia, (int, float)) and potencia >= limite)
            tabela["destaque"] = {"col": 1, "min": limite, "rotulo": f"≥ {limite} kVA (exigência do item)"}
            tabela["resumo"] = f"{quantidade} com {limite} kVA ou mais"
        tabelas.append(tabela)

    for grupo in D.get("inventario", []):
        if not grupo["linhas"]:
            continue
        tabelas.append({
            "titulo": grupo["categoria"],
            "cols": [["Qtd", "num"], ["Equipamento", "texto"], ["Especificação", "texto"],
                     ["Localização", "filtro"], ["Onde consta", "texto"]],
            "linhas": grupo["linhas"],
            "soma": [0],
            "total": sum(_n(linha[0]) for linha in grupo["linhas"]),
            "resumo": "",
        })
    return tabelas


def _horas_da_linha(e):
    """Horas por ano de uma linha do escopo (vezes × quantidade × horas cada), ou None se faltar número de verdade."""
    fq, vol, t = (num(e[4]), num(e[5]), num(e[7]))
    return fq * vol * t if None not in (fq, vol, t) else None


def _equipe(D, P, cal_ano, jornada):
    """Linhas da equipe com número de verdade. Horas brutas vazias vêm do calendário (jornada × dias úteis do ano ÷ 12)."""
    linhas, faltas = [], []
    for q in D["equipe"]:
        pessoas, brutas, desconto = num(q[1]), num(q[2]), num(q[3])
        if brutas is None and cal_ano:
            brutas = jornada * len(cal_ano) / 12
            q[2] = round(brutas, 1)
        if None in (pessoas, brutas, desconto):
            faltas.append(q[0])
        linhas.append({"nome": q[0], "funcao": carga.funcao(q[0]), "pessoas": pessoas or 0,
                       "unitario": max(0.0, (brutas or 0) - (desconto or 0))})
    return linhas, faltas


def _por_funcao(escopo, horas, equipe, edital):
    """(lista por função, divisão do "técnico ou ajudante"): demanda e oferta em horas por mês, pessoas que a carga pede
    e o mínimo do edital. A equipe fixada pelo edital vale mais que a estimada: o mínimo entra na oferta."""
    minimos = (edital or {}).get("minimo") or {}
    fixada = bool((edital or {}).get("fixada"))
    base = {}
    for q in equipe:
        base.setdefault(q["funcao"], []).append(q)
    oferta, usadas = {}, {}
    for f, linhas in base.items():
        pessoas = sum(q["pessoas"] for q in linhas)
        unitario = (sum(q["pessoas"] * q["unitario"] for q in linhas) / pessoas) if pessoas else 0
        minimo = num(minimos.get(f))
        usadas[f] = max(pessoas, minimo) if (fixada and minimo is not None) else pessoas
        oferta[f] = usadas[f] * unitario
    fixa, pools = {}, {}
    for e, h in zip(escopo, horas, strict=False):
        if not h:
            continue
        perfil = e[8] if len(e) > 8 else ""
        if carga.e_flexivel(perfil):
            chave = frozenset(carga.funcoes_do_perfil(perfil))
            pools[chave] = pools.get(chave, 0) + h / 12
        else:
            for f, fracao in carga.repartir(perfil).items():
                fixa[f] = fixa.get(f, 0) + h * fracao / 12
    demanda, flex = carga.distribuir_flexivel(fixa, pools, oferta)
    funcoes = [f for f in (*carga.FUNCOES, "Outros") if f in demanda or f in base or f in minimos]
    saida = []
    for f in funcoes:
        linhas = base.get(f, [])
        pessoas = sum(q["pessoas"] for q in linhas)
        unitario = (sum(q["pessoas"] * q["unitario"] for q in linhas) / pessoas) if pessoas else 0
        diferentes = len({round(q["unitario"], 1) for q in linhas if q["pessoas"]}) > 1
        composicao = ("média de " + " e ".join(f"{q['pessoas']:g} × {q['unitario']:.0f} h ({q['nome']})" for q in linhas if q["pessoas"])
                      if diferentes else "")
        minimo = num(minimos.get(f))
        efetivas = usadas.get(f, 0)
        total = oferta.get(f, 0)
        d = demanda.get(f, 0)
        capacidade_declarada = unitario > 0
        status = "OK"
        if d and not capacidade_declarada:
            status = "fora da capacidade"  # ex.: engenheiro rateado, só visita e laudo
        elif d > total + 1e-9 or (minimo is not None and pessoas < minimo):
            status = "REVER"
        saida.append({"funcao": f, "demanda_h_mes": round(d, 2), "oferta_h_mes": round(total, 2),
                      "h_por_pessoa": round(unitario, 2), "pessoas_equipe": pessoas, "pessoas_usadas": efetivas,
                      "pessoas_necessarias": carga.pessoas_para(d, unitario) if capacidade_declarada else None,
                      "fte": round(d / unitario, 2) if capacidade_declarada else None,
                      "cobertura": round(total / d, 2) if d else None, "folga_h": round(total - d, 2),
                      "minimo_edital": minimo, "status": status, "composicao": composicao})
    return saida, flex


def _exigencias(D, escopo, horas):
    """Cada exigência do edital com as horas que ela tem no escopo, onde entra no custo e a situação."""
    por_id = {}
    for e, h in zip(escopo, horas, strict=False):
        for rid in IDS.findall(str(e[3])):
            achado = por_id.setdefault(rid, {"horas_ano": 0.0, "atividades": [], "parcial": False})
            achado["atividades"].append(e[2])
            if h is None:
                achado["parcial"] = True
            else:
                achado["horas_ano"] += h
    justificadas = D.get("exigencias_sem_atividade") or {}
    custo_ref = D.get("custo_ref")  # {exigência: [linhas de custo]}, escrito pela precificação (A-48, A-87)
    saida = []
    for r in D["requisitos"]:
        rid, grupo = r[0], r[1]
        achado = por_id.get(rid)
        if achado:
            situacao = "horas parciais" if achado["parcial"] else "na conta"
        elif grupo != "Execução":
            situacao = "outra etapa"  # peças, SLA e qualificação têm outro lugar na conta
        elif rid in justificadas:
            situacao = "justificada"
        else:
            situacao = "sem atividade"
        custos = None
        if isinstance(custo_ref, dict):
            custos = [str(c) for c in (custo_ref.get(rid) or [])]
        saida.append({"id": rid, "grupo": grupo, "texto": r[2], "recursos": r[7],
                      "horas_mes": round(achado["horas_ano"] / 12, 2) if achado else 0.0,
                      "atividades": achado["atividades"] if achado else [], "situacao": situacao,
                      "motivo": justificadas.get(rid, ""), "custos": custos,
                      "precisa_de_custo": grupo in GRUPOS_COM_CUSTO,
                      "sem_custo": custos is not None and grupo in GRUPOS_COM_CUSTO and not custos})
    return saida


def _conferir_divisores(escopo, horas, detalhes_ap, jornada):
    """A-86: unidade de tempo, divisor de aparelhos por dia e pessoas por atividade. Devolve a lista do que não bate."""
    achados = []
    for d in detalhes_ap:
        qtd, pessoas = d["quantidade"], d["pessoas"]
        if "dupla" in carga.sem_acento(str(d.get("perfil", ""))) and pessoas != 2:
            achados.append(f"{d['grupo']}: o perfil fala em dupla, mas a conta usa {pessoas:g} pessoas")
        for tipo, h in d["horas_visita"].items():
            dia = d["dias_equipe"].get(tipo)
            if h is None or qtd is None or dia is None or not pessoas:
                continue
            esperado = qtd * (h - (d.get("extra_h") or 0)) / (pessoas * jornada)
            if abs(esperado - dia) > 0.05 * max(1.0, dia):
                achados.append(f"{d['grupo']}, {tipo}: {dia:g} dias de equipe, mas as horas dão {esperado:.1f}")
            if h > jornada:
                achados.append(f"{d['grupo']}, {tipo}: {h:g} h por aparelho é mais que a jornada de {jornada:g} h (unidade de tempo?)")
    for e, h in zip(escopo, horas, strict=False):
        tempo = num(e[7])
        if e[2] and h is not None and tempo is not None and tempo > 3 * jornada and APARELHO_UNICO.search(str(e[6])):
            achados.append(f"{e[2][:60]}: {tempo:g} h por {e[6]} é mais de 3 jornadas para um só aparelho (unidade de tempo?)")
    return achados


def _tarefas_primeiro_ciclo(escopo, horas, detalhes_ap, flex):
    """Tarefas do primeiro mês para a agenda e a reserva de corretiva por função (horas por mês).

    A preventiva das famílias de aparelhos é a visita que o calendário põe no mês 1. Serviço pontual de início
    (vistoria, mobilização, cadastro) entra inteiro no mês 1; o resto do escopo, na média mensal."""
    tarefas, reserva = [], {}
    for i, (e, h) in enumerate(zip(escopo, horas, strict=False)):
        if not h:
            continue
        perfil = e[8] if len(e) > 8 else ""
        if e[0] == "Corretiva" or e[1] == "Não programada":
            for f, fr in carga.repartir(perfil, flex).items():
                reserva[f] = reserva.get(f, 0) + h * fr / 12
            continue
        pontual = bool(UMA_VEZ.search(f"{e[0]} {e[2]}")) and (num(e[4]) or 0) <= 1 and not DEPOIS.search(e[2])
        familia = next((d for d in detalhes_ap if e[0] == "Preventiva" and f"de {d['grupo']}" in e[2]), None)
        if familia:
            tipo = next((t for t in carga.INTERVALO if f"Preventiva {t} de " in e[2]), None)
            horas_visita = familia["horas_visita"].get(tipo)
            mes1 = (familia["visitas_mes"][0].get(tipo, 0) * horas_visita) if horas_visita is not None else 0.0
        else:
            mes1 = h if pontual else h / 12
        if mes1 <= 0:
            continue
        tarefas.append({"id": f"A-{i + 1:02d}", "descricao": e[2], "funcoes": carga.repartir(perfil, flex),
                        "horas": mes1, "mes1": mes1, "uma_vez": pontual,
                        "dupla": "dupla" in carga.sem_acento(perfil) and e[0] != "Preventiva"})
    return tarefas, reserva


def calcular(D, parametros=None, versoes=None):
    """Todas as contas da análise. `parametros` é o que `carga.resolver_parametros` devolve (sem ele, só a reserva)."""
    limites = D.get("limites", {})
    P = parametros
    if D.get("aparelhos") and P is None:
        P, versoes = carga.resolver_parametros(D)
    P = P or {}
    jornada = num((D.get("calendario") or {}).get("jornada_h")) or carga.JORNADA_H

    # 1. famílias de aparelhos viram linhas do escopo (uma vez só: a conta pode rodar mais de uma vez no mesmo D)
    if D.get("aparelhos") and "_aparelhos" not in D:
        linhas, detalhes = carga.expandir_aparelhos(D, P, jornada)
        D["escopo"] = list(D["escopo"]) + linhas
        D["_aparelhos"] = detalhes
    detalhes_ap = D.get("_aparelhos", [])

    # 2. calendário e equipe
    tem_calendario = bool(D.get("calendario")) or bool(detalhes_ap)
    if tem_calendario:
        cal_mes, cal_ano, inicio = agenda.calendario(D.get("calendario"))
    else:
        cal_mes, cal_ano, inicio = [], [], None
    equipe, equipe_sem_numero = _equipe(D, P, cal_ano if D.get("calendario") else None, jornada)

    # 3. horas por linha: sem número de verdade a linha fica de fora da soma e é listada (nunca vira zero)
    escopo = D["escopo"]
    reais = [_horas_da_linha(e) for e in escopo]
    horas = [h if h is not None else 0 for h in reais]
    sem_duracao = [e[2] for e, h in zip(escopo, reais, strict=False) if h is None and e[2]]
    carga_tipo = {}
    for tipo in ("Programada", "Não programada", "Indireta"):
        ano = sum(h for h, e in zip(horas, escopo, strict=False) if e[1] == tipo)
        carga_tipo[tipo] = [ano, ano / 12]
    total = sum(v[0] for v in carga_tipo.values())
    carga_tipo["Total requerido"] = [total, total / 12]
    req = total / 12

    # 4. função, equipe do edital, mês mais pesado
    edital = D.get("equipe_edital") or {}
    funcoes, flex = _por_funcao(escopo, reais, equipe, edital)
    disp = sum(f["oferta_h_mes"] for f in funcoes) if funcoes else 0
    preventiva_ano = sum((d["quantidade"] or 0) * h * d["visitas_ano"].get(t, 0)
                         for d in detalhes_ap for t, h in d["horas_visita"].items() if h is not None)
    meses = carga.meses_do_ano(detalhes_ap, total, preventiva_ano) if detalhes_ap else []
    pesado = None
    if meses:
        mp = max(meses, key=lambda m: m["horas"])
        com_horas = [f for f in funcoes if f["h_por_pessoa"]]
        pessoas_total = sum(f["pessoas_usadas"] for f in com_horas)
        por_pessoa = disp / pessoas_total if pessoas_total else None
        pesado = {"mes": mp["mes"], "visitas": mp["visitas"], "horas": mp["horas"], "capacidade": round(disp, 1),
                  "cabe": mp["horas"] <= disp + 1e-9, "media": round(req, 1),
                  "pessoas_necessarias": carga.pessoas_para(mp["horas"], por_pessoa) if pessoas_total else None}
        if not all(d["concentrada"] for d in detalhes_ap):
            # Para comparar: todas as visitas maiores no mesmo mês (o que acontece se o órgão não deixar escalonar).
            mc = max(carga.meses_do_ano(detalhes_ap, total, preventiva_ano, concentrado=True), key=lambda m: m["horas"])
            pesado["se_concentrado"] = {"mes": mc["mes"], "horas": mc["horas"], "cabe": mc["horas"] <= disp + 1e-9,
                                        "pessoas_necessarias": carga.pessoas_para(mc["horas"], por_pessoa) if pessoas_total else None}

    # 5. primeiro ciclo (calculado quando há aparelhos ou calendário) e agenda por profissional
    ciclo = D["testes"]["ciclo"]
    primeiro, agenda_saida = None, None
    if tem_calendario and cal_mes:
        tarefas, reserva = _tarefas_primeiro_ciclo(escopo, reais, detalhes_ap, flex)
        carga_m1 = sum(t["mes1"] for t in tarefas) + sum(reserva.values())
        primeiro = {"carga": round(carga_m1, 1), "capacidade": round(disp, 1), "folga": round(disp - carga_m1, 1),
                    "resultado": "Atende" if carga_m1 <= disp + 1e-9 else "Não atende"}
        if detalhes_ap:  # com aparelhos, o ciclo é calculado: a descrição e a observação continuam do analista
            ciclo[1], ciclo[2] = primeiro["carga"], primeiro["capacidade"]
        pessoas_ag = []
        plantao = (D.get("agenda") or {}).get("plantao") or {}
        for f in funcoes:
            n = int(f["pessoas_usadas"] or 0)
            if not f["h_por_pessoa"]:
                continue
            discount = reserva.get(f["funcao"], 0) / n if n else 0
            for k in range(n):
                pessoas_ag.append({"nome": f"{f['funcao']} {k + 1}", "funcao": f["funcao"],
                                   "horas_mes": max(0.0, f["h_por_pessoa"] - discount),
                                   "plantao": k >= n - int(num(plantao.get(f["funcao"])) or 0)})
        com_gente = {p["funcao"] for p in pessoas_ag}
        tarefas_ok = [t for t in tarefas if any(f in com_gente for f in t["funcoes"])]
        fora = [t["descricao"] for t in tarefas if t not in tarefas_ok]
        tarefas_ok.sort(key=lambda t: (not t["uma_vez"], -t["horas"]))
        if pessoas_ag:
            agenda_saida = agenda.agendar(tarefas_ok, pessoas_ag, cal_mes, jornada,
                                          (D.get("agenda") or {}).get("inicio_expediente", "08:00"))
            agenda_saida["fora_da_agenda"] = fora
    v_ciclo = [num(ciclo[1]), num(ciclo[2])]
    # "Atende" só sai com dois números de verdade: texto ("8" contra "1") e vazio não valem zero
    res_ciclo = "Indeterminado" if None in v_ciclo else ("Atende" if v_ciclo[1] >= v_ciclo[0] else "Não atende")

    nb, gr = D.get("nobreaks", []), D.get("geradores", [])
    exigencias = _exigencias(D, escopo, reais)
    sem_atividade = [x["id"] for x in exigencias if x["situacao"] == "sem atividade"]
    sem_custo = [x["id"] for x in exigencias if x["sem_custo"]]
    divisores = _conferir_divisores(escopo, reais, detalhes_ap, jornada)
    busca_ok = isinstance(edital.get("busca"), str) and edital["busca"].strip() != ""
    equipe_do_edital_insuficiente = bool(edital.get("fixada")) and any(
        f["status"] == "REVER" for f in funcoes)
    na_equipe = {q["funcao"] for q in equipe}
    sem_equipe = [e[2] for e in escopo if e[2] and len(e) > 8 and set(carga.funcoes_do_perfil(e[8])) - na_equipe]
    capacidade_ok = (disp > 0 and all(f["status"] != "REVER" for f in funcoes)
                     and (pesado is None or pesado["cabe"]) and (agenda_saida is None or agenda_saida["cabe"])
                     and (primeiro is None or primeiro["resultado"] == "Atende") and res_ciclo != "Não atende")
    checks = [
        ("Requisitos sem grupo", sum(1 for r in D["requisitos"] if r[2] and not r[1])),
        ("Requisitos sem fonte", sum(1 for r in D["requisitos"] if r[2] and not r[3])),
        ("Requisitos sem risco", sum(1 for r in D["requisitos"] if r[2] and not r[8])),
        ("Exigências de execução sem atividade no escopo", len(sem_atividade)),
        ("Exigências que precisam de custo e não têm linha de custo", len(sem_custo)),
        ("Divisor de aparelhos por dia, pessoas ou unidade de tempo que não batem com as horas", len(divisores)),
        ("Atividades sem tipo de carga", sum(1 for e in escopo if e[2] and not e[1])),
        ("Atividades sem duração (horas parciais)", len(sem_duracao)),
        ("Atividades com zero hora por ano", sum(1 for h, e in zip(reais, escopo, strict=False) if e[2] and h == 0)),
        ("Atividades sem requisito de origem", sum(1 for e in escopo if e[2] and not e[3])),
        ("Atividades de função que não está na equipe", len(sem_equipe)),
        ("Peças e materiais sem forma de pagamento", sum(1 for p in D["pecas"] if p[0] and not p[3])),
        ("Equipamentos sem faixa de atendimento", sum(1 for x in nb + gr if _n(x[0]) > 0 and not x[4])),
        ("Carga requerida não calculada (1 = falta)", 0 if total > 0 else 1),
        ("Capacidade da equipe não informada (1 = falta)", 0 if disp > 0 and not equipe_sem_numero else 1),
        ("Busca da equipe mínima do edital não registrada (1 = falta)", 0 if busca_ok else 1),
        ("Funções com horas acima da equipe (REVER)", sum(1 for f in funcoes if f["status"] == "REVER")),
        ("Mês mais pesado acima da capacidade da equipe (1 = não cabe)", 0 if (pesado is None or pesado["cabe"]) else 1),
        ("Teste de pior SLA sem resultado (1 = falta)", 0 if D["testes"]["sla"][3] else 1),
        ("Pontos de atenção sem providência", sum(1 for p in D["pontos"] if p[2] and not p[5])),
        ("Conclusão não preenchida (1 = falta)", 0 if D.get("conclusao") else 1),
    ]
    return {
        "horas": horas,
        "carga": carga_tipo,
        "num": {"req": req, "disp": disp, "cob": (disp / req) if req else 0, "folga": disp - req,
                "parcial": bool(sem_duracao) or bool(equipe_sem_numero)},
        "parcial": {"atividades_sem_duracao": sem_duracao, "equipe_sem_numero": equipe_sem_numero},
        "ciclo": res_ciclo,
        "checks": [(n, v, "OK" if v == 0 else "ALERTA") for n, v in checks],
        "nNb": sum(_n(x[0]) for x in nb),
        "nGr": sum(_n(x[0]) for x in gr),
        "nb_ok": sum(_n(x[0]) for x in nb if "nobreak" in limites and num(x[1]) is not None and num(x[1]) >= limites["nobreak"]),
        "gr_ok": sum(_n(x[0]) for x in gr if "gerador" in limites and num(x[1]) is not None and num(x[1]) >= limites["gerador"]),
        "limites": limites,
        "inventarios": inventarios(D),
        "parametros": P,
        "versoes": versoes or {},
        "aparelhos": detalhes_ap,
        "por_funcao": funcoes,
        "equipe_edital": {"busca": edital.get("busca", ""), "fixada": bool(edital.get("fixada")),
                          "fonte": edital.get("fonte", ""), "minimo": edital.get("minimo") or {},
                          "da_conta": not equipe_do_edital_insuficiente},
        "capacidade_ok": capacidade_ok,
        "limita": min((f for f in funcoes if f["cobertura"] is not None and f["status"] != "fora da capacidade"),
                      key=lambda f: f["cobertura"], default={}).get("funcao"),
        "meses": meses,
        "mes_pesado": pesado,
        "primeiro_ciclo": primeiro,
        "agenda": agenda_saida,
        "exigencias": exigencias,
        "divisores": divisores,
        "calendario": {"inicio": inicio.isoformat() if isinstance(inicio, date) else None,
                       "dias_uteis_ano": len(cal_ano), "dias_uteis_primeiro_mes": len(cal_mes)} if tem_calendario else None,
    }
