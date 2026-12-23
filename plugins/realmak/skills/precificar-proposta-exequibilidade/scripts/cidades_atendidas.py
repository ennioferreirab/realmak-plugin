#!/usr/bin/env python3
"""Distância por estrada até cada cidade atendida, a partir da capital do estado (campo `cidades_atendidas`).

Só Python da biblioteca padrão. Coordenadas em `assets/municipios.csv`; a rota vem do serviço público OSRM
(OpenStreetMap), que só recebe as coordenadas.

    python cidades_atendidas.py --uf PR --base base-custos.json --precificacao analise/precificacao.json \
        Curitiba Londrina "Foz do Iguaçu" "Joinville/SC"

`--uf` é o estado onde o serviço é prestado (a origem é a capital dele); cidade de outro estado vai como Nome/UF.
`km` é a distância só de ida; null quando não há rota por estrada. Com menos de duas cidades nada é gravado.
`--origem "Brasília/DF"` mede a partir de outra cidade, mesmo até uma cidade só, para conferência (não grava no card).

Conta básica de viabilidade por local, antes do preço (vale também para um local só):

    python cidades_atendidas.py --viabilidade locais.json --base base-custos.json [--uf RN] [--saida viabilidade.json]

`locais.json`: {"locais": [{"nome": "Natal/RN", "aparelhos": [{"tipo": "cassete", "quantidade": 237,
"capacidade_tr_total": 450, "capacidade": "7 a 48 mil BTU/h"}], "horas_mes": 376.1, "pessoas": 3,
"km_mes": 660, "viagens_mes": 1, "pedagio_viagem": 0, "diaria_dia": 0, "dias_diaria_mes": 0}]}.
Cada local sai com aparelhos, capacidade em TR, horas, pessoas, km de ida e volta por mês, litros (km por litro da base,
12 sem ela), gasolina, horas de estrada, pedágio, diária e, se `desgaste_por_km` (R$ por km, pneu e óleo) vier no local
ou na base, o desgaste. `km_mes` informado vale; sem ele, o km sai da rota até o
local (origem = capital do estado), ida e volta, `viagens_mes` vezes (padrão 1).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import unicodedata
import urllib.request
from collections import Counter
from difflib import get_close_matches
from pathlib import Path

MUNICIPIOS = Path(__file__).resolve().parents[1] / "assets/municipios.csv"
OSRM = "https://router.project-osrm.org"
AGENTE = "cidades-atendidas/1.0"
LOTE = 90  # destinos por consulta (o serviço aceita até 100 coordenadas)
LONGE_DA_ESTRADA_M = 5000  # sede a mais que isto da malha viária ligada: não há estrada até ela
VOLTA_SUSPEITA, VOLTA_SEM_ESTRADA = 2.5, 3.0  # distância por estrada sobre a distância em linha reta
KM_POR_LITRO_PADRAO = 12  # Ennio, 17/12/2026; vale quando a base não traz `km_por_litro`
VELOCIDADE_KMH = 70  # média de estrada, só para estimar as horas de viagem
BTU_POR_TR = 12000


class Erro(ValueError):
    pass


def chave(texto):
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return " ".join("".join(c if c.isalnum() else " " for c in t).split())


def carregar_municipios():
    with MUNICIPIOS.open(encoding="utf-8", newline="") as f:
        return {
            (m["uf"], chave(m["nome"])): {**m, "lat": float(m["lat"]), "lon": float(m["lon"])}
            for m in csv.DictReader(f)
        }


def separar(nome, uf_padrao):
    cidade, barra, uf = str(nome).rpartition("/")
    if not barra:
        cidade, uf = nome, uf_padrao
    if not uf:
        raise Erro(f"'{nome}': informe o estado (Nome/UF ou --uf)")
    return cidade.strip(), uf.strip().upper()


def achar(municipios, nome, uf_padrao=None):
    cidade, uf = separar(nome, uf_padrao)
    achado = municipios.get((uf, chave(cidade)))
    if achado is None:
        parecidas = get_close_matches(chave(cidade), [c for u, c in municipios if u == uf], n=3, cutoff=0.7)
        sugestao = ", ".join(municipios[(uf, p)]["nome"] for p in parecidas)
        raise Erro(f"município '{cidade}/{uf}' não encontrado" + (f"; parecidos: {sugestao}" if sugestao else ""))
    return achado


def linha_reta_km(a, b):
    la, lb = math.radians(a["lat"]), math.radians(b["lat"])
    h = (math.sin((lb - la) / 2) ** 2
         + math.cos(la) * math.cos(lb) * math.sin(math.radians(b["lon"] - a["lon"]) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(h))


def consultar(caminho):
    pedido = urllib.request.Request(OSRM + caminho, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(pedido, timeout=60) as resposta:
        dados = json.load(resposta)
    if dados.get("code") != "Ok":
        raise Erro(f"serviço de rotas respondeu {dados.get('code')}")
    return dados


def pontos(*lugares):
    return ";".join(f"{p['lon']:.4f},{p['lat']:.4f}" for p in lugares)


def distancias(origem, destinos, consulta=consultar):
    """km por estrada da origem a cada destino (None sem estrada) e os avisos de quem ficou sem rota."""
    kms, avisos = [], []
    for i in range(0, len(destinos), LOTE):
        lote = destinos[i : i + LOTE]
        dados = consulta(f"/table/v1/driving/{pontos(origem, *lote)}?sources=0&annotations=distance")
        for destino, metros, ponto in zip(lote, dados["distances"][0][1:], dados["destinations"][1:], strict=True):
            nome = f"{destino['nome']}/{destino['uf']}"
            if destino == origem:
                kms.append(0)
                continue
            if metros is None or ponto.get("distance", 0) > LONGE_DA_ESTRADA_M:
                kms.append(None)
                avisos.append(f"{nome}: sem rota por estrada; conferir se o acesso é só por barco ou aeronave.")
                continue
            km, reta = metros / 1000, linha_reta_km(origem, destino)
            if km > 100 and km > VOLTA_SUSPEITA * reta:
                rota = consulta(f"/route/v1/driving/{pontos(origem, destino)}?steps=true&overview=false")
                balsa = any(p.get("mode") == "ferry" for leg in rota["routes"][0]["legs"] for p in leg["steps"])
                if balsa and km > VOLTA_SEM_ESTRADA * reta:
                    kms.append(None)
                    avisos.append(
                        f"{nome}: a única rota dá uma volta de {km:.0f} km com balsa ({reta:.0f} km em linha reta); "
                        "conferir se o acesso é só por barco ou aeronave."
                    )
                    continue
                avisos.append(f"{nome}: {km:.0f} km por estrada para {reta:.0f} km em linha reta; conferir a rota.")
            kms.append(round(km))
    return kms, avisos


def montar(cidades, uf=None, origem=None, parametros=None, consulta=consultar):
    """(`cidades_atendidas` ou None com menos de duas cidades e sem `origem`, avisos)."""
    municipios = carregar_municipios()
    destinos = []
    for nome in cidades:
        m = achar(municipios, nome, uf)
        if m not in destinos:
            destinos.append(m)
    if len(destinos) < 2 and not origem:
        return None, ["Menos de duas cidades: não há o que gravar em cidades_atendidas."]
    estado = (uf or Counter(d["uf"] for d in destinos).most_common(1)[0][0]).upper()
    if origem:
        partida = achar(municipios, origem, estado)
    else:
        partida = next((m for (u, _), m in municipios.items() if u == estado and m["capital"] == "1"), None)
        if partida is None:
            raise Erro(f"estado '{estado}' desconhecido")
    kms, avisos = distancias(partida, destinos, consulta)
    itens = sorted(
        ({"cidade": d["nome"], "uf": d["uf"], "km": km} for d, km in zip(destinos, kms, strict=True)),
        key=lambda x: (x["km"] is None, x["km"] or 0, x["cidade"]),
    )
    total = 2 * sum(km for km in kms if km is not None)
    litro, consumo = (parametros or {}).get("preco_litro"), (parametros or {}).get("km_por_litro")
    combustivel = None
    if litro and consumo:
        valor = total / consumo * litro
        combustivel = round(valor, -2) if valor >= 100 else round(valor)
        combustivel = int(combustivel)
    saida = {"origem": partida["nome"], "itens": itens, "km_ida_volta_total": total,
             "combustivel_estimado": combustivel}
    return saida, avisos


def _numero(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0


def _tr_do_tipo(aparelho):
    """Capacidade total do tipo em TR: total informado, ou unitária (TR ou BTU/h) vezes a quantidade."""
    qtd = aparelho.get("quantidade")
    if _numero(aparelho.get("capacidade_tr_total")):
        return aparelho["capacidade_tr_total"]
    if _numero(qtd) and _numero(aparelho.get("capacidade_unitaria_tr")):
        return qtd * aparelho["capacidade_unitaria_tr"]
    if _numero(qtd) and _numero(aparelho.get("capacidade_unitaria_btu")):
        return qtd * aparelho["capacidade_unitaria_btu"] / BTU_POR_TR
    return None


def viabilidade(locais, parametros=None, uf=None, origem=None, consulta=consultar):
    """Conta básica por local. `parametros` é o `parametros` da base de custos (km_por_litro, preco_litro).

    Devolve {parametros, locais, total, avisos, dados_servico}. Nada aqui é preço: é o que o local pede de gente,
    estrada e gasolina, para decidir antes da precificação se o serviço cabe."""
    parametros = parametros or {}
    avisos = []
    consumo = parametros.get("km_por_litro")
    consumo_de = "base"
    if not (_numero(consumo) and consumo > 0):
        consumo, consumo_de = KM_POR_LITRO_PADRAO, "padrão do grupo"
    litro = parametros.get("preco_litro") if _numero(parametros.get("preco_litro")) else None
    if litro is None:
        avisos.append("Sem preco_litro na base: a gasolina fica sem valor (litros calculados).")
    municipios = carregar_municipios()
    partida = None
    saida = []
    for local in locais:
        nome = str(local.get("nome") or "").strip()
        if not nome:
            raise Erro("local sem nome")
        tipos, tr_total, qtd_total = [], 0.0, 0
        for ap_ in local.get("aparelhos") or []:
            qtd, tr = ap_.get("quantidade"), _tr_do_tipo(ap_)
            if not _numero(qtd):
                avisos.append(f"{nome}: aparelho '{ap_.get('tipo', '?')}' sem quantidade numérica.")
                continue
            tipos.append({"tipo": ap_.get("tipo", ""), "quantidade": qtd, "capacidade": ap_.get("capacidade", ""),
                          "capacidade_tr": tr})
            qtd_total += qtd
            if tr is None:
                avisos.append(f"{nome}: capacidade em TR de '{ap_.get('tipo', '?')}' não informada; total em TR parcial.")
            else:
                tr_total += tr
        viagens = local.get("viagens_mes") if _numero(local.get("viagens_mes")) else 1
        km_ida, km_fonte = None, ""
        if _numero(local.get("km_mes")):
            km_mes, km_fonte = local["km_mes"], "informado"
        else:
            if partida is None:
                estado = (uf or separar(nome, None)[1]).upper() if (uf or "/" in nome) else None
                if origem:
                    partida = achar(municipios, origem, estado)
                elif estado:
                    partida = next((m for (u, _), m in municipios.items() if u == estado and m["capital"] == "1"), None)
                if partida is None:
                    raise Erro(f"{nome}: informe km_mes, --uf ou --origem para medir a rota")
            destino = achar(municipios, nome, uf)
            if destino == partida:
                km_mes, km_fonte = 0, "mesma cidade da origem"
                avisos.append(f"{nome}: é a cidade de partida; informe km_mes (rodagem dentro da cidade) se houver.")
            else:
                kms, aviso_rota = distancias(partida, [destino], consulta)
                avisos += aviso_rota
                km_ida = kms[0]
                km_mes, km_fonte = (round(2 * km_ida * viagens) if km_ida is not None else None), "rota"
                if km_mes is None:
                    avisos.append(f"{nome}: sem rota por estrada; km do mês em aberto.")
        litros = km_mes / consumo if km_mes is not None else None
        gasolina = litros * litro if litros is not None and litro is not None else None
        horas_estrada = km_mes / VELOCIDADE_KMH if km_mes is not None else None
        pedagio = local["pedagio_viagem"] * viagens if _numero(local.get("pedagio_viagem")) else None
        desgaste_km = local.get("desgaste_por_km", parametros.get("desgaste_por_km"))
        desgaste = km_mes * desgaste_km if km_mes is not None and _numero(desgaste_km) else None
        diaria = local["diaria_dia"] * local["dias_diaria_mes"] if (
            _numero(local.get("diaria_dia")) and _numero(local.get("dias_diaria_mes"))) else None
        saida.append({
            "local": nome, "aparelhos": qtd_total, "tipos": tipos,
            "capacidade_tr": round(tr_total, 1) if tr_total or tipos else None,
            "horas_mes": local.get("horas_mes") if _numero(local.get("horas_mes")) else None,
            "pessoas": local.get("pessoas") if _numero(local.get("pessoas")) else None,
            "km_ida": km_ida, "km_mes": km_mes, "km_fonte": km_fonte,
            "litros_mes": round(litros, 1) if litros is not None else None,
            "gasolina_mes": round(gasolina, 2) if gasolina is not None else None,
            "horas_estrada_mes": round(horas_estrada, 1) if horas_estrada is not None else None,
            "pedagio_mes": pedagio, "diaria_mes": diaria, "desgaste_mes": round(desgaste, 2) if desgaste is not None else None,
        })

    def soma(campo):
        valores = [x[campo] for x in saida if x[campo] is not None]
        return round(sum(valores), 2) if valores else None

    total = {c: soma(c) for c in ("aparelhos", "capacidade_tr", "horas_mes", "km_mes", "litros_mes",
                                  "gasolina_mes", "horas_estrada_mes", "pedagio_mes", "diaria_mes", "desgaste_mes")}
    return {
        "parametros": {"km_por_litro": consumo, "km_por_litro_fonte": consumo_de, "preco_litro": litro,
                       "velocidade_kmh": VELOCIDADE_KMH},
        "locais": saida, "total": total, "avisos": avisos, "dados_servico": _linhas_dados_servico(saida),
    }


def _fmt(v, casas=0):
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _linhas_dados_servico(locais):
    """Uma linha `[campo, informação, onde consta]` por local, pronta para o `dados_servico` do relatório."""
    linhas = []
    for x in locais:
        partes = [f"{_fmt(x['aparelhos'])} aparelhos"]
        if x["capacidade_tr"] is not None:
            partes[0] += f" ({_fmt(x['capacidade_tr'])} TR)"
        if x["horas_mes"] is not None:
            partes.append(f"{_fmt(x['horas_mes'], 1)} h por mês")
        if x["pessoas"] is not None:
            partes.append(f"{_fmt(x['pessoas'])} pessoas")
        if x["km_mes"] is not None:
            viagem = f"{_fmt(x['km_mes'])} km por mês (ida e volta)"
            if x["litros_mes"] is not None:
                viagem += f", {_fmt(x['litros_mes'])} litros"
            if x["gasolina_mes"] is not None:
                viagem += f", R$ {_fmt(x['gasolina_mes'])} de gasolina"
            partes.append(viagem)
        if x["horas_estrada_mes"]:
            partes.append(f"{_fmt(x['horas_estrada_mes'], 1)} h de estrada")
        for rotulo, campo in (("pedágio", "pedagio_mes"), ("diária", "diaria_mes"), ("desgaste do veículo", "desgaste_mes")):
            if x[campo]:
                partes.append(f"{rotulo} R$ {_fmt(x[campo])} por mês")
        linhas.append([f"Viabilidade: {x['local']}", "; ".join(partes), "(C) cálculo"])
    return linhas


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cidades", nargs="*", help="Nome ou Nome/UF")
    ap.add_argument("--viabilidade", help="locais.json: conta básica por local (aceita um local só)")
    ap.add_argument("--saida", help="com --viabilidade, grava o resultado neste JSON")
    ap.add_argument("--uf", help="estado onde o serviço é prestado")
    ap.add_argument("--origem", help="outra cidade de partida, só para conferência")
    ap.add_argument("--base", help="base-custos.json, para o combustível")
    ap.add_argument("--precificacao", help="precificacao.json onde gravar cidades_atendidas")
    a = ap.parse_args(argv)
    if a.origem and a.precificacao:
        ap.error("--origem é só para conferência: no card a origem é a capital do estado")
    if not a.cidades and not a.viabilidade:
        ap.error("informe as cidades ou --viabilidade locais.json")
    try:
        parametros = json.loads(Path(a.base).read_text(encoding="utf-8")).get("parametros") if a.base else None
        if a.viabilidade:
            locais = json.loads(Path(a.viabilidade).read_text(encoding="utf-8")).get("locais") or []
            resultado = viabilidade(locais, parametros, a.uf, a.origem)
            if a.saida:
                Path(a.saida).write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
            return 0
        saida, avisos = montar(a.cidades, a.uf, a.origem, parametros)
        if a.precificacao:
            arquivo = Path(a.precificacao)
            prec = json.loads(arquivo.read_text(encoding="utf-8"))
            if saida is None:
                prec.pop("cidades_atendidas", None)
            else:
                prec["cidades_atendidas"] = saida
            arquivo.write_text(json.dumps(prec, ensure_ascii=False, indent=1), encoding="utf-8")
    except Erro as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as erro:
        print(f"erro: {erro}. Sem distâncias, não grave cidades_atendidas e registre a falta em condicoes.",
              file=sys.stderr)
        return 3
    print(json.dumps({"cidades_atendidas": saida, "avisos": avisos}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
