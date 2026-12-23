"""Score da recomendação de análise, só com biblioteca padrão.

Uso: python3 skills/score/scripts/score.py <licitacao_id>
     python3 .../score.py --dados <pasta do agente> [--saida <topo.json>]
     python3 .../score.py --dados <pasta do agente> --so-exequivel
     python3 .../score.py --exemplo

Versão 2 (17/12/2026): só o score de 0 a 100, com justificativas por conta e a decisão que acompanha o preço
(`calcular_v2`; `calcular` e `motivos_nota` ficam para ler análise antiga).
Três perguntas, em pontos, lidas das saídas da análise (`analise/*.json`, contrato
do plano 2026-11-16-analise-edital-e-cotacao-sob-demanda.md):
  Podemos participar? (triagem)  aderência da empresa mais aderente em habilitacao.json
  Dá para executar? (lote)       conclusão de tecnica.json
  Dá lucro? (margem)             margem e exequibilidade de precificacao.json
Falta de dado vale pontos parciais, nunca zera, menos o dado essencial: sem ele não há nota (`falta_essencial`). Grava `relatorio/topo.json` e, sem `--saida`, regrava o
`exequivel` (principal e cenários) de `analise/precificacao.json` pela regra de preço.

A margem mínima e os pesos da nota são do grupo: vêm de `parametros` em `fontes/instrucoes_ia.json` (versão 2, painel
do CRM) e, sem eles, da reserva em `assets/parametros-grupo.json` da skill do plugin `precificar-proposta-exequibilidade`
(mesmos valores da carga inicial). O `margem_minima_pct` gravado na precificação não os substitui.
A exequibilidade é recalculada: primeiro o preço contra o valor orçado, teto e piso (`avaliar_orcado` de `aplicar_pedido.py`,
da mesma skill), depois `margem_pct` contra essa mínima; o `exequivel` gravado não é lido.

O parser do AGENTS.md lê apenas os mapas score/precificacao e os escalares de
caminho; não é um parser YAML geral. Campo ausente usa o padrão abaixo, e o
fallback aparece no tooltip.
"""
import argparse
import json
import math
import os
import re
import runpy
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]  # pasta do agente: AGENTS.md e referencias/
REGRAS_GRUPO = "precificar-proposta-exequibilidade/scripts/regras_grupo.py"
APLICAR_PEDIDO = "precificar-proposta-exequibilidade/scripts/aplicar_pedido.py"
DADO_ESSENCIAL = "analisar-edital/scripts/dado_essencial.py"
AVISOS_GRUPO = "analisar-edital/scripts/avisos_grupo.py"


def arquivo_do_plugin(relativo):
    """Acha um arquivo nas skills do plugin que acompanham este agente."""
    base = Path(__file__).resolve().parents[5]
    pastas = [base / "skills",  # cópia fixada pela análise (daemon)
              base / "plugins" / "realmak" / "skills"]  # checkout do repositório
    if os.environ.get("SKILLS_DIR"):
        pastas.append(Path(os.environ["SKILLS_DIR"]))  # contêiner do daemon, fora da cópia fixada
    for pasta in pastas:
        if (pasta / relativo).is_file():
            return pasta / relativo
    raise FileNotFoundError(f"{relativo} não encontrado em: {', '.join(map(str, pastas))}")


REGRAS = runpy.run_path(str(arquivo_do_plugin(REGRAS_GRUPO)))
RESERVA = REGRAS["reserva"]()  # valores de hoje, usados quando o painel não os traz
# Parâmetros que vêm do painel (não do AGENTS.md): não aparecem como "padrão" no tooltip.
DO_PAINEL = {"precificacao.margem_minima_pct", "precificacao.tributos_pct",
             "score.pontos.triagem", "score.pontos.lote", "score.pontos.margem"}
REGRA_PRECO = runpy.run_path(str(arquivo_do_plugin(APLICAR_PEDIDO)))
ESSENCIAL = runpy.run_path(str(arquivo_do_plugin(DADO_ESSENCIAL)))
AVISOS = runpy.run_path(str(arquivo_do_plugin(AVISOS_GRUPO)))


PADRAO = {
    "nome_agente": "analisador-edital",
    "pasta_licitacoes": "/data/conlicitacao/licitacoes",
    "score": {
        "pontos": dict(RESERVA["pesos_nota"]),
        "faixas_nota": {"baixa": 0, "media": 30, "oportunidade": 55, "alta": 75},
    },
    "precificacao": {"tributos_pct": RESERVA["tributos_padrao_pct"], "margem_minima_pct": RESERVA["margem_minima_pct"]},
}
ROTULOS = {1: "Baixa", 2: "Média", 3: "Inconclusivo", 4: "Oportunidade", 5: "Alta"}


def numero(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)





def pct(x):
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"



def escalar_yaml(texto):
    texto = texto.strip()
    if texto.startswith("{") and texto.endswith("}"):
        return {k.strip(): escalar_yaml(v) for k, v in
                (parte.split(":", 1) for parte in texto[1:-1].split(",") if ":" in parte)}
    if texto.startswith("[") and texto.endswith("]"):
        return [escalar_yaml(x) for x in texto[1:-1].split(",") if x.strip()]
    try:
        return json.loads(texto)
    except (ValueError, TypeError):
        return texto.strip("\"'")



def parametros(raiz, pasta=None):
    """`pasta`: pasta do agente na licitação; dela vêm os parâmetros do painel (fontes/instrucoes_ia.json)."""
    try:
        texto = (raiz / "AGENTS.md").read_text(encoding="utf-8")
    except OSError:
        texto = ""
    mapas = {}
    for trecho in re.findall(r"```ya?ml\s*\n(.*?)```", texto, re.S):
        pilha = [(-1, mapas)]
        for linha in trecho.splitlines():
            # Comentários fora de aspas; valores lidos aqui não contêm escapes YAML.
            linha = re.split(r"\s+#", linha, maxsplit=1)[0].rstrip()
            m = re.match(r"^( *)([a-z_]+):\s*(.*)$", linha)
            if not m:
                continue
            indentacao, chave, valor = len(m[1]), m[2], m[3]
            if indentacao == 0 and chave not in PADRAO:
                pilha = [(-1, mapas)]
                continue
            while len(pilha) > 1 and indentacao <= pilha[-1][0]:
                pilha.pop()
            if indentacao and len(pilha) == 1:
                continue
            pai = pilha[-1][1]
            pai[chave] = escalar_yaml(valor) if valor else {}
            if not valor:
                pilha.append((indentacao, pai[chave]))
    faltantes = []

    def mesclar(padrao, lido, prefixo=""):
        saida = {}
        for chave, valor in padrao.items():
            caminho = f"{prefixo}.{chave}" if prefixo else chave
            atual = lido.get(chave) if isinstance(lido, dict) else None
            if isinstance(valor, dict):
                saida[chave] = mesclar(valor, atual, caminho)
            elif ((numero(valor) and numero(atual)) or
                  (isinstance(valor, str) and isinstance(atual, str) and atual) or
                  (isinstance(valor, list) and isinstance(atual, list) and len(atual) == len(valor)
                   and all(numero(x) for x in atual) and atual == sorted(atual))):
                saida[chave] = atual
            else:
                saida[chave] = valor
                faltantes.append(caminho)
        return saida
    params = mesclar(PADRAO, mapas)
    # Margem mínima, pesos da nota e tributos padrão: o painel do CRM vale sobre o AGENTS.md; sem ele, a reserva.
    # A margem mínima nunca vem do AGENTS.md nem da precificação gravada.
    painel = REGRAS["ler_painel"](pasta)
    params["precificacao"]["margem_minima_pct"] = painel.get("margem_minima_pct", RESERVA["margem_minima_pct"])
    if "tributos_padrao_pct" in painel:
        params["precificacao"]["tributos_pct"] = painel["tributos_padrao_pct"]
    if "pesos_nota" in painel:
        params["score"]["pontos"] = {k: painel["pesos_nota"][k] for k in ("triagem", "lote", "margem")}
    return params, [c for c in faltantes if c not in DO_PAINEL]


ADERENCIA = {"alta": 1.0, "media": 0.75, "baixa": 0.4, "nao_atende": 0.0}
VIAVEL = {"sim": 1.0, "com_ressalvas": 2 / 3, "nao": 0.0}
CHAVE_SEGURA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def chave_segura(valor):
    return bool(CHAVE_SEGURA.fullmatch(str(valor or ""))) and ".." not in str(valor or "")


def ler(pasta, nome):
    try:
        valor = json.loads((pasta / "analise" / f"{nome}.json").read_text(encoding="utf-8"))
        return valor if isinstance(valor, dict) else None
    except (OSError, ValueError):
        return None


def empresa_alvo_habilitacao(hab, tec=None, prec=None):
    """Resolve a empresa avaliada na habilitação: empresa_precificada > empresa_avaliada > mais_aderente > 1ª."""
    empresas = [e for e in (hab or {}).get("empresas") or [] if isinstance(e, dict)]
    if not empresas:
        return None, False
    por_chave = {e.get("empresa"): e for e in empresas if isinstance(e.get("empresa"), str)}
    for origem in ((prec or {}).get("empresa_precificada"), (tec or {}).get("empresa_avaliada")):
        if isinstance(origem, str) and origem in por_chave:
            mais = (hab or {}).get("mais_aderente")
            return por_chave[origem], bool(mais and origem != mais)
    mais = (hab or {}).get("mais_aderente")
    if isinstance(mais, str) and mais in por_chave:
        return por_chave[mais], False
    return empresas[0], False


def termo_participar(hab, maximo, tec=None, prec=None):
    escolhida, _ = empresa_alvo_habilitacao(hab, tec, prec)
    if not escolhida:
        return round(maximo / 2), "Habilitação não analisada"
    fator = ADERENCIA.get(escolhida.get("aderencia"))
    if fator is None:
        return round(maximo / 2), "Aderência não informada"
    return round(maximo * fator), f"{escolhida.get('empresa')}: aderência {escolhida.get('aderencia')}"


def premissa_motivo(dados):
    """O que falta confirmar (`premissa_motivo`), em texto que pode ir ao card; None em análise antiga ou texto impróprio."""
    texto = (dados or {}).get("premissa_motivo")
    return _curto(texto) if _limpo(texto) else None


