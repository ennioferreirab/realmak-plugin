#!/usr/bin/env python3
"""Confere os campos do card (seções v2) em edital.json, habilitacao.json, tecnica.json, precificacao.json e indice-envio.json.

Uso: python3 validar_card.py <pasta analise/ ou arquivo.json> [...]
     python3 validar_card.py --pendencias <pasta analise/ ou habilitacao.json> [...]
       (pendências a fazer por nível e linhas do card com o agrupamento; sem `nivel`, estima pela régua do contrato)
  Pasta: confere edital.json, habilitacao.json, tecnica.json, precificacao.json e, se existir, ../../montagem-proposta/indice-envio.json.
  Sai com 1 e lista o que corrigir; 0 quando tudo confere. Campos v2 de edital/habilitacao são opcionais.

Regras (CONTRATO.md):
- edital.json: `convocacao` {modo: separada|conjunta, fonte}; `atencao[]` com `situacao` aberto|resolvido,
  `resolucao` (obrigatória quando resolvido) e `destino` {tipo, ref}; sem micro-prazo em `prazos[]`;
  `registro_precos` (quando presente) com `e_registro_precos` booleano, `fonte` com página, `adesao`
  sim|nao|edital_nao_diz (null quando não é registro de preços) e `resumo` curto, por extenso, sem a sigla.
  Com `registro_precos`, o relatório da técnica traz a resposta (manutenção: item "Registro de preços" em
  `leitura_rapida` de `dados-analise.json`; fornecimento: `ident.registro_precos` de `dados-fornecimento.json`).
- habilitacao.json (empresas[].exigencias[]) e indice-envio.json (itens[]): `depende_lance` booleano; item da
  etapa proposta que carrega preço (proposta ajustada, planilha, anexo com preço) precisa de `depende_lance: true`.
- habilitacao.json, níveis das pendências (empresa que já usa `nivel`): toda pendência a fazer tem `nivel`
  inabilita|atencao|rotina; `rotina` exige `grupo_aviso` certidoes_rotina|declaracoes e nunca cabe a atestado, CAT,
  registro no conselho, ato societário, balanço, capital, credenciamento ou documento de terceiro; `id` não se repete
  na empresa e tem o mesmo `rotulo` em todas as empresas; `pendencias[]` em `{ref}` (ou `{ref: null, texto, nivel}`)
  e `ultima_conferencia.ainda_pendentes_ref` com ids existentes.
- tecnica.json: `tipo` em manutencao|fornecimento; `empresa_avaliada` obrigatória em realmak|aforca|nortfort|una|sublime;
  `arquivos[]` obrigatório listando os HTMLs fixos da skill
  (manutenção: `analise/analise-manutencao.html` e `analise/analise-manutencao-relatorio.html`; fornecimento:
  `analise/analise-fornecimento.html`), com caminho relativo seguro e arquivo existente não vazio no disco;
  `conclusao.ressalvas[]` (strings curtas <= 200; a que vem de uma exigência vai como `{texto, ref}`, uma por
  pendência) e `conclusao.atencao[]` opcional
  com objetos `{titulo (<= 120), o_que_fazer (opcional <= 200), fonte (opcional), ref (opcional, id hab-NNN)}`; `entrega.vigencia`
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
# Nível das pendências da habilitação (CONTRATO.md): o que tira a empresa, o que pede decisão e a rotina agrupada.
NIVEIS_PENDENCIA = ("inabilita", "atencao", "rotina")
GRUPOS_AVISO = ("certidoes_rotina", "declaracoes")
DECLARACAO_RE = re.compile(r"\bdeclara[cç](?:[aã]o|[oõ]es)\b", re.IGNORECASE)
# Nunca é rotina (salvo declaração da própria empresa): o que decide a habilitação ou depende de terceiro.
NUNCA_ROTINA_RE = re.compile(
    r"atestado|\bCATs?\b|\bCAOs?\b|acervo|credenciament|solidariedade|fabricante|autoriza[cç][aã]o"
    r"|\bCREA\b|\bCAU\b|\bCFT\b|\bCRQ\b|\bCRA\b|conselho|ato constitutivo|contrato social|estatuto|ato societ"
    r"|balan[cç]o|\bDRE\b|[ií]ndices? cont|capital|patrim[oô]nio l[ií]quido|licen[cç]a|alvar[aá]|garantia"
    r"|bombeiro|CBM[A-Z]{2}\b|registro profissional|respons[aá]vel t[eé]cnico",
    re.IGNORECASE,
)
SICAF_RE = re.compile(r"\bSICAF\b", re.IGNORECASE)
REF_PENDENCIA_RE = re.compile(r"hab-\d{3}(?:-\d{2})?\Z")
INABILITA_RE = re.compile(r"\binabilit", re.IGNORECASE)
SIGLA_RE = re.compile(r"\b[A-Z][A-Z0-9]{2,}\b")
SIGLAS_COMUNS = {"LTDA", "EPP", "CNPJ", "PNCP", "SICAF", "ATA", "ARP", "DOU", "TR", "ETP", "NBR", "ABNT", "MEI"}
CODIGO_PENDENCIA_RE = re.compile(r"\bhab-\d+(?:-\d+)?\b|\b[HP]-\d+\b", re.IGNORECASE)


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


ADESAO_VALORES = ("sim", "nao", "edital_nao_diz")
REGISTRO_RESUMO_MAX = 160
PAGINA_RE = re.compile(r"\b(?:p|pp|p[aá]g|p[aá]gina|fl|fls)\.?\s*\d", re.IGNORECASE)
SIGLA_REGISTRO_RE = re.compile(r"\bSRP\b")


def validar_registro_precos(reg: object) -> list[str]:
    """`edital.json.registro_precos`: é registro de preços, adesão à ata e a fonte com página (CONTRATO.md)."""
    if reg is None:
        return []
    if not isinstance(reg, dict):
        return ["registro_precos deve ser um objeto"]
    erros: list[str] = []
    e_registro = reg.get("e_registro_precos")
    if not isinstance(e_registro, bool):
        erros.append("registro_precos.e_registro_precos deve ser true ou false")
    if not _texto(reg.get("fonte")) or not PAGINA_RE.search(reg["fonte"]):
        erros.append("registro_precos.fonte obrigatória com documento, item e página (ex.: 'Edital 1.1 (p. 1)')")
    adesao = reg.get("adesao")
    if e_registro is True:
        if adesao not in ADESAO_VALORES:
            erros.append("registro_precos.adesao deve ser 'sim', 'nao' ou 'edital_nao_diz' em registro de preços")
        elif adesao in ("sim", "nao") and not (_texto(reg.get("adesao_fonte")) and PAGINA_RE.search(reg["adesao_fonte"])):
            erros.append("registro_precos.adesao_fonte obrigatória com item e página quando a adesão é sim ou não")
    elif e_registro is False and adesao is not None:
        erros.append("registro_precos.adesao deve ser null quando não é registro de preços")
    for campo in ("limite_adesao", "vigencia_ata"):
        if _texto(reg.get(campo)) and not _texto(reg.get(f"{campo}_fonte")):
            erros.append(f"registro_precos.{campo}_fonte obrigatória quando {campo} vem preenchido")
    resumo = reg.get("resumo")
    if not _texto(resumo):
        erros.append("registro_precos.resumo obrigatório (uma frase curta para o leitor)")
    else:
        if len(resumo) > REGISTRO_RESUMO_MAX:
            erros.append(f"registro_precos.resumo com mais de {REGISTRO_RESUMO_MAX} caracteres")
        if "registro de preço" not in resumo.lower():
            erros.append("registro_precos.resumo deve dizer 'registro de preços' por extenso")
    for campo, valor in reg.items():
        if isinstance(valor, str) and SIGLA_REGISTRO_RE.search(valor):
            erros.append(f"registro_precos.{campo}: escreva 'registro de preços' por extenso, sem a sigla")
    return erros


def validar_registro_no_relatorio(edital: object, pasta: Path) -> list[str]:
    """Com `registro_precos` no edital, o relatório publicado da técnica traz a resposta."""
    reg = edital.get("registro_precos") if isinstance(edital, dict) else None
    if not isinstance(reg, dict) or not _texto(reg.get("resumo")):
        return []
    erros: list[str] = []
    manut = pasta / "dados-analise.json"
    if manut.exists():
        try:
            dados = json.loads(manut.read_text(encoding="utf-8"))
        except ValueError:
            dados = {}
        linhas = dados.get("leitura_rapida") if isinstance(dados, dict) else None
        if not any(
            isinstance(linha, list) and linha and "registro de preço" in str(linha[0]).lower()
            for linha in linhas or []
        ):
            erros.append(
                "dados-analise.json: inclua em leitura_rapida o item [\"Registro de preços\", <registro_precos.resumo "
                "do edital>] e gere de novo os HTMLs"
            )
    forn = pasta / "dados-fornecimento.json"
    if forn.exists():
        try:
            dados = json.loads(forn.read_text(encoding="utf-8"))
        except ValueError:
            dados = {}
        ident = dados.get("ident") if isinstance(dados, dict) else None
        if not (isinstance(ident, dict) and _texto(ident.get("registro_precos"))):
            erros.append(
                "dados-fornecimento.json: preencha ident.registro_precos com registro_precos.resumo do edital "
                "e gere de novo o HTML"
            )
    return erros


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
        if tipo == "exigencia" and isinstance(titulo, str) and INABILITA_RE.search(titulo):
            erros.append(
                f"{nome}.titulo: tire \"inabilita\" do título do risco ligado a uma exigência; o card mostra o nível "
                "dela (Inabilita, Atenção ou Rotina) ao lado"
            )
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
    erros += validar_registro_precos(edital.get("registro_precos"))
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


def a_fazer(item: dict) -> bool:
    """Exigência que o card mostra como "a fazer": não atende ou tem providência em `acao`."""
    acao = item.get("acao")
    tem_acao = isinstance(acao, dict) and _texto(acao.get("o_que"))
    return item.get("situacao") != "atende" or tem_acao


def _texto_exigencia(item: dict) -> str:
    return " ".join(str(item.get(c) or "") for c in ("rotulo", "exigencia"))


def _validar_niveis(empresa: dict, e: int) -> list[str]:
    """Nível e agrupamento das pendências (CONTRATO.md, "Níveis e agrupamento das pendências").

    Só vale para a empresa que já usa `nivel` (análise nova); análise antiga sem o campo continua válida.
    """
    erros: list[str] = []
    exigencias = [x for x in empresa.get("exigencias") or [] if isinstance(x, dict)]
    usa_nivel = any("nivel" in x for x in exigencias)
    vistos: set[str] = set()
    for i, item in enumerate(empresa.get("exigencias") or []):
        if not isinstance(item, dict):
            continue
        nome = f"empresas[{e}].exigencias[{i}]"
        rotulo = item.get("rotulo") or item.get("exigencia") or item.get("id")
        ident = item.get("id")
        if usa_nivel and _texto(ident):
            if ident in vistos:
                erros.append(f"{nome}: id '{ident}' repetido na empresa; emita cada pendência uma vez")
            vistos.add(ident)
        nivel = item.get("nivel")
        grupo_aviso = item.get("grupo_aviso")
        if nivel is not None and nivel not in NIVEIS_PENDENCIA:
            erros.append(f"{nome}.nivel deve ser um de {', '.join(NIVEIS_PENDENCIA)}")
            continue
        if grupo_aviso is not None:
            if grupo_aviso not in GRUPOS_AVISO:
                erros.append(f"{nome}.grupo_aviso deve ser um de {', '.join(GRUPOS_AVISO)}")
            elif nivel != "rotina":
                erros.append(f"{nome}.grupo_aviso só vale com nivel 'rotina'")
        if usa_nivel and nivel is None and a_fazer(item):
            erros.append(f"{nome} ({rotulo}): pendência sem nivel (inabilita, atencao ou rotina)")
        if nivel in ("inabilita", "atencao") and a_fazer(item) and not _texto(item.get("motivo")):
            erros.append(
                f"{nome} ({rotulo}): nivel '{nivel}' exige motivo (a lacuna, a ressalva ou o caminho conhecido), "
                "inclusive com situacao 'atende'"
            )
        if (
            item.get("situacao") == "atende"
            and ACERVO_PROFISSIONAL_RE.search(_texto_exigencia(item))
            and PROFISSIONAL_FORA_QUADRO_RE.search(str(item.get("prova") or ""))
        ):
            erros.append(
                f"{nome} ({rotulo}): a prova diz que o profissional não é RT atual nem do quadro; use situacao "
                "'parcial' com nivel 'atencao' se o edital aceita membro da equipe (ação: compromisso de participar) "
                "ou 'inabilita' se exige vínculo na sessão, com o motivo"
            )
        if nivel == "rotina":
            if grupo_aviso is None:
                erros.append(f"{nome} ({rotulo}): nivel 'rotina' exige grupo_aviso (certidoes_rotina ou declaracoes)")
            rotulo_txt = str(item.get("rotulo") or item.get("exigencia") or "")
            declaracao = bool(DECLARACAO_RE.search(rotulo_txt))
            sicaf = bool(SICAF_RE.search(rotulo_txt))
            if not declaracao and not sicaf and NUNCA_ROTINA_RE.search(rotulo_txt):
                erros.append(
                    f"{nome} ({rotulo}): atestado, CAT, registro no conselho, ato societário, balanço, capital, "
                    "credenciamento ou documento de terceiro não é rotina; use 'inabilita' ou 'atencao'"
                )
            elif grupo_aviso == "declaracoes" and not DECLARACAO_RE.search(_texto_exigencia(item)):
                erros.append(f"{nome} ({rotulo}): grupo 'declaracoes' só para declaração redigida pela empresa")
    return erros


def _validar_rotulos_entre_empresas(hab: dict) -> list[str]:
    """O mesmo `id` tem o mesmo `rotulo` em todas as empresas: a chave do checklist do card vem do rótulo."""
    if not any(
        isinstance(x, dict) and "nivel" in x
        for emp in hab.get("empresas") or []
        for x in emp.get("exigencias") or []
    ):
        return []
    erros: list[str] = []
    rotulos: dict[str, str] = {}
    for emp in hab.get("empresas") or []:
        for item in emp.get("exigencias") or []:
            if not isinstance(item, dict) or not _texto(item.get("id")):
                continue
            rotulo = str(item.get("rotulo") or "")
            anterior = rotulos.setdefault(item["id"], rotulo)
            if anterior != rotulo:
                erros.append(
                    f"{item['id']}: rotulo diferente entre empresas ('{anterior}' x '{rotulo}'); use o rótulo do edital"
                )
    return erros


# Certidão ou consulta de rotina emitida na internet (estimativa para análises antigas sem `nivel`).
CERTIDAO_ROTINA_RE = re.compile(
    r"FGTS|\bCRF\b|fal[eê]ncia|recupera[cç][aã]o judicial|concordata|\bCNDT\b|trabalhist|RFB|PGFN|federal"
    r"|estadual|distrital|municipal|fazenda|tribut|\bCNPJ\b|SICAF|\bCEIS\b|\bCNEP\b|CADIN|san[cç][oõ]|inid[oô]ne"
    r"|improbidade|impedid|cadastro|inscri[cç][aã]o|certid[aã]o negativa|regularidade",
    re.IGNORECASE,
)
NAO_APROFUNDADA_RE = re.compile(r"n[ãa]o aprofundada|n[ãa]o avaliada em profundidade", re.IGNORECASE)


def estimar_nivel(item: dict) -> tuple[str, str | None]:
    """Nível e grupo de uma pendência sem `nivel` (análise antiga), pela mesma régua do contrato.

    Serve para contar avisos antes/depois; não substitui o `nivel` que a análise nova grava.
    """
    if item.get("nivel") in NIVEIS_PENDENCIA:
        return item["nivel"], item.get("grupo_aviso")
    rotulo = str(item.get("rotulo") or item.get("exigencia") or "")
    if DECLARACAO_RE.search(rotulo):
        return "rotina", "declaracoes"
    decisiva = NUNCA_ROTINA_RE.search(rotulo) and not SICAF_RE.search(rotulo)
    if decisiva:
        return ("atencao" if item.get("situacao") == "atende" else "inabilita"), None
    if CERTIDAO_ROTINA_RE.search(rotulo):
        if item.get("situacao") in ("nao_atende", "parcial"):
            return "atencao", None
        return "rotina", "certidoes_rotina"
    return ("inabilita" if item.get("risco_principal") else "atencao"), None


def resumo_pendencias(hab: dict) -> list[dict]:
    """Por empresa aprofundada: pendências a fazer por nível e quantas linhas o card mostra com o agrupamento."""
    saida = []
    for emp in hab.get("empresas") or []:
        if not isinstance(emp, dict):
            continue
        if NAO_APROFUNDADA_RE.search(f"{emp.get('resumo') or ''} {emp.get('resultado') or ''}"):
            continue
        itens = [x for x in emp.get("exigencias") or [] if isinstance(x, dict) and a_fazer(x)]
        contagem = {n: 0 for n in NIVEIS_PENDENCIA}
        grupos: dict[str, list[str]] = {g: [] for g in GRUPOS_AVISO}
        destacadas = []
        estimado = False
        for x in itens:
            estimado = estimado or x.get("nivel") not in NIVEIS_PENDENCIA
            nivel, grupo = estimar_nivel(x)
            contagem[nivel] += 1
            if nivel == "rotina" and grupo in grupos:
                grupos[grupo].append(str(x.get("rotulo") or x.get("id")))
            else:
                destacadas.append((NIVEIS_PENDENCIA.index(nivel), x.get("ordem_edital") or 999, nivel, x))
        destacadas.sort(key=lambda t: (t[0], t[1]))
        linhas = [f"[{n}] {x.get('id') or ''} {x.get('rotulo') or ''}".strip() for _, _, n, x in destacadas]
        if grupos["certidoes_rotina"]:
            linhas.append(f"Certidões de rotina: {len(grupos['certidoes_rotina'])} a emitir/renovar")
        if grupos["declaracoes"]:
            linhas.append(f"Declarações a gerar ({len(grupos['declaracoes'])})")
        saida.append({
            "empresa": emp.get("empresa"), "a_fazer": len(itens), "por_nivel": contagem,
            "linhas_card": len(linhas), "linhas": linhas, "grupos": grupos, "nivel_estimado": estimado,
            "inabilita": [x.get("id") for _, _, n, x in destacadas if n == "inabilita"],
        })
    return saida


def _validar_textos_sem_codigo(hab: dict) -> list[str]:
    """O `id` vai só em campo de referência; texto que o card mostra a pessoas não leva `hab-NNN` (análise nova)."""
    empresas = [e for e in hab.get("empresas") or [] if isinstance(e, dict)]
    if not any(isinstance(x, dict) and "nivel" in x for e in empresas for x in e.get("exigencias") or []):
        return []
    erros: list[str] = []
    textos = [("resultado", hab.get("resultado"))]
    for e, emp in enumerate(empresas):
        textos.append((f"empresas[{e}].resumo", emp.get("resumo")))
        textos += [(f"empresas[{e}].pendencias[{i}]", t.get("texto") if isinstance(t, dict) else t)
                   for i, t in enumerate(emp.get("pendencias") or [])]
        for i, x in enumerate(emp.get("exigencias") or []):
            if isinstance(x, dict):
                acao = x.get("acao") if isinstance(x.get("acao"), dict) else {}
                textos += [(f"empresas[{e}].exigencias[{i}].motivo", x.get("motivo")),
                           (f"empresas[{e}].exigencias[{i}].acao.o_que", acao.get("o_que"))]
    for nome, texto in textos:
        if isinstance(texto, str) and CODIGO_PENDENCIA_RE.search(texto):
            erros.append(f"{nome}: tire o código interno ({CODIGO_PENDENCIA_RE.search(texto).group(0)}) do texto; "
                         "cite a exigência pelo rótulo")
    return erros


def _validar_referencias(hab: dict) -> list[str]:
    """`pendencias[]` como `{ref}` ou `{ref: null, texto, nivel}` e `ultima_conferencia.ainda_pendentes_ref`."""
    erros: list[str] = []
    todos_ids: set[str] = set()
    for e, emp in enumerate(hab.get("empresas") or []):
        if not isinstance(emp, dict):
            continue
        exigencias = [x for x in emp.get("exigencias") or [] if isinstance(x, dict)]
        ids = {x.get("id") for x in exigencias if _texto(x.get("id"))}
        todos_ids |= ids
        usa_nivel = any("nivel" in x for x in exigencias)
        vistos: set[str] = set()
        for i, p in enumerate(emp.get("pendencias") or []):
            nome = f"empresas[{e}].pendencias[{i}]"
            if isinstance(p, str):
                if usa_nivel:
                    erros.append(f"{nome}: em análise nova use {{\"ref\": \"hab-NNN\"}} ou {{\"ref\": null, \"texto\", \"nivel\"}}")
                continue
            if not isinstance(p, dict):
                erros.append(f"{nome}: deve ser objeto {{ref}} ou texto (legado)")
                continue
            ref = p.get("ref")
            if ref is None:
                if not _texto(p.get("texto")):
                    erros.append(f"{nome}: pendência sem ref precisa de texto")
                if p.get("nivel") not in NIVEIS_PENDENCIA:
                    erros.append(f"{nome}: pendência sem ref precisa de nivel ({', '.join(NIVEIS_PENDENCIA)})")
            elif not isinstance(ref, str) or ref not in ids:
                erros.append(f"{nome}: ref {ref!r} não é id de exigência desta empresa")
            elif ref in vistos:
                erros.append(f"{nome}: ref '{ref}' repetida; cada pendência aparece uma vez")
            else:
                vistos.add(ref)
    conferencia = hab.get("ultima_conferencia")
    refs = conferencia.get("ainda_pendentes_ref") if isinstance(conferencia, dict) else None
    if refs is not None:
        if not isinstance(refs, list):
            erros.append("ultima_conferencia.ainda_pendentes_ref deve ser lista de ids")
        else:
            for ref in refs:
                if not isinstance(ref, str) or ref not in todos_ids:
                    erros.append(f"ultima_conferencia.ainda_pendentes_ref: {ref!r} não é id de exigência")
    return erros


BASTIDOR_BUSCA_RE = re.compile(
    r"\brodada\b|ferramenta|pagin[ae]|\bdevolveu\b|\bretornou\b|foram lidos|\bbusca por\b|\bd\d{2,}\b", re.IGNORECASE
)
CONTAGEM_PENDENCIAS_RE = re.compile(
    r"\b\d+\s+(?:pend[êe]ncias?|exig[êe]ncias?\s+(?:a fazer|pendentes?|em aberto)|inabilit\w*|de aten[çc][ãa]o|de rotina|a fazer)\b",
    re.IGNORECASE,
)
ATO_SOCIETARIO_RE = re.compile(
    r"ato constitutivo|contrato social|estatuto|altera[çc][ãa]o contratual|consolida[çc][ãa]o contratual|ato societ", re.IGNORECASE
)
PROVA_INEXISTENCIA_RE = re.compile(
    r"n[ãa]o (?:existe|est[áa] registrad|foi registrad|consta (?:da|na) junta)|inexistente|sem registro", re.IGNORECASE
)
ACERVO_PROFISSIONAL_RE = re.compile(r"\bCATs?\b|acervo t[ée]cnico|atestado|t[ée]cnico[- ]profissional", re.IGNORECASE)
PROFISSIONAL_FORA_QUADRO_RE = re.compile(
    r"(?:n[ãa]o|nenhum\w*(?: dos \w+)?)\s+(?:consta\w*|[ée]|s[ãa]o|est[áa]\w*|aparece\w*|figura\w*)\s+"
    r"(?:mais\s+)?(?:como\s+|entre\s+(?:os\s+)?|no\s+)?(?:o\s+|um\s+)?"
    r"(?:RTs?\b|respons[áa]ve(?:l|is)\s+t[ée]cnic|quadro)",
    re.IGNORECASE,
)
CAMPOS_REFERENCIA = {"id", "ref", "ainda_pendentes_ref", "caminho", "arquivos", "tipo"}


def textos_com_codigo(dados, caminho: str = "") -> list[str]:
    """Textos (fora dos campos de referência) com `hab-NNN`, `H-18` ou `P-3`: o card não retira esses códigos."""
    erros = []
    if isinstance(dados, dict):
        for k, v in dados.items():
            if k not in CAMPOS_REFERENCIA:
                erros += textos_com_codigo(v, f"{caminho}.{k}" if caminho else k)
    elif isinstance(dados, list):
        for i, v in enumerate(dados):
            erros += textos_com_codigo(v, f"{caminho}[{i}]")
    elif isinstance(dados, str) and CODIGO_PENDENCIA_RE.search(dados):
        erros.append(
            f"{caminho}: tire o código interno ({CODIGO_PENDENCIA_RE.search(dados).group(0)}) do texto; "
            "cite a exigência pelo nome"
        )
    return erros


def _empresa_usa_nivel(emp: dict) -> bool:
    return any(isinstance(x, dict) and "nivel" in x for x in emp.get("exigencias") or [])


def contagem_na_prosa(textos) -> list[str]:
    """Prosa sem número de pendências: só a tela conta (checklist, depois do lance)."""
    erros = []
    for nome, texto in textos:
        achado = CONTAGEM_PENDENCIAS_RE.search(texto) if isinstance(texto, str) else None
        if achado:
            erros.append(
                f"{nome}: tire o número de pendências (\"{achado.group(0)}\"); a tela conta com a regra dela. "
                "Diga o que decide pelo rótulo curto"
            )
    return erros


def _textos_prosa_habilitacao(hab: dict) -> list:
    textos = [("resultado", hab.get("resultado"))]
    for e, emp in enumerate(hab.get("empresas") or []):
        if not isinstance(emp, dict) or not _empresa_usa_nivel(emp):
            continue
        textos += [(f"empresas[{e}].resumo", emp.get("resumo")), (f"empresas[{e}].resultado", emp.get("resultado"))]
        conf = emp.get("ultima_conferencia")
        if isinstance(conf, dict):
            textos.append((f"empresas[{e}].ultima_conferencia.resumo", conf.get("resumo")))
    if not any(_empresa_usa_nivel(e) for e in hab.get("empresas") or [] if isinstance(e, dict)):
        return []
    return textos


def _validar_ato_societario(hab: dict) -> list[str]:
    """Ato societário só é `inabilita` com prova, no motivo, de que o ato exigido não existe ou não está registrado."""
    erros = []
    for e, emp in enumerate(hab.get("empresas") or []):
        if not isinstance(emp, dict):
            continue
        for i, x in enumerate(emp.get("exigencias") or []):
            if not isinstance(x, dict) or x.get("nivel") != "inabilita" or not a_fazer(x):
                continue
            if ATO_SOCIETARIO_RE.search(str(x.get("rotulo") or "")) and not PROVA_INEXISTENCIA_RE.search(str(x.get("motivo") or "")):
                erros.append(
                    f"empresas[{e}].exigencias[{i}] ({x.get('rotulo')}): ato societário está em registro público; use "
                    "nivel \"atencao\" com a ação de pedir a certidão na Junta, ou prove no motivo que o ato não existe "
                    "ou não está registrado"
                )
    return erros


def _validar_pesquisa_incompleta(hab: dict) -> list[str]:
    """`pesquisa_incompleta[].motivo` diz o efeito para quem lê, sem código nem bastidor da busca."""
    erros = []
    for i, item in enumerate(hab.get("pesquisa_incompleta") or []):
        motivo = item.get("motivo") if isinstance(item, dict) else None
        if not isinstance(motivo, str):
            continue
        nome = f"pesquisa_incompleta[{i}].motivo"
        if CODIGO_PENDENCIA_RE.search(motivo):
            erros.append(f"{nome}: tire o código interno ({CODIGO_PENDENCIA_RE.search(motivo).group(0)}) do texto")
        achado = BASTIDOR_BUSCA_RE.search(motivo)
        if achado:
            erros.append(
                f"{nome}: tire o bastidor da busca (\"{achado.group(0)}\"); diga o que ficou sem conferir e o efeito, "
                "ex.: \"Atestados de disjuntor conferidos só em parte no Cérebro; pode haver prova não lida\""
            )
    return erros


def validar_habilitacao(hab: dict) -> list[str]:
    erros: list[str] = (
        _validar_rotulos_entre_empresas(hab) + _validar_textos_sem_codigo(hab) + _validar_referencias(hab)
        + _validar_pesquisa_incompleta(hab) + _validar_ato_societario(hab)
        + contagem_na_prosa(_textos_prosa_habilitacao(hab))
    )
    for e, empresa in enumerate(hab.get("empresas") or []):
        exigencias = empresa.get("exigencias") or []
        erros += _validar_itens(exigencias, f"empresas[{e}].exigencias")
        erros += _validar_niveis(empresa, e)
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


def _chave_titulo(texto) -> str:
    return " ".join(str(texto or "").lower().split()).rstrip(".")


def _validar_conclusao_tecnica(tec: dict) -> list[str]:
    erros: list[str] = []
    conclusao = tec.get("conclusao")
    if conclusao is None:
        return erros
    if not isinstance(conclusao, dict):
        return ["conclusao deve ser objeto JSON"]
    refs_ressalvas: set = set()
    refs_por_titulo = {
        _chave_titulo(a.get("titulo")): a.get("ref")
        for a in conclusao.get("atencao") or []
        if isinstance(a, dict) and isinstance(a.get("titulo"), str) and isinstance(a.get("ref"), str)
    }
    ressalvas = conclusao.get("ressalvas")
    if ressalvas is not None:
        if not isinstance(ressalvas, list):
            erros.append("conclusao.ressalvas deve ser lista")
        else:
            for i, item in enumerate(ressalvas):
                nome = f"conclusao.ressalvas[{i}]"
                if isinstance(item, dict):
                    texto, ref = item.get("texto"), item.get("ref")
                    if not (isinstance(ref, str) and REF_PENDENCIA_RE.match(ref)):
                        erros.append(f"{nome}.ref deve ser o id da pendência na habilitação (ex.: hab-019)")
                    elif ref in refs_ressalvas:
                        erros.append(f"{nome}.ref '{ref}' repetida; uma ressalva por pendência")
                    refs_ressalvas.add(ref)
                    sobra = set(item) - {"texto", "ref"}
                    if sobra:
                        erros.append(
                            f"{nome}: objeto só com texto e ref (sobrou {', '.join(sorted(sobra))}); "
                            "o_que_fazer e fonte vão em conclusao.atencao[]"
                        )
                elif isinstance(item, str):
                    texto = item
                    ref_atencao = refs_por_titulo.get(_chave_titulo(item))
                    if ref_atencao:
                        erros.append(
                            f"{nome} é a pendência {ref_atencao} de conclusao.atencao[]; grave {{\"texto\", \"ref\": \"{ref_atencao}\"}}"
                        )
                else:
                    erros.append(f"{nome} deve ser texto ou {{texto, ref}} quando vier de uma exigência")
                    continue
                if not isinstance(texto, str) or not texto.strip():
                    erros.append(f"{nome} vazio")
                elif len(texto) > RESSALVA_TEXTO_MAX:
                    erros.append(f"{nome} com mais de {RESSALVA_TEXTO_MAX} caracteres")
            if ressalvas:
                for i, a in enumerate(conclusao.get("atencao") or []):
                    ref = a.get("ref") if isinstance(a, dict) else None
                    if isinstance(ref, str) and REF_PENDENCIA_RE.match(ref) and ref not in refs_ressalvas:
                        erros.append(
                            f"conclusao.atencao[{i}] aponta {ref}, mas nenhuma ressalva traz essa ref: grave a ressalva "
                            f"dessa pendência como {{\"texto\", \"ref\": \"{ref}\"}} (troque a string que fala dela)"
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
                ref = item.get("ref")
                if ref is not None and not (isinstance(ref, str) and REF_PENDENCIA_RE.match(ref)):
                    erros.append(f"{nome}.ref deve ser o id da pendência na habilitação (ex.: hab-019)")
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


def _validar_refs_tecnica(tec: dict, pasta_agente: Path | None) -> list[str]:
    """`ref` de `conclusao.atencao[]` e `conclusao.ressalvas[]` existe em `analise/habilitacao.json` (quando há)."""
    caminho = pasta_agente / "analise" / "habilitacao.json" if pasta_agente else None
    conclusao = tec.get("conclusao")
    if not caminho or not caminho.exists() or not isinstance(conclusao, dict):
        return []
    try:
        hab = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    ids = {
        x.get("id")
        for e in (hab.get("empresas") or [] if isinstance(hab, dict) else [])
        if isinstance(e, dict)
        for x in e.get("exigencias") or []
        if isinstance(x, dict) and x.get("id")
    }
    if not ids:
        return []
    erros = []
    for campo in ("atencao", "ressalvas"):
        for i, item in enumerate(conclusao.get(campo) or []):
            ref = item.get("ref") if isinstance(item, dict) else None
            if isinstance(ref, str) and REF_PENDENCIA_RE.match(ref) and ref not in ids:
                erros.append(f"conclusao.{campo}[{i}].ref '{ref}' não existe em habilitacao.json")
    return erros


def _ler_habilitacao(pasta_agente: Path | None) -> dict:
    caminho = pasta_agente / "analise" / "habilitacao.json" if pasta_agente else None
    if not caminho or not caminho.exists():
        return {}
    try:
        hab = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return hab if isinstance(hab, dict) else {}


EMPRESAS_NOMES = {"AFORÇA", "AFORCA", "REALMAK", "NORTFORT", "UNA", "SUBLIME", "FORÇA"}


def termos_da_pendencia(rotulo: str) -> set[str]:
    """Siglas e nomes próprios do rótulo (CBMDF, CAT, Socomec), fora dos parênteses (nome só depois da 1ª palavra)."""
    texto = re.sub(r"\([^)]*\)", " ", str(rotulo or ""))
    palavras = re.findall(r"[A-Za-zÀ-ÿ0-9]+", texto)
    return {
        w for n, w in enumerate(palavras)
        if (SIGLA_RE.fullmatch(w) or (n and w[0].isupper() and len(w) >= 4))
        and w.upper() not in SIGLAS_COMUNS | EMPRESAS_NOMES
    }


def termos_das_pendencias(hab: dict, refs: set | None = None) -> dict[str, str]:
    """Termo -> rótulo das pendências `inabilita`/`atencao` a fazer (só as de `refs`, quando informado)."""
    saida: dict[str, str] = {}
    for emp in hab.get("empresas") or []:
        if not isinstance(emp, dict):
            continue
        for x in emp.get("exigencias") or []:
            if (isinstance(x, dict) and x.get("nivel") in ("inabilita", "atencao") and a_fazer(x)
                    and (refs is None or x.get("id") in refs)):
                for termo in termos_da_pendencia(x.get("rotulo")):
                    saida.setdefault(termo, str(x.get("rotulo")))
    return saida


def _checar_pendencia_repetida(textos, pasta_agente: Path | None, refs: set | None = None,
                               so_com_habilitacao: bool = False) -> list[str]:
    """Texto corrido de técnica e precificação não repete a pendência da habilitação: diz a contagem e aponta o Plano."""
    termos = termos_das_pendencias(_ler_habilitacao(pasta_agente), refs)
    if not termos:
        return []
    erros = []
    for nome, texto in textos:
        if not isinstance(texto, str):
            continue
        for frase in re.split(r"(?<=[.;!?])\s+", texto):
            if so_com_habilitacao and not re.search(r"habilita", frase, re.IGNORECASE):
                continue
            achados = [t for t in re.findall(r"[A-Za-zÀ-ÿ0-9]+", frase) if t in termos]
            if achados:
                erros.append(
                    f"{nome}: repete a pendência da habilitação ({termos[achados[0]]}) em \"{frase[:80]}\"; aponte o Plano "
                    "sem nomear a pendência e sem número (ex.: \"o preço só vale com as pendências que inabilitam "
                    "resolvidas; ver Plano\")"
                )
                break
    return erros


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
    erros += _validar_refs_tecnica(tec, pasta_agente)
    conclusao_tec = tec.get("conclusao") if isinstance(tec.get("conclusao"), dict) else {}
    refs_tec = {
        item.get("ref")
        for campo in ("atencao", "ressalvas")
        for item in conclusao_tec.get(campo) or []
        if isinstance(item, dict) and item.get("ref")
    }
    if refs_tec:
        erros += _checar_pendencia_repetida([("conclusao.resumo", conclusao_tec.get("resumo"))], pasta_agente, refs_tec)
    erros += contagem_na_prosa([("conclusao.resumo", conclusao_tec.get("resumo"))])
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
    textos = [("resumo", prec.get("resumo"))] + [
        (f"condicoes[{i}].texto", c.get("texto")) for i, c in enumerate(prec.get("condicoes") or []) if isinstance(c, dict)
    ]
    erros += textos_com_codigo(prec)
    erros += contagem_na_prosa(textos)
    erros += _checar_pendencia_repetida(textos, pasta_agente, so_com_habilitacao=True)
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
    topo = pasta.parent / "relatorio" / "topo.json"
    if topo.exists():
        dados_topo = json.loads(topo.read_text(encoding="utf-8"))
        saida["relatorio/topo.json"] = textos_com_codigo(dados_topo) + contagem_na_prosa(
            [("sintese", dados_topo.get("sintese"))]
            + [(f"motivos_nota[{i}].texto", m.get("texto")) for i, m in enumerate(dados_topo.get("motivos_nota") or [])
               if isinstance(m, dict)]
        )
    if "tecnica.json" in saida and "edital.json" in saida:
        saida["tecnica.json"] += validar_registro_no_relatorio(
            json.loads((pasta / "edital.json").read_text(encoding="utf-8")), pasta
        )
    if "habilitacao.json" in saida and "edital.json" in saida:
        saida["habilitacao.json"] += validar_risco_x_nivel(
            json.loads((pasta / "edital.json").read_text(encoding="utf-8")),
            json.loads((pasta / "habilitacao.json").read_text(encoding="utf-8")),
        )
    return saida


def validar_risco_x_nivel(edital: dict, hab: dict) -> list[str]:
    """Exigência com risco no edital (`atencao[].destino.ref`) não é rotina: o edital viu algo além de juntar."""
    if not isinstance(edital, dict) or not isinstance(hab, dict):
        return []
    refs = {
        (a.get("destino") or {}).get("ref")
        for a in edital.get("atencao") or []
        if isinstance(a, dict) and isinstance(a.get("destino"), dict) and a["destino"].get("tipo") == "exigencia"
    }
    erros = []
    for emp in hab.get("empresas") or []:
        if not isinstance(emp, dict):
            continue
        for x in emp.get("exigencias") or []:
            if isinstance(x, dict) and x.get("id") in refs and x.get("nivel") == "rotina" and a_fazer(x):
                erros.append(
                    f"{emp.get('empresa')} {x.get('id')} ({x.get('rotulo')}): o edital aponta risco nesta exigência, "
                    "então ela não é rotina; use nivel \"atencao\" (ou \"inabilita\") e diga no motivo o que vai além "
                    "de juntar o documento"
                )
    return erros


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "--pendencias":
        for arg in argv[1:]:
            caminho = Path(arg)
            caminho = caminho / "habilitacao.json" if caminho.is_dir() else caminho
            resumo = resumo_pendencias(json.loads(caminho.read_text(encoding="utf-8")))
            print(json.dumps({"arquivo": str(caminho), "empresas": resumo}, ensure_ascii=False, indent=1))
        return 0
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
