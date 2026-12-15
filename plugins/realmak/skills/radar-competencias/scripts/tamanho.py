#!/usr/bin/env python3
"""Seção "Tamanho da pesquisa": mede o total de editais do recorte, guarda o tempo da rodada e escreve o bloco.

Tudo sai de arquivo da própria rodada: horários em PASTA/rodada.json, contagens em combinacao.json ("tamanho"),
documentos abertos em PASTA/fontes e evidencias.json. Total que não foi medido não vira número: o bloco sai sem a porcentagem.
"""
from __future__ import annotations

import concurrent.futures as cf
import contextlib
import datetime as dt
import glob
import json
import os
import random
import time

LIMITE_DA_BUSCA = 10_000  # o portal não passa deste número de resultados por consulta
PERIODOS, DIAS = 20, 4  # amostra do Brasil: 20 períodos de 4 dias, espalhados pelo período
TAMANHO_DA_PAGINA = 500  # o portal aceita páginas grandes: menos consultas
ESPERA_DA_SEGUNDA_PASSADA = 30  # segundos: tempo para o portal voltar


# ---------------------------------------------------------------- horários da rodada
def _ler(caminho: str) -> dict:
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _gravar(pasta: str, rodada: dict) -> None:
    with open(os.path.join(pasta, "rodada.json"), "w", encoding="utf-8") as f:
        json.dump(rodada, f, ensure_ascii=False)


def _horas_desde(iso: str, agora: dt.datetime) -> float:
    return (agora - dt.datetime.fromisoformat(iso)).total_seconds() / 3600


def marcar_inicio(pasta: str, agora: dt.datetime | None = None) -> None:
    """Chamado pela busca. Rodar a busca de novo no mesmo dia (lotes confirmados) não zera o relógio."""
    agora = agora or dt.datetime.now().astimezone()
    r = _ler(os.path.join(pasta, "rodada.json"))
    if not r.get("inicio") or _horas_desde(r["inicio"], agora) > 24:
        r = {"inicio": agora.isoformat(timespec="seconds")}
    r.pop("fim", None)
    _gravar(pasta, r)


def marcar_fim(pasta: str, agora: dt.datetime | None = None) -> dict:
    """Chamado quando o relatório é montado. Remontar um relatório antigo, um dia depois, não estica o tempo."""
    agora = agora or dt.datetime.now().astimezone()
    r = _ler(os.path.join(pasta, "rodada.json"))
    if r.get("inicio") and (not r.get("fim") or _horas_desde(r["inicio"], agora) <= 24):
        r["fim"] = agora.isoformat(timespec="seconds")
        _gravar(pasta, r)
    return r


# ---------------------------------------------------------------- total de editais e avisos no portal
def _parametros(q: str, ini: str, fim: str, ufs: str | None, pagina: int) -> dict:
    p = {"tipos_documento": "edital", "status": "todos", "ordenacao": "-data", "pagina": str(pagina),
         "tam_pagina": str(TAMANHO_DA_PAGINA), "data_publicacao_inicio": ini, "data_publicacao_fim": fim}
    if q:
        p["q"] = q
    if ufs:
        p["ufs"] = ufs
    return p


def _pagina(api, params: dict) -> dict:
    """Uma página, com segunda chance mais longa. Falhou de novo: levanta, porque contagem pela metade engana."""
    try:
        return api.buscar(params)
    except RuntimeError:
        return api.buscar(params, tentativas=api.tentativas * 2)