def termo_executar(tec, maximo):
    if (tec or {}).get("premissa_decisiva") is True:
        return round(maximo / 3), premissa_motivo(tec) or "Capacidade depende de premissa sem confirmação"
    conclusao = (tec or {}).get("conclusao") or {}
    fator = VIAVEL.get(conclusao.get("viavel"))
    if fator is None:
        return round(maximo / 3), "Análise técnica sem conclusão"
    return round(maximo * fator), {"sim": "Atende", "com_ressalvas": "Atende com condições", "nao": "Não atende"}[conclusao["viavel"]]


def percentual_valido(valor):
    return numero(valor) and 0 <= valor <= 100


def tributos_da_precificacao(prec):
    aliquota = prec.get("tributos_pct")
    if percentual_valido(aliquota):
        return aliquota
    preco = prec.get("preco_mensal")
    if not numero(preco) or preco <= 0:
        return None
    componentes = prec.get("componentes")
    valores = [
        c.get("valor_mensal") for c in componentes
        if isinstance(c, dict) and c.get("componente") == "tributos"
    ] if isinstance(componentes, list) else []
    if len(valores) == 1 and numero(valores[0]) and 0 <= valores[0] <= preco:
        return 100 * valores[0] / preco
    return None


def resumo_precificacao(prec, params):
    tributos = tributos_da_precificacao(prec)
    minimo = params["precificacao"]["margem_minima_pct"]
    sufixo_tributos = " (alíquota pendente)" if prec.get("tributos_pendente") is True else ""
    partes = [
        (f"tributos {pct(tributos)}" if tributos is not None
         else f"hipótese: tributos {pct(params['precificacao']['tributos_pct'])}") + sufixo_tributos,
        f"hipótese do grupo: margem mínima {pct(minimo)}",
    ]
    margem = prec.get("margem_pct")
    if numero(margem):
        rotulo = "margem calculada"
        if prec.get("premissa_decisiva") is True:
            rotulo = "margem condicionada"
        partes.append(f"{rotulo} {pct(margem)}")
    return ", ".join(partes)


def piso_do_preco(prec, edital=None):
    """(situação, texto) do `preco_global` contra o valor orçado; ver `avaliar_orcado`. Só acima dele reprova."""
    return REGRA_PRECO["avaliar_orcado"](prec or {}, (prec or {}).get("preco_global"), edital)


def motivo_da_reprovacao(prec, edital=None):
    """Frase da trava de preço: diz quando o preço passa do orçado, que não é caso de inexequibilidade."""
    if piso_do_preco(prec, edital)[1] == REGRA_PRECO["ACIMA_DO_ORCADO"]:
        return REGRA_PRECO["ACIMA_DO_ORCADO"]
    return "Preço inexequível no valor estimado"


def classificar_preco(prec, params, edital=None):
    """`nao` acima do orçado; senão `sim`, `no_limite` ou `nao` pela `margem_pct` e pela mínima vigente.
    None quando o orçado não reprova e não há margem.

    O `exequivel` gravado não é lido: análises antigas o calcularam com outra mínima.
    """
    if piso_do_preco(prec, edital)[0] == "nao":
        return "nao"
    margem = (prec or {}).get("margem_pct")
    if not numero(margem):
        return None
    if margem < 0:
        return "nao"
    return "sim" if margem >= params["precificacao"]["margem_minima_pct"] else "no_limite"


def melhor_margem_no_teto(prec, edital=None):
    """Margem do cenário mais favorável cobrando o máximo que o órgão paga, quando nem ela dá lucro; senão None.

    Cada cenário é levado ao teto com o custo dele, porque o prejuízo num lance com desconto não prova prejuízo no teto.
    Só vale se algum cenário foi testado com custo menor que o do principal, com teto conhecido e alíquota confirmada.
    """
    prec = prec or {}
    teto, tributos = REGRA_PRECO["teto_do_preco"](prec, edital), tributos_da_precificacao(prec)
    if teto is None or tributos is None or prec.get("tributos_pendente") is True:
        return None
    liquido = 100 - tributos

    def no_teto(item):
        margem, preco = item.get("margem_pct"), item.get("preco_global")
        if not numero(margem) or not numero(preco) or preco <= 0:
            return None
        return liquido - (liquido - margem) * preco / teto

    base = no_teto(prec)
    cenarios = [no_teto(c) for c in prec.get("cenarios") or [] if isinstance(c, dict)]
    melhor = max((m for m in cenarios if m is not None), default=None)
    if base is None or melhor is None or melhor < base + 0.5 or melhor >= 0:
        return None
    return melhor


def termo_lucro(prec, params, maximo, edital=None):
    if not prec:
        return round(maximo / 4), None, "Sem precificação"
    melhor = melhor_margem_no_teto(prec, edital)
    if melhor is not None:
        return 0, prec.get("margem_pct"), f"Prejuízo até no melhor cenário ({pct(melhor)})"
    if prec.get("premissa_decisiva") is True:
        return round(maximo / 4), None, premissa_motivo(prec) or "Margem depende de premissa sem confirmação"
    margem = prec.get("margem_pct")
    minima = params["precificacao"]["margem_minima_pct"]
    classe = classificar_preco(prec, params, edital)
    if classe is None:
        return round(maximo / 4), None, "Margem não calculada"
    if classe == "sim":
        return maximo, margem, f"Margem {pct(margem)} (mínima {pct(minima)})"
    if classe == "no_limite":
        return round(maximo / 2), margem, f"Margem {pct(margem)}, abaixo da mínima de {pct(minima)}"
    situacao, texto = piso_do_preco(prec, edital)
    if situacao == "nao":
        return 0, margem if numero(margem) else None, texto
    return 0, margem, f"Margem negativa ({pct(margem)})"


MOTIVO_PREJUIZO = "Prejuízo até no melhor cenário, cobrando o máximo do edital"
NOMES_EMPRESA = {
    "realmak": "Realmak",
    "nortfort": "Nortfort",
    "aforca": "Aforça",
    "una": "Una",
    "sublime": "Sublime",
}
MOTIVOS_MIN, MOTIVOS_MAX, MOTIVO_TEXTO_MAX, RESSALVA_MAX, RESSALVA_ACAO_MAX = 3, 5, 90, 200, 160
ATENCAO_TEC_TITULO_MAX, ATENCAO_TEC_ACAO_MAX = 120, 200
# Códigos internos e nomes de arquivo não aparecem em texto visível ao usuário.
PADROES_INTERNOS = re.compile(
    r"\b(?:hab-\d+|[HP]-\d+|G[123])\b|\b[\w./-]+\.(?:json|html|xlsx|md|pdf|docx?)\b", re.IGNORECASE)
CONTAGEM_PENDENCIAS = re.compile(
    r"\b(?:\d+|dois|duas|tr[êe]s|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|qua?torze|quinze|dezesseis|dezessete|dezoito|dezenove|vinte)\s+(?:pend[êe]ncias?|exig[êe]ncias?\s+(?:a fazer|pendentes?|em aberto)|inabilit\w*|de aten[çc][ãa]o|de rotina|a fazer)\b",
    re.IGNORECASE,
)
PADROES_BASTIDOR = re.compile(r"empresa_avaliada|rodada|herança|heranca", re.IGNORECASE)


def _curto(texto, limite=MOTIVO_TEXTO_MAX):
    texto = " ".join(str(texto).split()).rstrip(".")
    return texto if len(texto) <= limite else texto[: limite - 1].rstrip(" ,;:") + "…"


def _limpo(texto):
    return isinstance(texto, str) and bool(texto.strip()) and not PADROES_INTERNOS.search(texto)


def _texto_ressalva(item):
    if isinstance(item, str):
        return item
    if isinstance(item, dict) and isinstance(item.get("texto"), str):
        return item["texto"]
    return ""


MOTIVO_REGISTRO_PRECOS = "Registro de preços com adesão à ata permitida a outros órgãos"


def registro_com_adesao(edital):
    """Registro de preços com adesão permitida (`edital.json.registro_precos`): motivo a favor, sem mudar o score."""
    reg = (edital or {}).get("registro_precos")
    return isinstance(reg, dict) and reg.get("e_registro_precos") is True and reg.get("adesao") == "sim"


def resumo_registro_precos(edital):
    reg = (edital or {}).get("registro_precos")
    resumo = reg.get("resumo") if isinstance(reg, dict) else None
    return " ".join(resumo.split()) if isinstance(resumo, str) and resumo.strip() else None


def visao_estrategica(edital, tec, prec):
    """Lista final da Visão estratégica: a do edital, com as perguntas que técnica ou precificação completaram (pelo id).

    É só leitura para a tela; não entra no score nem na nota.
    """
    base = (edital or {}).get("visao_estrategica")
    if not isinstance(base, list):
        return None
    complementos = {}
    for fonte in (tec, prec):
        for item in (fonte or {}).get("visao_estrategica") or []:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                complementos[item["id"]] = item
    final = []
    for item in base:
        ident = item.get("id") if isinstance(item, dict) else None
        final.append(complementos.pop(ident, item) if ident else item)
    return final + list(complementos.values())


