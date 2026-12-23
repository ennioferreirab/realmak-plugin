"""Avisos do grupo que não mudam a nota (references/avisos-do-grupo.md): serviço fora do DF e preço inexequível.

Lido por `validar_card.py` (edital, técnica e precificação) e pelo `score.py` do analisador, para a regra ter um lugar só.
"""
from __future__ import annotations

import re

# Análise gerada a partir daqui segue a regra; as antigas continuam válidas como estão.
DESDE = "2026-12-23T22"

UFS = frozenset(["AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"])

# Só menção direta a Brasília ou à falta de sede. "Equipe local" sozinho não serve: pode ser falta de gente ou de cotação.
_AQUI = r"(?:Bras[íi]lia\b(?! de Minas)|DF\b|Distrito Federal\b)"
_DISTANCIA = re.compile(
    rf"\b(?:longe|fora|sa[íi]da|saindo|sai|parte|partindo|dist[âa]ncia|distante|vindo|vinda|vem|viaja|viajando|viage[mn]s?)\b[^.;]{{0,25}}\b{_AQUI}|"
    rf"\b(?:km|quil[ôo]metros)\b[^.;]{{0,10}}\b(?:de|do|da|at[ée]) {_AQUI}|\bsem sede\b|\bsede (?:no DF|em Bras[íi]lia)\b", re.IGNORECASE)
_CAPACIDADE = re.compile(r"\bcarga\b|\bfalta", re.IGNORECASE)  # falta de gente ou de horas continua contando
_EQUIPE = re.compile(r"\b(?:equipe|dupla|t[ée]cnic|colaborador|m[ãa]o de obra)", re.IGNORECASE)

_INEXEQUIVEL = re.compile(
    r"\binexequ|\bdesconto (?:acima|maior|superior)\b[^.;]{0,15}\d|\babaixo de \d+\s*% do (?:valor )?(?:or[çc]ad|estimad)", re.IGNORECASE)
# Outro risco com palavras parecidas: preço acima do máximo, garantia adicional e preço baixo do próprio órgão.
_OUTRO_RISCO = re.compile(
    r"\b(?:pre[çc]os?|valor(?:es)?|unit[áa]rios?)\b[^.;]{0,30}\b(?:acima|passa[rm]?) d[oa]\b|\bgarantia\b|\b(?:planilha|or[çc]amento) do [óo]rg[ãa]o\b",
    re.IGNORECASE)
_HABILITACAO = re.compile(r"\boficina|\bescrit[óo]rio|\bfilial|\bsede\b|\bregistro\b|\bhabilita|\batestad", re.IGNORECASE)
_SEM_ESTRADA = re.compile(r"\bavi[ãa]o|\baeronave|\ba[ée]re[oa]|\bbarco|\bembarca|\blancha|\bbalsa|\bfluvial|\bestrada\b", re.IGNORECASE)


def _texto(valor: object) -> str:
    return valor if isinstance(valor, str) else ""


def _lista(dados: object, campo: str) -> list:
    valor = dados.get(campo) if isinstance(dados, dict) else None
    return valor if isinstance(valor, list) else []


def servico_fora_do_df(edital: object) -> bool:
    """Serviço executado só fora do DF, por `cabecalho.uf_execucao`. Compra e análise antiga, sem o campo, ficam de fora."""
    cabecalho = edital.get("cabecalho") if isinstance(edital, dict) else None
    ufs = _lista(cabecalho, "uf_execucao")
    return bool(ufs) and "DF" not in ufs and cabecalho.get("tipo_objeto") != "fornecimento"


def so_distancia(texto: object) -> bool:
    """A frase fala da distância até Brasília ou de não haver sede na cidade, e não de falta de gente."""
    return bool(_DISTANCIA.search(_texto(texto))) and not _CAPACIDADE.search(_texto(texto))


def _ressalva_de_distancia(item: object, campo: str = "texto") -> bool:
    """Ressalva só de distância, sem ligação com exigência da habilitação."""
    if isinstance(item, dict):
        return not item.get("ref") and so_distancia(item.get(campo))
    return so_distancia(item)


def _equipe_de_brasilia(teste: object) -> bool:
    rotulo = _texto(teste.get("rotulo")) if isinstance(teste, dict) else ""
    return bool(_DISTANCIA.search(rotulo) and _EQUIPE.search(rotulo))


