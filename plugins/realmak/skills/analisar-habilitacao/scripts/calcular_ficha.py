#!/usr/bin/env python3
"""Contas da habilitação por ficha, sem o modelo fazer aritmética: quantidades e percentuais dos atestados,
validade das certidões na data da sessão e índices contábeis. Entrada e saída em JSON.

Uso:
  python3 calcular_ficha.py quantidades <entrada.json>
  python3 calcular_ficha.py certidoes   <entrada.json>
  python3 calcular_ficha.py indices     <entrada.json>
(ou `-` para ler o JSON do stdin). Formatos em references/ficha.md.

quantidades: {"exigencias":[{id, tipos[], unidade, minimo? | percentual+base, periodo_minimo_meses?, capacidade?{min,max,unidade}}],
              "linhas":[{documento, contrato?, tipo, quantidade, unidade, capacidade?{valor,unidade}, pagina, status?, periodo?{inicio,fim}, titular_ok?}]}
  - só conta linha `status: "verificado"` com número; "não lido" nunca vira zero: fica em `nao_lidos` e o resultado
    é `indeterminado` enquanto ele puder fechar a conta (abrir o original);
  - o mesmo contrato, tipo e capacidade em dois documentos (atestado e CAT) conta uma vez, pelo maior valor; capacidades
    diferentes do mesmo tipo e contrato somam;
  - unidade diferente da exigida ou `titular_ok: false` não conta (vai para `descartadas`, com o motivo);
  - `capacidade` na exigência (ex.: 9 a 80 mil BTU/h, 5 a 20 TR) filtra pela capacidade unitária da linha (BTU/h e TR se convertem,
    1 TR = 12.000 BTU/h); fora da faixa vai para `descartadas`; linha sem capacidade lida vai para `nao_lidos`;
  - `status` ausente com `quantidade` numérica vale `verificado` (a ficha só traz quantidade verificada);
  - `duvida: true` na linha (equivalência de tipo em aberto, ex.: "split VRF" contando como VRF) tira a linha de `provado` e a lista
    em `com_duvida`; se só com ela a conta fecha, o resultado é `parcial` (decisão do técnico), nunca `atende`;
  - tempo: períodos dos contratos que entraram na conta, sobrepostos contam uma vez (períodos somados).
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date

DIAS_MES = 30.4375
BTU_POR_TR = 12000.0


def _data(valor) -> date | None:
    try:
        return date.fromisoformat(str(valor)[:10])
    except (TypeError, ValueError):
        return None


def _num(valor):
    if isinstance(valor, bool) or valor is None:
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _limpo(x: float):
    return int(x) if float(x).is_integer() else round(x, 4)


def _capacidade(valor, unidade, alvo: str):
    """Capacidade unitária na unidade da exigência (BTU/h e TR se convertem); None se não der para comparar."""
    v = _num(valor)
    if v is None:
        return None
    de = str(unidade or "").strip().lower().replace("/h", "").replace("btus", "btu")
    para = str(alvo or "").strip().lower().replace("/h", "").replace("btus", "btu")
    if de == para:
        return v
    if de == "tr" and para == "btu":
        return v * BTU_POR_TR
    if de == "btu" and para == "tr":
        return v / BTU_POR_TR
    return None


def _fora_da_faixa(cap: float, faixa: dict) -> bool:
    minimo, maximo = _num(faixa.get("min")), _num(faixa.get("max"))
    return (minimo is not None and cap < minimo) or (maximo is not None and cap > maximo)


def requerido(exigencia: dict):
    """Mínimo da exigência: o número dito ou o percentual da base (unidades inteiras arredondam para cima)."""
    minimo = _num(exigencia.get("minimo"))
    if minimo is not None:
        return _limpo(minimo)
    pct, base = _num(exigencia.get("percentual")), _num(exigencia.get("base"))
    if pct is None or base is None:
        return None
    valor = base * pct / 100
    if exigencia.get("unidade", "un") == "un":
        return int(math.ceil(round(valor, 9)))
    return _limpo(math.ceil(round(valor * 100, 9)) / 100)


def meses_somados(intervalos: list[tuple[date, date]]) -> float:
    """Meses cobertos pela união dos períodos (sobreposição conta uma vez)."""
    uniao: list[list[date]] = []
    for ini, fim in sorted(intervalos):
        if uniao and ini <= uniao[-1][1]:
            uniao[-1][1] = max(uniao[-1][1], fim)
        else:
            uniao.append([ini, fim])
    return round(sum((f - i).days for i, f in uniao) / DIAS_MES, 1)


def quantidade(exigencia: dict, linhas: list[dict]) -> dict:
    tipos = {str(t).strip().lower() for t in exigencia.get("tipos", [])}
    unidade = str(exigencia.get("unidade", "un")).strip().lower()
    minimo = requerido(exigencia)
    contam: dict[tuple, dict] = {}
    descartadas: list[dict] = []
    nao_lidos: list[dict] = []
    com_duvida: list[dict] = []
    for linha in linhas:
        if str(linha.get("tipo", "")).strip().lower() not in tipos:
            continue
        ref = {"documento": linha.get("documento"), "tipo": linha.get("tipo"), "pagina": linha.get("pagina")}
        qtd = _num(linha.get("quantidade"))
        faixa = exigencia.get("capacidade")
        cap_linha = linha.get("capacidade")
        if isinstance(cap_linha, dict):
            cap_valor, cap_unidade = cap_linha.get("valor"), cap_linha.get("unidade")
        else:
            cap_valor, cap_unidade = cap_linha, linha.get("capacidade_unidade")
        status = linha.get("status") or ("verificado" if qtd is not None else "não lido")
        cap = _capacidade(cap_valor, cap_unidade, faixa.get("unidade")) if faixa else None
        if status != "verificado" or qtd is None:
            nao_lidos.append({**ref, "status": status})
        elif faixa and cap is None:
            nao_lidos.append({**ref, "status": "sem capacidade lida"})
        elif faixa and _fora_da_faixa(cap, faixa):
            descartadas.append({**ref, "quantidade": qtd, "motivo": f"capacidade {_limpo(cap)} {faixa.get('unidade')} fora da faixa"})
        elif linha.get("duvida") is True:
            com_duvida.append({**ref, "quantidade": qtd, "motivo": linha.get("motivo_duvida")})
        elif linha.get("titular_ok") is False:
            descartadas.append({**ref, "quantidade": qtd, "motivo": "documento de outro titular"})
        elif str(linha.get("unidade", "")).strip().lower() != unidade:
            descartadas.append({**ref, "quantidade": qtd, "motivo": f"unidade {linha.get('unidade')} diferente de {unidade}"})
        elif qtd < 0:
            descartadas.append({**ref, "quantidade": qtd, "motivo": "quantidade negativa"})
        else:
            # mesmo contrato, tipo e capacidade em outro documento (atestado e CAT, cópia, adendo) é o mesmo serviço;
            # capacidades diferentes do mesmo tipo (12.000 e 18.000 BTU/h) são aparelhos diferentes e somam
            chave = (linha.get("contrato") or linha.get("documento"), str(linha.get("tipo")).strip().lower(),
                     None if cap_valor is None else (_limpo(_num(cap_valor)), str(cap_unidade or "").strip().lower()))
            nova = {**ref, "contrato": linha.get("contrato"), "quantidade": qtd, "periodo": linha.get("periodo")}
            atual = contam.get(chave)
            if atual is None:
                contam[chave] = nova
                continue
            ganha, perde = (nova, atual) if qtd > atual["quantidade"] else (atual, nova)
            contam[chave] = ganha
            descartadas.append({"documento": perde["documento"], "tipo": perde["tipo"], "pagina": perde.get("pagina"),
                                "quantidade": _limpo(perde["quantidade"]),
                                "motivo": "mesmo contrato e tipo em outro documento: conta uma vez, pelo maior valor"})
    parcelas = [{**{k: v for k, v in p.items() if k != "periodo"}, "quantidade": _limpo(p["quantidade"])} for p in contam.values()]
    provado = _limpo(sum(p["quantidade"] for p in contam.values()))
    intervalos, sem_periodo = [], []
    for p in contam.values():
        per = p.get("periodo") or {}
        ini, fim = _data(per.get("inicio")), _data(per.get("fim"))
        if ini and fim and fim >= ini:
            intervalos.append((ini, fim))
        else:
            sem_periodo.append(p["documento"])
    meses = meses_somados(intervalos)
    meses_min = _num(exigencia.get("periodo_minimo_meses"))
    qtd_ok = (provado > 0) if minimo is None else provado >= minimo
    meses_ok = None if meses_min is None else meses >= meses_min
    duvida_total = sum(d["quantidade"] for d in com_duvida)
    fecha_so_com_duvida = bool(com_duvida) and not qtd_ok and minimo is not None and provado + duvida_total >= minimo
    if qtd_ok and meses_ok is not False:
        resultado = "atende"
    elif fecha_so_com_duvida or qtd_ok:
        resultado = "parcial"
    elif nao_lidos:
        resultado = "indeterminado"
    elif provado > 0:
        resultado = "parcial"
    else:
        resultado = "nao_provado"
    soma = " + ".join(str(_limpo(p["quantidade"])) for p in contam.values()) or "0"
    if minimo is None:
        contra = "sem mínimo numérico"
    elif exigencia.get("minimo") is None and exigencia.get("percentual") is not None:
        contra = f"{minimo} ({_limpo(_num(exigencia['percentual']))}% de {_limpo(_num(exigencia.get('base')))})"
    else:
        contra = str(minimo)
    return {
        "id": exigencia.get("id"), "unidade": unidade, "requerido": minimo, "provado": provado,
        "saldo": None if minimo is None else _limpo(provado - minimo), "conta": f"{soma} = {provado} contra {contra}",
        "resultado": resultado, "parcelas": parcelas, "descartadas": descartadas, "nao_lidos": nao_lidos,
        "com_duvida": com_duvida, "fecha_so_com_duvida": fecha_so_com_duvida,
        "meses": meses, "meses_minimo": meses_min, "meses_ok": meses_ok, "contratos_sem_periodo": sem_periodo,
    }


def certidoes(entrada: dict) -> dict:
    sessao = _data(entrada.get("sessao"))
    if sessao is None:
        raise SystemExit("certidoes: informe `sessao` AAAA-MM-DD")
    margem = int(entrada.get("margem_dias", 0))
    saida = []
    for linha in entrada.get("linhas", []):
        validade = _data(linha.get("validade"))
        if validade is None:
            situacao, acao = "validade_nao_lida", "verificar"
        else:
            dias = (validade - sessao).days
            if dias >= margem:
                situacao, acao = "vigente", "nenhuma"
            elif linha.get("emitivel_na_hora"):
                situacao, acao = "vence_antes_da_sessao", "emitir"
            else:
                situacao, acao = "vencida_nao_emitivel_na_hora", "providenciar"
        saida.append({"chave": linha.get("chave"), "documento": linha.get("documento"), "validade": linha.get("validade"),
                      "dias_apos_sessao": None if validade is None else (validade - sessao).days,
                      "situacao": situacao, "acao": acao})
    return {"sessao": str(sessao), "margem_dias": margem, "linhas": saida}


def indices(entrada: dict) -> dict:
    operador = entrada.get("operador", ">=")
    minimos = entrada.get("minimos", {"lg": 1, "lc": 1, "sg": 1})
    passa = (lambda v, m: v > m) if operador == ">" else (lambda v, m: v >= m)
    saida = []
    for b in entrada.get("balancos", []):
        n = {k: _num(b.get(k)) for k in ("ativo_circulante", "passivo_circulante", "realizavel_lp", "exigivel_lp", "ativo_total",
                                          "patrimonio_liquido", "capital_social")}
        exigivel = None if n["passivo_circulante"] is None else n["passivo_circulante"] + (n["exigivel_lp"] or 0)
        valores = {
            "lg": None if None in (n["ativo_circulante"], exigivel) or not exigivel else (n["ativo_circulante"] + (n["realizavel_lp"] or 0)) / exigivel,
            "lc": None if None in (n["ativo_circulante"], n["passivo_circulante"]) or not n["passivo_circulante"] else n["ativo_circulante"] / n["passivo_circulante"],
            "sg": None if None in (n["ativo_total"], exigivel) or not exigivel else n["ativo_total"] / exigivel,
        }
        indice = {}
        for nome, v in valores.items():
            m = _num(minimos.get(nome))
            ok = None if v is None or m is None else passa(v, m)
            indice[nome] = {"valor": None if v is None else round(v, 4), "minimo": m, "ok": ok,
                            "arredondamento_interfere": None if v is None or m is None else passa(round(v, 2), m) != ok}
        capital = _num(entrada.get("capital_minimo"))
        pl = _num(entrada.get("pl_minimo"))
        extra = {}
        if capital is not None:
            extra["capital_social_ok"] = None if n["capital_social"] is None else n["capital_social"] >= capital
        if pl is not None:
            extra["patrimonio_liquido_ok"] = None if n["patrimonio_liquido"] is None else n["patrimonio_liquido"] >= pl
        oks = [i["ok"] for i in indice.values()]
        saida.append({"exercicio": b.get("exercicio"), "documento": b.get("documento"), "pagina": b.get("pagina"), "indices": indice,
                      **extra, "indices_ok": None if None in oks else all(oks)})
    return {"operador": operador, "balancos": saida}


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in ("quantidades", "certidoes", "indices"):
        print(__doc__, file=sys.stderr)
        return 2
    if argv[2] == "-":
        bruto = sys.stdin.read()
    else:
        with open(argv[2], encoding="utf-8") as arquivo:
            bruto = arquivo.read()
    entrada = json.loads(bruto)
    if argv[1] == "quantidades":
        saida = {"calculos": [quantidade(e, entrada.get("linhas", [])) for e in entrada.get("exigencias", [])]}
    elif argv[1] == "certidoes":
        saida = certidoes(entrada)
    else:
        saida = indices(entrada)
    print(json.dumps(saida, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