def motivos_nota(hab, tec, prec, params, travas=(), avisos=(), edital=None):
    """3 a 5 motivos curtos da nota (`sinal` + ou -, `texto` até 90 caracteres), do estado atual."""
    motivos = []
    empresas = [e for e in (hab or {}).get("empresas") or [] if isinstance(e, dict)]
    escolhida, escolhida_diferente = empresa_alvo_habilitacao(hab, tec, prec)
    aderencia = (escolhida or {}).get("aderencia")
    nome = NOMES_EMPRESA.get((escolhida or {}).get("empresa"), "Nenhuma empresa")
    todas_nao_atendem = bool(empresas) and all(e.get("aderencia") == "nao_atende" for e in empresas)
    if aderencia == "alta":
        motivos.append(("+", f"{nome} atende bem à habilitação"))
    elif aderencia in ("media", "baixa") and _inabilitam(escolhida):
        ids = _inabilitam(escolhida)
        # Sem número: a tela conta as pendências com a regra dela (checklist, depois do lance).
        if len(ids) == 1:
            motivos.append(("-", f"{nome}: há pendência que pode inabilitar", ids[0]))
        else:
            motivos.append(("-", f"{nome}: há pendências que podem inabilitar"))
    elif aderencia == "media":
        motivos.append(("-", f"{nome} atende parte da habilitação; há documentos a conferir"))
    elif aderencia == "baixa":
        motivos.append(("-", f"{nome} atende pouco da habilitação"))
    elif aderencia == "nao_atende":
        if escolhida_diferente or not todas_nao_atendem:
            motivos.append(("-", f"{nome} não atende à habilitação"))
        else:
            motivos.append(("-", "Nenhuma empresa do grupo atende à habilitação"))
    else:
        motivos.append(("-", "Habilitação ainda não analisada"))

    conclusao = (tec or {}).get("conclusao") or {}
    ressalvas = ressalvas_tecnicas(tec)
    if (tec or {}).get("premissa_decisiva") is True:
        motivos.append(("-", premissa_motivo(tec) or "Execução depende de premissa ainda sem confirmação"))
    elif conclusao.get("viavel") == "sim":
        motivos.append(("+", "Análise técnica indica que dá para executar"))
    elif conclusao.get("viavel") == "com_ressalvas":
        motivos.append(("-", *ressalvas[0]) if ressalvas else ("-", "Execução possível, com ressalvas técnicas"))
    elif conclusao.get("viavel") == "nao":
        motivos.append(("-", "Análise técnica indica que não dá para executar"))
    else:
        motivos.append(("-", "Análise técnica sem conclusão"))

    prec = prec or {}
    margem = prec.get("margem_pct")
    minima = params["precificacao"]["margem_minima_pct"]
    classe = classificar_preco(prec, params, edital)
    if not prec:
        motivos.append(("-", "Preço ainda não calculado"))
    elif melhor_margem_no_teto(prec, edital) is not None:
        motivos.append(("-", MOTIVO_PREJUIZO))
    elif prec.get("premissa_decisiva") is True:
        motivos.append(("-", premissa_motivo(prec) or "Margem depende de premissa ainda sem confirmação"))
    elif classe is None:
        motivos.append(("-", "Margem ainda não calculada"))
    elif classe == "nao":
        motivos.append(("-", motivo_da_reprovacao(prec, edital)))
    elif classe == "sim":
        motivos.append(("+", f"Margem de {pct(margem)}, acima da mínima de {pct(minima)}"))
    else:
        motivos.append(("-", f"Margem de {pct(margem)}, abaixo da mínima de {pct(minima)}"))

    extras = []
    for trava in travas:
        extras.append(("-", trava["motivo"]))
    if registro_com_adesao(edital):
        extras.append(("+", MOTIVO_REGISTRO_PRECOS))
    if prec.get("tributos_pendente") is True:
        extras.append(("-", "Alíquota tributária pendente de confirmação contábil"))
    if (tec or {}).get("premissa_decisiva") is not True and len(ressalvas) > (
            1 if conclusao.get("viavel") == "com_ressalvas" else 0):
        extras.append(("-", *ressalvas[1 if conclusao.get("viavel") == "com_ressalvas" else 0]))
    motivos = motivos + [m for m in extras if m[1] not in {x[1] for x in motivos}]
    return [
        {"sinal": m[0], "texto": _curto(m[1]), **({"ref": m[2]} if len(m) > 2 and m[2] else {})}
        for m in motivos[:MOTIVOS_MAX]
    ]


def _chave_titulo(texto):
    return " ".join(str(texto or "").lower().split()).rstrip(".…")


def ressalvas_tecnicas(tec):
    """Ressalvas úteis da técnica como (texto, ref|None). A `ref` vem da ressalva `{texto, ref}` ou do ponto de
    `conclusao.atencao[]` com o mesmo título; sem ressalvas, usa os títulos de `atencao[]` (com a `ref` deles)."""
    conclusao = (tec or {}).get("conclusao") or {}
    atencao = [a for a in conclusao.get("atencao") or [] if isinstance(a, dict)]
    ref_por_titulo = {_chave_titulo(a.get("titulo")): a.get("ref") for a in atencao if a.get("ref")}
    saida = []
    for r in conclusao.get("ressalvas") or []:
        texto = _texto_ressalva(r)
        if not _limpo(texto) or PADROES_BASTIDOR.search(texto):
            continue
        ref = r.get("ref") if isinstance(r, dict) else None
        saida.append((texto, ref or ref_por_titulo.get(_chave_titulo(texto))))
    if not saida:
        saida = [
            (a["titulo"], a.get("ref")) for a in atencao
            if _limpo(a.get("titulo")) and not PADROES_BASTIDOR.search(a["titulo"])
        ]
    return saida


def _inabilitam(empresa):
    """Ids das pendências `nivel: "inabilita"` a fazer da empresa (CONTRATO.md, níveis das pendências)."""
    saida = []
    for x in (empresa or {}).get("exigencias") or []:
        if not isinstance(x, dict) or x.get("nivel") != "inabilita":
            continue
        acao = x.get("acao") if isinstance(x.get("acao"), dict) else {}
        if (x.get("situacao") != "atende" or acao.get("o_que")) and x.get("id") not in saida:
            saida.append(x.get("id"))
    return saida


def validar_motivos_nota(motivos, tec=None):
    """Problemas de `topo.json.motivos_nota` (lista vazia = ok). Com `tec`, o motivo que repete uma ressalva ligada
    a uma pendência da habilitação precisa trazer a `ref` dela."""
    refs_tec = {_chave_titulo(t): ref for t, ref in ressalvas_tecnicas(tec) if ref} if tec else {}
    if not isinstance(motivos, list) or not MOTIVOS_MIN <= len(motivos) <= MOTIVOS_MAX:
        return [f"motivos_nota deve ser lista de {MOTIVOS_MIN} a {MOTIVOS_MAX} itens"]
    problemas = []
    for i, m in enumerate(motivos, 1):
        if not isinstance(m, dict) or m.get("sinal") not in ("+", "-"):
            problemas.append(f"motivo {i}: sinal deve ser + ou -")
            continue
        texto = m.get("texto")
        if not isinstance(texto, str) or not texto.strip():
            problemas.append(f"motivo {i}: texto vazio")
        elif len(texto) > MOTIVO_TEXTO_MAX:
            problemas.append(f"motivo {i}: texto com {len(texto)} caracteres (máximo {MOTIVO_TEXTO_MAX})")
        elif PADROES_INTERNOS.search(texto):
            problemas.append(f"motivo {i}: código interno ou nome de arquivo no texto")
        elif CONTAGEM_PENDENCIAS.search(texto):
            problemas.append(f"motivo {i}: tire o número de pendências do texto (a tela conta)")
        ref = m.get("ref")
        if ref is not None and not (isinstance(ref, str) and re.fullmatch(r"hab-\d{3}(?:-\d{2})?", ref)):
            problemas.append(f"motivo {i}: ref deve ser o id da pendência (ex.: hab-019)")
        elif ref is None and isinstance(texto, str):
            chave = _chave_titulo(texto)
            faltando = [r for t, r in refs_tec.items() if chave and (t == chave or t.startswith(chave))]
            if faltando:
                problemas.append(f"motivo {i}: repete a ressalva da pendência {faltando[0]}; grave \"ref\": \"{faltando[0]}\"")
    return problemas


def validar_motivo_registro(motivos, edital):
    """Registro de preços com adesão permitida fica como motivo a favor em `motivos_nota` (também depois do G3)."""
    if not registro_com_adesao(edital) or not isinstance(motivos, list):
        return []
    if any(isinstance(m, dict) and m.get("sinal") == "+" and "registro de preço" in str(m.get("texto")).lower()
           for m in motivos):
        return []
    return [f'motivos_nota: inclua o motivo a favor {{"sinal": "+", "texto": "{MOTIVO_REGISTRO_PRECOS}"}}']


def validar_premissa(dados, rotulo):
    """`premissa_decisiva: true` exige `premissa_motivo`: o card precisa dizer o que falta confirmar."""
    if (dados or {}).get("premissa_decisiva") is not True:
        return []
    texto = dados.get("premissa_motivo")
    if not _limpo(texto):
        return [f"{rotulo}: premissa_decisiva sem premissa_motivo (o que falta confirmar e o efeito, sem código nem arquivo)"]
    if len(texto) > MOTIVO_TEXTO_MAX:
        return [f"{rotulo}: premissa_motivo com {len(texto)} caracteres (máximo {MOTIVO_TEXTO_MAX})"]
    return []


def _checar_texto_tecnico(problemas, rotulo, texto, limite=None):
    if not isinstance(texto, str):
        return
    if PADROES_BASTIDOR.search(texto):
        problemas.append(f"conclusão técnica ({rotulo}): bastidor da rodada ou campo interno no texto")
    elif PADROES_INTERNOS.search(texto):
        problemas.append(f"conclusão técnica ({rotulo}): código interno ou nome de arquivo no texto")
    if limite is not None and len(texto) > limite:
        problemas.append(f"conclusão técnica ({rotulo}): {len(texto)} caracteres (máximo {limite})")


def validar_ressalva_tecnica(tec):
    """Problemas na conclusão técnica: sem bastidores da rodada, ressalvas curtas (lista vazia = ok)."""
    conclusao = (tec or {}).get("conclusao") or {}
    problemas = []
    _checar_texto_tecnico(problemas, "resumo", conclusao.get("resumo"))
    for i, item in enumerate(conclusao.get("ressalvas") or [], 1):
        rotulo = f"ressalva {i}"
        if isinstance(item, str):
            _checar_texto_tecnico(problemas, rotulo, item, RESSALVA_MAX)
        elif isinstance(item, dict):
            ref = item.get("ref")
            if ref is not None and not (isinstance(ref, str) and re.fullmatch(r"hab-\d{3}(?:-\d{2})?", ref)):
                problemas.append(f"conclusão técnica ({rotulo}.ref): deve ser o id da pendência (ex.: hab-019)")
            texto = item.get("texto")
            if not isinstance(texto, str) or not texto.strip():
                problemas.append(f"conclusão técnica ({rotulo}): texto obrigatório")
            else:
                _checar_texto_tecnico(problemas, rotulo, texto, RESSALVA_MAX)
            acao = item.get("o_que_fazer")
            if acao is not None:
                if not isinstance(acao, str):
                    problemas.append(f"conclusão técnica ({rotulo}.o_que_fazer): deve ser texto")
                else:
                    _checar_texto_tecnico(problemas, f"{rotulo}.o_que_fazer", acao, RESSALVA_ACAO_MAX)
            fonte = item.get("fonte")
            if fonte is not None and not isinstance(fonte, str):
                problemas.append(f"conclusão técnica ({rotulo}.fonte): deve ser texto")
        else:
            problemas.append(f"conclusão técnica ({rotulo}): deve ser texto ou objeto {{texto, o_que_fazer, fonte}}")
    atencao = conclusao.get("atencao")
    if atencao is not None:
        if not isinstance(atencao, list):
            problemas.append("conclusão técnica (atencao): deve ser lista")
        else:
            for i, item in enumerate(atencao, 1):
                rotulo = f"atencao {i}"
                if not isinstance(item, dict):
                    problemas.append(f"conclusão técnica ({rotulo}): deve ser objeto {{titulo, o_que_fazer, fonte}}")
                    continue
                titulo = item.get("titulo")
                if not isinstance(titulo, str) or not titulo.strip():
                    problemas.append(f"conclusão técnica ({rotulo}): titulo obrigatório")
                else:
                    _checar_texto_tecnico(problemas, rotulo, titulo, ATENCAO_TEC_TITULO_MAX)
                acao = item.get("o_que_fazer")
                if acao is not None:
                    if not isinstance(acao, str):
                        problemas.append(f"conclusão técnica ({rotulo}.o_que_fazer): deve ser texto")
                    else:
                        _checar_texto_tecnico(problemas, f"{rotulo}.o_que_fazer", acao, ATENCAO_TEC_ACAO_MAX)
                fonte = item.get("fonte")
                if fonte is not None and not isinstance(fonte, str):
                    problemas.append(f"conclusão técnica ({rotulo}.fonte): deve ser texto")
    return problemas


