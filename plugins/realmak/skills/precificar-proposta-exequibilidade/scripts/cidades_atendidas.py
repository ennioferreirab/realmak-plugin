#!/usr/bin/env python3
"""Distância por estrada até cada cidade atendida, a partir da capital do estado (campo `cidades_atendidas`).

Só Python da biblioteca padrão. Coordenadas em `assets/municipios.csv`; a rota vem do serviço público OSRM
(OpenStreetMap), que só recebe as coordenadas.

    python cidades_atendidas.py --uf PR --base base-custos.json --precificacao analise/precificacao.json \
        Curitiba Londrina "Foz do Iguaçu" "Joinville/SC"

`--uf` é o estado onde o serviço é prestado (a origem é a capital dele); cidade de outro estado vai como Nome/UF.
`km` é a distância só de ida; null quando não há rota por estrada. Com menos de duas cidades nada é gravado.
`--origem "Brasília/DF"` mede a partir de outra cidade, só para conferência (não grava no card).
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
    """(`cidades_atendidas` ou None com menos de duas cidades, avisos)."""
    municipios = carregar_municipios()
    destinos = []
    for nome in cidades:
        m = achar(municipios, nome, uf)
        if m not in destinos:
            destinos.append(m)
    if len(destinos) < 2:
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cidades", nargs="+", help="Nome ou Nome/UF")
    ap.add_argument("--uf", help="estado onde o serviço é prestado")
    ap.add_argument("--origem", help="outra cidade de partida, só para conferência")
    ap.add_argument("--base", help="base-custos.json, para o combustível")
    ap.add_argument("--precificacao", help="precificacao.json onde gravar cidades_atendidas")
    a = ap.parse_args(argv)
    if a.origem and a.precificacao:
        ap.error("--origem é só para conferência: no card a origem é a capital do estado")
    try:
        parametros = json.loads(Path(a.base).read_text(encoding="utf-8")).get("parametros") if a.base else None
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
