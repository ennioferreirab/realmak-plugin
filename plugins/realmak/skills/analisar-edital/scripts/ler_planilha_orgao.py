"""Lê as fórmulas de uma planilha do órgão (xlsx) e aponta o que costuma esconder erro.

Uso: python3 ler_planilha_orgao.py <arquivo.xlsx> [--json]

O texto extraído de uma planilha só traz os valores. A fórmula mostra soma que não cobre todas as linhas, total
digitado à mão e item que é cópia de outro. Só leitura: o arquivo não é alterado.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SOMA_RE = re.compile(r"^=\s*SUM\(\s*([A-Z]+)(\d+)\s*:\s*([A-Z]+)(\d+)\s*\)\s*$", re.IGNORECASE)
COPIA_RE = re.compile(r"^=\s*\$?([A-Z]+)\$?(\d+)\s*$")
TEXTO_NUMERO_RE = re.compile(r"^\s*(?:R\$\s*)?\d{1,3}(?:\.\d{3})*,\d{2}\s*$|^\s*\d+(?:[.,]\d+)?\s*$")


def analisar(caminho: Path) -> dict:
    import openpyxl  # só nesta execução: o plugin não exige a biblioteca para as outras skills

    formulas = openpyxl.load_workbook(caminho, data_only=False)
    valores = openpyxl.load_workbook(caminho, data_only=True)
    achados: list[dict] = []
    total_formulas = 0
    for aba in formulas.worksheets:
        ws_v = valores[aba.title]
        ultima = aba.max_row
        for linha in aba.iter_rows():
            for c in linha:
                v = c.value
                if isinstance(v, str) and v.startswith("="):
                    total_formulas += 1
                    soma = SOMA_RE.match(v)
                    if soma and soma[1].upper() == soma[3].upper():
                        col, fim = soma[1].upper(), int(soma[4])
                        abaixo = [aba[f"{col}{r}"].value for r in range(fim + 1, c.row)]
                        if any(isinstance(x, (int, float)) for x in abaixo):
                            achados.append({"aba": aba.title, "celula": c.coordinate, "tipo": "soma_nao_cobre_linhas",
                                            "texto": f"{v} para na linha {fim}, mas há números abaixo, até a linha {c.row - 1}"})
                    copia = COPIA_RE.match(v)
                    if copia:
                        achados.append({"aba": aba.title, "celula": c.coordinate, "tipo": "item_copia_de_outro",
                                        "texto": f"{v}: o valor é cópia da célula {copia[1].upper()}{copia[2]}"})
                    if ws_v[c.coordinate].value is None:
                        achados.append({"aba": aba.title, "celula": c.coordinate, "tipo": "sem_valor_calculado",
                                        "texto": "fórmula sem resultado guardado: a planilha não foi calculada ao salvar"})
                elif isinstance(v, str) and TEXTO_NUMERO_RE.match(v) and c.row > 1:
                    achados.append({"aba": aba.title, "celula": c.coordinate, "tipo": "numero_como_texto",
                                    "texto": f"'{v.strip()}' está gravado como texto e não entra nas somas"})
        # total digitado à mão: linha rotulada "total" com número fixo
        for linha in aba.iter_rows(min_row=1, max_row=ultima):
            rotulo = next((x.value for x in linha if isinstance(x.value, str) and re.search(r"\btotal\b", x.value, re.IGNORECASE)), None)
            if rotulo:
                fixos = [x for x in linha if isinstance(x.value, (int, float)) and not isinstance(x.value, bool)]
                if fixos:
                    achados.append({"aba": aba.title, "celula": fixos[-1].coordinate, "tipo": "total_digitado",
                                    "texto": f"a linha '{str(rotulo).strip()}' tem número fixo, sem fórmula"})
    return {"arquivo": caminho.name, "abas": [w.title for w in formulas.worksheets], "formulas": total_formulas, "achados": achados}


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    resultado = analisar(Path(argv[0]))
    if "--json" in argv:
        print(json.dumps(resultado, ensure_ascii=False, indent=1))
    else:
        print(f"{resultado['arquivo']}: {resultado['formulas']} fórmulas em {len(resultado['abas'])} aba(s)")
        for a in resultado["achados"]:
            print(f"  - {a['aba']}!{a['celula']} ({a['tipo']}): {a['texto']}")
        if not resultado["achados"]:
            print("  nada suspeito nas fórmulas")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