def nota_de(score, config):
    f = config["faixas_nota"]
    return 5 if score >= f["alta"] else 4 if score >= f["oportunidade"] else 2 if score >= f["media"] else 1


def calcular(pasta, params, fallbacks=()):
    edital, hab, tec, prec = (ler(pasta, n) for n in ("edital", "habilitacao", "tecnica", "precificacao"))
    config = params["score"]
    maximos = config["pontos"]
    pt, mt = termo_participar(hab, maximos["triagem"], tec=tec, prec=prec)
    pl, ml = termo_executar(tec, maximos["lote"])
    pm, margem, mm = termo_lucro(prec, params, maximos["margem"], edital)
    score = pt + pl + pm

    travas, avisos = [], []
    avaliadas = [e for e in (hab or {}).get("empresas") or [] if isinstance(e, dict) and e.get("exigencias")]
    if avaliadas and all(e.get("aderencia") == "nao_atende" for e in avaliadas):
        travas.append({"motivo": "Nenhuma empresa do grupo atende à habilitação", "escopo": "global", "fonte": "habilitacao.json"})
    else:
        alvo_hab, escolhida_diferente = empresa_alvo_habilitacao(hab, tec, prec)
        if escolhida_diferente and (alvo_hab or {}).get("aderencia") == "nao_atende":
            nome_alvo = NOMES_EMPRESA.get(alvo_hab.get("empresa"), alvo_hab.get("empresa") or "empresa escolhida")
            avisos.append(f"Empresa escolhida ({nome_alvo}) não atende à habilitação; revisar antes de disputar")
    tecnica_condicionada = (tec or {}).get("premissa_decisiva") is True
    preco_condicionado = (prec or {}).get("premissa_decisiva") is True
    if not tecnica_condicionada and ((tec or {}).get("conclusao") or {}).get("viavel") == "nao":
        travas.append({"motivo": "Análise técnica: não atende", "escopo": "global", "fonte": "tecnica.json"})
    if melhor_margem_no_teto(prec, edital) is not None:
        travas.append({"motivo": MOTIVO_PREJUIZO, "escopo": "global", "fonte": "precificacao.json"})
    elif not preco_condicionado and classificar_preco(prec, params, edital) == "nao":
        travas.append({"motivo": motivo_da_reprovacao(prec, edital), "escopo": "global", "fonte": "precificacao.json"})
    situacao_piso, texto_piso = piso_do_preco(prec, edital)
    if situacao_piso == "aviso":
        avisos.append(texto_piso)
    depende_premissa = tecnica_condicionada or preco_condicionado
    if depende_premissa:
        avisos.append("Equipe ou preço depende de premissa decisiva ainda sem confirmação")
    if (prec or {}).get("tributos_pendente") is True:
        motivo_trib = (prec.get("tributos_pendente_motivo") or "").strip() if isinstance(prec.get("tributos_pendente_motivo"), str) else ""
        avisos.append(motivo_trib or "Alíquota tributária pendente de confirmação contábil")
    if travas:
        score = min(score, 20)
        nota = 1
    elif margem is None and pl > 0:
        nota = 3
    else:
        nota = nota_de(score, config)
        if nota == 1 and depende_premissa:
            nota = 3

    termos = [{"rotulo": "Podemos participar?", "pontos": pt, "maximo": maximos["triagem"], "motivo": mt},
              {"rotulo": "Dá para executar?", "pontos": pl, "maximo": maximos["lote"], "motivo": ml},
              {"rotulo": "Dá lucro?", "pontos": pm, "maximo": maximos["margem"], "motivo": mm}]
    hipotese = resumo_precificacao(prec or {}, params)
    tip = [f"{t['rotulo']} {t['pontos']}/{t['maximo']}: {t['motivo']}" for t in termos]
    if travas:
        tip.append("Trava, score até 20: " + "; ".join(f"{t['motivo']} ({t['fonte']})" for t in travas))
    elif nota == 3:
        tip.append("Nota 3: premissa decisiva sem confirmação" if depende_premissa else "Nota 3: margem não calculada")
    tip.append(hipotese)
    if fallbacks:
        tip.append("Parâmetros padrão: " + ", ".join(fallbacks))
    if travas:
        sintese = "A análise indica um impedimento para disputar. Confira o motivo antes de decidir."
    elif nota <= 3 or depende_premissa:
        sintese = "Confirme as pendências de habilitação, execução ou preço antes de decidir."
    else:
        sintese = "Vale avaliar a disputa, considerando as condições de habilitação e preço."
    return {"score": score, "nota": nota, "rotulo": ROTULOS[nota], "termos": termos, "sintese": sintese,
            "motivos_nota": motivos_nota(hab, tec, prec, params, travas, avisos, edital=edital),
            "registro_precos": resumo_registro_precos(edital),
            "visao_estrategica": visao_estrategica(edital, tec, prec),
            "trava": travas or None, "avisos": avisos, "hipotese_precificacao": hipotese,
            "tip_score": "\n".join(tip)}



# ---------------------------------------------------------------------------------------------------------------
# Versão 2 (análise de edital v3, 17/12/2026): uma nota só (0 a 100), três contas com justificativas e a decisão
# que acompanha o preço. Contrato em referencias/card/CONTRATO.md, "Análise de edital v3".
# ---------------------------------------------------------------------------------------------------------------
NIVEIS_FALTA = ("emitir", "terceiro", "sem_saida")
TETO_TRAVA = 20
MAX_TERCEIRO = 3  # a 4ª exigência que depende de terceiro não tira mais ponto
JUST_TITULO_MAX, JUST_CAUSA_MAX, JUST_NUMERO_MAX, LIMITOU_MAX, MUDARIA_MAX, FALTA_MOTIVO_MAX = 80, 240, 40, 200, 200, 90
DECISOES = {
    "disputar": "Vale disputar",
    "avaliar": "Avaliar com cuidado",
    "nao_disputar_neste_preco": "Não disputar neste preço",
    "nao_disputar": "Não disputar",
    "sem_nota": "Sem nota",
}
CAUSAS_PRECO = ("prejuizo_no_teto", "preco_acima_orcado")
TEXTO_CAUSA = {
    "prejuizo_no_teto": "Prejuízo no teto do edital",
    "preco_acima_orcado": "Preço acima do valor orçado",
    "preco_abaixo_do_piso": "Preço abaixo do piso do edital",  # só em análise até 23/12/2026; hoje é aviso
    "sem_saida_habilitacao": "Habilitação sem saída a tempo",
    "tecnica_nao_atende": "Análise técnica: não atende",
}


def _j(sinal, titulo, causa, efeito=0, numero=None, ref=None, destino=None):
    item = {"sinal": sinal, "titulo": _curto(titulo, JUST_TITULO_MAX) + ".", "causa": _curto(causa, JUST_CAUSA_MAX) + ".",
            "efeito_pontos": int(efeito)}
    if numero:
        item["numero"] = _curto(numero, JUST_NUMERO_MAX)
    if ref:
        item["ref"] = ref
        item["destino"] = {"tipo": "exigencia", "ref": ref}
    elif destino:
        item["destino"] = destino
    return item


def _reais_mil(valor):
    """R$ 39,5 mil por mês (acima de mil) ou R$ 530."""
    if abs(valor) >= 1000:
        return "R$ " + f"{abs(valor) / 1000:.1f}".replace(".", ",").replace(",0", "") + " mil"
    return "R$ " + f"{abs(valor):.0f}"


def _reais(valor):
    return "R$ " + f"{abs(valor):,.0f}".replace(",", ".")


def _edital_com_teto(edital):
    """O estimado que o edital declara só como referência (`cabecalho.valor_e_teto.e_limite: false`) não é teto."""
    cab = (edital or {}).get("cabecalho")
    ve = cab.get("valor_e_teto") if isinstance(cab, dict) else None
    if isinstance(ve, dict) and ve.get("e_limite") is False:
        return {**edital, "cabecalho": {**cab, "valor_sigiloso": True}}
    return edital


def _a_fazer(x):
    acao = x.get("acao") if isinstance(x.get("acao"), dict) else {}
    return isinstance(x, dict) and (x.get("situacao") != "atende" or bool(acao.get("o_que")))


# Declaração que a própria empresa assina é "só emitir" (decisão B), mesmo que a prova venha depois do contrato.
SO_DECLARACAO = re.compile(r"^\s*(?:uma\s+|a\s+)?declara[cç](?:[aã]o|[oõ]es)\b", re.IGNORECASE)
DECLARACAO_DE_TERCEIRO = re.compile(r"fabricante|emitid[ao]|expedid[ao]|fornecid[ao]|cliente|terceiro|seguradora|cart[oó]rio", re.IGNORECASE)


# Garantia do contrato (caução, seguro-garantia, fiança) pedida só na assinatura não é habilitação: se vencer, a empresa
# contrata o seguro ou a fiança e o custo já está no preço. É "só emitir" (decisão B), mesmo que a emissão seja de seguradora ou banco.
GARANTIA_CONTRATUAL = re.compile(r"seguro[- ]garantia|garantia\s+(?:de\s+execu[cç][aã]o|contratual|de\s+\d+\s*%)|cau[cç][aã]o|fian[cç]a", re.IGNORECASE)
NA_ASSINATURA = re.compile(r"assinatura", re.IGNORECASE)


