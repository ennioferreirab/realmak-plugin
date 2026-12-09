#!/usr/bin/env python3
"""Confere os campos do card (seções v2) em edital.json, habilitacao.json, tecnica.json, precificacao.json e indice-envio.json.

Uso: python3 validar_card.py <pasta analise/ ou arquivo.json> [...]
  Pasta: confere edital.json, habilitacao.json, tecnica.json, precificacao.json e, se existir, ../../montagem-proposta/indice-envio.json.
  Sai com 1 e lista o que corrigir; 0 quando tudo confere. Campos v2 de edital/habilitacao são opcionais.

Regras (CONTRATO.md):
- edital.json: `convocacao` {modo: separada|conjunta, fonte}; `atencao[]` com `situacao` aberto|resolvido,
  `resolucao` (obrigatória quando resolvido) e `destino` {tipo, ref}; sem micro-prazo em `prazos[]`.
- habilitacao.json (empresas[].exigencias[]) e indice-envio.json (itens[]): `depende_lance` booleano; item da
  etapa proposta que carrega preço (proposta ajustada, planilha, anexo com preço) precisa de `depende_lance: true`.
- tecnica.json: `tipo` em manutencao|fornecimento; `empresa_avaliada` obrigatória em realmak|aforca|nortfort|una|sublime;
  `arquivos[]` obrigatório listando os HTMLs fixos da skill
  (manutenção: `analise/analise-manutencao.html` e `analise/analise-manutencao-relatorio.html`; fornecimento:
  `analise/analise-fornecimento.html`), com caminho relativo seguro e arquivo existente não vazio no disco;
  `conclusao.ressalvas[]` (lista de strings curtas <= 200) e `conclusao.atencao[]` opcional
  com objetos `{titulo (<= 120), o_que_fazer (opcional <= 200), fonte (opcional)}`; `entrega.vigencia`
  (opcional <= 120) e `entrega.vigencia_fonte` (opcional).
  Em `itens[]` (`atende`) e `sla[]` (`viavel`), resposta "nao" ou "verificar" exige `motivo` (<= 160) e
  `o_que_fazer` (<= 200): o card mostra os dois no balão da situação.
- precificacao.json: `empresa_precificada` obrigatória em realmak|aforca|nortfort|una|sublime;
  `arquivos[]` (quando presente) com caminhos relativos seguros e arquivos existentes não vazios no disco.
"""

from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

MODOS_CONVOCACAO = ("separada", "conjunta")
SITUACOES_ATENCAO = ("aberto", "resolvido")
GRAVIDADES_ATENCAO = ("alta", "media", "baixa")
PREFIXO_PROPOSTA_LANCE = "proposta e lance:"
ATENCAO_TITULO_MAX = 80
TIPOS_DESTINO = ("exigencia", "precificacao", "tecnica", "edital", "etapa")
ETAPAS_DESTINO = ("sessao", "proposta", "habilitacao", "contrato")
MARCADOR_HTML_RE = re.compile(r"\{([a-zA-ZÀ-ÿ_][a-zA-ZÀ-ÿ0-9_.-]{0,40})\}")
DADOS_SCRIPT_RE = re.compile(r"\bconst\s+DADOS\s*=\s*")
# Micro-prazo (horas/minutos) não é prazo de etapa: só a data da sessão; o resto é momento.
MICRO_PRAZO_RE = re.compile(
    r"\b\d+\s*(?:h|hs|hr|hrs|horas?|min|minutos?)\b|\b(?:uma|duas|tr[eê]s|quatro|meia)\s+horas?\b",
    re.IGNORECASE,
)
# Documento da etapa proposta que leva o preço final (proposta ajustada, planilha, anexo com preço).
DEPENDE_LANCE_RE = re.compile(
    r"\blance\b|planilha|composi[cç][aã]o de (?:pre[cç]|custo)|proposta de pre[cç]os"
    r"|pre[cç]os? (?:unit|global|final|de refer)|anexos? (?:de|com) pre[cç]o",
    re.IGNORECASE,
)
# Credenciamento / carta de solidariedade / autorização de terceiro não depende do lance mesmo quando cita itens da planilha.
DOCUMENTO_TERCEIRO_RE = re.compile(
    r"credenciamento|carta de solidariedade|autoriza[cç][aã]o (?:do|de) fabricante",
    re.IGNORECASE,
)
# Anti-padrão: mandar descobrir/confirmar a marca com o órgão ou em anexo sem constatar "marca não informada no edital".
MARCA_NAO_PROCURADA_RE = re.compile(
    r"(?:descobrir|identificar)\s+(?:a\s+|o\s+)?(?:marca(?:/modelo)?|fabricante)"
    r"|confirmar\s+(?:a\s+)?marca(?:\s+\w+){0,3}\s+(?:com\s+o\s+[oó]rg[aã]o|junto\s+ao\s+[oó]rg[aã]o)",
    re.IGNORECASE,
)
MARCA_NAO_INFORMADA_RE = re.compile(r"marca\s+n[aã]o\s+informada\s+no\s+edital", re.IGNORECASE)


