#!/usr/bin/env python3
"""Monta o ESQUELETO da parcial de habilitação de uma empresa a partir da ficha (modo ficha), sem o modelo escrever o JSON inteiro.

Uso (na pasta do agente `agents/analisador-edital`, onde estão `analise/` e `fontes/`):
  python3 montar_habilitacao.py <alias> [--pasta <pasta do agente>]

Lê, em `<pasta>`: `analise/edital.json`, `fontes/habilitacao/<alias>/comparacao.json` (a pesquisa, T1), `calculos.json`,
`downloads.json` (links dos originais) e, se existir, `revisao.json` (o que o T2 completou). Grava
`analise/habilitacao/<alias>.json` (o mesmo contrato do card) e `fontes/habilitacao/<alias>/cautela.json`.

O que o script decide sozinho (nenhum modelo): uma linha de saída por linha da pesquisa (nunca funde), todos os campos que vêm
do edital (rótulo, exigência, fonte, grupo, item, ordem, etapa, momento, entrega), a situação pelo resultado da pesquisa e
pelas contas de `calcular_ficha.py`, o link e a prova a partir do documento e da página, nível, ação e justificativa
padrão, e a regra de cautela (linha com ação pendente nunca fica `atende`; ver cautela.py).
O que o T2 completa em `revisao.json`: só o texto que o script não sabe (motivo, prova_itens, ação, justificativa, parecer) e a
situação das linhas que abriu no original. Em `revisao.json` a situação só pode ficar igual ou mais restrita que a calculada;
subir `nao_responde` para `atende` exige `prova_original: {documento, pagina}`.

`comparacao.json` (por linha, além de `id`, `resultado`, `documento`, `pagina`, `valor`, `abrir`; os demais campos são opcionais):
  rotulo (parte do rótulo da linha desdobrada), exigencia, fonte (da linha desdobrada), documento_nome, documentos[{documento,pagina,nome}],
  curta (prova curta até 110), validade (AAAA-MM-DD, certidão) + emitivel_na_hora, pendencia{tipo,o_que,onde,quem,ate} com
  tipo em consultar|visto|prazo|condicionada|decidir|terceiro|emitir|assinar, etapa_envio, momento, entrega.
`resultado`: atende | so_emitir | declaracao | parcial | falta | nao_responde.

`revisao.json`: {"empresa": {"aderencia","resumo","resultado","parecer":[{rotulo,texto}],"perguntas_tecnico","pesquisa_incompleta",
"mais_aderente"}, "linhas": {"hab-013-01": {"situacao","nivel","motivo","prova","prova_itens","prova_curta","acao","justificativa",
"entrega","etapa_envio","momento","bloqueia","risco_inabilitacao","validade","prova_original"}}}.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import calcular_ficha  # noqa: E402
import cautela  # noqa: E402
import conferir_cobertura  # noqa: E402

RESULTADO_TETO = {"atende": "atende", "so_emitir": "atende", "declaracao": "atende", "parcial": "parcial",
                  "falta": "parcial", "nao_responde": "verificar"}
TIPO_ACAO = {"consultar": "consultar", "visto": "emitir", "prazo": "decidir", "condicionada": "decidir",
             "decidir": "decidir", "terceiro": "localizar_prova", "emitir": "emitir", "assinar": "emitir"}
NIVEL_FALTA_DO_NIVEL = {"rotina": "emitir", "atencao": "terceiro", "inabilita": "sem_saida"}
EFEITO_PONTOS = {"emitir": 0, "terceiro": -8, "sem_saida": -30}
EFEITO_NOTA = {
    "emitir": "Não tira ponto: é só emitir, assinar ou juntar.",
    "terceiro": "Tira 8 pontos de \"Podemos participar?\" até a prova existir.",
    "sem_saida": "Limita o total da nota a 20 e zera \"Podemos participar?\" enquanto não houver saída.",
}
MOMENTOS = {"ate_convocacao": "Na convocação — ", "contrato": "Antes do contrato — ", "diligencia": "Em diligência — ",
            "orientacao": "Orientação — "}
GRUPOS = ("juridica", "fiscal", "trabalhista", "economico_financeira", "tecnica")
NOME_GRUPO = {"juridica": "jurídica", "fiscal": "fiscal", "trabalhista": "trabalhista",
              "economico_financeira": "contábil", "tecnica": "técnica"}
DECLARACAO_RE = re.compile(r"\bdeclara[cç](?:[aã]o|[oõ]es)\b", re.IGNORECASE)
CONTRATO_RE = re.compile(r"antes (?:de|da|do) (?:assin|iniciar|in[ií]cio|contrat)|na assinatura|ap[óo]s a assinatura|na execu[cç][aã]o|"
                         r"cobrado na execu", re.IGNORECASE)
SESSAO_RE = re.compile(r"junto com a proposta|na proposta inicial|antes da sess[aã]o|com a proposta inicial", re.IGNORECASE)
PAGINA_RE = re.compile(r"\s*\((?:p\.|pp\.|págs?\.)\s*[\d, e-]+\)|\s*\bp\.\s*\d+(?:\s*(?:e|a|-)\s*\d+)?", re.IGNORECASE)
CLAUSULA_RE = re.compile(
    r"\b(?:ite(?:m|ns)|subite(?:m|ns)|cl[aá]usulas?|se[cç][aã]o|anexos?|edital|TR|ETP|NT)\s+(?:[IVXL]+\b|\d+(?:\.\d+)*)"
    r"|(?<![\d.,])\d{1,2}\.\d{1,2}(?:\.\d{1,2})*(?![\d.,])|\bn[º°o]\.?\s*\d+[\d./-]*|\bhab-\d+(?:-\d+)?\b", re.IGNORECASE)
SO_DECLARACAO_RE = re.compile(r"^\s*(?:uma\s+|a\s+)?declara[cç](?:[aã]o|[oõ]es)\b", re.IGNORECASE)
DECLARACAO_DE_TERCEIRO_RE = re.compile(r"fabricante|emitid[ao]|expedid[ao]|fornecid[ao]|cliente|terceiro|seguradora|cart[oó]rio", re.IGNORECASE)
GUIA = {"consultar": "consulta", "visto": "visto do conselho", "prazo": "prazo depois da assinatura",
        "condicionada": "declaração condicionada", "decidir": "decisão", "terceiro": "documento de terceiro"}


def _json(caminho: Path, padrao=None):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def _corta(texto: str, limite: int) -> str:
    texto = re.sub(r"\s+", " ", str(texto or "")).strip()
    if len(texto) <= limite:
        return texto
    corte = texto[: limite - 1].rsplit(" ", 1)[0].rstrip(" ,;:.")
    return corte + "…"


def _leitura(texto: str) -> str:
    """Texto de leitura do card: sem cláusula, número de documento nem código da exigência (ficam em `fonte` e na prova)."""
    texto = PAGINA_RE.sub("", str(texto or ""))
    texto = CLAUSULA_RE.sub("", texto)
    texto = re.sub(r"\b[\w./-]+\.(?:json|html|xlsx|md|pdf|docx?)\b", "", texto, flags=re.IGNORECASE)
    texto = re.sub(r"\(\s*[,;e ]*\)", "", texto)
    return re.sub(r"\s+([,.;:])", r"\1", re.sub(r"\s{2,}", " ", texto)).strip(" ,;:")


def _frase(texto: str, limite: int) -> str:
    """Primeira frase do texto, sem referência de página nem cláusula, no limite."""
    texto = _leitura(texto)
    texto = re.split(r"(?<=[.;])\s", texto.strip(), maxsplit=1)[0]
    return _corta(texto.rstrip(".;"), limite)


def _validador():
    caminho = AQUI.parent.parent / "analisar-edital" / "scripts" / "validar_card.py"
    if not caminho.exists():
        return None
    spec = importlib.util.spec_from_file_location("validar_card_habilitacao", caminho)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def base_do_edital(edital: dict, ident: str) -> dict | None:
    m = re.match(r"^(hab-\d+)(?:-\d+)?$", ident)
    if m:
        return next((h for h in edital.get("habilitacao") or [] if h.get("id") == m.group(1)), None)
    m = re.match(r"^decl-(\d+)$", ident)
    decls = edital.get("declaracoes") or []
    if m and 0 < int(m.group(1)) <= len(decls):
        d = decls[int(m.group(1)) - 1]
        texto = str(d.get("declaracao") or "")
        return {"id": ident, "rotulo": _corta(_leitura(texto.split(" (")[0]), 100), "grupo": "juridica", "exigencia": texto,
                "fonte": d.get("fonte") or "", "observacao": ""}
    return None


def momento_e_etapa(base: dict, lin: dict) -> tuple[str, str]:
    texto = f"{base.get('observacao') or ''} {base.get('exigencia') or ''}"
    momento = lin.get("momento") or ("contrato" if CONTRATO_RE.search(texto) else "ate_convocacao")
    etapa = lin.get("etapa_envio") or ("sessao" if SESSAO_RE.search(texto) else "habilitacao")
    return momento, etapa


def entrega_padrao(momento: str, etapa: str) -> str:
    if momento == "contrato":
        return "na assinatura do contrato"
    if etapa == "sessao":
        return "junto com a proposta"
    return "quando o pregoeiro pedir a habilitação"


def item_do_edital(fonte: str) -> str:
    texto = re.sub(r"^Edital\s+", "", str(fonte or "").strip())
    return _corta(re.split(r"\s\(|;", texto, maxsplit=1)[0], 80)


def copias(lin: dict, links: dict, nomes: dict) -> str:
    docs = []
    if lin.get("documento"):
        docs.append({"documento": lin["documento"], "nome": lin.get("documento_nome")})
    docs += [d for d in lin.get("documentos") or [] if isinstance(d, dict) and d.get("documento")]
    partes, vistos = [], set()
    for d in docs:
        url = links.get(d["documento"])
        if not url or url in vistos:
            continue
        vistos.add(url)
        nome = d.get("nome") or nomes.get(d["documento"]) or "Documento da empresa"
        partes.append(f"{nome} {url}")
    return "Cópias: " + "; ".join(partes) if partes else ""


def situacao_pela_pesquisa(lin: dict, calculo: dict | None, sessao: str | None) -> tuple[str, dict]:
    """(situação, extras): o teto vem do resultado da pesquisa e das contas; nunca do texto."""
    teto = RESULTADO_TETO.get(lin.get("resultado"), "verificar")
    extras: dict = {}
    if calculo:
        resultado = calculo.get("resultado")
        if resultado != "atende":
            teto = cautela.limitar(teto, "parcial")
        extras["calculo"] = calculo
    if "validade" in lin and sessao:
        saida = calcular_ficha.certidoes({"sessao": sessao, "linhas": [{
            "chave": lin.get("id"), "documento": lin.get("documento"), "validade": lin.get("validade"),
            "emitivel_na_hora": bool(lin.get("emitivel_na_hora", True))}]})["linhas"][0]
        extras["certidao"] = saida
        if saida["situacao"] == "vencida_nao_emitivel_na_hora":
            teto = cautela.limitar(teto, "parcial")
        elif saida["situacao"] == "validade_nao_lida":
            teto = cautela.limitar(teto, "verificar")
    return teto, extras


def montar_linha(base: dict, lin: dict, ordem: int, ctx: dict, rev: dict) -> tuple[dict, dict]:
    ident = lin["id"]
    sufixo = lin.get("rotulo")
    rotulo = base.get("rotulo") if not sufixo or sufixo == base.get("rotulo") else f"{base.get('rotulo')} — {sufixo}"
    exigencia = lin.get("exigencia") or base.get("exigencia") or ""
    fonte = lin.get("fonte") or base.get("fonte") or ""
    momento, etapa = momento_e_etapa(base, lin)
    calculo = ctx["quantidades"].get(ident)
    teto, extras = situacao_pela_pesquisa(lin, calculo, ctx["sessao"])
    pend = lin.get("pendencia") if isinstance(lin.get("pendencia"), dict) else None

    # --- situação: a revisão só restringe (ou sobe nao_responde com prova do original)
    situacao = teto
    pedida = rev.get("situacao")
    if pedida in cautela.ORDEM:
        if cautela.ORDEM[pedida] <= cautela.ORDEM[teto]:
            situacao = pedida
        elif lin.get("resultado") == "nao_responde" and isinstance(rev.get("prova_original"), dict) \
                and rev["prova_original"].get("documento") and rev["prova_original"].get("pagina"):
            situacao = cautela.limitar(pedida, "atende")

    # --- ação, motivo, prova
    acao = rev.get("acao") if isinstance(rev.get("acao"), dict) else None
    if acao is None and pend:
        acao = {"o_que": _corta(pend.get("o_que") or "", 120), "quem": pend.get("quem") or "Equipe de licitações",
                "ate": pend.get("ate") or "", "tipo": TIPO_ACAO.get(pend.get("tipo"), "decidir"), "onde": pend.get("onde") or ""}
    certidao = extras.get("certidao")
    if acao is None and certidao and certidao["situacao"] in ("vence_antes_da_sessao", "vencida_nao_emitivel_na_hora"):
        emitir = certidao["situacao"] == "vence_antes_da_sessao"
        acao = {"o_que": "Emitir a certidão pela internet antes da sessão." if emitir else "Providenciar a certidão; não sai pela internet.",
                "quem": "Equipe de licitações", "ate": "", "tipo": "emitir" if emitir else "decidir", "onde": ""}
    acao_generica = acao is not None and rev.get("acao") is None and pend is None and certidao is None
    if acao is None and lin.get("resultado") in ("so_emitir", "declaracao"):
        acao_generica = True
        declaracao = lin.get("resultado") == "declaracao" or bool(DECLARACAO_RE.search(f"{rotulo} {exigencia}"))
        acao = {"o_que": "Gerar e assinar a declaração do modelo." if declaracao else "Emitir ou juntar o documento antes de entregar.",
                "quem": "Equipe de licitações", "ate": "", "tipo": "emitir", "onde": ""}

    valor = lin.get("valor") or ""
    curta = rev.get("prova_curta") or _leitura(lin.get("curta") or "") or _frase(valor, 110)
    motivo = rev.get("motivo")
    if motivo is None:
        if calculo and calculo.get("requerido") is not None and calculo.get("resultado") != "atende":
            falta = (calculo["requerido"] or 0) - (calculo.get("provado") or 0)
            motivo = _corta(f"Provado {calculo.get('provado')} de {calculo['requerido']} {calculo.get('unidade', '')}; falta {max(falta, 0)}.", 120)
        elif pend:
            motivo = _corta(_leitura(pend.get("o_que") or ""), 120)
        elif lin.get("resultado") == "nao_responde":
            motivo = "A ficha não responde; falta conferir o original."
        elif lin.get("resultado") == "falta":
            motivo = "Não consta no acervo; falta localizar ou emitir."
        else:
            motivo = _frase(valor, 120)

    # --- regra de cautela (final, sobre o texto que ficou)
    final, motivos = cautela.aplicar(situacao, pend, valor, motivo, curta, (acao or {}).get("o_que"))
    cautelada = final != situacao
    situacao = final
    if cautelada and not rev.get("motivo"):
        rotulo_pend = GUIA.get(motivos[0]["tipo"], "ação") if motivos else "ação"
        trecho = motivos[0]["trecho"]
        frase = next((f for f in re.split(r"(?<=[.;])\s", f"{valor} {exigencia}") if trecho.lower()[:30] in f.lower()), "")
        motivo = _corta(f"Ação pendente ({rotulo_pend}): {_frase((pend or {}).get('o_que') or frase or trecho, 90)}.", 120)
    if cautelada and (acao is None or acao_generica):
        acao = {"o_que": _corta(f"Concluir a {GUIA.get(motivos[0]['tipo'], 'ação')} pendente antes de entregar.", 120),
                "quem": "Equipe de licitações", "ate": "", "tipo": TIPO_ACAO.get(motivos[0]["tipo"], "decidir"), "onde": ""}

    if calculo and calculo.get("referencia_edital"):
        ref = calculo["referencia_edital"]
        fonte = ref["fonte"]
        exigencia += " " + calcular_ficha.texto_minimo(calculo)
        if ref.get("divergencia"):
            exigencia += " " + ref["divergencia"]
        if calculo.get("depende_interpretacao"):
            situacao = "verificar"
            motivo = f"Comprovado {calculo['provado']}. Confirmar se o mínimo é {calculo['requerido']} ou {ref['minimo_alternativo']}."
            acao = {"o_que": motivo, "quem": "Equipe de licitações", "ate": "", "tipo": "decidir", "onde": ""}
        elif calculo.get("resultado") != "atende":
            situacao = cautela.limitar(situacao, "parcial")

    # --- nível e agrupamento
    a_fazer = situacao != "atende" or bool(acao)
    grupo = base.get("grupo") or "juridica"
    nivel = rev.get("nivel")
    grupo_aviso = rev.get("grupo_aviso")
    if a_fazer and nivel is None:
        if situacao == "atende":
            nivel = "rotina"
        elif calculo and grupo == "tecnica" and situacao != "atende":
            nivel = "inabilita"
        elif certidao and situacao == "parcial":
            nivel = "atencao"
        elif lin.get("resultado") in ("so_emitir", "declaracao") or (pend and pend.get("tipo") in ("assinar", "condicionada")
                                                                      and DECLARACAO_RE.search(f"{rotulo} {exigencia}")):
            nivel = "rotina"
        else:
            nivel = "atencao"
    if nivel in ("inabilita", "atencao") and a_fazer and not motivo:
        motivo = "Falta conferir a prova."
    if nivel == "rotina" and grupo_aviso is None:
        grupo_aviso = "declaracoes" if DECLARACAO_RE.search(f"{rotulo} {exigencia}") else "certidoes_rotina"
    if (nivel == "atencao" and SO_DECLARACAO_RE.search(exigencia) and not DECLARACAO_DE_TERCEIRO_RE.search(exigencia)
            and "nivel" not in rev):
        nivel, grupo_aviso = "rotina", "declaracoes"  # declaração que a própria empresa assina é só emitir (0 ponto), mesmo condicionada
    if base["id"] in ctx["risco"] and nivel == "rotina" and a_fazer:
        nivel, grupo_aviso = "atencao", None  # o edital aponta risco nesta exigência: não é rotina

    prova = rev.get("prova")
    if prova is None:
        corpo = f"- {_corta(sufixo or base.get('rotulo') or rotulo, 40)}: {valor}".strip() if valor else ""
        cop = copias(lin, ctx["links"], ctx["nomes"])
        prova = "\n".join(p for p in (corpo, cop) if p)
    prova_itens = rev.get("prova_itens")
    if prova_itens is None and calculo and calculo.get("requerido") is not None and nivel == "inabilita":
        prova_itens = [
            {"rotulo": "Comprovado no acervo", "texto": _corta(f"{calculo.get('provado')} de {calculo['requerido']} {calculo.get('unidade', '')}, "
                                                             "com atestado e CAT ou ART.", 160)},
            {"rotulo": "O que falta", "texto": _corta(f"{max((calculo['requerido'] or 0) - (calculo.get('provado') or 0), 0)} "
                                                       f"{calculo.get('unidade', '')} com atestado, quantidade e CAT ou ART.", 160)},
        ]

    saida = {
        "id": ident, "rotulo": rotulo, "exigencia": exigencia, "fonte": fonte, "situacao": situacao, "prova": prova,
        "validade": rev.get("validade", (lin.get("validade") or "")), "grupo": grupo, "motivo": motivo if (a_fazer or situacao != "atende") else (rev.get("motivo") or ""),
        "prova_curta": curta, "entrega": rev.get("entrega") or lin.get("entrega") or entrega_padrao(momento, etapa),
        "etapa_envio": rev.get("etapa_envio") or etapa, "ordem_edital": ordem, "item_edital": item_do_edital(fonte),
        "bloqueia": bool(rev.get("bloqueia", False)), "momento": rev.get("momento") or momento,
        "risco_inabilitacao": bool(rev.get("risco_inabilitacao", a_fazer)), "depende_lance": bool(rev.get("depende_lance", False)),
    }
    if prova_itens:
        saida["prova_itens"] = prova_itens
    if nivel:
        saida["nivel"] = nivel
    if acao:
        saida["acao"] = acao
    if a_fazer and nivel:
        nf = NIVEL_FALTA_DO_NIVEL[nivel]
        just = {
            "nivel_falta": nf, "edital_pede": _corta(re.sub(r"\bhab-\d+(?:-\d+)?\b", "", (
                f"Com risco apontado no edital: {exigencia[:1].lower()}{exigencia[1:]}" if nf == "terceiro" and SO_DECLARACAO_RE.search(exigencia) else exigencia)), 600),
            "nivel_minimo": (f"{calculo['requerido']} {calculo.get('unidade', '')}".strip() if calculo and calculo.get("requerido") is not None
                             else "O edital não fixa mínimo além de apresentar o documento."),
            "temos": _corta(_leitura(valor) or "Nada localizado no acervo.", 400),
            "falta": _corta(motivo, 200),
            "como_resolver": [(acao or {}).get("o_que") or "Localizar o documento no acervo e juntar."],
            "efeito_pontos": EFEITO_PONTOS[nf], "efeito_nota": EFEITO_NOTA[nf],
        }
        for k, v in (rev.get("justificativa") or {}).items():
            just[k] = v
        saida["justificativa"] = just
    saida["motivo_bloqueio"] = rev.get("motivo_bloqueio") or f"{MOMENTOS.get(saida['momento'], 'Antes da sessão — ')}{fonte}"
    if grupo_aviso:
        saida["grupo_aviso"] = grupo_aviso
    for k, v in rev.items():
        if k not in saida and k not in ("situacao", "prova_original", "grupo_aviso") and v is not None:
            saida[k] = v
    registro = {"id": ident, "teto_pesquisa": teto, "situacao": situacao, "cautela": motivos if cautelada else [],
                "revisar": bool(lin.get("abrir")) and situacao != "atende" or (nivel in ("inabilita", "atencao") and a_fazer)}
    return saida, registro


def envelope(alias: str, exigencias: list[dict], rev: dict) -> dict:
    por_grupo = {g: [x for x in exigencias if x["grupo"] == g] for g in GRUPOS}
    fecha = [NOME_GRUPO[g] for g, xs in por_grupo.items() if xs and all(x["situacao"] == "atende" and not x.get("acao") for x in xs)]
    tem_inab = [x for x in exigencias if x.get("nivel") == "inabilita"]
    tem_aten = [x for x in exigencias if x.get("nivel") == "atencao"]
    aderencia = rev.get("aderencia") or ("baixa" if tem_inab else "media" if tem_aten else "alta")
    parecer = rev.get("parecer")
    if parecer is None:
        parecer = []
        if fecha:
            parecer.append({"rotulo": "Fecha", "texto": _corta("Sem pendência na parte " + ", ".join(fecha) + ".", 160)})
        if tem_aten:
            grupos = [NOME_GRUPO[g] for g in GRUPOS if any(x["grupo"] == g for x in tem_aten)]
            parecer.append({"rotulo": "Atenção", "texto": _corta("A conferir na parte " + " e ".join(grupos) + ".", 160)})
        if tem_inab:
            grupos = [NOME_GRUPO[g] for g in GRUPOS if any(x["grupo"] == g for x in tem_inab)]
            parecer.append({"rotulo": "Decidem", "texto": _corta("Decide a habilitação na parte " + " e ".join(grupos) + ".", 160)})
        parecer = parecer or [{"rotulo": "Fecha", "texto": "Todas as exigências estão comprovadas, com certidões e declarações a emitir."}]
    ordem = {"inabilita": 0, "atencao": 1}
    pendencias = [{"ref": x["id"]} for x in sorted((x for x in exigencias if x.get("nivel") in ordem),
                                                    key=lambda x: (ordem[x["nivel"]], x["ordem_edital"]))]
    resumo = rev.get("resumo") or (parecer[0]["texto"] + (" " + parecer[-1]["texto"] if len(parecer) > 1 else ""))
    return {"empresa": alias, "aderencia": aderencia, "resumo": resumo, "parecer": parecer, "exigencias": exigencias,
            "pendencias": pendencias}


def montar(pasta: Path, alias: str, agora: datetime | None = None) -> tuple[dict, dict, list[str], list[str]]:
    edital = _json(pasta / "analise" / "edital.json", {})
    dados = pasta / "fontes" / "habilitacao" / alias
    comp = _json(dados / "comparacao.json", None)
    if not comp or not comp.get("linhas"):
        raise SystemExit(f"sem comparacao.json com linhas em {dados}: a pesquisa (T1) grava antes")
    calculos = _json(dados / "calculos.json", {}) or {}
    quant = calculos.get("quantidades") or {}
    quant = {c.get("id"): c for c in (quant.get("calculos") if isinstance(quant, dict) else quant) or [] if isinstance(c, dict)}
    ids = {lin.get("id") for lin in comp["linhas"]}
    for chave, regra in calcular_ficha.bases_do_edital(pasta).items():
        ref = calcular_ficha.referencia(chave, regra)
        conta = quant.get(chave, {})
        if chave not in ids or conta.get("referencia_edital") != ref or conta.get("requerido") != calcular_ficha.requerido(ref):
            raise SystemExit(f"{chave}: cálculo ausente ou diferente do edital. Refazer quantidades antes de montar {alias}.")
    downloads = _json(dados / "downloads.json", {}) or {}
    links, nomes = {}, {}
    for ex in downloads.get("exigencias") or []:
        for c in ex.get("candidatos") or []:
            if c.get("id") and (c.get("url") or c.get("baixar")):
                links[c["id"]] = c.get("url") or c.get("baixar")
    revisao = _json(dados / "revisao.json", {}) or {}
    rev_linhas = revisao.get("linhas") or {}
    risco = {(a.get("destino") or {}).get("ref") for a in edital.get("atencao") or []
             if isinstance(a, dict) and isinstance(a.get("destino"), dict) and a["destino"].get("tipo") == "exigencia"}
    ctx = {"quantidades": quant, "links": links, "nomes": nomes, "sessao": comp.get("data"), "risco": risco}
    erros: list[str] = []
    exigencias, registros = [], []
    for ordem, lin in enumerate(comp["linhas"], start=1):
        base = base_do_edital(edital, lin.get("id", ""))
        if base is None:
            if lin.get("rotulo") and lin.get("exigencia") and lin.get("fonte"):
                base = {"id": lin["id"], "rotulo": lin["rotulo"], "exigencia": lin["exigencia"], "fonte": lin["fonte"],
                        "grupo": lin.get("grupo") or "juridica", "observacao": ""}
                lin = {**lin, "rotulo": None}
            else:
                erros.append(f"{lin.get('id')}: não está no edital.json; informe rotulo, exigencia e fonte na linha da pesquisa")
                continue
        x, r = montar_linha(base, lin, ordem, ctx, rev_linhas.get(lin["id"]) or {})
        exigencias.append(x)
        registros.append(r)
    ids_comp = {x["id"] for x in exigencias}
    for ident in rev_linhas:
        if ident not in ids_comp:
            erros.append(f"revisao.json: a linha {ident} não está em comparacao.json; linha nova entra pela pesquisa, não pela revisão")
    agora = agora or datetime.now()
    empresa = envelope(alias, exigencias, revisao.get("empresa") or {})
    parcial = {"versao": 1, "gerado_em": agora.strftime("%Y-%m-%dT%H:%M"), "empresa": alias,
               "mais_aderente": (revisao.get("empresa") or {}).get("mais_aderente"),
               "resultado": (revisao.get("empresa") or {}).get("resultado") or empresa["resumo"],
               "empresas": [empresa], "emitiveis": (revisao.get("empresa") or {}).get("emitiveis") or [],
               "perguntas_tecnico": (revisao.get("empresa") or {}).get("perguntas_tecnico") or [],
               "pesquisa_incompleta": (revisao.get("empresa") or {}).get("pesquisa_incompleta") or []}
    avisos: list[str] = []
    cobertura_erros, cobertura_avisos = conferir_cobertura.conferir(edital, parcial)
    erros += cobertura_erros
    avisos += cobertura_avisos
    erros += cautela.linhas_fora_da_regra(parcial)
    validador = _validador()
    if validador is not None:
        erros += validador.validar_habilitacao(parcial)
        erros += validador.validar_risco_x_nivel(edital, parcial)
    return parcial, {"registros": registros}, erros, avisos


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    pasta = Path(".") if (Path("analise") / "edital.json").exists() else Path("agents/analisador-edital")
    if "--pasta" in argv:
        pasta = Path(argv[argv.index("--pasta") + 1])
        args = [a for a in args if a != str(pasta)]
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    alias = args[0]
    parcial, extra, erros, avisos = montar(pasta, alias)
    destino = pasta / "analise" / "habilitacao" / f"{alias}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(parcial, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    registros = extra["registros"]
    (pasta / "fontes" / "habilitacao" / alias / "cautela.json").write_text(json.dumps(
        {"empresa": alias, "linhas_cauteladas": [r for r in registros if r["cautela"]]}, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")
    contagem: dict[str, int] = {}
    for x in parcial["empresas"][0]["exigencias"]:
        contagem[x["situacao"]] = contagem.get(x["situacao"], 0) + 1
    print(f"gravado: {destino} ({len(registros)} linhas; {contagem})")
    for r in registros:
        if r["cautela"]:
            print(f"cautela: {r['id']} {r['teto_pesquisa']} -> {r['situacao']} ({'; '.join(m['tipo'] for m in r['cautela'])})")
    revisar = [r["id"] for r in registros if r["revisar"]]
    if revisar:
        print("revisar em revisao.json (texto e situação só destas, quando abrir o original): " + ", ".join(revisar))
    for e in avisos:
        print(e)
    for e in erros:
        print("erro:", e)
    print("montagem: OK" if not erros else f"montagem: {len(erros)} erro(s) para corrigir em revisao.json (ou na pesquisa) e rodar de novo")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