def so_garantia_na_assinatura(x):
    just = x.get("justificativa") if isinstance(x.get("justificativa"), dict) else {}
    texto = " ".join(str(v or "") for v in (x.get("rotulo"), just.get("edital_pede")))
    na_assinatura = x.get("momento") == "contrato" or bool(NA_ASSINATURA.search(str(x.get("entrega") or "")))
    return bool(GARANTIA_CONTRATUAL.search(texto)) and na_assinatura


def _nivel_falta(x):
    just = x.get("justificativa") if isinstance(x.get("justificativa"), dict) else {}
    nivel = just.get("nivel_falta") if just.get("nivel_falta") in NIVEIS_FALTA else None
    pede = str(just.get("edital_pede") or "")
    if nivel == "terceiro" and SO_DECLARACAO.search(pede) and not DECLARACAO_DE_TERCEIRO.search(pede):
        return "emitir"
    if nivel == "terceiro" and so_garantia_na_assinatura(x):
        return "emitir"
    return nivel


def conta_participar(hab, tec, prec, maximo):
    """(pontos, justificativas, trava|None, falta_confirmar|None). Só falta que depende de terceiro tira ponto."""
    escolhida, _ = empresa_alvo_habilitacao(hab, tec, prec)
    if not escolhida:
        pontos = round(maximo / 2)
        return pontos, [_j("-", "Habilitação ainda não analisada", "Sem a leitura das exigências, esta conta vale metade dos pontos",
                           pontos - maximo)], None, "Habilitação ainda não analisada"
    nome = NOMES_EMPRESA.get(escolhida.get("empresa"), escolhida.get("empresa") or "A empresa")
    exigencias = [x for x in escolhida.get("exigencias") or [] if isinstance(x, dict)]
    if not any(_nivel_falta(x) for x in exigencias) and not any(isinstance(x.get("justificativa"), dict) for x in exigencias):
        # Habilitação sem os campos novos (análise antiga relida): vale a aderência.
        fator = ADERENCIA.get(escolhida.get("aderencia"))
        if fator is None:
            pontos = round(maximo / 2)
            return pontos, [_j("-", "Aderência não informada", f"A habilitação de {nome} não traz a aderência, e a conta vale metade",
                               pontos - maximo)], None, "Aderência da habilitação não informada"
        pontos = round(maximo * fator)
        if escolhida.get("aderencia") == "alta":
            return pontos, [_j("+", f"{nome} atende bem à habilitação", "As exigências do edital estão comprovadas")], None, None
        titulo = {"media": f"{nome} atende parte da habilitação", "baixa": f"{nome} atende pouco da habilitação",
                  "nao_atende": f"{nome} não atende à habilitação"}.get(escolhida.get("aderencia"), f"{nome}: habilitação")
        causa = "Há exigências sem prova suficiente. Veja o plano por etapa"
        trava = None
        if escolhida.get("aderencia") == "nao_atende":
            trava = {"causa": "sem_saida_habilitacao", "motivo": "Nenhuma empresa do grupo atende à habilitação"}
        return pontos, [_j("-", titulo, causa, pontos - maximo)], trava, None

    por_nivel = {n: [x for x in exigencias if _a_fazer(x) and _nivel_falta(x) == n] for n in NIVEIS_FALTA}
    justificativas, trava = [], None
    if por_nivel["sem_saida"]:
        for i, x in enumerate(por_nivel["sem_saida"]):
            just = x["justificativa"]
            justificativas.append(_j("-", just.get("falta") or f"Sem saída: {x.get('rotulo')}", just.get("efeito_nota") or
                                     "Não há caminho até a data da entrega",
                                     -maximo if i == 0 else 0, ref=x.get("id") if _id_valido(x.get("id")) else None))
        trava = {"causa": "sem_saida_habilitacao", "motivo": "Habilitação sem saída a tempo"}
        return 0, justificativas, trava, None
    por = round(maximo / 4)
    tirados = 0
    for i, x in enumerate(por_nivel["terceiro"]):
        just = x["justificativa"]
        efeito = -por if i < MAX_TERCEIRO else 0
        tirados += -efeito
        resolver = (just.get("como_resolver") or [""])[0] if isinstance(just.get("como_resolver"), list) else ""
        causa = " ".join(p for p in (just.get("falta"), resolver) if isinstance(p, str) and p.strip()) or "Depende de terceiro"
        titulo = just.get("falta") if isinstance(just.get("falta"), str) and len(just["falta"]) <= 70 else f"Falta {x.get('rotulo') or 'exigência'}"
        justificativas.append(_j("-", titulo, causa, efeito, ref=x.get("id") if _id_valido(x.get("id")) else None))
    if por_nivel["emitir"]:
        justificativas.append(_j("+", "O resto da habilitação só pede emitir, assinar ou juntar",
                                 "Isso não tira ponto: a empresa tem o documento ou o emite pela internet"))
    elif not por_nivel["terceiro"]:
        justificativas.append(_j("+", f"{nome} atende à habilitação", "As exigências do edital estão comprovadas"))
    return maximo - tirados, justificativas, None, None


def _id_valido(valor):
    return isinstance(valor, str) and bool(re.fullmatch(r"hab-\d{3}(?:-\d{2})?", valor))


def conta_executar(tec, maximo):
    """(pontos, justificativas, trava|None, falta_confirmar|None)."""
    tec = tec or {}
    dim = tec.get("dimensionamento") if isinstance(tec.get("dimensionamento"), dict) else {}
    horas = (f"O serviço pede {dim['carga_horas_mes']:.0f} h por mês e a equipe entrega {dim['horas_disponiveis_mes']:.0f} h"
             if numero(dim.get("carga_horas_mes")) and numero(dim.get("horas_disponiveis_mes")) else None)
    if tec.get("premissa_decisiva") is True:
        pontos = round(maximo / 3)
        motivo = premissa_motivo(tec) or "Capacidade depende de premissa sem confirmação"
        return pontos, [_j("-", "A capacidade depende de uma premissa", motivo, pontos - maximo)], None, motivo
    conclusao = tec.get("conclusao") or {}
    viavel = conclusao.get("viavel")
    if viavel not in VIAVEL:
        pontos = round(maximo / 3)
        return pontos, [_j("-", "Análise técnica sem conclusão", "Sem a conclusão técnica, esta conta vale um terço dos pontos",
                           pontos - maximo)], None, "Análise técnica sem conclusão"
    ressalvas = _ressalvas_com_preco(tec)
    if viavel == "nao":
        return 0, [_j("-", "A análise técnica diz que não dá para executar", (horas or "O serviço não cabe na equipe possível"), -maximo)], \
            {"causa": "tecnica_nao_atende", "motivo": "Análise técnica: não atende"}, None
    # Dificuldade que já está no preço não tira ponto de novo (decisão A de Ennio).
    abertas = [r for r in ressalvas if not r[2]]
    no_preco = [r for r in ressalvas if r[2]]
    if viavel == "com_ressalvas" and (abertas or not ressalvas):
        pontos = round(maximo * VIAVEL["com_ressalvas"])
        justificativas = []
        for i, (texto, ref, _) in enumerate(abertas or [("Execução possível, com ressalvas técnicas", None, False)]):
            justificativas.append(_j("-", texto, "Condição para executar que ainda não está resolvida nem no preço",
                                     (pontos - maximo) if i == 0 else 0, ref=ref))
        if horas:
            justificativas.append(_j("+", "As horas cabem", horas))
        return pontos, justificativas, None, None
    justificativas = []
    if horas:
        justificativas.append(_j("+", "As horas cabem", horas))
    else:
        justificativas.append(_j("+", "A análise técnica indica que dá para executar", "A equipe e o escopo fecham"))
    for texto, ref, _ in no_preco:
        justificativas.append(_j("+", texto, "Já está no preço, então não tira ponto", ref=ref))
    return maximo, justificativas, None, None


def _ressalvas_com_preco(tec):
    """Como (texto, ref, no_preco): as ressalvas abertas e, de `conclusao.no_preco[]`, a dificuldade que o preço já paga."""
    conclusao = (tec or {}).get("conclusao") or {}
    saida = [(_curto(texto, JUST_TITULO_MAX), ref, False) for texto, ref in ressalvas_tecnicas(tec)]
    for texto in conclusao.get("no_preco") or []:
        if _limpo(texto):
            saida.append((_curto(texto, JUST_TITULO_MAX), None, True))
    return saida


def teto_da_parte(prec, edital=None):
    """Teto do que se disputa, ou None quando só se conhece o total do edital e a disputa é de parte dele."""
    disputado = (prec or {}).get("valor_estimado_disputado")
    if numero(disputado) and disputado > 0 and REGRA_PRECO["teto_do_preco"](prec, edital):
        return disputado
    if REGRA_PRECO["disputa_parcial"](prec or {}, edital):
        return None
    return REGRA_PRECO["teto_do_preco"](prec or {}, edital)


def margem_de_referencia(prec, edital=None):
    """Margem no teto do edital (o que o preço deixa se o órgão pagar o máximo) ou, sem teto conhecido, a do principal.

    É a margem da trava de prejuízo no teto (decisão C), não a da nota: a nota usa a do lance (`margem_do_lance`)."""
    prec = prec or {}
    teto, tributos = teto_da_parte(prec, edital), tributos_da_precificacao(prec)
    margem, preco = prec.get("margem_pct"), prec.get("preco_global")
    if not numero(margem):
        return None
    if teto and tributos is not None and numero(preco) and preco > 0 and prec.get("tributos_pct") is not None and prec.get("tributos_pendente") is not True:
        misto = _lance_misto(prec)
        if misto:
            # Lance com a verba de peças: a verba é fixa, só o preço dos serviços sobe até o teto. Na forma dos serviços,
            # margem = (preço × (1 − tributos dos serviços) − custo efetivo) ÷ preço.
            ts, tp, verba, mensal, meses = misto
            custo_ef = prec["custo_mensal"] - verba * (ts - tp) / 100 if numero(prec.get("custo_mensal")) else None
            preco_teto = teto / meses
            if custo_ef is not None and preco_teto > 0:
                return ((preco_teto * (1 - ts / 100) - custo_ef) / preco_teto) * 100
        liquido = 100 - tributos
        return liquido - (liquido - margem) * preco / teto
    return margem


