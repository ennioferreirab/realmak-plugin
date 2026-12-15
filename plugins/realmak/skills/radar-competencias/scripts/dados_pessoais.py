#!/usr/bin/env python3
"""CPF no texto da skill radar-competencias (só biblioteca padrão).

Microempreendedor individual vem no PNCP com o CPF do titular no nome, só com números ("NOME SOBRENOME 12345678909")
ou pontuado ("NOME SOBRENOME (CPF: 000.000.000-00)"), e pessoa física pode vir com o CPF no lugar do CNPJ. CPF nunca entra em arquivo de busca nem em relatório.
"""
from __future__ import annotations

import re

# pontuado (000.000.000-00, também com espaços): vale como CPF mesmo sem conferir o dígito verificador
CPF_FORMATADO = re.compile(r"(?<![\d.])\d{3}\.\s?\d{3}\.\s?\d{3}\s?-\s?\d{2}(?!\d)")
# 11 dígitos em qualquer outra escrita (seguidos, com espaços, barra ou traço); só é CPF se o dígito verificador conferir.
# Dígito ligado por ponto, traço ou barra a outro número é CNPJ, processo ou contrato; letra ("-MEI", "FULANO-") não é.
_CORPO = r"\d{3}[. ]?\d{3}[. ]?\d{3}\s?[-/. ]?\s?\d{2}(?!\d)(?![.\-/]\d)"
_SOLTO = rf"(?<!\d)(?<!\d[.\-/]){_CORPO}"
ENDERECO = r"(?:https?://|www\.)\S+"
CPF_SOLTO = re.compile(rf"(?P<endereco>{ENDERECO})|{_SOLTO}", re.IGNORECASE)  # número dentro de endereço não conta
# em nome de fornecedor não há número de processo: 11 dígitos saem sempre, válidos ou não, com o "-" que os prende ao sufixo
ONZE_NO_NOME = re.compile(r"(?<!\d)\d{11}(?!\d)(?:[-/](?=[A-Za-z]))?")
_ROTULO = r"\bCPF(?:\s*/\s*MF)?(?:\s+sob)?(?:\s+o)?(?:\s*n[º°o]?\.?)?\s*[:\-–]?\s*"
# o CPF com o rótulo sai inteiro, junto com o par de parênteses ou o separador que o prende ao nome
CPF_COM_ROTULO = re.compile(rf"\(\s*{_ROTULO}{_CORPO}\s*\)|(?:\s*[,;\-–])?\s*{_ROTULO}{_CORPO}", re.IGNORECASE)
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
    """CPF no texto: pontuado (000.000.000-00), ou 11 dígitos em outra escrita com dígito verificador de CPF.
    Não pega CNPJ (14 dígitos, com ou sem pontuação), número de processo ou de contrato nem número dentro de endereço."""
    achados = [m.group() for m in CPF_FORMATADO.finditer(texto or "")]
    resto = CPF_FORMATADO.sub(" ", texto or "")  # para não contar o mesmo CPF duas vezes
    achados += [m.group() for m in CPF_SOLTO.finditer(resto) if not m.group("endereco") and cpf_valido(m.group())]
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


def limpar_texto(texto: str | None) -> str | None:
    """Tira o CPF de um texto livre (objeto, motivo): pontuado, com ou sem "(CPF: ...)", ou em 11 dígitos.
    Texto sem CPF volta igual."""
    if not texto:
        return texto
    t = CPF_COM_ROTULO.sub("", texto)
    t = CPF_FORMATADO.sub("", t)
    t = CPF_SOLTO.sub(lambda m: "" if not m.group("endereco") and cpf_valido(m.group()) else m.group(), t)
    if t == texto:
        return texto
    t = re.sub(r"\(\s*\)", "", t)  # parênteses que ficaram vazios
    return re.sub(r"\s+", " ", t).strip()


def limpar_nome(nome: str | None) -> str | None:
    """Para nome de fornecedor: tira o CPF, qualquer sequência de 11 dígitos e a sobra de separador no fim."""
    if not nome:
        return nome
    n = limpar_texto(ONZE_NO_NOME.sub("", CPF_COM_ROTULO.sub("", nome)))
    n = re.sub(r"[\s,;/\-–]+$", "", n)
    return re.sub(r"\s+", " ", n).strip()


def eh_cpf(identificador: str | None) -> bool:
    """Identificador de fornecedor com 11 dígitos é pessoa física (CPF): não é empresa concorrente."""
    return len(re.sub(r"\D", "", identificador or "")) == 11