def depende_do_lance(item: dict) -> bool:
    """Pela regra: `depende_lance` explícito vale; sem ele, item da etapa proposta com preço no rótulo."""
    if isinstance(item.get("depende_lance"), bool):
        return item["depende_lance"]
    if item.get("etapa_envio") != "proposta":
        return False
    rotulo = str(item.get("rotulo") or item.get("nome") or "")
    if rotulo and DOCUMENTO_TERCEIRO_RE.search(rotulo) and not DEPENDE_LANCE_RE.search(rotulo):
        return False
    texto = " ".join(str(item.get(c) or "") for c in ("rotulo", "exigencia", "nome"))
    return bool(DEPENDE_LANCE_RE.search(texto))


def _checar_marca_nao_procurada(texto_acao: object, contexto: str, origem: str) -> list[str]:
    if not _texto(texto_acao):
        return []
    if MARCA_NAO_PROCURADA_RE.search(str(texto_acao)) and not MARCA_NAO_INFORMADA_RE.search(contexto):
        return [
            f"{origem} manda descobrir/confirmar a marca sem procurar no edital, TR e anexos; "
            "procure no inventário/anexos ou escreva explicitamente 'marca não informada no edital'"
        ]
    return []


def _texto(valor: object) -> bool:
    return isinstance(valor, str) and bool(valor.strip())


def validar_edital(edital: dict) -> list[str]:
    erros: list[str] = []
    conv = edital.get("convocacao")
    if conv is not None:
        if not isinstance(conv, dict) or conv.get("modo") not in MODOS_CONVOCACAO:
            erros.append("convocacao.modo deve ser 'separada' ou 'conjunta'")
        elif not _texto(conv.get("fonte")):
            erros.append("convocacao.fonte obrigatória (item do edital)")
    ids_hab = {h.get("id") for h in edital.get("habilitacao") or [] if isinstance(h, dict) and h.get("id")}
    for i, ponto in enumerate(edital.get("atencao") or []):
        nome = f"atencao[{i}]"
        titulo = ponto.get("titulo")
        if isinstance(titulo, str) and titulo.strip().lower().startswith(PREFIXO_PROPOSTA_LANCE):
            if len(titulo.strip()) > ATENCAO_TITULO_MAX:
                erros.append(f"{nome}.titulo com mais de {ATENCAO_TITULO_MAX} caracteres")
            if not _texto(ponto.get("fonte")):
                erros.append(f"{nome}.fonte obrigatória em alerta de proposta e lance (cite a cláusula)")
            if not _texto(ponto.get("o_que_fazer")):
                erros.append(f"{nome}.o_que_fazer obrigatório em alerta de proposta e lance (o que conferir ao preencher)")
            if ponto.get("gravidade") not in GRAVIDADES_ATENCAO:
                erros.append(f"{nome}.gravidade deve ser um de {', '.join(GRAVIDADES_ATENCAO)}")
        contexto_at = " ".join(str(ponto.get(c) or "") for c in ("titulo", "ponto", "o_que_fazer"))
        erros += _checar_marca_nao_procurada(ponto.get("o_que_fazer"), contexto_at, f"{nome}.o_que_fazer")
        situacao = ponto.get("situacao")
        if situacao is not None and situacao not in SITUACOES_ATENCAO:
            erros.append(f"{nome}.situacao deve ser 'aberto' ou 'resolvido'")
        if situacao == "resolvido" and not _texto(ponto.get("resolucao")):
            erros.append(f"{nome}.resolucao obrigatória quando resolvido (frase curta)")
        if ponto.get("resolucao") is not None and len(str(ponto["resolucao"])) > 160:
            erros.append(f"{nome}.resolucao com mais de 160 caracteres")
        destino = ponto.get("destino")
        if situacao == "resolvido" and not isinstance(destino, dict):
            erros.append(f"{nome}.destino obrigatório quando resolvido")
        if destino is None:
            continue
        if not isinstance(destino, dict) or destino.get("tipo") not in TIPOS_DESTINO:
            erros.append(f"{nome}.destino.tipo deve ser um de {', '.join(TIPOS_DESTINO)}")
            continue
        tipo, ref = destino["tipo"], destino.get("ref")
        if tipo in ("exigencia", "etapa") and not _texto(ref):
            erros.append(f"{nome}.destino.ref obrigatório para tipo '{tipo}'")
        elif tipo == "etapa" and ref not in ETAPAS_DESTINO:
            erros.append(f"{nome}.destino.ref de etapa deve ser um de {', '.join(ETAPAS_DESTINO)}")
        elif tipo == "exigencia" and ids_hab and ref not in ids_hab:
            erros.append(f"{nome}.destino.ref '{ref}' não existe em habilitacao[].id do edital")
    for i, perg in enumerate(edital.get("perguntas_tecnico") or []):
        if isinstance(perg, dict):
            texto_p = str(perg.get("pergunta") or "")
            erros += _checar_marca_nao_procurada(texto_p, texto_p, f"perguntas_tecnico[{i}].pergunta")
    for i, prazo in enumerate(edital.get("prazos") or []):
        for campo in ("prazo", "data", "momento"):
            if MICRO_PRAZO_RE.search(str(prazo.get(campo) or "")):
                erros.append(
                    f"prazos[{i}].{campo} traz micro-prazo (horas/minutos); "
                    "use só a data da sessão ou o momento ('quando o pregoeiro pedir')"
                )
    return erros