def _lance_misto(prec):
    """(tributos dos serviços %, das peças %, verba por mês, preço mensal, meses) quando o lance soma a verba de peças; senão None."""
    if (prec or {}).get("lance_inclui_pecas") is not True:
        return None
    servicos, pecas = prec.get("servicos"), prec.get("pecas_no_lance")
    if not isinstance(servicos, dict) or not isinstance(pecas, dict):
        return None
    ts, tp, verba = servicos.get("tributos_pct"), pecas.get("tributos_pct"), pecas.get("preco_mensal")
    mensal, glob = prec.get("preco_mensal"), prec.get("preco_global")
    if not all(numero(v) for v in (ts, tp, verba, mensal, glob)) or mensal <= 0 or glob <= 0:
        return None
    return ts, tp, verba, mensal, glob / mensal


def margem_do_lance(prec):
    """Margem do preço recomendado (o lance total, com a verba de peças quando o edital a soma)."""
    margem = (prec or {}).get("margem_pct")
    return margem if numero(margem) else None


def testes_de_estresse(prec):
    """[(rótulo, margem)] dos testes da `sensibilidade` que pioram a margem do lance (±20%, todos os custos sobem, uma pessoa a mais)."""
    lance = margem_do_lance(prec)
    saida = []
    for t in (prec or {}).get("sensibilidade") or []:
        if isinstance(t, dict) and numero(t.get("margem_pct")) and (lance is None or t["margem_pct"] < lance - 0.005):
            saida.append((str(t.get("rotulo") or "Teste de estresse"), t["margem_pct"]))
    return saida


def premissa_e_estresse(prec):
    """A `margem_premissa_pct` gravada é a de um teste da sensibilidade: é estresse, não o caso esperado sobre dado não confirmado."""
    prec = prec or {}
    pior = prec.get("margem_premissa_pct")
    return numero(pior) and any(abs(m - pior) <= 0.015 for _, m in testes_de_estresse(prec))


def premissa_decisiva(prec):
    """Premissa decisiva de verdade: o caso esperado sobre dado não confirmado, não um teste de estresse da tabela."""
    prec = prec or {}
    return prec.get("premissa_decisiva") is True and not premissa_e_estresse(prec)


def margem_da_premissa(prec):
    """Margem no caso esperado do dado não confirmado; None sem premissa decisiva ou sem o número."""
    prec = prec or {}
    pior = prec.get("margem_premissa_pct")
    return pior if premissa_decisiva(prec) and numero(pior) else None


def penalidade_estresse(prec, minima, maximo):
    """(pontos a tirar, quantos testes ficam abaixo da mínima, quantos testes, o pior) dos testes de estresse.

    Teste de estresse só tira parte dos pontos, proporcional: no máximo 1/4 do peso, quando todos os testes ficam abaixo da mínima."""
    testes = testes_de_estresse(prec)
    abaixo = [t for t in testes if t[1] < minima]
    if not abaixo:
        return 0, 0, len(testes), None
    return round(maximo / 4 * len(abaixo) / len(testes)), len(abaixo), len(testes), min(abaixo, key=lambda t: t[1])


def conta_lucro(prec, params, maximo, edital=None):
    """(pontos, justificativas, trava|None, falta_confirmar|None, margem_ref, ressalva|None).

    A nota usa a margem do LANCE (o preço recomendado, com a verba de peças quando o edital a soma), não a do teto. Premissa
    decisiva que derruba essa margem abaixo da mínima do grupo tira pontos e deixa a decisão em "disputar com ressalva".
    A trava de prejuízo continua olhando o teto do edital (decisão C)."""
    if not prec:
        pontos = round(maximo / 4)
        return pontos, [_j("-", "O preço ainda não foi calculado", "Sem a precificação, esta conta vale um quarto dos pontos",
                           pontos - maximo)], None, "Preço ainda não calculado", None, None
    edital = _edital_com_teto(edital)
    minima = params["precificacao"]["margem_minima_pct"]
    situacao, texto_orcado = piso_do_preco(prec, edital)
    margem_teto = margem_de_referencia(prec, edital)
    destino = {"tipo": "precificacao", "ref": ""}
    if situacao == "nao":
        return 0, [_j("-", "O preço passa do valor orçado", texto_orcado, -maximo, destino=destino)], \
            {"causa": "preco_acima_orcado", "motivo": TEXTO_CAUSA["preco_acima_orcado"]}, None, margem_teto, None
    if margem_teto is None:
        pontos = round(maximo / 4)
        return pontos, [_j("-", "A margem ainda não foi calculada", "Sem a margem, esta conta vale um quarto dos pontos",
                           pontos - maximo, destino=destino)], None, "Margem ainda não calculada", None, None
    if margem_teto < 0:
        causa = f"No teto do edital a margem fica em {pct(margem_teto)}, abaixo da mínima do grupo ({pct(minima)})"
        mensal = prec.get("preco_mensal")
        if numero(mensal) and mensal > 0:
            causa = f"O edital paga até {_reais(mensal)} por mês e a margem fica em {pct(margem_teto)}, abaixo da mínima de {pct(minima)}"
        return 0, [_j("-", "O contrato dá prejuízo", causa, -maximo, numero=pct(margem_teto), destino=destino)], \
            {"causa": "prejuizo_no_teto", "motivo": TEXTO_CAUSA["prejuizo_no_teto"]}, None, margem_teto, None
    lance = margem_do_lance(prec)
    lance = margem_teto if lance is None else lance
    pior = margem_da_premissa(prec)
    decisiva = premissa_decisiva(prec)
    falta = premissa_motivo(prec) if decisiva else None
    ressalva = None
    if lance >= minima and (pior is None or pior >= minima):
        pontos = maximo
        justificativas = [_j("+", "A margem passa da mínima", f"A margem do lance é de {pct(lance)} e a mínima do grupo é {pct(minima)}",
                             numero=pct(lance), destino=destino)]
    elif lance >= minima:
        # O lance passa da mínima, mas a premissa decisiva a derruba: tira pontos e liga a ressalva.
        pontos = _pontos_lucro_por_margem(pior, minima, maximo)
        motivo = falta or "Margem depende de premissa sem confirmação"
        justificativas = [
            _j("+", "A margem do lance passa da mínima", f"A margem é de {pct(lance)} e a mínima do grupo é {pct(minima)}",
               numero=pct(lance), destino=destino),
            _j("-", "A premissa a confirmar derruba a margem", f"{motivo}. Nesse caso a margem fica em {pct(pior)}, abaixo da mínima de {pct(minima)}",
               pontos - maximo, numero=pct(pior), destino=destino)]
        ressalva = f"Se a premissa se confirmar, a margem fica em {pct(pior)}, abaixo da mínima de {pct(minima)}"
    else:
        pontos = _pontos_lucro_por_margem(lance, minima, maximo)
        titulo = "A margem do lance fica abaixo da mínima" if lance >= 0 else "O lance dá prejuízo"
        justificativas = [_j("-", titulo, f"A margem é de {pct(lance)} e a mínima do grupo é {pct(minima)}",
                             pontos - maximo, numero=pct(lance), destino=destino)]
        ressalva = f"A margem do lance é de {pct(lance)}, abaixo da mínima de {pct(minima)}"
    if decisiva and not (lance >= minima and pior is not None and pior < minima):
        falta = falta or "Margem depende de premissa sem confirmação"
        justificativas.append(_j("-", "A margem depende de um dado a confirmar", falta, 0, destino=destino))
    if pontos == maximo:
        # A margem do lance passa da mínima: os testes de estresse tiram só parte dos pontos, proporcional, e não zeram a conta.
        tira, abaixo, total, pior_teste = penalidade_estresse(prec, minima, maximo)
        if tira:
            pontos -= tira
            justificativas.append(_j("-", "Em parte dos testes de estresse a margem fica abaixo da mínima",
                                     f"Em {abaixo} de {total} testes a margem cai abaixo da mínima de {pct(minima)}; o pior é {pior_teste[0].split(' (')[0].lower()}, "
                                     f"com {pct(pior_teste[1])}", -tira, numero=f"{abaixo} de {total}", destino=destino))
    if prec.get("tributos_pendente") is True:
        justificativas.append(_j("-", "A alíquota de tributos está pendente", "Falta a confirmação contábil da alíquota", 0, destino=destino))
    return pontos, justificativas, None, falta, margem_teto, ressalva


def _pontos_lucro_por_margem(margem, minima, maximo):
    return maximo if margem >= minima else round(maximo / 2) if margem >= 0 else 0


def falta_essencial(edital, tec, prec):
    """O que impede a nota: dado que falta no certame ou custo tirado do próprio valor orçado (23/12/2026)."""
    itens = ESSENCIAL["faltas"](edital, tec)
    if itens:
        return {"titulo": ESSENCIAL["titulo"](itens), "itens": itens}
    if ESSENCIAL["validar"](edital, True):
        if str((edital or {}).get("gerado_em") or "") < ESSENCIAL["DESDE"]:  # análise antiga: a conta de antes
            return None
        return {"titulo": "falta conferir a quantidade no edital", "itens": [{
            "documento": None, "dado": "conferir a quantidade no edital", "fonte": "Leitura do edital",
            "impede": "confiar no preço: a leitura não disse onde está o que será atendido e quanto",
            "pedir": "analisar de novo", "procurado": "leitura gravada"}]}
    demanda = ESSENCIAL["demanda_suposta"](tec)
    if demanda:
        return {"titulo": "falta equipe com base real", "itens": [{
            "documento": None, "dado": "equipe com base real", "fonte": "Análise técnica",
            "impede": f"confiar no preço: a equipe saiu de uma parte suposta da demanda ({_curto(demanda[0], 40)})",
            "pedir": "refazer com as quantidades e composições do orçamento do órgão", "procurado": "análise técnica gravada"}]}
    trechos = ESSENCIAL["custo_por_porcentagem"](prec)
    if not trechos:
        return None
    return {"titulo": "falta custo com base real", "itens": [{
        "documento": None, "dado": "custo com base real", "fonte": "Precificação",
        "impede": f"confiar no preço: o custo saiu do valor orçado ({_curto(trechos[0], 60)})",
        "pedir": "refazer a precificação com cotação, base de custos ou tabela oficial", "procurado": "precificação gravada"}]}


def topo_sem_nota(falta, edital, tec):
    return {
        "versao": 2, "score": None, "soma_contas": None,
        "decisao": {"codigo": "sem_nota", "rotulo": DECISOES["sem_nota"], "lance_recomendado": None},
        "falta_essencial": falta, "falta_confirmar": False, "falta_confirmar_motivo": "", "limite_nota": None,
        "limitou": "", "contas": [], "sintese": _curto(f"Sem preço e sem nota: {falta['titulo']}", 199) + ".",
        "registro_precos": resumo_registro_precos(edital), "visao_estrategica": visao_estrategica(edital, tec, None),
        "trava": None, "avisos": [], "hipotese_precificacao": "", "tip_score": f"Sem nota: {falta['titulo']}",
    }


