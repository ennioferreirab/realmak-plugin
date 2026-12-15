#!/usr/bin/env python3
"""CPF no texto da skill radar-competencias (só biblioteca padrão).

Microempreendedor individual vem no PNCP com o CPF do titular no fim do nome, só com números ("NOME SOBRENOME 12345678909"),
e pessoa física pode vir com o CPF no lugar do CNPJ. CPF nunca entra em arquivo de busca nem em relatório.
"""
from __future__ import annotations

import re

CPF_FORMATADO = re.compile(r"(?<![\d.])\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
ONZE_DIGITOS = re.compile(r"(?<![\d.\-/])\d{11}(?![\d\-/])")
CHAVES_DE_ENDERECO = {"url", "link", "href", "uri", "cnpj", "id", "numero_controle_pncp", "compra", "compra_de_origem"}


def cpf_valido(digitos: str) -> bool:
    d = re.sub(r"\D", "", digitos or "")
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for i in (9, 10):
        soma = sum(int(d[k]) * (i + 1 - k) for k in range(i))
        if int(d[i]) != (soma * 10 % 11) % 10:
            return False
    return True


def achar_cpf(texto: str) -> list[str]:
    """CPF no texto: formatado (000.000.000-00) ou 11 dígitos seguidos com dígito verificador de CPF.
    Não pega CNPJ (14 dígitos, com ou sem pontuação) nem número dentro de endereço."""
    achados = [m.group() for m in CPF_FORMATADO.finditer(texto or "")]
    achados += [m.group() for m in ONZE_DIGITOS.finditer(texto or "") if cpf_valido(m.group())]
    return achados


def varrer_cpf(obj, caminho: str = "") -> list[str]:
    """Caminhos de todo texto visível que tem CPF. Valores sob chaves de endereço e de identificação (url, cnpj...) são ignorados."""
    achados: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in CHAVES_DE_ENDERECO:
                continue
            achados += varrer_cpf(v, f"{caminho}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            achados += varrer_cpf(v, f"{caminho}/{i}")
    elif isinstance(obj, str) and achar_cpf(obj):
        achados.append(caminho)
    return achados


def limpar_nome(nome: str | None) -> str | None:
    """Tira do nome os 11 dígitos de CPF (no fim do nome do MEI, ou soltos com dígito verificador válido)."""
    if not nome:
        return nome
    n = re.sub(r"(?<![\d.\-/])\d{11}(?![\d\-/])", lambda m: "" if cpf_valido(m.group()) else m.group(), nome)
    n = re.sub(r"[\s,\-–]+$", "", n)  # sobra de separador
    return re.sub(r"\s+", " ", n).strip()


def eh_cpf(identificador: str | None) -> bool:
    """Identificador de fornecedor com 11 dígitos é pessoa física (CPF): não é empresa concorrente."""
    return len(re.sub(r"\D", "", identificador or "")) == 11
