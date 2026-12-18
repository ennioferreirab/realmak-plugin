#!/usr/bin/env python3
"""Regra de cautela da habilitação por ficha (determinística, sem modelo): linha com ação pendente nunca fica `atende`.

Ação pendente = consulta a fazer (Cadin, CEIS, CNEP, SICAF), visto do conselho a pedir, prazo a cumprir depois da sessão,
declaração condicionada (promete instalar ou abrir algo que só existe depois do contrato), decisão ou terceiro por vir.
A linha cai para `parcial` (ou `verificar` quando a consulta ainda não foi feita). Emitir certidão pela internet e assinar
declaração-modelo continuam `atende` com `acao` (contrato do card).

Usado por `montar_habilitacao.py` (ao montar) e por `conferir_cobertura.py` (conferência final do arquivo, mesmo que o modelo
tenha mexido nele à mão). Também roda como comando: `python3 cautela.py <habilitacao/<alias>.json>` lista as linhas fora da regra.
"""

from __future__ import annotations

import json
import re
import sys

# menor = mais restrito; "mais permissivo" é chegar mais perto de `atende`
ORDEM = {"nao_atende": 0, "verificar": 1, "parcial": 2, "atende": 3}

# `pendencia.tipo` dito pela pesquisa (comparacao.json) e o teto da situação
TETO_POR_TIPO = {
    "consultar": "verificar",   # a consulta ainda não foi feita: o resultado não é conhecido
    "visto": "parcial",         # visto no conselho a pedir
    "prazo": "parcial",         # prazo a cumprir depois da sessão
    "condicionada": "parcial",  # declaração que promete algo que só existe depois (escritório, base, equipe)
    "decidir": "parcial",       # decisão da direção antes de assinar
    "terceiro": "parcial",      # depende de documento ou ato de terceiro
}

_SANCOES = r"cadin|ceis|cnep|sicaf|tcu|san[cç][aãõo]|improbidade|inid[oô]ne"
_PADROES: list[tuple[str, re.Pattern]] = [
    ("consultar", re.compile(
        rf"(?=.*(?:{_SANCOES}))(?=.*(?:\bconsultar\b|\ba consultar\b|consulta (?:a fazer|pendente|ainda n[ãa]o feita)"
        rf"|falta consultar|n[ãa]o (?:foi )?consultad[oa]))", re.IGNORECASE | re.DOTALL)),
    ("visto", re.compile(
        r"(?=.*\bvisto\b)(?=.*(?:\bpedir\b|\bsolicitar\b|\bobter\b|providenciar|requerer|a pedir|a obter|pendente"
        r"|antes (?:de|do) (?:iniciar|in[ií]cio)|em \d+ dias|a emitir))", re.IGNORECASE | re.DOTALL)),
    ("prazo", re.compile(
        r"\b(?:em|no prazo de|at[ée]|dentro de)\s+\d+\s+(?:dias(?:\s+[úu]teis)?|meses)\s+(?:da|do|de|ap[óo]s|depois d[aeo]|contados d[aeo])\s+"
        r"(?:vig[eê]ncia|assinatura|contrato|in[ií]cio|ordem|convoca)", re.IGNORECASE)),
    ("condicionada", re.compile(
        r"\ba instalar\b|\binstalar[áa]\b|\bainda n[ãa]o (?:possui|tem|instalou|abriu)\b|\bpromete\b|\bprometid[ao]\b"
        r"|compromet\w+ (?:a )?(?:instalar|abrir|contratar|manter)|\bsem escrit[oó]rio\b"
        r"|\bs[óo]\b[^.;]{0,40}\b(?:depois|ap[óo]s)\b|\bdepende de (?:receber|o [óo]rg[ãa]o|o tribunal|terceiro|resposta)\b",
        re.IGNORECASE)),
]


def limitar(situacao: str, teto: str) -> str:
    """A mais restrita das duas (nunca solta uma linha)."""
    return situacao if ORDEM.get(situacao, 0) <= ORDEM.get(teto, 0) else teto


def detectar(*textos: object) -> list[dict]:
    """Pendências que o texto da linha entrega: [{tipo, teto, trecho}]."""
    corpo = " ".join(str(t) for t in textos if t)
    achados = []
    for tipo, padrao in _PADROES:
        achado = padrao.search(corpo)
        if achado:
            trecho = achado.group(0).strip()
            achados.append({"tipo": tipo, "teto": TETO_POR_TIPO[tipo],
                            "trecho": trecho[:80] if len(trecho) > 3 else corpo[:80]})
    return achados


def aplicar(situacao: str, pendencia: dict | None, *textos: object) -> tuple[str, list[dict]]:
    """Devolve (situação com a regra aplicada, motivos). `pendencia` é o campo estruturado da pesquisa."""
    motivos = []
    if isinstance(pendencia, dict) and pendencia.get("tipo") in TETO_POR_TIPO:
        tipo = pendencia["tipo"]
        motivos.append({"tipo": tipo, "teto": TETO_POR_TIPO[tipo], "trecho": str(pendencia.get("o_que") or tipo)[:80]})
    motivos += detectar(*textos)
    for m in motivos:
        situacao = limitar(situacao, m["teto"])
    return situacao, motivos


def linhas_fora_da_regra(parcial: dict) -> list[str]:
    """Para a conferência final: linha `atende` com pendência dita no próprio texto (valor, motivo, ação, prova curta)."""
    erros = []
    for emp in parcial.get("empresas") or [parcial]:
        for x in emp.get("exigencias") or []:
            if not isinstance(x, dict) or x.get("situacao") != "atende":
                continue
            acao = x.get("acao") if isinstance(x.get("acao"), dict) else {}
            achados = detectar(x.get("motivo"), x.get("prova_curta"), acao.get("o_que"))
            if achados:
                a = achados[0]
                erros.append(
                    f"cautela: {x.get('id')} ({str(x.get('rotulo'))[:50]}) está 'atende' com ação pendente ({a['tipo']}: "
                    f"\"{a['trecho']}\"); use situacao '{a['teto']}' ou menos e diga a pendência no motivo"
                )
    return erros


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8") as arquivo:
        erros = linhas_fora_da_regra(json.load(arquivo))
    for e in erros:
        print(e)
    print("cautela: OK" if not erros else f"cautela: {len(erros)} linha(s) fora da regra")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