def calcular_v2(pasta, params, fallbacks=()):
    edital, hab, tec, prec = (ler(pasta, n) for n in ("edital", "habilitacao", "tecnica", "precificacao"))
    falta = falta_essencial(edital, tec, prec)
    if falta:
        return topo_sem_nota(falta, edital, tec)
    tec, prec = AVISOS["sem_distancia"](edital, tec, prec)  # fora de Brasília é aviso e não tira ponto
    maximos = params["score"]["pontos"]
    pp, jp, tp, fp = conta_participar(hab, tec, prec, maximos["triagem"])
    pe, je, te, fe = conta_executar(tec, maximos["lote"])
    pl, jl, tl, fl, margem_ref, ressalva = conta_lucro(prec, params, maximos["margem"], edital)
    contas = [
        {"chave": "lucro", "rotulo": "Dá lucro?", "pontos": pl, "maximo": maximos["margem"], "justificativas": jl},
        {"chave": "participar", "rotulo": "Podemos participar?", "pontos": pp, "maximo": maximos["triagem"], "justificativas": jp},
        {"chave": "executar", "rotulo": "Dá para executar?", "pontos": pe, "maximo": maximos["lote"], "justificativas": je},
    ]
    soma = pp + pe + pl
    travas = [t for t in (tl, tp, te) if t]
    avisos = []
    alvo_hab, escolhida_diferente = empresa_alvo_habilitacao(hab, tec, prec)
    if escolhida_diferente and (alvo_hab or {}).get("aderencia") == "nao_atende" and not tp:
        avisos.append(f"Empresa escolhida ({NOMES_EMPRESA.get(alvo_hab.get('empresa'), alvo_hab.get('empresa'))}) não atende à habilitação; revisar antes de disputar")
    situacao_piso, texto_piso = piso_do_preco(prec, _edital_com_teto(edital))
    if situacao_piso == "aviso":
        avisos.append(texto_piso)
    if (prec or {}).get("tributos_pendente") is True:
        motivo_trib = prec.get("tributos_pendente_motivo")
        avisos.append(motivo_trib.strip() if isinstance(motivo_trib, str) and motivo_trib.strip() else "Alíquota tributária pendente de confirmação contábil")
    # Uma conta de preço que reprova já limita; a primeira causa da lista dá o texto (preço, habilitação, técnica).
    limite = None
    score = soma
    if travas:
        score = min(soma, TETO_TRAVA)
        causa = travas[0]["causa"]
        limite = {"teto": TETO_TRAVA, "causa": causa, "texto": TEXTO_CAUSA[causa]}
    falta_motivos = [m for m in (fp, fe, fl) if m]
    falta = bool(falta_motivos) and not travas
    decisao_codigo = ("nao_disputar_neste_preco" if limite and limite["causa"] in CAUSAS_PRECO else "nao_disputar" if limite
                      else "disputar" if score >= params["score"]["faixas_nota"]["oportunidade"] else "avaliar")
    lance = None
    if not limite and prec and numero(prec.get("preco_mensal")):
        lance = prec["preco_mensal"]  # o lance total do sistema do órgão (com a verba de peças, quando o edital a soma)
    if limite:
        limitou = f"As três contas somam {soma}, mas {limite['texto'][0].lower() + limite['texto'][1:]} limita a nota a {TETO_TRAVA}."
        if soma <= TETO_TRAVA:
            limitou = f"{limite['texto']} limita a nota a {TETO_TRAVA}."
    else:
        limitou = "A nota é a soma das três contas."
        estresse = -sum(j["efeito_pontos"] for j in jl if j["titulo"].startswith("Em parte dos testes de estresse"))
        if estresse:
            limitou += f" Os testes de estresse tiram {estresse} pontos de lucro."
        if falta:
            limitou += f" Falta confirmar: {_curto(falta_motivos[0], FALTA_MOTIVO_MAX)}."
    decisao = {"codigo": decisao_codigo, "rotulo": DECISOES[decisao_codigo], "lance_recomendado": lance}
    if ressalva and not limite and decisao_codigo == "disputar":
        decisao.update({"rotulo": "Disputar com ressalva", "com_ressalva": True, "ressalva": ressalva})
        limitou = f"A nota é a soma das três contas. {ressalva}, e isso tira {maximos['margem'] - pl} pontos de lucro."
    topo = {
        "versao": 2, "score": score, "soma_contas": soma,
        "decisao": decisao,
        "falta_confirmar": falta, "falta_confirmar_motivo": _curto(falta_motivos[0], FALTA_MOTIVO_MAX) if falta else "",
        "limite_nota": limite, "limitou": limitou, "contas": contas,
    }
    muda = _o_que_mudaria(prec, params, soma, pp + pe, maximos["margem"], travas, margem_ref)
    if muda:
        topo["o_que_mudaria"] = muda
    if travas:
        topo["sintese"] = ("O preço no teto do edital dá prejuízo. Não disputar neste preço."
                           if decisao_codigo == "nao_disputar_neste_preco" else
                           "A análise indica um impedimento para disputar. Confira o motivo antes de decidir.")
    elif decisao.get("com_ressalva"):
        topo["sintese"] = "Vale disputar com ressalva: a margem fica abaixo da mínima do grupo. Veja o motivo no preço antes de decidir."
    elif falta or decisao_codigo == "avaliar":
        topo["sintese"] = "Confirme o que falta de habilitação, execução ou preço antes de decidir."
    else:
        topo["sintese"] = "Vale avaliar a disputa, considerando as condições de habilitação e preço."
    hipotese = resumo_precificacao(prec or {}, params)
    tip = [f"{c['rotulo']} {c['pontos']}/{c['maximo']}" for c in contas]
    if limite:
        tip.append(f"{limite['texto']}: a nota fica em até {TETO_TRAVA}")
    tip.append(hipotese)
    if fallbacks:
        tip.append("Parâmetros padrão: " + ", ".join(fallbacks))
    topo.update({"registro_precos": resumo_registro_precos(edital), "visao_estrategica": visao_estrategica(edital, tec, prec),
                 "trava": [{"motivo": t["motivo"], "causa": t["causa"]} for t in travas] or None, "avisos": avisos,
                 "hipotese_precificacao": hipotese, "tip_score": "\n".join(tip)})
    return topo


def _o_que_mudaria(prec, params, soma, outras, maximo_lucro, travas, margem_ref):
    juntas = (prec or {}).get("falta_confirmar_juntas")
    if not isinstance(juntas, dict) or not numero(juntas.get("custo_cai_mes")):
        return None
    preco = prec.get("preco_mensal")
    depois = juntas.get("margem_para_pct")
    if not numero(depois) and numero(preco) and preco > 0 and numero(margem_ref):
        depois = margem_ref + juntas["custo_cai_mes"] / preco * 100
    if not numero(depois):
        return None
    minima = params["precificacao"]["margem_minima_pct"]
    restante = [t for t in travas if t["causa"] not in ("prejuizo_no_teto",)]
    novo = outras + _pontos_lucro_por_margem(depois, minima, maximo_lucro)
    if restante or depois < 0:
        novo = min(novo, TETO_TRAVA)
    if novo <= min(soma, TETO_TRAVA if travas else soma):
        return None
    return {"texto": f"Cortar {_reais_mil(juntas['custo_cai_mes'])} do custo mensal leva a margem a {pct(depois)} e a nota de "
                     f"{min(soma, TETO_TRAVA) if travas else soma} para {novo}.", "score_depois": novo}


