#!/usr/bin/env python3
"""Lista os arquivos de uma pasta pública do Google Drive, com o link de download de cada um.

A página comum da pasta mostra só os nomes; a versão incorporada traz o identificador de cada arquivo.

Uso: python3 listar_pasta_drive.py <link da pasta> [palavra ...]
Com palavras, mostra só os arquivos cujo nome ou subpasta contém alguma delas. Sai 0 com arquivos, 1 sem nenhum e 2 quando
a pasta não abre. Cada linha: caminho do arquivo, tabulação, link para `baixar_documento` ou download direto.
"""
from __future__ import annotations

import html
import re
import sys
import unicodedata
import urllib.error
import urllib.request

PASTA = "https://drive.google.com/embeddedfolderview?id={}"
ARQUIVO = "https://drive.usercontent.google.com/download?id={}&export=download&confirm=t"
MAX_PASTAS = 60
_ID = re.compile(r"(?:/folders/|[?&]id=)([\w-]{10,})")
_ENTRADA = re.compile(
    r'href="https://(?:drive|docs)\.google\.com/([^"]+)"[^>]*>.*?class="flip-entry-title"[^>]*>([^<]+)<', re.DOTALL)
# Documento nativo do Google não tem arquivo para baixar: exporta no formato do Office.
_NATIVO = {"document": "docx", "spreadsheets": "xlsx", "presentation": "pptx"}


def sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def ler_pagina(identificador: str) -> str:
    with urllib.request.urlopen(PASTA.format(identificador), timeout=30) as resposta:  # noqa: S310 - endereço fixo do Drive
        return resposta.read().decode("utf-8", "replace")


def entradas(pagina: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """`(arquivos, subpastas)`: nome e link de download; nome e identificador."""
    arquivos, pastas = [], []
    for caminho, nome in _ENTRADA.findall(pagina):
        nome = " ".join(html.unescape(nome).split())
        if pasta := re.match(r"drive/folders/([\w-]+)", caminho):
            pastas.append((nome, pasta.group(1)))
        elif arquivo := re.match(r"file/d/([\w-]+)", caminho):
            arquivos.append((nome, ARQUIVO.format(arquivo.group(1))))
        elif (nativo := re.match(r"(\w+)/d/([\w-]+)", caminho)) and nativo.group(1) in _NATIVO:
            tipo, identificador = nativo.groups()
            formato = _NATIVO[tipo]
            arquivos.append((f"{nome}.{formato}", f"https://docs.google.com/{tipo}/d/{identificador}/export?format={formato}"))
    return arquivos, pastas


def listar(identificador: str, abrir=ler_pagina) -> tuple[list[tuple[str, str]], list[str]]:
    """`(arquivos, subpastas que não abriram)`. A pasta de entrada que não abre levanta o erro."""
    saida, falhas, fila, vistas = [], [], [("", identificador)], set()
    while fila and len(vistas) < MAX_PASTAS:
        prefixo, atual = fila.pop(0)
        if atual in vistas:
            continue
        vistas.add(atual)
        try:
            arquivos, pastas = entradas(abrir(atual))
        except (OSError, urllib.error.URLError):
            if not prefixo:
                raise
            falhas.append(prefixo)
            continue
        saida += [(prefixo + nome, link) for nome, link in arquivos]
        fila += [(f"{prefixo}{nome}/", filho) for nome, filho in pastas]
    return saida, falhas + [prefixo for prefixo, atual in fila if atual not in vistas]


def main(argv: list[str]) -> int:
    achado = _ID.search(argv[0]) if argv else None
    if not achado:
        print(__doc__)
        return 2
    try:
        arquivos, falhas = listar(achado.group(1))
    except (OSError, urllib.error.URLError) as erro:
        print(f"A pasta não abriu ({erro}). Pode ser privada.", file=sys.stderr)
        return 2
    palavras = [sem_acento(p) for p in argv[1:]]
    escolhidos = [(n, link) for n, link in arquivos if not palavras or any(p in sem_acento(n) for p in palavras)]
    for nome, link in escolhidos:
        print(f"{nome}\t{link}")
    print(f"{len(escolhidos)} de {len(arquivos)} arquivos", file=sys.stderr)
    if falhas:
        print("Subpastas não lidas: " + "; ".join(falhas), file=sys.stderr)
    return 0 if escolhidos else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