def _varrer(api, q: str, ini: str, fim: str, ufs: str | None) -> tuple[int, list[dict]]:
    pri = _pagina(api, _parametros(q, ini, fim, ufs, 1))
    total = int(pri.get("total") or 0)
    itens = list(pri.get("items") or [])
    for pg in range(2, (min(total, LIMITE_DA_BUSCA) + TAMANHO_DA_PAGINA - 1) // TAMANHO_DA_PAGINA + 1):
        itens += _pagina(api, _parametros(q, ini, fim, ufs, pg)).get("items") or []
    return total, itens


def _com_segunda_passada(ex, ler, pedidos: list) -> list:
    """`ler(pedido)` em paralelo. O que o portal derrubou volta depois de uma espera, um por vez; falhou de novo, levanta.

    As páginas que vieram estão no cache: a segunda passada só pede as que faltam."""
    def tentar(pedido):
        try:
            return ler(pedido), False
        except RuntimeError:
            return None, True

    feitos = list(ex.map(tentar, pedidos))
    if any(falhou for _, falhou in feitos):
        time.sleep(ESPERA_DA_SEGUNDA_PASSADA)
    return [ler(pedido) if falhou else valor for pedido, (valor, falhou) in zip(pedidos, feitos, strict=True)]


def periodos_da_amostra(ini: str, fim: str) -> list[tuple[str, str]]:
    """Um período curto em cada vigésimo do recorte, em dia sorteado sempre igual (mesma rodada, mesma amostra)."""
    d0, d1 = dt.date.fromisoformat(ini), dt.date.fromisoformat(fim)
    passo = (d1 - d0).days / PERIODOS
    if passo <= DIAS:
        return [(ini, fim)]
    sorteio = random.Random(7)
    inicios = [d0 + dt.timedelta(days=int(k * passo) + sorteio.randint(0, int(passo) - DIAS)) for k in range(PERIODOS)]
    return [(d.isoformat(), (d + dt.timedelta(days=DIAS - 1)).isoformat()) for d in inicios]


def medir_total(api, consultas: list[str], trata_do_servico, origens: set[str], ufs: str | None, ini: str, fim: str,
                trabalhadores: int = 6) -> dict:
    """Quantos editais e avisos destes serviços o portal tem no recorte.

    Com UF, conta todos. No Brasil (ou se uma consulta passa do limite do portal), conta os de uma amostra de períodos
    e projeta pelo total de cada consulta. `trata_do_servico` é o mesmo filtro usado nos contratos.
    `origens` são as licitações de origem dos contratos vistos: "base" é quantos editais foram examinados e
    "com_contrato", quantos deles estão entre as origens. A porcentagem sai dessa divisão, nunca de conjuntos diferentes.
    """
    try:
        with cf.ThreadPoolExecutor(max_workers=trabalhadores) as ex:
            totais = _com_segunda_passada(ex, lambda q: int(_pagina(api, _parametros(q, ini, fim, ufs, 1)).get("total") or 0), consultas)
            contar = bool(ufs) and max(totais, default=0) <= LIMITE_DA_BUSCA
            janelas = [(ini, fim)] if contar else periodos_da_amostra(ini, fim)
            soma, vistos = 0, {}
            pares = [(q, i, f) for i, f in janelas for q in consultas]
            for total, itens in _com_segunda_passada(ex, lambda par: _varrer(api, par[0], par[1], par[2], ufs), pares):
                soma += total
                vistos.update({it.get("numero_controle_pncp"): it for it in itens})
        examinados = {chave for chave, it in vistos.items() if trata_do_servico(it.get("description") or "")}
        do_servico = len(examinados)
        if not contar and janelas == [(ini, fim)]:
            contar = max(totais, default=0) <= LIMITE_DA_BUSCA  # período curto: a "amostra" é o período inteiro
        total = do_servico if contar else round(sum(totais) * do_servico / soma) if soma else 0
        if not total:
            return {"falha": "a contagem não achou nenhum edital destes serviços"}
        medida = {"modo": "contado" if contar else "estimado", "total": total, "base": do_servico, "com_contrato": len(examinados & origens)}
        if not contar:
            medida.update(periodos=len(janelas), dias=DIAS)
    except Exception as e:  # sem medida, sem porcentagem: a rodada continua
        return {"falha": str(e)[-150:]}
    with contextlib.suppress(Exception):  # é só contexto
        medida["todos_os_assuntos"] = int(_pagina(api, _parametros("", ini, fim, ufs, 1)).get("total") or 0)
    return medida


# ---------------------------------------------------------------- o bloco do relatório
def numero(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def numero_redondo(n: int) -> str:
    """Para estimativa: dois algarismos ("40 mil", "4,4 milhões")."""
    casas = max(len(str(int(n))) - 2, 0)
    n = round(n, -casas)
    if n >= 1_000_000:
        v = f"{n / 1_000_000:.1f}".replace(".", ",").removesuffix(",0")
        return f"{v} {'milhão' if v == '1' else 'milhões'}"
    if n >= 10_000:
        return f"{numero(n // 1000)} mil"
    return numero(n)


def duracao(rodada: dict) -> str | None:
    if not (rodada.get("inicio") and rodada.get("fim")):
        return None
    minutos = (dt.datetime.fromisoformat(rodada["fim"]) - dt.datetime.fromisoformat(rodada["inicio"])).total_seconds() / 60
    if minutos < 1:
        return "menos de 1 min"
    if minutos < 60:
        return f"cerca de {round(minutos)} min"
    horas, resto = divmod(5 * round(minutos / 5), 60)
    return f"cerca de {horas}h{resto:02d}" if resto else f"cerca de {horas}h"


def documentos_abertos(pasta: str, evidencias: dict) -> tuple[int, int]:
    """(contratos abertos para conferir o texto, empresas com declaração de cliente lida)."""
    baixados: dict[str, set] = {}
    for arq in glob.glob(os.path.join(glob.escape(pasta), "fontes", "*", "garimpo.json")):
        baixados[os.path.basename(os.path.dirname(arq))] = {
            a.get("url") or a.get("arquivo") for a in _ler(arq).get("arquivos") or []
            if str(a.get("classe") or "").lower().startswith("contrato")}
    lidos, com_declaracao = {}, set()
    for cnpj, por_servico in (evidencias or {}).items():
        for chave, provas in por_servico.items():
            for p in provas if not chave.startswith("_") else []:
                if p.get("tipo") == "contrato":
                    lidos.setdefault(cnpj, set()).add((p.get("fonte") or {}).get("url"))
                elif p.get("tipo") in ("atestado", "parecer_aceite"):
                    com_declaracao.add(cnpj)
    # a lista de arquivos baixados é a mais completa; sem ela (leitura à mão), valem os contratos citados nas provas
    contratos = sum(len(v) for v in baixados.values()) + sum(len(v) for c, v in lidos.items() if not baixados.get(c))
    return contratos, len(com_declaracao)


def bloco(medidas: dict, onde: list[str] | None, periodo: tuple[str, str], tempo: str | None, abertos: tuple[int, int]) -> dict:
    """{"numeros": três pares (valor, rótulo), "linhas": pares (título, texto)}. `onde` são os nomes dos estados; None = Brasil."""
    contratos, declaracoes = abertos
    origem = medidas["licitacoes_de_origem"]
    total = medidas.get("total_editais") or {}
    do_servico = medidas["contratos_dos_servicos"]

    leitura = f"Lemos o resumo de {numero(medidas['contratos_lidos'])} contratos. Destes serviços são {numero(do_servico)}"
    leitura += f", e {numero(medidas['contratos_na_regiao'])} são da região." if onde else "."
    if contratos:
        leitura += f" Abrimos {numero(contratos)} {'contrato' if contratos == 1 else 'contratos'} para conferir o texto."
    else:
        leitura += " Nenhum contrato foi aberto para conferir o texto."
    if declaracoes:
        leitura += f" Lemos declarações de clientes de {declaracoes} {'empresa' if declaracoes == 1 else 'empresas'}."
    if medidas.get("amostra"):
        leitura += " Nos serviços mais comuns, lemos só os contratos mais recentes."

    barra = None
    parte = f"Os contratos{' da região' if onde else ''} vieram de {numero(origem)} licitações de origem."
    estimado = total.get("modo") == "estimado"
    if total.get("total"):
        quanto = f"cerca de {numero_redondo(total['total'])}" if estimado else numero(total["total"])
        parte += f" O portal tem {quanto} editais e avisos destes serviços no mesmo recorte."
        vistas, base = total["com_contrato"], total["base"]
        pct = 100 * vistas / base
        pct = 5 * round(pct / 5) if estimado else round(pct)
        barra = {"pct": pct, "estimada": estimado} if vistas else None
        pct = f"perto de {pct}%" if pct else "menos de 1%" if not estimado else "menos de 5%"
        if not vistas:
            parte += " Não vimos contrato de nenhum deles." if not estimado else " Na amostra, não vimos contrato de nenhum deles."
        elif estimado:
            parte += f" Pela amostra, vimos contratos de {pct} deles."
        else:
            parte += f" Vimos contratos de {numero(vistas)} deles, {pct}."
    if estimado:
        como = (f"O total é estimado. Contamos os editais de {total['periodos']} períodos de {total['dias']} dias"
                " e projetamos para o período todo.")
    elif total.get("total"):
        como = "O total foi contado: passamos por todos os editais e avisos destes serviços no recorte."
    else:
        como = "Não conseguimos medir o total no portal desta vez. Por isso não há porcentagem."
    if total.get("todos_os_assuntos"):
        n = total["todos_os_assuntos"]
        quantos = f"{numero(round(n / 1000))} mil" if 10_000 <= n < 999_500 else numero_redondo(n)
        como += f" De todos os assuntos, são {quantos}{' de' if n >= 999_500 else ''} editais e avisos."

    data = lambda iso: dt.date.fromisoformat(iso).strftime("%d/%m/%Y")  # noqa: E731
    if onde:
        lugar = ", ".join(onde)
        lugar = f"{lugar}. Das empresas principais, olhamos também contratos de outros estados."
    else:
        lugar = "Brasil inteiro."
    recorte = f"{lugar} Contratos publicados de {data(periodo[0])} a {data(periodo[1])} no portal nacional de contratações."
    return {
        "parte": barra,
        "numeros": [[numero(do_servico), "contratos destes serviços"], [numero(medidas["empresas"]), "empresas"],
                    [tempo or "não medido", "para gerar o relatório"]],
        "linhas": [["O que foi olhado", recorte], ["Contratos", leitura], ["Parte do total", parte], ["Como contamos", como]],
    }
