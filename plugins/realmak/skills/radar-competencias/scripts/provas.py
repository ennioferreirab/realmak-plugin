#!/usr/bin/env python3
"""Regra de prova da skill radar-competencias (só biblioteca padrão).

Dado o conjunto de evidências de uma empresa para um serviço, devolve o nível de prova:

  Provado     atestado ou certidão de acervo lido, ou parecer do órgão que aceitou o atestado,
                 em nome da EMPRESA e não executado por subcontratada
  Contratado     contrato assinado lido inclui o serviço (sem atestado), sem subcontratação
  Indício        só o resumo do contrato cita o serviço; ou o contrato NOMEIA essa parte entre as que
                 podem ser subcontratadas (permissão geral não rebaixa); ou o atestado foi recusado pelo
                 órgão; ou a experiência é do responsável técnico em outra empresa
  Não achado nada público foi achado (não quer dizer que a empresa não faça)

Só é Provado se a própria empresa é a executante. Experiência do responsável técnico, feita por outra
empresa, não é da empresa: vale Indício e a célula leva a marca `so_rt`.

Formato de uma evidência (dict):
  tipo        atestado | cat | parecer_aceite | contrato | resumo_contrato | disputa
  escopo      empresa (padrão) | responsavel_tecnico
  subcontratado   true quando o contrato nomeia essa parte do serviço como subcontratada (ou já aponta a
                  subcontratada); permissão geral de subcontratar, sem nomear a parte, é false
  recusado    {"motivo": "..."} quando o órgão recusou o atestado
  porte       {"valor": 500, "unidade": "kVA", "pagina": 3, "trecho": "..."}
  fonte       {"rotulo": "...", "url": "...", "pagina": 3}
  uf_origem   UF do órgão do documento (o atestado vale mesmo de outro estado)
"""
from __future__ import annotations

import itertools

NIVEIS = ("Provado", "Contratado", "Indício", "Não achado")
FORCA = {n: len(NIVEIS) - 1 - i for i, n in enumerate(NIVEIS)}  # Provado=3 ... Não achado=0
TIPOS_PROVA = {"atestado", "cat", "parecer_aceite"}


def nivel_da_evidencia(ev: dict) -> str:
    """Nível que UMA evidência sustenta sozinha."""
    tipo = ev.get("tipo")
    if tipo == "disputa":
        return "Não achado"  # disputar não prova que faz o serviço
    if (ev.get("escopo") or "empresa") != "empresa":
        # experiência do responsável técnico (feita por outra empresa) não é da empresa: só pista
        return "Indício" if tipo in TIPOS_PROVA and not ev.get("recusado") else "Não achado"
    if ev.get("recusado"):
        return "Indício"  # atestado recusado entra com o motivo, mas não prova
    sub = bool(ev.get("subcontratado"))
    if tipo in TIPOS_PROVA:
        return "Indício" if sub else "Provado"
    if tipo == "contrato":
        return "Indício" if sub else "Contratado"
    if tipo == "resumo_contrato":
        return "Indício"
    return "Não achado"


def nivel_do_servico(evidencias: list[dict]) -> str:
    melhor = "Não achado"
    for ev in evidencias or []:
        n = nivel_da_evidencia(ev)
        if FORCA[n] > FORCA[melhor]:
            melhor = n
    return melhor


def maior_porte(evidencias: list[dict], unidade: str | None = None) -> dict | None:
    """Maior porte registrado entre as evidências que SUSTENTAM o nível (ou, na falta delas, entre todas)."""
    nivel = nivel_do_servico(evidencias)
    candidatas = [e for e in evidencias or [] if e.get("porte") and nivel_da_evidencia(e) == nivel]
    if not candidatas:
        candidatas = [e for e in evidencias or [] if e.get("porte")]
    melhores = None
    for e in candidatas:
        p = e["porte"]
        if unidade and p.get("unidade") != unidade:
            continue
        if melhores is None or float(p.get("valor") or 0) > float(melhores["porte"].get("valor") or 0):
            melhores = e
    if not melhores:
        return None
    texto = melhores["porte"].get("porte_texto") or melhores.get("porte_texto")
    return dict(melhores["porte"], fonte=melhores.get("fonte"), uf_origem=melhores.get("uf_origem"), **({"porte_texto": texto} if texto else {}))


