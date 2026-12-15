#!/usr/bin/env python3
"""Regras do grupo vindas do painel do CRM (contrato C4), com valor de reserva.

Só biblioteca padrão. Ordem de leitura (a mesma das skills):
  1. `fontes/instrucoes_ia.json` da pasta do agente (dentro da plataforma), `versao` 2 com `parametros`;
  2. a ferramenta MCP `regras_grupo` (fora da plataforma; as skills a chamam e passam o JSON em --arquivo);
  3. a reserva, `assets/parametros-grupo.json` (igual à carga inicial do painel).
Arquivo `versao` 1, sem `parametros`, ilegível ou com valor inválido: vale a reserva daquele parâmetro.

Uso:  python3 regras_grupo.py <pasta do agente | instrucoes_ia.json>   imprime o que vale e de onde vem.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

RESERVA_ARQUIVO = Path(__file__).resolve().parents[1] / "assets/parametros-grupo.json"
CHAVES_PESOS = ("triagem", "lote", "margem")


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


def parametros(pasta_agente=None) -> dict:
    """Parâmetros que valem: painel quando válido, reserva no resto. `origem` diz de onde veio cada chave."""
    base = reserva()
    painel = ler_painel(pasta_agente)
    valores = {k: painel.get(k, base[k]) for k in base if k != "reserva_fonte"}
    valores["origem"] = {k: ("painel" if k in painel else "reserva") for k in valores}
    return valores


def margem_minima(pasta_agente=None) -> float:
    return float(parametros(pasta_agente)["margem_minima_pct"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(json.dumps(parametros(sys.argv[1]), ensure_ascii=False, indent=1))
