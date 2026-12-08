"""Formatação e resumo estruturado por grupo da resposta de `cerebro_habilitacao`.

Empresas com acervo grande (ex.: SUBLIME, REALMAK, AFORCA) retornam dezenas ou milhares de
documentos em `/v2/cerebro/habilitacao`, ultrapassando o teto do MCP (100 mil caracteres).
Cortar o JSON no meio quebra a resposta e oculta grupos finais, lacunas e o bloco `habilitacao`.

Este módulo mantém a resposta intacta quando cabe no teto e, quando excede, compacta/resume de
forma progressiva e estruturada por grupo, preservando JSON válido, grupos centrais de habilitação
(`JURIDICO`, `FISCAL`, `ECONOMICO`), status dos campos (nunca transformando `não verificado` em
`não consta`) e indicando exatamente o que foi resumido e como detalhar.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from ..capping import cap_text, dumps
from ..config import MAX_RESULT_CHARS

GRUPOS_PRIORITARIOS = frozenset({"JURIDICO", "FISCAL", "ECONOMICO"})
TIPOS_SERIES_OPERACIONAIS = frozenset({"art", "contrato", "garantia_contratual", "ata_rp"})

# (cap_grupos_prioritarios, cap_grupos_secundarios, cap_series, cap_lacunas, cap_listas_ids)
_PERFIS: tuple[tuple[int | None, int | None, int | None, int | None, int | None], ...] = (
    (None, None, None, None, None),
    (None, 15, None, None, None),
    (None, 10, 120, 120, 30),
    (None, 5, 80, 80, 15),
    (30, 5, 60, 60, 10),
    (15, 3, 40, 40, 5),
    (5, 2, 20, 20, 0),
    (0, 0, 10, 10, 0),
    (0, 0, 0, 0, 0),
)


def _json_compacto(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)


def _inverter_texto(valor: str) -> str:
    return "".join(chr(0x10FFFF - ord(ch)) for ch in valor) if valor else "\U0010ffff"


def _compactar_doc(doc: Any) -> Any:
    if not isinstance(doc, dict):
        return doc
    out: dict[str, Any] = {}
    for chave in ("documento", "tipo", "servico", "periodo"):
        valor = doc.get(chave)
        if valor is not None:
            out[chave] = valor
    meta = doc.get("metadados")
    if isinstance(meta, dict) and meta.get("nome"):
        out["nome"] = meta["nome"]
    estado = doc.get("estado")
    if isinstance(estado, dict):
        limpo = {k: v for k, v in estado.items() if v is not None}
        if limpo:
            out["estado"] = limpo
    campos = doc.get("campos")
    if isinstance(campos, dict):
        campos_compactos: dict[str, Any] = {}
        for nome_campo, dados_campo in campos.items():
            if isinstance(dados_campo, dict):
                item: dict[str, Any] = {}
                if dados_campo.get("valor") is not None:
                    item["valor"] = dados_campo["valor"]
                # Preserva sempre o status original (`não verificado` nunca vira `não consta`).
                if dados_campo.get("status") is not None:
                    item["status"] = dados_campo["status"]
                campos_compactos[nome_campo] = item
            else:
                campos_compactos[nome_campo] = dados_campo
        if campos_compactos:
            out["campos"] = campos_compactos
    return out


def _chave_ordenacao_doc(doc: Any) -> tuple[int, str, str]:
    if not isinstance(doc, dict):
        return (2, "\U0010ffff", str(doc))
    estado = doc.get("estado")
    versao = estado.get("versao") if isinstance(estado, dict) else ""
    prio_versao = 0 if versao == "vigente" else 1
    emissao = ""
    campos = doc.get("campos")
    if isinstance(campos, dict):
        em = campos.get("emissao")
        if isinstance(em, dict) and isinstance(em.get("valor"), str):
            emissao = em["valor"]
    if not emissao and isinstance(doc.get("periodo"), str):
        emissao = doc["periodo"]
    return (prio_versao, _inverter_texto(emissao), str(doc.get("documento") or ""))


def _chave_ordenacao_serie(serie: Any) -> tuple[int, int, str, str]:
    if not isinstance(serie, dict):
        return (2, 3, "\U0010ffff", str(serie))
    tipo = str(serie.get("tipo") or "")
    prio_tipo = 1 if tipo in TIPOS_SERIES_OPERACIONAIS else 0
    sit = str(serie.get("situacao") or "")
    prio_sit = {"vencida": 0, "validade não determinada": 1, "vigente": 2}.get(sit, 3)
    emissao = str(serie.get("emissao") or "")
    return (prio_tipo, prio_sit, _inverter_texto(emissao), str(serie.get("serie") or ""))


def _chave_ordenacao_lacuna(lacuna: Any) -> tuple[int, int, str, str]:
    if not isinstance(lacuna, dict):
        return (3, 1, "", str(lacuna))
    tipo = str(lacuna.get("tipo") or "")
    prio_tipo = 2 if tipo == "cat_ausente" else (0 if tipo == "serie" else 1)
    serie = str(lacuna.get("serie") or "")
    tipo_serie = serie.split("|", 1)[0] if serie else ""
    prio_op = 1 if tipo_serie in TIPOS_SERIES_OPERACIONAIS else 0
    return (prio_tipo, prio_op, serie, str(lacuna.get("documento") or ""))


def _contagem_por_chave(itens: list[Any], chave: str, padrao: str = "sem_tipo") -> dict[str, int]:
    return dict(Counter(str(x.get(chave) or padrao) for x in itens if isinstance(x, dict)).most_common())


def _montar_candidato(
    resp: dict[str, Any],
    *,
    tamanho_original: int,
    limit: int,
    prio_cap: int | None,
    sec_cap: int | None,
    series_cap: int | None,
    lacunas_cap: int | None,
    ids_cap: int | None,
) -> dict[str, Any]:
    grupos_orig = resp.get("grupos") if isinstance(resp.get("grupos"), list) else []
    total_docs = sum(len(g.get("documentos") or []) for g in grupos_orig if isinstance(g, dict))

    grupos_out: list[Any] = []
    grupos_resumidos: list[dict[str, Any]] = []
    exibidos_total = 0

    for grupo in grupos_orig:
        if not isinstance(grupo, dict):
            grupos_out.append(grupo)
            continue
        nome = str(grupo.get("grupo") or "")
        docs_raw = grupo.get("documentos") if isinstance(grupo.get("documentos"), list) else []
        por_tipo = _contagem_por_chave(docs_raw, "tipo")
        cap = prio_cap if nome in GRUPOS_PRIORITARIOS else sec_cap
        if cap is not None and len(docs_raw) > cap:
            selecionados = sorted(docs_raw, key=_chave_ordenacao_doc)[:cap]
            docs_out = [_compactar_doc(d) for d in selecionados]
            omitidos = len(docs_raw) - len(docs_out)
            grupos_out.append(
                {
                    "grupo": nome,
                    "total_documentos": len(docs_raw),
                    "exibidos": len(docs_out),
                    "omitidos": omitidos,
                    "resumido": True,
                    "por_tipo": por_tipo,
                    "documentos": docs_out,
                    "como_detalhar": (
                        f"Use cerebro_buscar_fichas(empresa=..., tipo=...) para consultar "
                        f"os demais {omitidos} documentos de {nome}."
                    ),
                }
            )
            grupos_resumidos.append(
                {"grupo": nome, "total": len(docs_raw), "exibidos": len(docs_out), "omitidos": omitidos}
            )
        else:
            docs_out = [_compactar_doc(d) for d in docs_raw]
            grupos_out.append(
                {
                    "grupo": nome,
                    "total_documentos": len(docs_raw),
                    "exibidos": len(docs_out),
                    "omitidos": 0,
                    "resumido": False,
                    "por_tipo": por_tipo,
                    "documentos": docs_out,
                }
            )
        exibidos_total += len(docs_out)

    lacunas_raiz_out = resp.get("lacunas")
    lacunas_raiz_resumo: dict[str, Any] | None = None
    if lacunas_cap is not None and isinstance(lacunas_raiz_out, list) and len(lacunas_raiz_out) > lacunas_cap:
        sel = sorted(lacunas_raiz_out, key=_chave_ordenacao_lacuna)[:lacunas_cap]
        lacunas_raiz_resumo = {
            "total": len(lacunas_raiz_out),
            "exibidos": len(sel),
            "omitidos": len(lacunas_raiz_out) - len(sel),
            "por_tipo": _contagem_por_chave(lacunas_raiz_out, "tipo"),
        }
        lacunas_raiz_out = sel

    hab_orig = resp.get("habilitacao")
    hab_out = hab_orig
    hab_resumo: dict[str, Any] = {}
    if isinstance(hab_orig, dict):
        hab_out = dict(hab_orig)
        if series_cap is not None and isinstance(hab_orig.get("series"), list) and len(hab_orig["series"]) > series_cap:
            s_all = hab_orig["series"]
            s_sel = sorted(s_all, key=_chave_ordenacao_serie)[:series_cap]
            hab_out["series"] = s_sel
            hab_resumo["series"] = {
                "total": len(s_all),
                "exibidos": len(s_sel),
                "omitidos": len(s_all) - len(s_sel),
                "por_situacao": _contagem_por_chave(s_all, "situacao", "sem_situacao"),
                "por_tipo": _contagem_por_chave(s_all, "tipo"),
            }
        if (
            lacunas_cap is not None
            and isinstance(hab_orig.get("lacunas"), list)
            and len(hab_orig["lacunas"]) > lacunas_cap
        ):
            l_all = hab_orig["lacunas"]
            l_sel = sorted(l_all, key=_chave_ordenacao_lacuna)[:lacunas_cap]
            hab_out["lacunas"] = l_sel
            hab_resumo["lacunas"] = {
                "total": len(l_all),
                "exibidos": len(l_sel),
                "omitidos": len(l_all) - len(l_sel),
                "por_tipo": _contagem_por_chave(l_all, "tipo"),
            }
        if ids_cap is not None:
            for campo_ids in ("atestados", "cats", "sem_grupo"):
                arr = hab_orig.get(campo_ids)
                if isinstance(arr, list) and len(arr) > ids_cap:
                    hab_out[campo_ids] = arr[:ids_cap]
                    hab_resumo[campo_ids] = {
                        "total": len(arr),
                        "exibidos": ids_cap,
                        "omitidos": len(arr) - ids_cap,
                    }
        if hab_resumo:
            hab_out["resumo"] = hab_resumo

    teve_omissao = bool(grupos_resumidos or hab_resumo or lacunas_raiz_resumo)
    resumo: dict[str, Any] = {
        "ativo": True,
        "nivel": "grupos_resumidos" if teve_omissao else "campos_compactados",
        "motivo": (
            f"Resposta original tinha {tamanho_original} caracteres (limite: {limit}). "
            + (
                "Resumida por grupo mantendo JSON íntegro e priorizando JURIDICO, FISCAL e ECONOMICO."
                if teve_omissao
                else "Campos extensos (trechos e caminhos) foram compactados mantendo todos os documentos."
            )
        ),
        "total_documentos": total_docs,
        "documentos_exibidos": exibidos_total,
        "documentos_omitidos": total_docs - exibidos_total,
        "grupos_resumidos": grupos_resumidos,
        "habilitacao_resumida": bool(hab_resumo),
        "como_detalhar": (
            "Use cerebro_buscar_fichas(empresa, tipo=...) para listar documentos omitidos e "
            "cerebro_provar(empresa, documento) para campos completos, trechos e link do original."
        ),
    }
    if lacunas_raiz_resumo:
        resumo["lacunas_resumidas"] = lacunas_raiz_resumo

    out: dict[str, Any] = {"resumo": resumo}
    for chave, valor in resp.items():
        if chave == "resumo":
            continue
        if chave == "grupos" and isinstance(resp.get("grupos"), list):
            out["grupos"] = grupos_out
        elif chave == "lacunas":
            out["lacunas"] = lacunas_raiz_out
        elif chave == "habilitacao":
            out["habilitacao"] = hab_out
        else:
            out[chave] = valor
    return out


def _fallback_minimo(resp: dict[str, Any], tamanho_original: int, limit: int) -> str:
    grupos_orig = resp.get("grupos") if isinstance(resp.get("grupos"), list) else []
    grupos_min = [
        {
            "grupo": str(g.get("grupo") or ""),
            "total_documentos": len(g.get("documentos") or []),
            "exibidos": 0,
            "omitidos": len(g.get("documentos") or []),
            "resumido": True,
            "documentos": [],
        }
        for g in grupos_orig
        if isinstance(g, dict)
    ]
    total_docs = sum(g["total_documentos"] for g in grupos_min)
    candidatos = [
        {
            "resumo": {
                "ativo": True,
                "nivel": "somente_contagens",
                "motivo": f"Resposta original tinha {tamanho_original} caracteres (limite: {limit}).",
                "total_documentos": total_docs,
                "documentos_exibidos": 0,
                "documentos_omitidos": total_docs,
                "como_detalhar": "Use cerebro_buscar_fichas(empresa, tipo=...) para detalhar cada grupo.",
            },
            "empresa": resp.get("empresa"),
            "cnpj": resp.get("cnpj"),
            "data_referencia": resp.get("data_referencia"),
            "grupos": grupos_min,
        },
        {
            "empresa": resp.get("empresa"),
            "data_referencia": resp.get("data_referencia"),
            "resumo": {
                "ativo": True,
                "nivel": "minimo",
                "total_documentos": total_docs,
                "documentos_omitidos": total_docs,
            },
            "grupos": [{"grupo": g["grupo"], "total": g["total_documentos"]} for g in grupos_min],
        },
    ]
    for cand in candidatos:
        texto = _json_compacto(cand)
        if len(texto) <= limit:
            return texto
    return cap_text(_json_compacto(candidatos[-1]), limit)


def formatar_habilitacao(resposta: Any, limit: int = MAX_RESULT_CHARS) -> str:
    """Formata a resposta de `cerebro_habilitacao` garantindo JSON válido dentro do limite."""
    if not isinstance(resposta, dict):
        return dumps(resposta, limit)

    legivel = json.dumps(resposta, ensure_ascii=False, indent=2, default=str)
    if len(legivel) <= limit:
        return legivel

    compacto_integral = _json_compacto(resposta)
    if len(compacto_integral) <= limit:
        return compacto_integral

    tamanho_original = len(legivel)
    for perfil in _PERFIS:
        candidato = _montar_candidato(
            resposta,
            tamanho_original=tamanho_original,
            limit=limit,
            prio_cap=perfil[0],
            sec_cap=perfil[1],
            series_cap=perfil[2],
            lacunas_cap=perfil[3],
            ids_cap=perfil[4],
        )
        texto = _json_compacto(candidato)
        if len(texto) <= limit:
            return texto

    return _fallback_minimo(resposta, tamanho_original, limit)