def _validar_itens(itens: list, nome: str) -> list[str]:
    erros = []
    for i, item in enumerate(itens):
        if not isinstance(item, dict):
            continue
        flag = item.get("depende_lance")
        if flag is not None and not isinstance(flag, bool):
            erros.append(f"{nome}[{i}].depende_lance deve ser booleano")
        elif flag is not True and depende_do_lance(item):
            erros.append(f"{nome}[{i}] ({item.get('exigencia') or item.get('rotulo')}): marque depende_lance: true")
    return erros


def validar_habilitacao(hab: dict) -> list[str]:
    erros: list[str] = []
    for e, empresa in enumerate(hab.get("empresas") or []):
        exigencias = empresa.get("exigencias") or []
        erros += _validar_itens(exigencias, f"empresas[{e}].exigencias")
        for i, item in enumerate(exigencias):
            if not isinstance(item, dict):
                continue
            acao = item.get("acao")
            if isinstance(acao, dict):
                contexto = " ".join(
                    str(v or "")
                    for v in (item.get("rotulo"), item.get("exigencia"), item.get("motivo"), acao.get("o_que"))
                )
                erros += _checar_marca_nao_procurada(
                    acao.get("o_que"), contexto, f"empresas[{e}].exigencias[{i}].acao.o_que"
                )
    return erros


def validar_indice(indice: dict) -> list[str]:
    erros = _validar_itens(indice.get("itens") or [], "itens")
    for i, item in enumerate(indice.get("itens") or []):
        if item.get("depende_lance") is True and item.get("situacao") == "OK" and item.get("lance_informado") is not True:
            erros.append(f"itens[{i}] ({item.get('exigencia')}): depende do lance e não pode estar OK sem lance_informado: true")
    return erros


EMPRESAS_ACEITAS = ("realmak", "aforca", "nortfort", "una", "sublime")
TIPOS_TECNICA = ("manutencao", "fornecimento")
HTMLS_OBRIGATORIOS_TECNICA = {
    "manutencao": ("analise/analise-manutencao.html", "analise/analise-manutencao-relatorio.html"),
    "fornecimento": ("analise/analise-fornecimento.html",),
}
RESSALVA_TEXTO_MAX = 200
ATENCAO_TEC_TITULO_MAX = 120
ATENCAO_TEC_ACAO_MAX = 200
ENTREGA_VIGENCIA_MAX = 120
PERIODO_VIGENCIA_RE = re.compile(r"\b(\d+)\s*(meses|mês|mes|anos?)\b", re.IGNORECASE)
TERMO_VIGENCIA_RE = re.compile(r"\b(?:prorrog[aá]vel|vig[eê]ncia)\b", re.IGNORECASE)


