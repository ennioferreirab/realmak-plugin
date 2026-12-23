#!/usr/bin/env python3
"""Dado essencial (references/dado-essencial.md): diz se falta e, se faltar, grava a precificação sem preço.

Uso:
  python3 dado_essencial.py <pasta analise>                       # sai 0 completo, 3 quando falta
  python3 dado_essencial.py <pasta analise> --sem-preco <empresa> # falta: grava precificacao.json sem números
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

CAMPOS = ("dado", "fonte", "impede", "pedir", "procurado")
TEXTO_MAX = 160
# Análise gerada a partir daqui precisa responder ao campo; as antigas continuam lidas como antes.
DESDE = "2026-12-23T01"
SAIU = 3
NAO_E_PRECO = ("termo-de-referencia.xlsx", "analise-fornecimento.xlsx")

# "47% do orçado", "70% a 95% do referencial", "50% do custo direto do orçamento", "pelo orçado de cada serviço".
# 100% ou mais do máximo é a regra da peça sem anúncio, não palpite; tributo e margem não são conferidos aqui.
_PCT = re.compile(
    r"(\d{1,3}(?:[.,]\d+)?)\s*%\s+(?:d[oae]s?\s+)?(?:(?:valor|pre[çc]o|total|custo|direto|do|da|sem|com|BDI)\s+){0,4}"
    r"(?:or[çc]ad[oa]|or[çc]amento|estimado|referencial|teto|m[áa]ximo)\b", re.IGNORECASE)
_PCT_SEM_BDI = re.compile(r"\d{1,3}(?:[.,]\d+)?\s*%\s+do\s+(?:pre[çc]o\s+sem\s+BDI|custo\s+direto\s+d[oe])", re.IGNORECASE)
# "Materiais a 80% da tabela" e "mão de obra a 40% do valor da OS"; "oferta de R$ 82 (82% da tabela)" é comparação e passa.
_DA_TABELA = re.compile(r"\ba\s+\d{1,2}(?:[.,]\d+)?\s*%\s+(?:da\s+tabela|do\s+valor\s+da\s+(?:OS|ordem))\b", re.IGNORECASE)
_CUSTO_SUPOSTO = re.compile(
    r"\b(?:custo(?:\s+real)?|materiais|pe[çc]as|m[ãa]o\s+de\s+obra)\s+a\s+\d{1,2}(?:[.,]\d+)?\s*%\s+d[oa]\s+"
    r"(?:or[çc]ad[oa]|or[çc]amento|estimado|referencial|teto|m[áa]ximo|tabela)\b", re.IGNORECASE)
# "Cenário-base de 20% do valor da capital": volume escolhido pela análise.
_FRACAO = re.compile(r"\b\d{1,2}(?:[.,]\d+)?\s*%\s+d[oa]\s+(?:valor|or[çc]ad[oa]|or[çc]amento|estimad[oa]|demanda|total)\b", re.IGNORECASE)
_TERMO = re.compile(r"^\s*(?:edital completo|termo de refer[êe]ncia|projeto b[áa]sico)\b(?!.*\b(?:anterior|superad|p[áa]ginas?\b))", re.IGNORECASE)
_PELO_ORCADO = re.compile(r"\b(?:estimad[oa]s?|calculad[oa]s?|custo)\s+(?:pelo|sobre o)\s+(?:valor\s+)?or[çc]ado", re.IGNORECASE)


def _texto(valor: object) -> bool:
    return isinstance(valor, str) and bool(valor.strip())


def _faltas(dados: object) -> list[dict]:
    campo = dados.get("dados_essenciais") if isinstance(dados, dict) else None
    if not isinstance(campo, dict) or campo.get("completo") is not False:
        return []
    itens = [x for x in campo.get("faltam") or [] if isinstance(x, dict) and (_texto(x.get("dado")) or _texto(x.get("documento")))]
    return itens or [{"documento": None, "dado": "quantidade do que será atendido"}]


def faltas(edital: object, tecnica: object = None) -> list[dict]:
    """O que falta segundo o edital e a técnica, sem repetir."""
    saida, vistos = [], set()
    for item in _faltas(edital) + _faltas(tecnica):
        chave = (str(item.get("documento") or "").strip().lower(), str(item.get("dado") or "").strip().lower())
        if chave not in vistos:
            vistos.add(chave)
            saida.append(item)
    return saida


def titulo(itens: list[dict]) -> str:
    """"falta o Estudo Técnico Preliminar" ou "falta quantidade de aparelhos" (o primeiro da lista)."""
    primeiro = itens[0]
    nome = str(primeiro.get("documento") or primeiro.get("dado") or "").strip()
    return "falta " + (nome if primeiro.get("documento") else nome[:1].lower() + nome[1:])


def custo_por_porcentagem(prec: object) -> list[str]:
    """Trechos em que o custo foi tirado do valor orçado."""
    if not isinstance(prec, dict):
        return []
    textos = [f"{c.get('fonte') or ''} {c.get('resumo') or ''}" for c in prec.get("componentes") or []
              if isinstance(c, dict) and c.get("componente") in ("mao_de_obra", "operacao", "pecas")]
    textos += [str(g.get("situacao") or "") for g in prec.get("pecas_grupos") or [] if isinstance(g, dict)]
    achados = []
    for texto in textos:
        pct = next((m.group(0) for m in _PCT.finditer(texto) if float(m.group(1).replace(",", ".")) < 100), None)
        outro = _PCT_SEM_BDI.search(texto) or _DA_TABELA.search(texto) or _PELO_ORCADO.search(texto)
        if pct or outro:
            achados.append(pct or outro.group(0))
    nomes = [str(x.get(campo) or "") for lista, campo in (("cenarios", "nome"), ("sensibilidade", "rotulo"))
             for x in prec.get(lista) or [] if isinstance(x, dict)]
    return achados + [m.group(0) for m in map(_CUSTO_SUPOSTO.search, nomes) if m]


def demanda_suposta(tec: object) -> list[str]:
    """Trechos em que a equipe saiu de uma fração da demanda escolhida pela análise."""
    if not isinstance(tec, dict):
        return []
    textos = [str(x.get("fonte") or "") for x in tec.get("equipe") or [] if isinstance(x, dict)]
    return list(dict.fromkeys(m.group(0) for m in map(_FRACAO.search, textos) if m))


def _termo_nao_lido(dados: dict) -> str | None:
    for item in dados.get("nao_lido") or []:
        if isinstance(item, dict) and not item.get("paginas") and _TERMO.search(str(item.get("arquivo") or "")):
            return item["arquivo"]
    return None


def validar(dados: object, obrigatorio: bool) -> list[str]:
    campo = dados.get("dados_essenciais") if isinstance(dados, dict) else None
    if campo is None:
        return ["dados_essenciais obrigatório: diga se o conjunto lido informa o que será atendido e quanto"] if obrigatorio else []
    if not isinstance(campo, dict) or not isinstance(campo.get("completo"), bool) or not isinstance(campo.get("faltam"), list):
        return ["dados_essenciais deve ter completo (true ou false) e faltam (lista)"]
    if campo["completo"]:
        if campo["faltam"]:
            return ["dados_essenciais: completo true não combina com itens em faltam"]
        nao_lido = _termo_nao_lido(dados)
        if nao_lido:
            return [f"dados_essenciais: completo true não combina com documento não lido ({nao_lido[:80]})"]
        return [] if _texto(campo.get("base")) else ["dados_essenciais: completo true pede base (documento, página e a quantidade encontrada)"]
    if not campo["faltam"]:
        return ["dados_essenciais: completo false pede ao menos um item em faltam"]
    erros = []
    for i, item in enumerate(campo["faltam"]):
        nome = f"dados_essenciais.faltam[{i}]"
        if not isinstance(item, dict):
            erros.append(f"{nome} deve ser objeto")
            continue
        if item.get("documento") is not None and not _texto(item.get("documento")):
            erros.append(f"{nome}.documento: nome do documento ou null")
        for chave in CAMPOS:
            if not _texto(item.get(chave)):
                erros.append(f"{nome}.{chave} obrigatório")
        erros += [f"{nome}.{k}: até {TEXTO_MAX} caracteres" for k, v in item.items() if isinstance(v, str) and len(v) > TEXTO_MAX]
    return erros


def sem_preco(empresa: str | None, itens: list[dict]) -> dict:
    return {
        "versao": 1, "gerado_em": datetime.now().strftime("%Y-%m-%dT%H:%M"), "empresa_precificada": empresa,
        "sem_preco": True, "resumo": f"Sem preço: {titulo(itens)}.", "preco_mensal": None, "preco_global": None,
        "custo_mensal": None, "margem_pct": None, "exequivel": None, "componentes": [], "cenarios": [], "condicoes": [], "arquivos": [],
    }


def gravar_sem_preco(analise: Path, empresa: str | None, itens: list[dict]) -> None:
    """Grava a precificação sem números e tira da vista planilha de preço de rodada anterior."""
    arquivo = analise / "precificacao.json"
    temporario = arquivo.with_name(f".precificacao.{os.getpid()}.tmp")
    temporario.write_text(json.dumps(sem_preco(empresa, itens), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporario, arquivo)
    for velha in [p for p in analise.glob("*.xlsx") if p.name not in NAO_E_PRECO]:
        (analise / "anterior").mkdir(exist_ok=True)
        os.replace(velha, analise / "anterior" / velha.name)


def ler(caminho: Path) -> dict | None:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) else None


def main(argv: list[str]) -> int:
    if not argv or (len(argv) > 1 and (argv[1] != "--sem-preco" or len(argv) != 3)):
        print(__doc__)
        return 2
    analise = Path(argv[0])
    itens = faltas(ler(analise / "edital.json"), ler(analise / "tecnica.json"))
    if itens and len(argv) == 3:
        gravar_sem_preco(analise, argv[2], itens)
    print(json.dumps({"completo": not itens, "faltam": itens}, ensure_ascii=False))
    return SAIU if itens else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