def tem_prova_do_responsavel(evidencias: list[dict]) -> bool:
    return any((e.get("escopo") == "responsavel_tecnico" and e.get("tipo") in TIPOS_PROVA and not e.get("recusado")) for e in evidencias or [])


def fontes_que_sustentam(sustentam: list[dict], limite: int = 3) -> list[dict]:
    """Fontes distintas (endereço + rótulo) das provas que sustentam o nível: o endereço sozinho não basta, porque
    no Compras.gov.br todos os anexos de um pregão têm o mesmo link."""
    vistas, saida = set(), []
    for e in sustentam:
        f = e.get("fonte") or {}
        chave = (f.get("url"), f.get("rotulo"))
        if f.get("url") and chave not in vistas:
            vistas.add(chave)
            saida.append(f)
    return saida[:limite]


def celula(evidencias: list[dict], unidade: str | None = None) -> dict:
    """Célula da matriz: nível, maior porte, marca do responsável técnico e fonte da melhor prova."""
    nivel = nivel_do_servico(evidencias)
    melhor = None
    for e in evidencias or []:
        if nivel_da_evidencia(e) == nivel and nivel != "Não achado":
            melhor = e
            break
    sustentam = [e for e in evidencias or [] if nivel != "Não achado" and nivel_da_evidencia(e) == nivel]
    recusas = [e["recusado"]["motivo"] for e in evidencias or [] if e.get("recusado") and e["recusado"].get("motivo")]
    return {
        "nivel": nivel,
        "porte": maior_porte(evidencias, unidade) if nivel != "Não achado" else None,
        "rt": tem_prova_do_responsavel(evidencias),
        "so_rt": bool(sustentam) and all((e.get("escopo") or "empresa") != "empresa" for e in sustentam),
        "fonte": (melhor or {}).get("fonte"),
        "fontes": fontes_que_sustentam(sustentam),
        "recusas": recusas,
    }


def completam(niveis: dict[str, dict[str, str]], servicos: list[str], minimo: str = "Contratado", maximo_tamanho: int = 3, limite: int = 5) -> list[dict]:
    """Grupos de empresas que, juntas, cobrem todos os serviços com pelo menos o nível `minimo`.

    niveis: {cnpj: {servico: nivel}}. Devolve os menores grupos primeiro (pares antes de trios) e,
    entre iguais, os de prova mais forte. Empresa que sozinha cobre tudo não entra em grupo.
    """
    piso = FORCA[minimo]
    cobre = {c: {s for s in servicos if FORCA.get(niveis[c].get(s, "Não achado"), 0) >= piso} for c in niveis}
    todos = set(servicos)
    if not todos:
        return []
    sozinhas = {c for c, cs in cobre.items() if cs >= todos}
    candidatas = [c for c in niveis if c not in sozinhas and cobre[c]]
    saida: list[dict] = []
    for tamanho in range(2, maximo_tamanho + 1):
        achados = []
        for grupo in itertools.combinations(candidatas, tamanho):
            if not set().union(*(cobre[c] for c in grupo)) >= todos:
                continue
            # minimal: sem as outras, nenhum membro deixa de ser necessário
            if any(set().union(*(cobre[x] for x in grupo if x != c)) >= todos for c in grupo):
                continue
            melhor_por_servico = [max(FORCA[niveis[c].get(s, "Não achado")] for c in grupo) for s in servicos]
            achados.append({"empresas": list(grupo), "pior_celula": min(melhor_por_servico), "soma": sum(melhor_por_servico)})
        achados.sort(key=lambda g: (-g["pior_celula"], -g["soma"], g["empresas"]))
        saida += achados
        if saida:
            break  # só sobe para trios se não houver pares
    return saida[:limite]