def _caminho_relativo_seguro(caminho: object) -> bool:
    if not isinstance(caminho, str):
        return False
    limpo = caminho.strip()
    if not limpo or limpo.startswith("/") or "\\" in limpo:
        return False
    partes = limpo.split("/")
    return not any(p in ("", ".", "..") for p in partes)


def _validar_conclusao_tecnica(tec: dict) -> list[str]:
    erros: list[str] = []
    conclusao = tec.get("conclusao")
    if conclusao is None:
        return erros
    if not isinstance(conclusao, dict):
        return ["conclusao deve ser objeto JSON"]
    ressalvas = conclusao.get("ressalvas")
    if ressalvas is not None:
        if not isinstance(ressalvas, list):
            erros.append("conclusao.ressalvas deve ser lista")
        else:
            for i, item in enumerate(ressalvas):
                nome = f"conclusao.ressalvas[{i}]"
                if isinstance(item, str):
                    if not item.strip():
                        erros.append(f"{nome} vazio")
                    elif len(item) > RESSALVA_TEXTO_MAX:
                        erros.append(f"{nome} com mais de {RESSALVA_TEXTO_MAX} caracteres")
                else:
                    erros.append(
                        f"{nome} deve ser texto (string); use conclusao.atencao[] para objetos {{titulo, o_que_fazer, fonte}}"
                    )
    atencao = conclusao.get("atencao")
    if atencao is not None:
        if not isinstance(atencao, list):
            erros.append("conclusao.atencao deve ser lista")
        else:
            for i, item in enumerate(atencao):
                nome = f"conclusao.atencao[{i}]"
                if not isinstance(item, dict):
                    erros.append(f"{nome} deve ser objeto {{titulo, o_que_fazer, fonte}}")
                    continue
                titulo = item.get("titulo")
                if not _texto(titulo):
                    erros.append(f"{nome}.titulo obrigatório")
                elif len(str(titulo)) > ATENCAO_TEC_TITULO_MAX:
                    erros.append(f"{nome}.titulo com mais de {ATENCAO_TEC_TITULO_MAX} caracteres")
                acao = item.get("o_que_fazer")
                if acao is not None and not isinstance(acao, str):
                    erros.append(f"{nome}.o_que_fazer deve ser texto")
                elif isinstance(acao, str) and len(acao) > ATENCAO_TEC_ACAO_MAX:
                    erros.append(f"{nome}.o_que_fazer com mais de {ATENCAO_TEC_ACAO_MAX} caracteres")
                fonte = item.get("fonte")
                if fonte is not None and not isinstance(fonte, str):
                    erros.append(f"{nome}.fonte deve ser texto")
    return erros


def _validar_entrega_tecnica(tec: dict) -> list[str]:
    erros: list[str] = []
    entrega = tec.get("entrega")
    if entrega is None:
        return erros
    if not isinstance(entrega, dict):
        return ["entrega deve ser objeto JSON"]
    prazo = entrega.get("prazo")
    vigencia = entrega.get("vigencia")
    vigencia_fonte = entrega.get("vigencia_fonte")
    if vigencia is not None:
        if not isinstance(vigencia, str):
            erros.append("entrega.vigencia deve ser texto")
        elif len(vigencia) > ENTREGA_VIGENCIA_MAX:
            erros.append(f"entrega.vigencia com mais de {ENTREGA_VIGENCIA_MAX} caracteres")
    if vigencia_fonte is not None and not isinstance(vigencia_fonte, str):
        erros.append("entrega.vigencia_fonte deve ser texto")
    if _texto(prazo) and _texto(vigencia):
        prazo_str = str(prazo)
        vig_periodos = {(m.group(1), m.group(2).lower().rstrip("s")) for m in PERIODO_VIGENCIA_RE.finditer(str(vigencia))}
        prazo_periodos = {(m.group(1), m.group(2).lower().rstrip("s")) for m in PERIODO_VIGENCIA_RE.finditer(prazo_str)}
        if TERMO_VIGENCIA_RE.search(prazo_str) or (vig_periodos and vig_periodos & prazo_periodos):
            erros.append(
                "entrega.prazo deve trazer apenas o início do serviço/entrega inicial, sem repetir a vigência "
                "(que fica em entrega.vigencia)"
            )
    return erros


