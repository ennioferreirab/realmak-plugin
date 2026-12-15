#!/usr/bin/env python3
"""Confere por texto as provas lidas pelos subagentes contra o PDF original (passo de conferência do principal).

Uso (precisa de pypdf; no venv da rodada: pip install pypdf):
  python3 -I conferir_provas.py PASTA/fontes/<cnpj>/provas.json

Para cada prova lida por texto, procura o `trecho_servico` e o trecho do porte na página indicada (ou numa vizinha)
do `arquivo`. Resultado por prova: OK, NAO_BATEU (o trecho não está nesse arquivo/página: pode ser arquivo trocado
ou trecho inventado; abra o documento) ou A_CONFERIR_NA_IMAGEM (prova lida por imagem: só uma pessoa ou o principal
vendo a imagem confere). Sai com código 1 se algum NAO_BATEU. `arquivo` e `pagina` precisam ser do documento onde o
trecho está (termo de referência é outro arquivo que o contrato).
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata


def normalizar(s: str) -> str:
    sem = "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")
    return re.sub(r"\W+", "", sem.lower())


def confere(trecho: str, paginas: list[str], pagina: int | None, vizinhas: int = 1) -> bool:
    """O trecho (primeiros 60 caracteres normalizados) aparece na página 1-indexada, ou em até `vizinhas` de distância."""
    chave = normalizar(trecho)[:60]
    if not chave or not pagina:
        return False
    for p in range(max(pagina - vizinhas, 1), min(pagina + vizinhas, len(paginas)) + 1):
        if chave in normalizar(paginas[p - 1]):
            return True
    return False


def paginas_do_pdf(caminho: str) -> list[str]:
    from pypdf import PdfReader  # só aqui, para o resto funcionar sem a biblioteca

    return [(p.extract_text() or "") for p in PdfReader(caminho).pages]


def conferir(arq_provas: str) -> list[dict]:
    base = os.path.dirname(os.path.abspath(arq_provas))
    with open(arq_provas, encoding="utf-8") as f:
        provas = json.load(f)["provas"]
    cache: dict[str, list[str]] = {}
    saida = []
    for i, p in enumerate(provas):
        arq = p.get("arquivo") or ""
        arq = arq if os.path.isabs(arq) else os.path.join(base, arq)
        pagina = p.get("pagina_trecho_servico") or p.get("pagina_servico") or (p.get("fonte") or {}).get("pagina")
        item = {"prova": i, "servico": p.get("servico"), "arquivo": p.get("arquivo"), "pagina": pagina}
        if p.get("lido_por") == "imagem":
            item["resultado"] = "A_CONFERIR_NA_IMAGEM"
        elif not os.path.exists(arq):
            item["resultado"] = "NAO_BATEU"
            item["motivo"] = "arquivo não existe"
        else:
            paginas = cache.setdefault(arq, paginas_do_pdf(arq))
            testes = [("servico", p.get("trecho_servico"), pagina)]
            porte = p.get("porte") or {}
            if porte.get("trecho") and porte.get("documento") in (None, p.get("arquivo")):
                testes.append(("porte", porte["trecho"], porte.get("pagina")))
            falhas = [nome for nome, tr, pg in testes if tr and not confere(tr, paginas, pg)]
            item["resultado"] = "NAO_BATEU" if falhas else "OK"
            if falhas:
                item["motivo"] = "trecho não encontrado: " + ", ".join(falhas)
        saida.append(item)
    return saida


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__)
        return 2
    res = conferir(argv[0])
    for r in res:
        print(json.dumps(r, ensure_ascii=False))
    contagem = {k: sum(1 for r in res if r["resultado"] == k) for k in ("OK", "NAO_BATEU", "A_CONFERIR_NA_IMAGEM")}
    print(json.dumps(contagem))
    return 1 if contagem["NAO_BATEU"] else 0


if __name__ == "__main__":
    sys.exit(main())
