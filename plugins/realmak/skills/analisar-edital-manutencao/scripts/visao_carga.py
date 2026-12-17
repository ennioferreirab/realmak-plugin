"""O que a conta de carga entrega, em linhas prontas para o painel e para o relatório.

Os dois leem daqui: horas por função, mês mais pesado, primeiro ciclo, agenda por profissional, aparelhos por tipo de
visita, situação de cada exigência e a "Base desta análise". Cada função devolve dados simples (sem HTML); quem
desenha escolhe o formato. Texto para quem decide: sem códigos internos.
"""

import hashlib
import json
from datetime import date, datetime
from pathlib import Path

from carga import PARAMETRO_DE

MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
TIPO_VISITA = {"mensal": "Mensal", "bimestral": "Bimestral", "trimestral": "Trimestral", "quadrimestral": "Quadrimestral", "semestral": "Semestral", "anual": "Anual"}
SITUACAO_EXIGENCIA = {
    "na conta": ("na conta", "ok"),
    "horas parciais": ("na conta, sem a duração de alguma atividade", "al"),
    "outra etapa": ("tratada em outra etapa (peças, prazo ou habilitação)", "nt"),
    "justificada": ("sem atividade, com motivo", "nt"),
    "sem atividade": ("sem atividade: falta pôr horas", "ru"),
}


def preventiva_no_escopo(escopo):
    """Há visita preventiva no escopo? Então a carga tem de vir mês a mês."""
    return any(isinstance(e, (list, tuple)) and e and e[0] == "Preventiva" for e in escopo or [])


def carga_incompleta(carga, escopo=None, exigir=None):
    """Campos que a carga devia trazer e saíram vazios. Lista vazia = carga completa.

    Com preventiva no escopo (ou `exigir=True`), a carga sai mês a mês: 12 meses, mês mais pesado, famílias de aparelhos, tipos de
    visita, parâmetros e versões. Função com demanda e sem horas na equipe precisa de explicação (`motivo`)."""
    if not isinstance(carga, dict):
        return ["carga.json: esperado um objeto"]
    problemas = []
    if exigir is None:
        exigir = preventiva_no_escopo(escopo) if escopo is not None else bool(carga.get("necessario_h_mes"))
    if exigir:
        if len(carga.get("meses") or []) != 12:
            problemas.append("meses: faltam os 12 meses (use `aparelhos` com as frequências do edital; quadrimestral é aceita)")
        if not carga.get("mes_pesado"):
            problemas.append("mes_pesado: vazio (sai do calendário de visitas)")
        for campo, onde in (("familias", "famílias de aparelhos"), ("tipos_de_visita", "tipos de visita"), ("parametros", "parâmetros usados"),
                            ("versoes", "números de versão de instruções e parâmetros")):
            if not carga.get(campo):
                problemas.append(f"{campo}: vazio ({onde})")
    for f in carga.get("por_funcao") or []:
        if f.get("demanda_h_mes") and not f.get("oferta_h_mes") and not f.get("motivo"):
            problemas.append(f"por_funcao {f.get('funcao')}: tem {f['demanda_h_mes']:g} h por mês de trabalho e 0 h de oferta, sem explicação")
    return problemas