class _TextoVisivelHtml(HTMLParser):
    """Coleta texto fora de <style> e <script> e o conteúdo bruto de <script> para checar const DADOS."""

    def __init__(self) -> None:
        super().__init__()
        self._ignorar: list[str] = []
        self.partes: list[str] = []
        self.scripts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("style", "script"):
            self._ignorar.append(t)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self._ignorar and self._ignorar[-1] == t:
            self._ignorar.pop()

    def handle_data(self, data: str) -> None:
        if not self._ignorar:
            self.partes.append(data)
        elif self._ignorar[-1] == "script":
            self.scripts.append(data)


def _encontrar_marcadores_html(conteudo: str) -> list[str]:
    achados: set[str] = set()
    parser = _TextoVisivelHtml()
    parser.feed(conteudo)
    parser.close()
    achados.update(m.group(0) for m in MARCADOR_HTML_RE.finditer("".join(parser.partes)))
    decoder = json.JSONDecoder()
    script_texto = "\n".join(parser.scripts)
    for m in DADOS_SCRIPT_RE.finditer(script_texto):
        try:
            dados, _ = decoder.raw_decode(script_texto, m.end())
        except json.JSONDecodeError:
            continue

        def _percorrer(valor: object) -> None:
            if isinstance(valor, dict):
                for v in valor.values():
                    _percorrer(v)
            elif isinstance(valor, list):
                for v in valor:
                    _percorrer(v)
            elif isinstance(valor, str):
                achados.update(hit.group(0) for hit in MARCADOR_HTML_RE.finditer(valor))

        _percorrer(dados)
    return sorted(achados)


def _validar_porques(tec: dict) -> list[str]:
    erros: list[str] = []
    for lista, campo in (("itens", "atende"), ("sla", "viavel")):
        for i, linha in enumerate(tec.get(lista) or []):
            if not isinstance(linha, dict) or linha.get(campo) not in ("nao", "verificar"):
                continue
            for chave, limite in (("motivo", 160), ("o_que_fazer", 200)):
                texto = linha.get(chave)
                if not _texto(texto):
                    erros.append(f"{lista}[{i}].{chave} obrigatório quando {campo} é '{linha[campo]}'")
                elif len(str(texto)) > limite:
                    erros.append(f"{lista}[{i}].{chave} com mais de {limite} caracteres")
    return erros


def _validar_arquivos_lista(
    arquivos: object, pasta_agente: Path | None, *, checar_marcadores_html: bool = False
) -> tuple[list[str], list[str]]:
    erros: list[str] = []
    caminhos: list[str] = []
    if not isinstance(arquivos, list):
        return ["arquivos deve ser uma lista"], caminhos
    raiz_real = pasta_agente.resolve() if pasta_agente is not None else None
    for i, item in enumerate(arquivos):
        nome = f"arquivos[{i}]"
        if not isinstance(item, dict):
            erros.append(f"{nome} deve ser objeto com rotulo e caminho")
            continue
        if not _texto(item.get("rotulo")):
            erros.append(f"{nome}.rotulo obrigatório")
        caminho = item.get("caminho")
        if not _caminho_relativo_seguro(caminho):
            erros.append(f"{nome}.caminho inválido ({caminho!r}): use caminho relativo sem '..'")
            continue
        caminho_str = str(caminho).strip()
        caminhos.append(caminho_str)
        if raiz_real is not None:
            alvo = pasta_agente / caminho_str
            try:
                alvo_real = alvo.resolve(strict=True)
            except OSError:
                erros.append(f"{nome}.caminho '{caminho_str}' não existe no disco")
                continue
            if not alvo_real.is_relative_to(raiz_real):
                erros.append(f"{nome}.caminho '{caminho_str}' aponta para fora da pasta do agente")
            elif not alvo.is_file() or alvo.is_symlink():
                erros.append(f"{nome}.caminho '{caminho_str}' não é arquivo regular")
            elif alvo.stat().st_size <= 0:
                erros.append(f"{nome}.caminho '{caminho_str}' está vazio (0 bytes)")
            elif checar_marcadores_html and alvo.suffix.lower() in (".html", ".htm"):
                marcadores = _encontrar_marcadores_html(alvo.read_text(encoding="utf-8", errors="replace"))
                if marcadores:
                    erros.append(
                        f"{nome}.caminho '{caminho_str}' contém marcadores não preenchidos: {', '.join(marcadores)}"
                    )
    return erros, caminhos