def gravar_decisao_preco(pasta, params, topo):
    """`decisao_preco` em analise/precificacao.json: sem lance recomendado quando o preço no teto dá prejuízo."""
    prec = ler(pasta, "precificacao")
    if prec is None:
        return None
    decisao = topo["decisao"]["codigo"]
    nova = {"codigo": "nao_disputar_neste_preco" if decisao == "nao_disputar_neste_preco" else "disputar",
            "lance_recomendado": topo["decisao"]["lance_recomendado"]}
    if topo["decisao"].get("ressalva"):
        nova["ressalva"] = topo["decisao"]["ressalva"]
    if decisao == "nao_disputar_neste_preco":
        edital = _edital_com_teto(ler(pasta, "edital"))
        margem = margem_de_referencia(prec, edital)
        preco, global_ = prec.get("preco_mensal"), prec.get("preco_global")
        meses = global_ / preco if numero(preco) and preco > 0 and numero(global_) else None
        teto_global = teto_da_parte(prec, edital)
        teto_mensal = teto_global / meses if teto_global and meses else preco if numero(preco) else None
        nova["titulo"] = "Sem preço para recomendar"
        if numero(margem) and margem < 0 and teto_mensal:
            perda = round(-margem / 100 * teto_mensal)
            nova["perda_mes_no_teto"] = perda
            texto = f"No teto do edital o contrato perde {_reais(perda)} por mês."
            minima = params["precificacao"]["margem_minima_pct"]
            custo, tributos = prec.get("custo_mensal"), prec.get("tributos_pct")
            # Preço que daria a margem mínima vigente, calculado aqui (não depende de `piso_sugerido`, que saiu da precificação).
            necessario = custo / (1 - tributos / 100 - minima / 100) if numero(custo) and numero(tributos) and tributos / 100 + minima / 100 < 1 else None
            if numero(necessario) and teto_mensal and necessario > teto_mensal:
                acima = round((necessario / teto_mensal - 1) * 100)
                nova["acima_do_teto_pct"] = acima
                texto += f" Para ganhar {pct(minima)}, o preço teria de passar do teto em {acima}%."
            nova["texto"] = texto
        else:
            nova["texto"] = topo["limite_nota"]["texto"] + ". Nenhum lance é recomendado."
    if prec.get("decisao_preco") == nova:
        return nova
    prec["decisao_preco"] = nova
    arquivo = pasta / "analise" / "precificacao.json"
    temporario = arquivo.with_name(f".precificacao.{os.getpid()}.tmp")
    temporario.write_text(json.dumps(prec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporario, arquivo)
    return nova


def validar_topo_v2(topo, tec=None):
    """Problemas de um `topo.json` versão 2 (lista vazia = ok)."""
    problemas = []
    if (topo.get("decisao") or {}).get("codigo") == "sem_nota":
        if topo.get("score") is not None or topo.get("contas") or (topo.get("decisao") or {}).get("lance_recomendado") is not None:
            problemas.append("sem_nota: score, contas e lance ficam vazios quando falta dado essencial")
        if not (topo.get("falta_essencial") or {}).get("itens"):
            problemas.append("sem_nota: falta_essencial precisa dizer o que falta")
        return problemas
    if not isinstance(topo.get("score"), int) or isinstance(topo.get("score"), bool) or not 0 <= topo["score"] <= 100:
        problemas.append("score deve ser inteiro de 0 a 100")
    for velho in ("nota", "rotulo", "motivos_nota", "termos"):
        if velho in topo:
            problemas.append(f"{velho}: não existe na versão 2 (só o score de 0 a 100)")
    decisao = topo.get("decisao")
    if not isinstance(decisao, dict) or decisao.get("codigo") not in DECISOES:
        problemas.append("decisao.codigo deve ser disputar, avaliar, nao_disputar_neste_preco ou nao_disputar")
    elif decisao["codigo"].startswith("nao_disputar") and decisao.get("lance_recomendado") is not None:
        problemas.append("decisao: com 'não disputar' nenhum lance é recomendado (lance_recomendado null)")
    elif _texto_ruim(decisao.get("rotulo")):
        problemas.append("decisao.rotulo: código interno ou nome de arquivo no texto")
    def texto(rotulo, valor, limite, obrigatorio=True):
        if valor in (None, "") and not obrigatorio:
            return
        if not isinstance(valor, str) or not valor.strip():
            problemas.append(f"{rotulo}: texto obrigatório")
        elif len(valor) > limite:
            problemas.append(f"{rotulo}: {len(valor)} caracteres (máximo {limite})")
        elif PADROES_INTERNOS.search(valor):
            problemas.append(f"{rotulo}: código interno ou nome de arquivo no texto")
        elif CONTAGEM_PENDENCIAS.search(valor):
            problemas.append(f"{rotulo}: tire o número de pendências do texto (a tela conta)")
        elif re.search(r"\bnota\s+[1-5]\s+de\s+5\b|\b[1-5]\s*/\s*5\b", valor, re.IGNORECASE):
            problemas.append(f"{rotulo}: a nota de 1 a 5 não existe mais")
    texto("limitou", topo.get("limitou"), LIMITOU_MAX)
    texto("sintese", topo.get("sintese"), 200, obrigatorio=False)
    limite = topo.get("limite_nota")
    if limite is not None and (not isinstance(limite, dict) or limite.get("causa") not in TEXTO_CAUSA):
        problemas.append("limite_nota.causa inválida")
    contas = topo.get("contas")
    if not isinstance(contas, list) or [c.get("chave") for c in contas if isinstance(c, dict)] != ["lucro", "participar", "executar"]:
        problemas.append("contas deve trazer lucro, participar e executar, nessa ordem")
        return problemas
    soma = 0
    for c in contas:
        chave = c["chave"]
        pontos, maximo = c.get("pontos"), c.get("maximo")
        if not isinstance(pontos, int) or not isinstance(maximo, int) or not 0 <= pontos <= maximo:
            problemas.append(f"conta {chave}: pontos e maximo devem ser inteiros, com 0 <= pontos <= maximo")
            continue
        soma += pontos
        js = c.get("justificativas")
        if not isinstance(js, list) or not js:
            problemas.append(f"conta {chave}: traga ao menos uma justificativa")
            continue
        efeitos = 0
        for i, j in enumerate(js, 1):
            rot = f"conta {chave}, justificativa {i}"
            if not isinstance(j, dict) or j.get("sinal") not in ("+", "-"):
                problemas.append(f"{rot}: sinal deve ser + ou -")
                continue
            texto(f"{rot}.titulo", j.get("titulo"), JUST_TITULO_MAX + 1)
            texto(f"{rot}.causa", j.get("causa"), JUST_CAUSA_MAX + 1)
            texto(f"{rot}.numero", j.get("numero"), JUST_NUMERO_MAX, obrigatorio=False)
            ef = j.get("efeito_pontos")
            if not isinstance(ef, int) or isinstance(ef, bool) or ef > 0:
                problemas.append(f"{rot}: efeito_pontos deve ser inteiro, 0 ou negativo")
            else:
                efeitos += ef
                if j["sinal"] == "+" and ef != 0:
                    problemas.append(f"{rot}: justificativa a favor tem efeito_pontos 0")
            ref = j.get("ref")
            if ref is not None and not _id_valido(ref):
                problemas.append(f"{rot}: ref deve ser o id da pendência (ex.: hab-019)")
        if pontos != maximo + efeitos:
            problemas.append(f"conta {chave}: {pontos} pontos não bate com {maximo} + efeitos ({efeitos})")
    if topo.get("soma_contas") != soma:
        problemas.append(f"soma_contas deve ser {soma}")
    esperado = min(soma, TETO_TRAVA) if limite else soma
    if isinstance(topo.get("score"), int) and topo["score"] != esperado:
        problemas.append(f"score deve ser {esperado} (soma das contas{', limitada pela trava' if limite else ''})")
    muda = topo.get("o_que_mudaria")
    if muda is not None:
        texto("o_que_mudaria.texto", (muda or {}).get("texto") if isinstance(muda, dict) else None, MUDARIA_MAX)
    if topo.get("falta_confirmar") is True:
        texto("falta_confirmar_motivo", topo.get("falta_confirmar_motivo"), FALTA_MOTIVO_MAX)
    return problemas


def _texto_ruim(valor):
    return isinstance(valor, str) and bool(PADROES_INTERNOS.search(valor))



def corrigir_exequivel(pasta, params):
    """Regrava em `analise/precificacao.json` o `exequivel` que diverge da regra. Devolve as trocas."""
    prec = ler(pasta, "precificacao")
    if prec is None:
        return []
    trocas = REGRA_PRECO["rotular_exequivel"](prec, params["precificacao"]["margem_minima_pct"], ler(pasta, "edital"))
    if trocas:
        arquivo = pasta / "analise" / "precificacao.json"
        # Troca atômica: o score e a conferência podem rodar ao mesmo tempo.
        temporario = arquivo.with_name(f".precificacao.{os.getpid()}.tmp")
        temporario.write_text(json.dumps(prec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporario, arquivo)
    return trocas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("licitacao_id", nargs="?")
    parser.add_argument("--dados", type=Path, help="pasta do agente na licitação (com analise/)")
    parser.add_argument("--saida", type=Path)
    parser.add_argument("--instrucoes", type=Path,
                        help="instrucoes_ia.json (ou o JSON da ferramenta regras_grupo); sem ele, fontes/instrucoes_ia.json da pasta")
    parser.add_argument("--exemplo", action="store_true")
    parser.add_argument("--so-exequivel", action="store_true",
                        help="só regrava o `exequivel` de analise/precificacao.json pela regra de preço")
    parser.add_argument("--v1", action="store_true",
                        help="reproduz a conta antiga (nota de 1 a 5 e motivos_nota) para comparar com análise de antes de 17/12/2026")
    parser.add_argument("--validar", action="store_true",
                        help="só valida topo.json (motivos_nota) e a conclusão de tecnica.json; sai 1 se houver problema")
    args = parser.parse_args()
    params, fallbacks = parametros(RAIZ)  # onde ficam as licitações; os parâmetros do painel vêm depois, da pasta
    if args.exemplo:
        pasta = RAIZ / "referencias" / "card" / "exemplo"
    elif args.dados:
        pasta = args.dados
    elif args.licitacao_id and chave_segura(args.licitacao_id):
        raiz = Path(os.environ.get("PASTA_LICITACOES", params["pasta_licitacoes"]))
        nome = os.environ.get("NOME_AGENTE", params["nome_agente"])
        pasta = raiz / args.licitacao_id / "agents" / nome
    else:
        parser.error("informe licitacao_id, --dados ou --exemplo")
    params, fallbacks = parametros(RAIZ, args.instrucoes or pasta)
    if args.so_exequivel:
        trocas = corrigir_exequivel(pasta, params)
        print(json.dumps({"exequivel_corrigido": trocas}, ensure_ascii=False))
        return
    if args.validar:
        try:
            topo = json.loads((pasta / "relatorio" / "topo.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            topo = None
        tec = ler(pasta, "tecnica")
        topo = topo if isinstance(topo, dict) else {}
        problemas = []
        if topo.get("versao") == 2:
            problemas += validar_topo_v2(topo, tec)
        else:  # análise antiga: nota de 1 a 5 e motivos curtos
            problemas += validar_motivos_nota(topo.get("motivos_nota"), tec)
            problemas += validar_motivo_registro(topo.get("motivos_nota"), ler(pasta, "edital"))
        problemas += validar_ressalva_tecnica(tec)
        problemas += validar_premissa(tec, "tecnica") + validar_premissa(ler(pasta, "precificacao"), "precificacao")
        if isinstance(topo.get("sintese"), str) and PADROES_INTERNOS.search(topo["sintese"]):
            problemas.append("sintese: código interno ou nome de arquivo no texto")
        if isinstance(topo.get("sintese"), str) and CONTAGEM_PENDENCIAS.search(topo["sintese"]):
            problemas.append("sintese: tire o número de pendências do texto (a tela conta)")
        print(json.dumps({"ok": not problemas, "problemas": problemas}, ensure_ascii=False))
        raise SystemExit(1 if problemas else 0)
    if not args.exemplo and not args.saida:  # com --saida é simulação: a análise não muda
        corrigir_exequivel(pasta, params)
    topo = (calcular if args.v1 else calcular_v2)(pasta, params, fallbacks)
    if args.exemplo and not args.saida:
        print(json.dumps(topo, ensure_ascii=False, indent=2))
        return
    saida = args.saida or pasta / "relatorio" / "topo.json"
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(json.dumps(topo, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if not args.exemplo and not args.saida and not args.v1:
        if topo["decisao"]["codigo"] == "sem_nota":
            # Preço em cima de suposição não fica à vista: vale mesmo que a precificação tenha gravado números.
            empresa = (ler(pasta, "precificacao") or {}).get("empresa_precificada") or (ler(pasta, "tecnica") or {}).get("empresa_avaliada")
            ESSENCIAL["gravar_sem_preco"](pasta / "analise", empresa, topo["falta_essencial"]["itens"])
        else:
            gravar_decisao_preco(pasta, params, topo)
    print(json.dumps({"saida": str(saida), "score": topo["score"],
                      **({"nota": topo["nota"]} if args.v1 else {"decisao": topo["decisao"]["codigo"]})}, ensure_ascii=False))


if __name__ == "__main__":
    main()