def sem_distancia(edital: object, tec: dict | None, prec: dict | None) -> tuple[dict | None, dict | None]:
    """Cópias da técnica e da precificação sem o que tira ponto só por ser fora do DF.

    A ressalva de distância vai para `no_preco[]` (o preço já parte de equipe local), a premissa sobre de onde a equipe
    sai deixa de ser decisiva e o teste com a equipe saindo de Brasília sai dos testes de estresse.
    """
    if not servico_fora_do_df(edital):
        return tec, prec
    if isinstance(tec, dict):
        tec = dict(tec)
        if so_distancia(tec.get("premissa_motivo")):
            tec["premissa_decisiva"] = False
        if isinstance(tec.get("conclusao"), dict):
            conclusao = tec["conclusao"] = dict(tec["conclusao"])
            ressalvas, atencao = _lista(conclusao, "ressalvas"), _lista(conclusao, "atencao")
            saem = [r for r in ressalvas if _ressalva_de_distancia(r)]
            conclusao["ressalvas"] = [r for r in ressalvas if not _ressalva_de_distancia(r)]
            conclusao["atencao"] = [a for a in atencao if not _ressalva_de_distancia(a, "titulo")]
            conclusao["no_preco"] = _lista(conclusao, "no_preco") + [r["texto"] if isinstance(r, dict) else r for r in saem]
            havia, sobrou = (ressalvas, conclusao["ressalvas"]) if ressalvas else (atencao, conclusao["atencao"])
            if conclusao.get("viavel") == "com_ressalvas" and havia and not sobrou:
                conclusao["viavel"] = "sim"
    if isinstance(prec, dict):
        prec = dict(prec)
        if so_distancia(prec.get("premissa_motivo")):
            prec["premissa_decisiva"] = False
        prec["sensibilidade"] = [t for t in _lista(prec, "sensibilidade") if not _equipe_de_brasilia(t)]
    return tec, prec


def validar_edital(edital: dict) -> list[str]:
    """Gravidade dos dois avisos em `atencao[]`, e a presença do aviso médio no serviço fora do DF."""
    if _texto(edital.get("gerado_em")) < DESDE:
        return []
    erros, pontos = [], [(i, a, _texto(a.get("titulo"))) for i, a in enumerate(_lista(edital, "atencao")) if isinstance(a, dict)]
    for i, ponto, titulo in pontos:
        if _INEXEQUIVEL.search(titulo) and not _OUTRO_RISCO.search(titulo) and ponto.get("gravidade") != "baixa":
            erros.append(f"atencao[{i}]: limite de preço inexequível é aviso de gravidade 'baixa' (avisos-do-grupo.md)")
    ufs = _lista(edital.get("cabecalho"), "uf_execucao")
    if not ufs or not all(isinstance(uf, str) and uf in UFS for uf in ufs):
        erros.append('cabecalho.uf_execucao: lista com a sigla de cada estado onde o serviço é feito ou o bem é entregue, como ["MG"]')
    if not servico_fora_do_df(edital):
        return erros
    for i, ponto, titulo in pontos:
        if so_distancia(titulo) and not _HABILITACAO.search(titulo) and ponto.get("gravidade") in ("alta", "baixa"):
            erros.append(f"atencao[{i}]: serviço fora de Brasília é aviso de gravidade 'media' (avisos-do-grupo.md)")
    if not any(so_distancia(t) or (a.get("gravidade") == "muito_alta" and _SEM_ESTRADA.search(t)) for _, a, t in pontos):
        erros.append("atencao: serviço fora do DF leva um ponto de gravidade 'media' com a cidade e a distância até Brasília "
                     "(avisos-do-grupo.md)")
    return erros


def validar_tecnica(tec: dict, edital: object) -> list[str]:
    """Fora do DF, a distância vai em `no_preco[]`: não é ressalva, premissa decisiva nem motivo de "nao"."""
    if _texto(tec.get("gerado_em")) < DESDE or not servico_fora_do_df(edital):
        return []
    erros, ressalvas = [], _lista(tec.get("conclusao"), "ressalvas")
    distancia = [i for i, r in enumerate(ressalvas) if _ressalva_de_distancia(r)]
    erros += [f"conclusao.ressalvas[{i}]: a distância até Brasília e a equipe local ainda por montar vão em conclusao.no_preco[] "
              "(avisos-do-grupo.md)" for i in distancia]
    if distancia and len(distancia) == len(ressalvas) and tec["conclusao"].get("viavel") == "nao":
        erros.append("conclusao.viavel: a distância não torna o serviço inviável; dimensione com equipe local (avisos-do-grupo.md)")
    if tec.get("premissa_decisiva") is True and so_distancia(tec.get("premissa_motivo")):
        erros.append("premissa_decisiva: a equipe local é regra do grupo, não premissa a confirmar; grave false")
    return erros


def validar_precificacao(prec: dict, edital: object) -> list[str]:
    """Fora do DF, o preço parte de equipe local; a equipe saindo de Brasília só aparece em `cenarios[]`."""
    if _texto(prec.get("gerado_em")) < DESDE or prec.get("sem_preco") or prec.get("pedido") or not servico_fora_do_df(edital):
        return []
    erros = []
    if prec.get("equipe_base") != "local":
        erros.append("equipe_base: serviço fora do DF parte de equipe local, em qualquer distância; refaça o custo-base sem viagem, "
                     "hospedagem nem hora de estrada desde Brasília e grave equipe_base \"local\" (avisos-do-grupo.md)")
    if any(_equipe_de_brasilia(t) for t in _lista(prec, "sensibilidade")):
        erros.append("sensibilidade: equipe saindo de Brasília é comparação e vai em cenarios[], porque teste de estresse tira ponto")
    if prec.get("premissa_decisiva") is True and so_distancia(prec.get("premissa_motivo")):
        erros.append("premissa_decisiva: a equipe local é regra do grupo, não premissa a confirmar; grave false")
    return erros