def validar_tecnica(tec: dict, pasta_agente: Path | None = None) -> list[str]:
    erros: list[str] = []
    if not isinstance(tec, dict):
        return ["tecnica.json deve ser um objeto JSON"]
    tipo = tec.get("tipo")
    if tipo not in TIPOS_TECNICA:
        erros.append(f"tipo deve ser um de {', '.join(TIPOS_TECNICA)} (recebeu {tipo!r})")
    empresa = tec.get("empresa_avaliada")
    if not isinstance(empresa, str) or empresa not in EMPRESAS_ACEITAS:
        erros.append(
            f"empresa_avaliada obrigatória em {', '.join(EMPRESAS_ACEITAS)} (recebeu {empresa!r})"
        )

    erros += _validar_conclusao_tecnica(tec)
    erros += _validar_entrega_tecnica(tec)
    erros += _validar_porques(tec)

    arquivos = tec.get("arquivos")
    if not isinstance(arquivos, list) or not arquivos:
        erros.append("arquivos obrigatório e não vazio (liste os relatórios HTML gerados pela skill)")
        return erros

    erros_arq, caminhos = _validar_arquivos_lista(arquivos, pasta_agente, checar_marcadores_html=True)
    erros += erros_arq

    if tipo in HTMLS_OBRIGATORIOS_TECNICA:
        obrigatorios = HTMLS_OBRIGATORIOS_TECNICA[tipo]
        for html_obrig in obrigatorios:
            if html_obrig not in caminhos:
                erros.append(
                    f"arquivos deve listar '{html_obrig}' para tipo '{tipo}' (gere o HTML pelo script da skill)"
                )
        if (
            tipo == "manutencao"
            and obrigatorios[0] in caminhos
            and obrigatorios[1] in caminhos
            and caminhos.index(obrigatorios[0]) > caminhos.index(obrigatorios[1])
        ):
            erros.append(
                f"em manutenção, '{obrigatorios[0]}' (painel) deve vir antes de '{obrigatorios[1]}' em arquivos[]"
            )
    return erros


def validar_precificacao(prec: dict, pasta_agente: Path | None = None) -> list[str]:
    erros: list[str] = []
    if not isinstance(prec, dict):
        return ["precificacao.json deve ser um objeto JSON"]
    empresa = prec.get("empresa_precificada")
    if not isinstance(empresa, str) or empresa not in EMPRESAS_ACEITAS:
        erros.append(
            f"empresa_precificada obrigatória em {', '.join(EMPRESAS_ACEITAS)} (recebeu {empresa!r})"
        )
    arquivos = prec.get("arquivos")
    if arquivos is not None:
        erros_arq, _ = _validar_arquivos_lista(arquivos, pasta_agente)
        erros += erros_arq
    return erros


def validar_pasta(pasta: Path) -> dict[str, list[str]]:
    pasta_agente = pasta.parent
    alvos = {
        "edital.json": (pasta / "edital.json", validar_edital),
        "habilitacao.json": (pasta / "habilitacao.json", validar_habilitacao),
        "tecnica.json": (pasta / "tecnica.json", lambda dados: validar_tecnica(dados, pasta_agente=pasta_agente)),
        "precificacao.json": (
            pasta / "precificacao.json",
            lambda dados: validar_precificacao(dados, pasta_agente=pasta_agente),
        ),
        "indice-envio.json": (pasta.parent / "montagem-proposta" / "indice-envio.json", validar_indice),
    }
    saida: dict[str, list[str]] = {}
    for nome, (caminho, funcao) in alvos.items():
        if caminho.exists():
            saida[nome] = funcao(json.loads(caminho.read_text(encoding="utf-8")))
    return saida


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    total = 0
    for arg in argv:
        caminho = Path(arg)
        if caminho.is_dir():
            resultado = validar_pasta(caminho)
        else:
            dados = json.loads(caminho.read_text(encoding="utf-8"))
            stem = caminho.stem.split("-")[0]
            pasta_agente = caminho.parent.parent if caminho.parent.name == "analise" else None
            if stem == "tecnica":
                resultado = {caminho.name: validar_tecnica(dados, pasta_agente=pasta_agente)}
            elif stem == "precificacao":
                resultado = {caminho.name: validar_precificacao(dados, pasta_agente=pasta_agente)}
            else:
                funcao = {"edital": validar_edital, "habilitacao": validar_habilitacao}.get(
                    stem, validar_indice if caminho.stem.startswith("indice") else validar_edital
                )
                resultado = {caminho.name: funcao(dados)}
        for nome, erros in resultado.items():
            total += len(erros)
            print(f"{nome}: {'OK' if not erros else str(len(erros)) + ' problema(s)'}")
            for erro in erros:
                print(f"  - {erro}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
