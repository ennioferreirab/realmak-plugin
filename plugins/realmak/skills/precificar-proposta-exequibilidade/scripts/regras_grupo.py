#!/usr/bin/env python3
"""Regras do grupo vindas do painel do CRM (contrato C4), com valor de reserva.

Só biblioteca padrão. Ordem de leitura (a mesma das skills):
  1. `fontes/instrucoes_ia.json` da pasta do agente (dentro da plataforma), `versao` 2 com `parametros`;
  2. a ferramenta MCP `regras_grupo` (fora da plataforma; as skills a chamam e passam o JSON em --arquivo);
  3. a reserva, `assets/parametros-grupo.json` (igual à carga inicial do painel).
Arquivo `versao` 1, sem `parametros`, ilegível ou com valor inválido: vale a reserva daquele parâmetro.

Parâmetros de negócio (`parametros.parametros_negocio`, contrato `versao` 2 e 3): lista de {chave, rotulo, valor, unidade,
tipo_servico} com chave estável. `resolver()` escolhe o valor de cada chave nesta ordem, e diz a origem de cada uma:
  edital > ajuste no card > tipo de serviço > grupo (tipo_servico vazio ou "grupo") > reserva (com aviso).
Os números de versão (`versoes: {instrucoes, parametros}` na `versao` 3; também lê `instrucoes_versao` e `parametros_versao`) vêm em `versoes()`.
Margem mínima, tributos e pesos: o painel vale; a reserva só entra no que o painel não traz.

Uso:  python3 regras_grupo.py <pasta do agente | instrucoes_ia.json>   imprime o que vale e de onde vem.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

RESERVA_ARQUIVO = Path(__file__).resolve().parents[1] / "assets/parametros-grupo.json"
CHAVES_PESOS = ("triagem", "lote", "margem")


ORIGENS = ("edital", "card", "tipo_servico", "grupo", "reserva")  # da que mais vale para a que menos vale
TIPO_PADRAO = "ar_condicionado_pequeno_medio"
SIM_NAO = {"sim": "sim", "nao": "nao", "não": "nao", "true": "sim", "false": "nao"}


def reserva() -> dict:
    """Valores de reserva (igual à carga inicial do painel)."""
    return json.loads(RESERVA_ARQUIVO.read_text(encoding="utf-8"))


def _numero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _valido(chave: str, v) -> bool:
    if chave in ("margem_minima_pct", "tributos_padrao_pct"):
        return _numero(v) and 0 <= v < 100
    if chave in ("valor_minimo_disputa", "janela_precos_anos"):
        return _numero(v) and v > 0
    if chave == "pesos_nota":
        return (isinstance(v, dict) and all(_numero(v.get(k)) and v[k] >= 0 for k in CHAVES_PESOS)
                and abs(sum(v[k] for k in CHAVES_PESOS) - 100) < 1e-9)
    if chave == "empresas_disputam":
        return isinstance(v, list) and bool(v) and all(isinstance(x, str) and x for x in v)
    if chave in ("precos_referencia", "produtividade"):
        return isinstance(v, list) and all(isinstance(x, dict) and _numero(x.get("valor")) for x in v)
    return False


CHAVE_NEGOCIO = re.compile(r"^[a-z0-9_.]+$")  # minúsculas, números, "_" e "."


def _texto_curto(v):
    return isinstance(v, str) and 0 < len(v.strip()) <= 40


def _item_negocio(item) -> dict | None:
    """Item `{chave, valor, ...}` válido do `parametros.parametros_negocio`; None quando a chave ou o valor não servem."""
    if not isinstance(item, dict) or not isinstance(item.get("chave"), str) or not CHAVE_NEGOCIO.match(item["chave"].strip()):
        return None
    valor = item.get("valor")
    if isinstance(valor, str) and valor.strip().lower() in SIM_NAO:
        valor = SIM_NAO[valor.strip().lower()]
    elif _texto_curto(valor):
        valor = valor.strip()
    elif not (_numero(valor) and valor >= 0):
        return None
    tipo = item.get("tipo_servico")
    tipo = tipo.strip() if isinstance(tipo, str) and tipo.strip() else "grupo"
    return {"chave": item["chave"].strip(), "valor": valor, "tipo_servico": tipo,
            "rotulo": item.get("rotulo") or item["chave"].strip(), "unidade": item.get("unidade") or ""}


def _negocio_valido(lista) -> list[dict]:
    itens = [_item_negocio(i) for i in lista] if isinstance(lista, list) else []
    return [i for i in itens if i]


def caminho_instrucoes(pasta_agente) -> Path | None:
    """Aceita a pasta do agente (com fontes/) ou o próprio instrucoes_ia.json."""
    if pasta_agente is None:
        return None
    p = Path(pasta_agente)
    return p if p.suffix == ".json" else p / "fontes" / "instrucoes_ia.json"


def ler_painel(pasta_agente) -> dict:
    """O que o painel entregou e é válido: {chave: valor}. Vazio sem arquivo, `versao` 1 ou arquivo ilegível."""
    arquivo = caminho_instrucoes(pasta_agente)
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo else None
    except (OSError, ValueError):
        return {}
    if not isinstance(dados, dict):
        return {}
    parametros = dados.get("parametros") if isinstance(dados.get("versao"), int) and dados["versao"] >= 2 else None
    if not isinstance(parametros, dict):
        return {}
    painel = {k: v for k, v in parametros.items() if _valido(k, v)}
    if _valido("empresas_disputam", dados.get("empresas_disputam")):
        painel["empresas_disputam"] = dados["empresas_disputam"]
    return painel


def _arquivo(pasta_agente) -> dict:
    arquivo = caminho_instrucoes(pasta_agente)
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo else None
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) and isinstance(dados.get("versao"), int) and dados["versao"] >= 2 else {}


def ler_negocio(pasta_agente) -> list[dict]:
    """Os `parametros.parametros_negocio` válidos do painel (contrato versao 2 ou 3). Vazio sem arquivo ou sem a lista."""
    parametros = _arquivo(pasta_agente).get("parametros")
    return _negocio_valido(parametros.get("parametros_negocio") if isinstance(parametros, dict) else None)


def _inteiro(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def versoes(pasta_agente) -> dict:
    """Números de versão das instruções e dos parâmetros que o painel gravou; None quando o arquivo não os traz."""
    dados = _arquivo(pasta_agente)
    agrupado = dados.get("versoes") if isinstance(dados.get("versoes"), dict) else {}
    return {
        "instrucoes": _inteiro(dados.get("instrucoes_versao", agrupado.get("instrucoes"))),
        "parametros": _inteiro(dados.get("parametros_versao", agrupado.get("parametros"))),
    }


def parametros(pasta_agente=None) -> dict:
    """Parâmetros que valem: painel quando válido, reserva no resto. `origem` diz de onde veio cada chave."""
    base = reserva()
    painel = ler_painel(pasta_agente)
    valores = {k: painel.get(k, base[k]) for k in base if k not in ("reserva_fonte", "parametros_negocio")}
    valores["origem"] = {k: ("painel" if k in painel else "reserva") for k in valores}
    return valores


def _bruto(valor):
    """Valor de edital ou de card: número, texto curto ("sim"/"nao") ou {"valor": ..., "fonte": ...}."""
    fonte = None
    if isinstance(valor, dict):
        fonte, valor = valor.get("fonte"), valor.get("valor")
    if isinstance(valor, str) and valor.strip().lower() in SIM_NAO:
        valor = SIM_NAO[valor.strip().lower()]
    elif _texto_curto(valor):
        valor = valor.strip()
    return (valor, fonte) if (_texto_curto(valor) or (_numero(valor) and valor >= 0)) else (None, None)


def resolver(tipo_servico=TIPO_PADRAO, pasta_agente=None, edital=None, card=None) -> dict:
    """Valor de cada chave de negócio, com a origem: edital > card > tipo de serviço > grupo > reserva.

    `edital` e `card` são {chave: valor | {"valor", "fonte"}}. Devolve {chave: {valor, unidade, rotulo, origem,
    fonte (só do edital), aviso (só da reserva)}}. Valor inválido de uma origem é ignorado e vale a seguinte."""
    painel = ler_negocio(pasta_agente)
    reservas = _negocio_valido(reserva().get("parametros_negocio"))
    chaves = {i["chave"] for i in painel + reservas}
    chaves |= {k for k in (edital or {}) if isinstance(k, str)} | {k for k in (card or {}) if isinstance(k, str)}

    def do_painel(chave, tipo):
        return next((i for i in painel if i["chave"] == chave and i["tipo_servico"] == tipo), None)

    saida = {}
    for chave in sorted(chaves):
        modelo = next((i for i in painel + reservas if i["chave"] == chave), None) or {}
        achado = None
        for origem, bruto in (("edital", (edital or {}).get(chave)), ("card", (card or {}).get(chave))):
            valor, fonte = _bruto(bruto)
            if valor is not None:
                achado = {"valor": valor, "origem": origem}
                if fonte:
                    achado["fonte"] = fonte
                break
        if achado is None:
            for origem, item in (("tipo_servico", do_painel(chave, tipo_servico)), ("grupo", do_painel(chave, "grupo"))):
                if item:
                    achado = {"valor": item["valor"], "origem": origem}
                    break
        if achado is None:
            item = next((i for i in reservas if i["chave"] == chave and i["tipo_servico"] in (tipo_servico, "grupo")), None)
            if item:
                achado = {"valor": item["valor"], "origem": "reserva",
                          "aviso": "Valor de reserva da skill: o painel do CRM não traz este parâmetro."}
        if achado:
            saida[chave] = {**achado, "unidade": modelo.get("unidade", ""), "rotulo": modelo.get("rotulo", chave)}
    return saida


def margem_minima(pasta_agente=None) -> float:
    return float(parametros(pasta_agente)["margem_minima_pct"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    saida = parametros(sys.argv[1])
    saida["parametros_negocio"] = resolver(TIPO_PADRAO, sys.argv[1])
    saida["versoes"] = versoes(sys.argv[1])
    print(json.dumps(saida, ensure_ascii=False, indent=1))