def numero(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def data_br(iso):
    """'2027-02-02' vira '02/02/2027'; o que não é data volta como veio."""
    try:
        return datetime.strptime(str(iso)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return str(iso or "")


# ------------------------------------------------------------------ horas por função


def por_funcao(calc):
    """Uma linha por função com horas, pessoas e situação. Função sem horas nem pessoas fica de fora."""
    saida = []
    for f in calc.get("por_funcao") or []:
        if not (f["demanda_h_mes"] or f["oferta_h_mes"]):
            continue  # função sem horas (ex.: preposto) não entra na conta de carga
        status = f["status"]
        if status == "fora da capacidade":
            texto, cls = "sem horas de campo na equipe: o que sobra é visita, documento e laudo", "nt"
        elif status == "REVER":
            minimo = f.get("minimo_edital")
            texto = "equipe menor que a mínima do edital" if minimo is not None and f["pessoas_equipe"] < minimo else "falta gente"
            cls = "ru"
        else:
            texto, cls = "cabe", "ok"
        saida.append({"funcao": f["funcao"], "pessoas": f["pessoas_equipe"], "precisa": f["demanda_h_mes"], "tem": f["oferta_h_mes"],
                      "cobertura": f["cobertura"], "pessoas_pede": f["pessoas_necessarias"], "fte": f["fte"], "minimo": f["minimo_edital"],
                      "folga": f["folga_h"], "texto": texto, "classe": cls, "composicao": f.get("composicao") or ""})
    return saida


def motivo_da_funcao(f):
    """Por que a função tem a oferta que tem: média por pessoa quando as linhas da equipe diferem e função sem horas de campo."""
    if f.get("demanda_h_mes") and not f.get("oferta_h_mes"):
        return (f"{f['funcao']} sem horas de campo na equipe: as {f['demanda_h_mes']:.0f} h por mês de plano, visita e laudo "
                "não entram na capacidade de campo")
    return f.get("composicao") or ""


def explicacao_funcoes(funcoes):
    """Frase por função cuja oferta precisa de explicação (média por pessoa, função sem horas de campo). Vazio quando nada a explicar."""
    frases = []
    for f in funcoes:
        if f.get("composicao"):
            frases.append(f"{f['funcao']}: {f['tem']:.0f} h por mês é {f['composicao']}.")
        elif f["texto"].startswith("sem horas de campo"):
            frases.append(f"{f['funcao']}: sem horas de campo na equipe; as {f['precisa']:.0f} h por mês de plano, visita e laudo não entram na capacidade.")
    return " ".join(frases)


def limita(calc):
    """Função que limita a conta, em uma frase; vazio quando não há."""
    f = calc.get("limita")
    if not f:
        return ""
    return f"Quem limita a conta: {f}. " + ("A capacidade fecha." if calc.get("capacidade_ok") else "A capacidade não fecha em algum ponto: veja o mês mais pesado e a agenda.")


# ------------------------------------------------------------------ mês a mês


def meses(calc):
    """(linhas, texto do mês mais pesado). Vazio quando a análise não tem calendário de visitas."""
    lista = calc.get("meses") or []
    if not lista:
        return [], ""
    disp = (calc.get("num") or {}).get("disp") or 0
    pesado = calc.get("mes_pesado") or {}
    linhas = []
    for m in lista:
        cabe = m["horas"] <= disp + 1e-9
        linhas.append({"mes": m["mes"], "visitas": [TIPO_VISITA.get(t, t) for t in m["visitas"]], "preventiva": m["preventiva_h"], "horas": m["horas"],
                       "tem": disp, "folga": disp - m["horas"], "texto": "cabe" if cabe else "não cabe", "classe": "ok" if cabe else "ru",
                       "pesado": m["mes"] == pesado.get("mes")})
    texto = ""
    if pesado:
        quais = ", ".join(TIPO_VISITA.get(t, t).lower() for t in pesado["visitas"]) or "sem visita maior"
        texto = f"Mês mais pesado: mês {pesado['mes']} ({quais}), {pesado['horas']:.0f} h contra {pesado['capacidade']:.0f} h da equipe. "
        concentrado = (calc.get("aparelhos") or []) and all(d.get("concentrada") for d in calc["aparelhos"])
        if pesado["cabe"]:
            texto += "Cabe."
        else:
            texto += "Não cabe" + ("." if concentrado else ", mesmo com as visitas maiores escalonadas pelos meses.")
            texto += (" O edital manda fazer todos no mesmo mês, e a equipe pede " if concentrado else " A equipe pede ") + (
                f"{pesado['pessoas_necessarias']} pessoas" if pesado.get("pessoas_necessarias") else "mais gente") + "."
        junto = pesado.get("se_concentrado")
        if junto and pesado["cabe"] and not junto.get("cabe") and not concentrado:
            gente = f"{junto['pessoas_necessarias']} pessoas" if junto.get("pessoas_necessarias") else "mais gente"
            texto += (f" Se o órgão pedir todas as visitas maiores no mesmo mês, o mês {junto['mes']} chega a {junto['horas']:.0f} h "
                      f"e a equipe pede {gente}.")
    return linhas, texto


def primeiro_ciclo(calc):
    pc = calc.get("primeiro_ciclo")
    if not pc:
        return ""
    return (f"Primeiro mês: {pc['carga']:.0f} h de trabalho contra {pc['capacidade']:.0f} h da equipe ({pc['resultado'].lower()}; folga de {pc['folga']:.0f} h). "
            "Vistoria e serviço de início entram inteiros no primeiro mês.")


# ------------------------------------------------------------------ agenda por profissional


def agenda(calc):
    """(linhas por profissional, frases do resumo). Sem agenda calculada, ([], [])."""
    ag = calc.get("agenda")
    if not ag:
        return [], []
    trava = (ag.get("trava") or {}).get("profissional")
    linhas = [{"profissional": p["profissional"], "funcao": p["funcao"], "horas": p["horas"], "dias": p["dias"], "ultimo": data_br(p.get("ultimo_dia")),
               "plantao": bool(p.get("plantao")), "trava": p["profissional"] == trava} for p in ag.get("profissionais") or []]
    frases = [f"A agenda do primeiro mês termina em {data_br(ag['termina_em'])}" + (f"; quem trava é {trava}." if trava else ".")
              + (" Tudo cabe nos dias úteis." if ag.get("cabe") else " Nem tudo cabe nos dias úteis do mês.")]
    for funcao, h in (ag.get("sem_agenda_h") or {}).items():
        frases.append(f"{funcao}: {h:.0f} h por mês ficam fora da agenda de campo (visita e laudo, sem dupla própria).")
    frases += [p[0].upper() + p[1:] if p.endswith(".") else p[0].upper() + p[1:] + "." for p in ag.get("pontos_a_verificar") or []]
    return linhas, frases


# ------------------------------------------------------------------ aparelhos por tipo de visita


def aparelhos(calc):
    """(famílias, linhas por tipo de visita) das famílias de aparelhos. Cada linha de tipo traz tempo, extra e horas por ano."""
    familias, tipos = [], []
    for d in calc.get("aparelhos") or []:
        qtd = d["quantidade"]
        prev_ano = 0.0
        for t, vezes in d["visitas_ano"].items():
            h = d["horas_visita"].get(t)
            extra = d.get("extra_h") or 0
            base = None if h is None else h - extra
            horas_ano = None if h is None or qtd is None else qtd * vezes * h
            prev_ano += horas_ano or 0
            tipos.append({"familia": d["grupo"], "quem": d["perfil"], "visita": TIPO_VISITA.get(t, t), "quantidade": qtd, "vezes": vezes,
                          "por_dia": (calc.get("parametros") or {}).get(f"preventiva.{PARAMETRO_DE.get(t, t)}_dia_pessoa", {}).get("valor"),
                          "minutos": d["minutos"].get(t), "tempo": base, "extra": extra, "horas_aparelho": h, "horas_ano": horas_ano,
                          "dias_equipe": d["dias_equipe"].get(t), "corretiva": False})
        cor = d.get("corretiva")
        corr_ano = None
        if cor and qtd is not None:
            vezes = cor["pct"] * 12 / 100  # falhas por aparelho por ano
            corr_ano = qtd * vezes * cor["horas"]
            tipos.append({"familia": d["grupo"], "quem": cor["perfil"], "visita": "Corretiva por falha", "quantidade": qtd, "vezes": vezes,
                          "por_dia": None, "minutos": None, "tempo": cor["horas"], "extra": 0, "horas_aparelho": cor["horas"],
                          "horas_ano": corr_ano, "dias_equipe": None, "corretiva": True})
        familias.append({"grupo": d["grupo"], "quantidade": qtd, "criticidade": d.get("criticidade") or "", "local": d.get("local") or "",
                         "quem": d["perfil"], "pessoas": d["pessoas"], "preventiva_ano": prev_ano, "corretiva_ano": corr_ano,
                         "distribuicao": "concentrada" if d.get("concentrada") else "escalonada",
                         **({"concentrada_fonte": d["concentrada_fonte"]} if d.get("concentrada") else {}),
                         "falhas_mes": d.get("falhas_mes"), "falhas_faixa": d.get("falhas_faixa")})
    return familias, tipos


# ------------------------------------------------------------------ exigências


def exigencia(x):
    """(texto, classe) da situação de uma exigência na conta."""
    texto, cls = SITUACAO_EXIGENCIA.get(x["situacao"], (x["situacao"], "nt"))
    if x.get("sem_custo"):
        return texto + "; falta a linha de custo", "ru"
    return texto, cls


def exigencias_por_id(calc):
    return {x["id"]: x for x in calc.get("exigencias") or []}


# ------------------------------------------------------------------ base desta análise


def versao_plugin():
    """Versão do plugin que roda este script, lida do plugin.json mais próximo; vazio se não achar."""
    for pasta in Path(__file__).resolve().parents:
        arq = pasta / ".claude-plugin" / "plugin.json"
        if arq.is_file():
            try:
                return str(json.loads(arq.read_text(encoding="utf-8")).get("version") or "")
            except (OSError, ValueError):
                return ""
    return ""


def revisao_dados(D):
    """Identificação curta dos dados desta análise (muda quando qualquer número ou texto muda)."""
    miolo = {k: v for k, v in D.items() if not str(k).startswith("_") and k != "base_analise"}
    return hashlib.sha256(json.dumps(miolo, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:12]


def base_analise(D, calc, preco=None):
    """Linhas (rótulo, valor) da "Base desta análise": data-base, versões, validade, o que foi refeito e o que mudou."""
    b = D.get("base_analise") or {}
    ident = D.get("ident") or {}
    if isinstance(ident, list):  # lista de pares [rótulo, valor]
        ident = {str(x[0]): x[1] for x in ident if isinstance(x, (list, tuple)) and len(x) > 1}
    versoes_calc = calc.get("versoes") or {}
    por_nome = {str(v.get("o_que", "")): v for v in (preco or {}).get("versoes") or []}

    def da_planilha(nome):
        v = por_nome.get(nome) or {}
        return "" if v.get("versao") in (None, "", "sem registro") else str(v["versao"])

    def lista(valor, vazio):
        valor = valor if isinstance(valor, list) else ([valor] if valor else [])
        return "; ".join(str(x).rstrip(".") for x in valor) or vazio

    plugin = b.get("versao_plugin") or da_planilha("Skills de análise")
    instr = b.get("versao_instrucoes") or da_planilha("Instruções para a IA") or str((versoes_calc.get("instrucoes") or {}).get("versao", "") if isinstance(versoes_calc.get("instrucoes"), dict) else versoes_calc.get("instrucoes") or "")
    custos = b.get("versao_custos") or da_planilha("Custos dos cargos")
    pars = b.get("versao_parametros") or da_planilha("Parâmetros do grupo") or str((versoes_calc.get("parametros") or {}).get("versao", "") if isinstance(versoes_calc.get("parametros"), dict) else versoes_calc.get("parametros") or "")
    docs = b.get("hashes_documentos") or []
    validade = b.get("validade") or {}
    partes_validade = []
    if validade.get("sessao"):
        partes_validade.append(f"a sessão é em {data_br(validade['sessao'])}")
    if validade.get("proposta_dias"):
        partes_validade.append(f"a proposta vale {validade['proposta_dias']} dias")
    refeito = b.get("recalculado")
    if not refeito:
        refeito = ["horas, pessoas e capacidade da equipe"] + (["preço, caixa e cenários (planilha de precificação)"] if preco else [])
    sem = "sem registro"
    return [
        ("Data-base", data_br(b.get("data_base") or ident.get("Data desta análise") or date.today().isoformat())),
        ("Processo e lote", " · ".join(x for x in (b.get("processo"), b.get("lote")) if x) or str(ident.get("Edital e processo") or sem)),
        ("Regras do plugin", plugin or sem),
        ("Instruções do grupo", instr or sem),
        ("Custos dos cargos", custos or sem),
        ("Parâmetros do grupo", pars or sem),
        ("Dados desta análise", f"revisão {b.get('revisao_entrada') or revisao_dados(D)}"),
        ("Documentos lidos", f"{len(docs)} com identificação gravada" if docs else sem),
        ("Vale até", "; ".join(partes_validade) or "sem prazo registrado"),
        ("Refeito nesta rodada", lista(refeito, sem)),
        ("Mudou desde a rodada anterior", lista(b.get("mudou_desde_anterior"), "sem registro de rodada anterior")),
        ("Ajustes feitos à mão", lista(b.get("adaptacoes_manuais"), "nenhum registrado")),
    ]


# ------------------------------------------------------------------ o que a precificação lê


def carga_para_planilha(D, calc):
    """`carga.json`: o que a planilha de precificação aproveita da conta de carga (horas por função e por mês, aparelhos,
    exigências e parâmetros). Só números e textos; a planilha refaz as contas em fórmulas em cima deles."""
    usados = {c: {"valor": p["valor"], "origem": p["origem"], "unidade": p.get("unidade", ""), "rotulo": p.get("rotulo", c)}
              for c, p in (calc.get("parametros") or {}).items() if c.startswith(("preventiva.", "corretiva.", "equipe."))}
    familias, tipos = aparelhos(calc)
    return {
        "versao": 1,
        "exige_calendario": preventiva_no_escopo(D.get("escopo")),
        "revisao_entrada": revisao_dados(D),
        "por_funcao": [{**{k: f[k] for k in ("funcao", "demanda_h_mes", "oferta_h_mes", "h_por_pessoa", "pessoas_equipe", "pessoas_usadas",
                                              "pessoas_necessarias", "fte", "minimo_edital", "status")},
                        "composicao": f.get("composicao") or "", "motivo": motivo_da_funcao(f)} for f in calc.get("por_funcao") or []],
        "meses": calc.get("meses") or [],
        "mes_pesado": calc.get("mes_pesado"),
        "primeiro_ciclo": calc.get("primeiro_ciclo"),
        "disponivel_h_mes": (calc.get("num") or {}).get("disp"),
        "necessario_h_mes": (calc.get("num") or {}).get("req"),
        "familias": familias,
        "tipos_de_visita": tipos,
        "exigencias": [{k: x[k] for k in ("id", "grupo", "texto", "situacao", "horas_mes", "atividades", "motivo", "precisa_de_custo")}
                       for x in calc.get("exigencias") or []],
        "parametros": usados,
        "versoes": calc.get("versoes") or {},
        "base_analise": {"versao_plugin": versao_plugin(), **(D.get("base_analise") or {})},
    }
