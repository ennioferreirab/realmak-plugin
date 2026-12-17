#!/usr/bin/env python3
"""Aplica um pedido de precificação (card: "Nova precificação") ao precificacao.json atual.

Só Python da biblioteca padrão. Parte da precificação existente, não refaz custos do zero.

    python aplicar_pedido.py precificacao.json pedido.json saida.json [--dados dados.json --dados-saida dados-novo.json]

Modos do pedido (percentuais em pontos percentuais, valores em reais):
  preco      -> preço mensal informado em `preco_mensal`
  desconto   -> valor_estimado x (1 - desconto_pct/100), dividido pelos meses da vigência
  margem     -> preço = custo / (1 - tributos - margem)
  premissas  -> recalcula o custo (folha_pct, pecas_fator, tributos_pct) e acha o preço pela margem

Margem = (preço x (1 - tributos) - custo) / preço. Sai com código 2 e mensagem em stderr se o pedido ou a
precificação atual não permitem o cálculo (nunca inventa número).
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import regras_grupo  # noqa: E402  (parâmetros do painel do CRM, com reserva)

MODOS = ("preco", "desconto", "margem", "premissas")
# Reserva (igual à carga inicial do painel). A margem que vale vem de `parametros` do painel quando houver (main/--instrucoes).
MARGEM_MINIMA_GRUPO = float(regras_grupo.reserva()["margem_minima_pct"])
# Piso de exequibilidade sobre o valor orçado, por tipo de objeto.
LIMITE_ENGENHARIA_PCT = 75.0  # Lei 14.133/2021, art. 59, §4º: obra e serviço de engenharia abaixo disso é inexequível
LIMITE_GERAL_PCT = 50.0  # IN Seges/ME 73/2022, art. 34: bens e serviços em geral, só indício (aviso, não reprova)
ACIMA_DO_ORCADO = "Preço acima do valor orçado"
MOTIVO_ACIMA_DO_ORCADO = "acima do valor orçado"
FOLGA_TETO = 1.0  # reais: sobra de arredondamento do preço mensal vezes os meses não é preço acima do orçado

# Leitura do texto do cabeçalho do edital, para precificação sem os campos próprios.
SEM_JULGAMENTO = re.compile(r"sem julgamento (?:por|de) pre[çc]o|sem competi[çc][ãa]o", re.IGNORECASE)
ESCOPO_UNICO = re.compile(r"\b(?:item|lote|grupo)\s+[úu]nico\b", re.IGNORECASE)
ESCOPO_PARCIAL = re.compile(r"\b(?:por|cada)\s+(?:item|itens|lotes?|grupos?)\b", re.IGNORECASE)
ENGENHARIA = re.compile(r"\bengenharia\b|\breforma\b|(?<!mão de )(?<!mao de )\bobras?\b", re.IGNORECASE)


class PedidoInvalido(ValueError):
    pass


def numero(valor, rotulo, *, positivo=False):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise PedidoInvalido(f"{rotulo} deve ser número")
    if positivo and valor <= 0:
        raise PedidoInvalido(f"{rotulo} deve ser maior que zero")
    return float(valor)


def reais(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(valor):
    return f"{valor:.2f}".replace(".", ",") + "%"


def componente(dados, nome):
    for item in dados.get("componentes") or []:
        if isinstance(item, dict) and item.get("componente") == nome and isinstance(item.get("valor_mensal"), (int, float)):
            return float(item["valor_mensal"])
    return None


def lance_misto(dados):
    """Dados da precificação cujo lance soma serviços e verba de peças (`lance_inclui_pecas`), ou None.

    Devolve (tributos dos serviços em %, tributos das peças em %, verba de peças por mês, custo mensal das peças da verba).
    O preço, o custo e a margem do arquivo são do lance total. Como a verba é fixa, a margem total tem a mesma forma de
    (preço × (1 − tributos dos serviços) − custo), com o custo ajustado por `custo_efetivo`: o pedido calcula nessa forma e
    volta ao total no fim."""
    if dados.get("lance_inclui_pecas") is not True:
        return None
    servicos, pecas = dados.get("servicos"), dados.get("pecas_no_lance")
    if not isinstance(servicos, dict) or not isinstance(pecas, dict):
        raise PedidoInvalido("lance_inclui_pecas exige os blocos servicos e pecas_no_lance na precificação atual")
    campos = (servicos.get("tributos_pct"), pecas.get("tributos_pct"), pecas.get("preco_mensal"), pecas.get("custo_mensal"))
    if not all(_numero_real(v) for v in campos):
        raise PedidoInvalido("servicos.tributos_pct, pecas_no_lance.tributos_pct, preco_mensal e custo_mensal devem ser números")
    return tuple(float(v) for v in campos)


def validar_pedido(pedido):
    if not isinstance(pedido, dict):
        raise PedidoInvalido("pedido deve ser objeto")
    modo = pedido.get("modo")
    if modo not in MODOS:
        raise PedidoInvalido(f"modo deve ser um de {', '.join(MODOS)}")
    if modo == "preco":
        numero(pedido.get("preco_mensal"), "preco_mensal", positivo=True)
    elif modo == "desconto":
        d = numero(pedido.get("desconto_pct"), "desconto_pct")
        if not 0 <= d < 100:
            raise PedidoInvalido("desconto_pct deve estar entre 0 e 100")
    elif modo == "margem":
        numero(pedido.get("margem_pct"), "margem_pct")
    else:
        prem = pedido.get("premissas")
        if not isinstance(prem, dict) or not any(prem.get(k) is not None for k in ("folha_pct", "pecas_fator", "tributos_pct", "margem_pct")):
            raise PedidoInvalido("premissas deve trazer ao menos um de folha_pct, pecas_fator, tributos_pct, margem_pct")
        if prem.get("folha_pct") is not None and numero(prem["folha_pct"], "folha_pct") <= -100:
            raise PedidoInvalido("folha_pct deve ser maior que -100")
        if prem.get("pecas_fator") is not None:
            numero(prem["pecas_fator"], "pecas_fator", positivo=True)
        if prem.get("tributos_pct") is not None:
            t = numero(prem["tributos_pct"], "tributos_pct")
            if not 0 <= t < 100:
                raise PedidoInvalido("tributos_pct deve estar entre 0 e 100")
        if prem.get("margem_pct") is not None:
            numero(prem["margem_pct"], "margem_pct")
    return modo


def preco_pela_margem(custo, tributos, margem):
    """Preço mensal em que (preço x (1 - tributos) - custo) / preço = margem (frações)."""
    divisor = 1 - tributos - margem
    if divisor <= 0:
        raise PedidoInvalido("tributos e margem somam 100% ou mais: não existe preço que feche essa margem")
    return custo / divisor


def margem_do_preco(preco, custo, tributos):
    return (preco * (1 - tributos) - custo) / preco * 100


def _positivo(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and valor > 0


def _cabecalho(edital):
    cab = edital.get("cabecalho") if isinstance(edital, dict) else None
    return cab if isinstance(cab, dict) else {}


def julga_preco(prec, edital=None):
    """Há disputa por preço? Em credenciamento ou preço fixado pelo órgão não há piso."""
    if isinstance(prec.get("julgamento_por_preco"), bool):
        return prec["julgamento_por_preco"]
    cab = _cabecalho(edital)
    return not ("credenciamento" in str(cab.get("modalidade") or "").lower()
                or SEM_JULGAMENTO.search(str(cab.get("criterio") or "")))


def servico_de_engenharia(prec, edital=None):
    """True (obra ou serviço de engenharia), False (bens e serviços em geral) ou None quando não dá para saber."""
    if isinstance(prec.get("servico_engenharia"), bool):
        return prec["servico_engenharia"]
    cab = _cabecalho(edital)
    if cab.get("tipo_objeto") == "fornecimento":
        return False
    # Manutenção de bens móveis e imóveis é serviço comum de engenharia (Lei 14.133, art. 6º, XXI, a).
    if cab.get("tipo_objeto") == "manutencao" or ENGENHARIA.search(str(cab.get("objeto") or "")):
        return True
    return None


def disputa_parcial(prec, edital=None):
    """A empresa pode disputar só parte do objeto (por item, lote ou grupo, ou preço que cobre só parte)?"""
    if prec.get("escopo_parcial") is True:
        return True
    criterio = str(_cabecalho(edital).get("criterio") or "")
    return not ESCOPO_UNICO.search(criterio) and bool(ESCOPO_PARCIAL.search(criterio))


def base_do_piso(prec, edital=None):
    """(orçado, percentual, engenharia, mesmo_escopo), ou None sem julgamento por preço ou sem valor orçado.

    O orçado é o do escopo disputado (`valor_estimado_disputado`); sem ele, o total, que só é comparável
    quando a disputa não é de parte do objeto.
    """
    if not julga_preco(prec, edital):
        return None
    disputado = prec.get("valor_estimado_disputado")
    orcado = disputado if _positivo(disputado) else prec.get("valor_estimado")
    if not _positivo(orcado):
        return None
    engenharia = servico_de_engenharia(prec, edital)
    limite = LIMITE_GERAL_PCT if engenharia is False else LIMITE_ENGENHARIA_PCT
    return orcado, limite, engenharia, _positivo(disputado) or not disputa_parcial(prec, edital)


def avaliar_piso(prec, preco_global, edital=None):
    """Piso de exequibilidade: a regra única deste script e do `score.py` do analisador.

    Devolve (situação, texto). "nao": obra ou serviço de engenharia abaixo de 75% no mesmo escopo. "aviso":
    indício em bens e serviços em geral (abaixo de 50%, só confirmado em diligência), ou piso que não dá para
    afirmar (falta o orçado da parte disputada, ou o tipo do objeto). (None, None): nada a apontar.
    """
    base = base_do_piso(prec, edital)
    if base is None or not _positivo(preco_global):
        return None, None
    orcado, limite, engenharia, mesmo_escopo = base
    if preco_global >= orcado * limite / 100:
        return None, None
    abaixo = f"Preço abaixo de {limite:.0f}% do valor orçado"
    if not mesmo_escopo:
        return "aviso", f"{abaixo} total, mas a disputa é de parte do objeto: falta o orçado só da parte disputada"
    if engenharia:
        return "nao", f"{abaixo} (inexequível)"
    if engenharia is None:
        return "aviso", f"{abaixo}: se for obra ou serviço de engenharia, é inexequível"
    return "aviso", f"{abaixo}: indício de inexequibilidade, a confirmar em diligência"


def teto_do_preco(prec, edital=None):
    """Valor que o preço não pode passar, ou None com orçamento sigiloso ou sem orçado do escopo.

    É o orçado do escopo disputado (`valor_estimado_disputado`), ou o `valor_estimado` quando a disputa é do objeto
    inteiro. Na disputa de parte sem o orçado dela, vale o total do edital: preço acima do total passa de qualquer parte.
    """
    cab = _cabecalho(edital)
    if cab.get("valor_sigiloso") is True:
        return None
    teto = prec.get("valor_estimado_disputado")
    if not _positivo(teto):
        teto = cab.get("valor_estimado") if disputa_parcial(prec, edital) else prec.get("valor_estimado")
    return teto if _positivo(teto) else None


def avaliar_orcado(prec, preco_global, edital=None):
    """(situação, texto) do preço contra o valor orçado: acima dele é "nao"; abaixo, vale o piso (`avaliar_piso`)."""
    teto = teto_do_preco(prec, edital)
    if teto is not None and _positivo(preco_global) and preco_global > teto + FOLGA_TETO:
        return "nao", ACIMA_DO_ORCADO
    return avaliar_piso(prec, preco_global, edital)


def classificar(margem_pct, prec, preco_global, margem_minima, edital=None):
    """Retorna (exequivel, avisos). Inexequível nunca é escondido."""
    avisos = []
    nivel = "sim"
    if margem_pct < 0:
        nivel = "nao"
        avisos.append(f"Margem negativa ({pct(margem_pct)}): o preço não cobre custo e tributos.")
    elif margem_pct < margem_minima:
        nivel = "no_limite"
        avisos.append(f"Margem {pct(margem_pct)} abaixo da mínima de {pct(margem_minima)}.")
    situacao, texto = avaliar_orcado(prec, preco_global, edital)
    if situacao == "nao":
        nivel = "nao"
        consequencia = "a proposta seria desclassificada" if texto == ACIMA_DO_ORCADO else "exige demonstração de custos"
        avisos.append(f"{texto}: {consequencia}.")
    elif situacao == "aviso":
        avisos.append(f"{texto}.")
    return nivel, avisos


def rotular_exequivel(prec, margem_minima, edital=None):
    """Regrava o `exequivel` do principal e de cada cenário pela regra única (`classificar`). Altera `prec`.

    O rótulo nunca vale como foi escrito: sai da margem do próprio item e do preço contra o orçado (teto e piso).
    Sem margem, só o orçado reprova; senão o item fica sem rótulo. Preço acima do orçado também grava
    `exequivel_motivo`. Devolve as trocas como (nome, antes, depois).
    """
    trocas = []
    cenarios = prec.get("cenarios")
    for item in [prec, *(cenarios if isinstance(cenarios, list) else [])]:
        if not isinstance(item, dict):
            continue
        margem, preco_global = item.get("margem_pct"), item.get("preco_global")
        situacao, texto = avaliar_orcado(prec, preco_global, edital)
        if isinstance(margem, (int, float)) and not isinstance(margem, bool):
            certo = classificar(margem, prec, preco_global, margem_minima, edital)[0]
        else:
            certo = "nao" if situacao == "nao" else None
        motivo = MOTIVO_ACIMA_DO_ORCADO if texto == ACIMA_DO_ORCADO else None
        antes = item.get("exequivel")
        if antes == certo and item.get("exequivel_motivo") == motivo:
            continue
        for campo, valor in (("exequivel", certo), ("exequivel_motivo", motivo)):
            if valor is None:
                item.pop(campo, None)
            else:
                item[campo] = valor
        trocas.append(("principal" if item is prec else str(item.get("nome") or "cenário"), antes, certo))
    return trocas


def _numero_real(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _lucro_e_margem(preco, custo, tributos):
    return round(preco * (1 - tributos) - custo, 2), round(margem_do_preco(preco, custo, tributos), 2)


def recalcular_faixas(faixas, precos, anterior, custo, tributos, meses, teto_mensal):
    """`faixas_lance` no custo e no preço do pedido. O texto de cada faixa fica; o do alvo novo é trocado."""
    novas = []
    for faixa in faixas:
        preco = precos.get(faixa.get("tipo")) if isinstance(faixa, dict) else None
        if not _positivo(preco):
            continue
        lucro, margem = _lucro_e_margem(preco, custo, tributos)
        nova = {**faixa, "preco_mensal": round(preco, 2), "preco_global": round(preco * meses, 2),
                "lucro_mensal": lucro, "margem_pct": margem}
        nova.pop("desconto_teto_pct", None)
        if teto_mensal and preco * meses <= teto_mensal * meses + FOLGA_TETO:
            nova["desconto_teto_pct"] = round(max(0.0, (1 - preco / teto_mensal) * 100), 2)
        if faixa["tipo"] == "alvo" and abs(preco - anterior) >= 0.01:
            nova.pop("nota_curta", None)
            nova["explicacao"] = "Preço definido no pedido de precificação."
        novas.append(nova)
    return novas


def calcular(atual, pedido, agora=None, edital=None, margem_minima=None):
    """Devolve a precificação nova a partir da atual e do pedido. Não altera `atual`.

    `edital` é o `edital.json` da análise: dele saem o tipo do objeto e o critério de julgamento para o piso.
    `margem_minima` é a do painel (parâmetros do grupo); sem ela vale a reserva.
    """
    modo = validar_pedido(pedido)
    custo_atual = atual.get("custo_mensal")
    if isinstance(custo_atual, bool) or not isinstance(custo_atual, (int, float)) or custo_atual <= 0:
        raise PedidoInvalido("precificacao.json atual sem custo_mensal: não há base para aplicar o pedido")
    tributos_pct = atual.get("tributos_pct")
    if isinstance(tributos_pct, bool) or not isinstance(tributos_pct, (int, float)):
        raise PedidoInvalido("precificacao.json atual sem tributos_pct: não há base para aplicar o pedido")
    preco_atual = atual.get("preco_mensal")
    if isinstance(preco_atual, bool) or not isinstance(preco_atual, (int, float)) or preco_atual <= 0:
        raise PedidoInvalido("precificacao.json atual sem preco_mensal: não há base para aplicar o pedido")
    valor_estimado = atual.get("valor_estimado") if isinstance(atual.get("valor_estimado"), (int, float)) else None
    vig = atual.get("vigencia_precificacao") or {}
    meses = vig.get("meses_iniciais")
    if isinstance(meses, bool) or not isinstance(meses, (int, float)) or meses <= 0:
        pg = atual.get("preco_global")
        meses = round(pg / preco_atual) if isinstance(pg, (int, float)) and pg > 0 else None
    if not meses:
        raise PedidoInvalido("precificacao.json atual sem vigência em meses (vigencia_precificacao.meses_iniciais)")
    meses = int(meses)
    # vale a do grupo (painel; reserva se não vier), não a gravada na precificação anterior
    margem_minima = MARGEM_MINIMA_GRUPO if margem_minima is None else float(margem_minima)

    novo = copy.deepcopy(atual)
    mo = componente(atual, "mao_de_obra")
    pecas = componente(atual, "pecas")
    custo = float(custo_atual)
    tributos = float(tributos_pct)
    margem_alvo = None  # margem do pedido, quando ele a fixa
    misto = lance_misto(atual)
    verba_mes = custo_verba = ts_inicial = 0.0
    if misto:
        # Lance com a verba de peças: calcula na forma dos serviços (custo efetivo e tributos dos serviços).
        ts_inicial, tp, verba_mes, custo_verba = misto
        tributos = ts_inicial
        custo = float(custo_atual) - verba_mes * (ts_inicial - tp) / 100
    custo_base, tributos_base = custo, tributos

    if modo == "preco":
        preco = float(pedido["preco_mensal"])
        rotulo = f"preço mensal de {reais(preco)}"
    elif modo == "desconto":
        if not valor_estimado:
            raise PedidoInvalido("precificacao.json atual sem valor_estimado: o desconto não tem base")
        d = float(pedido["desconto_pct"])
        preco = valor_estimado * (1 - d / 100) / meses
        rotulo = f"desconto de {pct(d)} sobre o valor estimado"
    elif modo == "margem":
        margem_alvo = float(pedido["margem_pct"])
        preco = preco_pela_margem(custo, tributos / 100, margem_alvo / 100)
        rotulo = f"margem de {pct(margem_alvo)}"
    else:
        prem = pedido["premissas"]
        partes = []
        if prem.get("folha_pct") is not None:
            if mo is None:
                raise PedidoInvalido("precificacao.json atual sem componente mao_de_obra: folha_pct não tem base")
            f = float(prem["folha_pct"])
            custo += mo * f / 100
            novo_mo = mo * (1 + f / 100)
            partes.append(f"folha {f:+.1f}%".replace(".", ","))
        else:
            novo_mo = mo
        if prem.get("pecas_fator") is not None:
            if pecas is None and not misto:
                raise PedidoInvalido("precificacao.json atual sem componente pecas: pecas_fator não tem base")
            k = float(prem["pecas_fator"])
            custo += (pecas or 0.0) * (k - 1)
            novo_pecas = pecas * k if pecas is not None else None
            if misto:
                custo += custo_verba * (k - 1)  # a verba de peças também custa k vezes
            partes.append(f"peças ×{k:g}".replace(".", ","))
        else:
            novo_pecas = pecas
        if prem.get("tributos_pct") is not None:
            tributos = float(prem["tributos_pct"])
            if misto:
                custo -= verba_mes * (tributos - ts_inicial) / 100  # o custo efetivo acompanha a alíquota dos serviços
            partes.append(f"tributos {pct(tributos)}")
        margem_alvo = float(prem["margem_pct"]) if prem.get("margem_pct") is not None else float(atual.get("margem_pct") or 0)
        if prem.get("margem_pct") is not None:
            partes.append(f"margem {pct(margem_alvo)}")
        preco = preco_pela_margem(custo, tributos / 100, margem_alvo / 100)
        rotulo = "premissas (" + ", ".join(partes) + ")"
        for item in novo.get("componentes") or []:
            if item.get("componente") == "mao_de_obra" and novo_mo is not None:
                item["valor_mensal"] = round(novo_mo, 2)
            if item.get("componente") == "pecas" and novo_pecas is not None:
                item["valor_mensal"] = round(novo_pecas, 2)
        if prem.get("pecas_fator") is not None:
            # A tabela de peças do card acompanha o fator, para bater com o componente.
            for lista, campo in (("pecas_itens", "custo_unitario"), ("pecas_grupos", "valor_anual")):
                for peca in novo.get(lista) or []:
                    if isinstance(peca, dict) and isinstance(peca.get(campo), (int, float)):
                        peca[campo] = round(peca[campo] * k, 2)

    if preco <= 0:
        raise PedidoInvalido("o pedido resulta em preço zerado ou negativo")

    margem = margem_do_preco(preco, custo, tributos / 100)
    preco_global = preco * meses
    exequivel, avisos = classificar(margem, atual, preco_global, margem_minima, edital)

    # Preço-alvo anterior: mesmo preço de antes, avaliado com o custo e os tributos de agora.
    anterior = float(preco_atual)
    margem_anterior = margem_do_preco(anterior, custo, tributos / 100)
    exeq_anterior, _ = classificar(margem_anterior, atual, anterior * meses, margem_minima, edital)

    # Preço na margem mínima e no piso sobre o orçado (quando comparável), como referências fixas.
    piso = preco_pela_margem(custo, tributos / 100, margem_minima / 100)
    cenarios = [
        {"nome": f"Pedido: {rotulo}", "preco_mensal": round(preco, 2), "preco_global": round(preco_global, 2),
         "margem_pct": round(margem, 2), "exequivel": exequivel, "origem": "pedido"},
        {"nome": "Preço-alvo anterior", "preco_mensal": round(anterior, 2), "preco_global": round(anterior * meses, 2),
         "margem_pct": round(margem_anterior, 2), "exequivel": exeq_anterior, "origem": "anterior"},
        {"nome": f"Margem mínima ({pct(margem_minima)})", "preco_mensal": round(piso, 2), "preco_global": round(piso * meses, 2),
         "margem_pct": round(margem_minima, 2), "exequivel": classificar(margem_minima, atual, piso * meses, margem_minima, edital)[0]},
    ]
    base_piso = base_do_piso(atual, edital)
    if base_piso and base_piso[3]:
        orcado, limite_pct = base_piso[:2]
        limite_global = orcado * limite_pct / 100
        limite = limite_global / meses
        m_lim = margem_do_preco(limite, custo, tributos / 100)
        cenarios.append({"nome": f"Limite de {limite_pct:.0f}% do valor orçado", "preco_mensal": round(limite, 2),
                         "preco_global": round(limite_global, 2), "margem_pct": round(m_lim, 2),
                         "exequivel": classificar(m_lim, atual, limite_global, margem_minima, edital)[0]})

    # Cenários de risco da rodada anterior (conservador, crítico...): o custo deles sai da própria margem gravada
    # (custo = preço x (1 - tributos - margem)) e é avaliado de novo no preço do pedido. Os que têm o custo de hoje
    # (base, piso, teto) já estão cobertos pelos cenários fixos acima.
    vistos = set()
    for velho in atual.get("cenarios") or []:
        if not isinstance(velho, dict) or velho.get("origem") in ("pedido", "anterior"):
            continue
        pg, mg, nome = velho.get("preco_global"), velho.get("margem_pct"), str(velho.get("nome") or "").strip()
        if not nome or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (pg, mg)) or pg <= 0:
            continue
        custo_velho = pg / meses * (1 - tributos_base / 100 - mg / 100)
        if abs(custo_velho - custo_base) <= 0.01 * custo_base:
            continue
        custo_risco = custo_velho + (custo - custo_base)  # acompanha a mudança de custo do pedido
        base = nome.split(",")[0].strip()
        if (base, round(custo_risco / 100)) in vistos:
            continue
        vistos.add((base, round(custo_risco / 100)))
        m_risco = margem_do_preco(preco, custo_risco, tributos / 100)
        cenarios.append({"nome": f"{base}, no preço do pedido", "preco_mensal": round(preco, 2),
                         "preco_global": round(preco_global, 2), "margem_pct": round(m_risco, 2),
                         "exequivel": classificar(m_risco, atual, preco_global, margem_minima, edital)[0], "origem": "ia"})

    sens = []
    if mo is not None:
        base_mo = novo_mo if modo == "premissas" and novo_mo is not None else mo
        sens.append({"rotulo": "Mão de obra +10%", "margem_pct": round(margem_do_preco(preco, custo + base_mo * 0.10, tributos / 100), 2)})
    if pecas is not None and pecas > 0:
        base_p = novo_pecas if modo == "premissas" and novo_pecas is not None else pecas
        sens.append({"rotulo": "Peças +20%", "margem_pct": round(margem_do_preco(preco, custo + base_p * 0.20, tributos / 100), 2)})
    sens.append({"rotulo": "Tributos +1 p.p.", "margem_pct": round(margem_do_preco(preco, custo, (tributos + 1) / 100), 2)})
    sens.append({"rotulo": "Preço −5%", "margem_pct": round(margem_do_preco(preco * 0.95, custo, tributos / 100), 2)})
    sens.sort(key=lambda s: abs(s["margem_pct"] - margem), reverse=True)  # maior impacto primeiro

    # Faixas de lance da rodada anterior: preço, lucro e margem valem o pedido, não o que era.
    faixas = atual.get("faixas_lance")
    teto = teto_do_preco(atual, edital)
    teto_mensal = teto / meses if teto else next(
        (f["preco_mensal"] for f in faixas or [] if isinstance(f, dict) and f.get("tipo") == "teto"
         and _positivo(f.get("preco_mensal"))), None)
    if isinstance(faixas, list):
        precos = {"teto": teto_mensal, "alvo": preco, "piso_seguro": piso, "equilibrio": custo / (1 - tributos / 100)}
        novo["faixas_lance"] = recalcular_faixas(faixas, precos, anterior, custo, tributos / 100, meses, teto_mensal)
    custo_total, tributos_total = custo, tributos
    if misto:  # volta do cálculo dos serviços ao lance total
        custo_total = custo + verba_mes * (tributos - misto[1]) / 100
        tributos_total = (tributos * (preco - verba_mes) + misto[1] * verba_mes) / preco
    for item in novo.get("componentes") or []:
        if item.get("componente") == "tributos":
            item["valor_mensal"] = round(preco * tributos_total / 100, 2)
            if tributos != tributos_base:
                item["resumo"] = f"Tributos de {pct(tributos)} sobre o preço, conforme o pedido."
        elif item.get("componente") == "margem":
            item["valor_mensal"] = round(preco * (1 - tributos_total / 100) - custo_total, 2)
            if item.get("resumo"):
                item["resumo"] = f"O que sobra do preço pedido. O mínimo do grupo é {pct(margem_minima)}."

    # Saíram do card (15/12/2026): os testes de risco e a linha "Efeito na margem". A rodada nova não os regrava.
    novo.pop("testes_risco", None)
    linhas = (novo.get("vigencia_precificacao") or {}).get("linhas")
    if isinstance(linhas, list):
        novo["vigencia_precificacao"]["linhas"] = [
            x for x in linhas if not (isinstance(x, dict) and x.get("rotulo") == "Efeito na margem")
        ]

    if misto:
        k_pecas = float(pedido["premissas"]["pecas_fator"]) if modo == "premissas" and pedido["premissas"].get("pecas_fator") is not None else 1.0
        custo_verba_novo = custo_verba * k_pecas
        preco_srv, custo_srv = preco - verba_mes, custo_total - custo_verba_novo
        novo["servicos"].update({"preco_mensal": round(preco_srv, 2), "preco_global": round(preco_srv * meses, 2), "tributos_pct": round(tributos, 2),
                                 "custo_mensal": round(custo_srv, 2), "margem_pct": round(margem_do_preco(preco_srv, custo_srv, tributos / 100), 2)})
        novo["pecas_no_lance"]["custo_mensal"] = round(custo_verba_novo, 2)
    novo.update({
        "gerado_em": (agora or datetime.now()).strftime("%Y-%m-%dT%H:%M"),
        "custo_mensal": round(custo_total, 2),
        "preco_mensal": round(preco, 2),
        "preco_global": round(preco_global, 2),
        "margem_pct": round(margem, 2),
        "tributos_pct": round(tributos_total, 2),
        "margem_minima_pct": margem_minima,
        "exequivel": exequivel,
        "piso_sugerido": round(piso, 2),
        "cenarios": cenarios,
        "sensibilidade": sens,
        "pedido": copy.deepcopy(pedido),
        "preco_anterior": {"preco_mensal": round(anterior, 2), "preco_global": round(anterior * meses, 2),
                           "margem_pct": round(margem_anterior, 2)},
        "avisos_pedido": avisos,
    })
    if isinstance(atual.get("bdi_pct"), (int, float)) and not isinstance(atual.get("bdi_pct"), bool):
        novo["bdi_pct"] = round((preco / custo_total - 1) * 100, 2)
    frase = (f"Pedido: {rotulo}. Preço mensal {reais(preco)}, global {reais(preco_global)} em {meses} meses, "
             f"margem {pct(margem)}, exequibilidade: {exequivel.replace('_', ' ')}.")
    if avisos:
        frase += " " + " ".join(avisos)
    if pedido.get("recado"):
        frase += f" Recado considerado: {str(pedido['recado']).strip()}"
    if vig.get("recomendacao"):
        frase += " " + str(vig["recomendacao"]).strip()
    novo["resumo"] = frase
    return novo


def ajustar_itens(itens, total):
    """Leva os valores unitários ao novo total, na mesma proporção, sem passar do máximo de cada item."""
    livres = [i for i in itens if isinstance(i, list) and len(i) == 6 and i[3] and i[5]]
    fixo = 0.0
    while livres:
        fator = (total - fixo) / sum(i[3] * i[5] for i in livres)
        presos = [i for i in livres if i[4] is not None and i[5] * fator > i[4]]
        if not presos:
            for i in livres:
                i[5] = math.floor(i[5] * fator * 100 + 1e-6) / 100
            return
        for i in presos:
            i[5] = i[4]
            fixo += i[3] * i[4]
        livres = [i for i in livres if not any(i is p for p in presos)]


def ajustar_dados_planilha(dados, pedido, resultado):
    """Dados da planilha de composição (`dados.json` de preencher_planilha.py) ajustados ao pedido."""
    novo = copy.deepcopy(dados)
    prem = novo.setdefault("premissas", {})
    fonte = f"Pedido de precificação de {pedido.get('pedido_em') or 'data não informada'}"
    prem["preco_mensal"] = {"valor": resultado["preco_mensal"], "fonte": fonte}
    prem["margem_minima"] = {"valor": round(resultado["margem_minima_pct"] / 100, 6), "fonte": "Parâmetros do grupo (margem mínima)"}
    if pedido.get("modo") == "premissas":
        p = pedido["premissas"]
        if p.get("tributos_pct") is not None:
            prem["tributos"] = {"valor": round(float(p["tributos_pct"]) / 100, 6), "fonte": fonte}
        if p.get("folha_pct") is not None:
            k = 1 + float(p["folha_pct"]) / 100
            for linha in novo.get("mao_de_obra") or []:
                if isinstance(linha, list):
                    for i in (2, 4):  # salário/honorário e benefícios
                        if len(linha) > i and isinstance(linha[i], (int, float)):
                            linha[i] = round(linha[i] * k, 2)
        if p.get("pecas_fator") is not None:
            k = float(p["pecas_fator"])
            for linha in novo.get("pecas") or []:
                if isinstance(linha, list) and len(linha) > 2 and isinstance(linha[2], (int, float)):
                    linha[2] = round(linha[2] * k, 2)
            grupo = (novo.get("operacao") or {}).get("pecas")
            if isinstance(grupo, dict) and isinstance(grupo.get("mensal"), (int, float)):
                grupo["mensal"] = round(grupo["mensal"] * k, 2)
    meses = prem.get("vigencia_meses")
    meses = meses.get("valor") if isinstance(meses, dict) else meses
    if novo.get("itens_edital") and meses:
        ajustar_itens(novo["itens_edital"], resultado["preco_mensal"] * meses)
    return novo


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("precificacao")
    ap.add_argument("pedido")
    ap.add_argument("saida")
    ap.add_argument("--dados", help="dados.json da planilha de composição, para ajustar ao pedido")
    ap.add_argument("--dados-saida", help="onde gravar o dados.json ajustado")
    ap.add_argument("--instrucoes", help="instrucoes_ia.json (ou o JSON da ferramenta regras_grupo) com os parâmetros do grupo; "
                    "sem ele, lê fontes/instrucoes_ia.json da pasta do agente e, sem esse, usa a reserva")
    args = ap.parse_args(argv)
    try:
        atual = json.loads(Path(args.precificacao).read_text(encoding="utf-8"))
        pedido = json.loads(Path(args.pedido).read_text(encoding="utf-8"))
        vizinho = Path(args.precificacao).with_name("edital.json")
        edital = json.loads(vizinho.read_text(encoding="utf-8")) if vizinho.is_file() else None
        pasta_agente = Path(args.precificacao).resolve().parent.parent
        margem = regras_grupo.margem_minima(args.instrucoes or pasta_agente)
        resultado = calcular(atual, pedido, edital=edital, margem_minima=margem)
        if args.dados:
            if not args.dados_saida:
                raise PedidoInvalido("--dados exige --dados-saida")
            dados = json.loads(Path(args.dados).read_text(encoding="utf-8"))
            Path(args.dados_saida).write_text(
                json.dumps(ajustar_dados_planilha(dados, pedido, resultado), ensure_ascii=False, indent=1), encoding="utf-8")
    except (PedidoInvalido, OSError, json.JSONDecodeError) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    Path(args.saida).write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: resultado[k] for k in ("preco_mensal", "preco_global", "margem_pct", "exequivel")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
