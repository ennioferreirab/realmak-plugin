"""Consulta a base de custos (versão 2) e devolve os valores para a planilha de proposta.

Uso:
    python consultar_base.py base-custos.json --listar
    python consultar_base.py base-custos.json --empresa aforca
    python consultar_base.py base-custos.json --empresa aforca --cargo "Técnico de manutenção"
    python consultar_base.py base-custos.json --empresa aforca --cargo "Técnico especializado" --salario-premissa 2500
    python consultar_base.py base-custos.json --empresa aforca --cargo "Técnico de manutenção" --salario-piso 2100

Sem --cargo, mostra regime tributário, tributos, encargos (itens, grupos e total) e os padrões do grupo.
Com --cargo, devolve o custo mensal de uma pessoa que a base já calculou para a empresa (`custos_cargos`) e a
linha pronta para a aba Custos MO do modelo: C = remuneração, D = encargos, E = VR, VT e uniforme.

Só quando o salário muda (piso do edital ou premissa de cargo sem salário) a conta é refeita aqui, igual à da
plataforma: CLT = (salário + adicionais) x (1 + encargos) + VR e VT sem o desconto do empregado + uniforme;
PJ = valor mensal, sem encargos nem benefícios. Não há lucro nem custo de administração da empresa.
"""

import argparse
import json
import sys
import unicodedata
from decimal import ROUND_HALF_UP, Decimal


def chave(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return t.lower().strip()


def conferir_versao(base):
    if not isinstance(base.get("custos_cargos"), list):
        sys.exit(
            "Base de custos sem o custo por cargo (`custos_cargos`). "
            "Busque a base atual da plataforma (ferramenta precificacao_base_custos)."
        )


def empresa_slug(base, nome):
    k = chave(nome).replace(" ", "")
    for slug, e in base["empresas"].items():
        if not slug.startswith("_") and (slug == k or chave(e.get("nome")).replace(" ", "") == k):
            return slug
    sys.exit(f"Empresa '{nome}' não está na base. Disponíveis: {', '.join(k for k in base['empresas'] if k[0] != '_')}")


def encargos_total(empresa):
    enc = empresa.get("encargos_sociais") or {}
    if enc.get("total") is not None:
        return enc["total"]
    grupos = [v for v in (enc.get("grupos") or {}).values() if v is not None]
    return sum(grupos) if grupos else None


def resumo_empresa(base, slug):
    e = base["empresas"][slug]
    trib = e.get("tributos") or {}
    return {
        "empresa": e.get("nome") or slug,
        "competencia": base["competencia"],
        "regime_tributario": e.get("regime_tributario"),
        "aliquota_tributos": trib.get("aliquota"),
        "retencao_tipica": trib.get("retencao_tipica"),
        "pendencia_tributos": trib.get("pendente"),
        "tributos": trib,
        "encargos_sociais": e.get("encargos_sociais"),
        "padroes_grupo": base["padroes_grupo"],
    }


def _d(v):
    return Decimal(str(v or 0))


def _centavos(v):
    return float(v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def conta_com_salario(base, slug, cargo, salario):
    """A conta da plataforma para um salário diferente do cadastrado (piso do edital ou premissa)."""
    empresa = base["empresas"][slug]
    padroes = base["padroes_grupo"]
    pj = cargo.get("vinculo") == "pj"
    total = 0 if pj else encargos_total(empresa)
    if total is None:
        sys.exit(f"{empresa.get('nome') or slug}: base sem encargos sociais; não há como calcular o custo do cargo.")
    s = _d(salario)
    peric = s * _d(padroes.get("periculosidade_pct")) / 100 if cargo.get("periculosidade") else _d(0)
    insal = _d(padroes.get("salario_minimo")) * _d(cargo.get("insalubridade_grau")) / 100
    adicionais = [
        {"campo": campo, "pct": pct, "valor": s * _d(pct) / 100} for campo, pct in (cargo.get("adicionais") or {}).items()
    ]
    remuneracao = s + peric + insal + sum((a["valor"] for a in adicionais), _d(0))
    dias = _d(0 if pj else padroes.get("dias_uteis_mes"))
    vr = dias * _d(padroes.get("vr_dia"))
    vr_desconto = min(_d(padroes.get("desconto_vr_mes")), vr)
    vt = dias * _d(padroes.get("vt_dia"))
    vt_desconto = min(s * _d(padroes.get("desconto_vt_pct")) / 100, vt)
    uniforme = _d(0 if pj else padroes.get("uniforme_mes"))
    encargos = remuneracao * _d(total)
    beneficios = vr - vr_desconto + vt - vt_desconto + uniforme
    custo = remuneracao + encargos + beneficios
    horas = _d(cargo.get("horas_mes") or padroes.get("horas_mes") or (base.get("parametros") or {}).get("horas_mes"))
    return {
        "salario_base": _centavos(s),
        "periculosidade": _centavos(peric),
        "insalubridade": _centavos(insal),
        "adicionais": [{**a, "valor": _centavos(a["valor"])} for a in adicionais],
        "remuneracao": _centavos(remuneracao),
        "encargos_pct": float(total),
        "encargos": _centavos(encargos),
        "vr": _centavos(vr),
        "vr_desconto": _centavos(vr_desconto),
        "vt": _centavos(vt),
        "vt_desconto": _centavos(vt_desconto),
        "uniforme": _centavos(uniforme),
        "beneficios": _centavos(beneficios),
        "custo_mensal": _centavos(custo),
        "horas_mes": float(horas) if horas else None,
        "custo_hora": _centavos(custo / horas) if horas else None,
    }


def linha_custos_mo(base, slug, cargo, salario_premissa=None, salario_piso=None):
    linha = next((c for c in base["cargos"] if chave(c.get("cargo")) == chave(cargo)), None)
    if linha is None:
        disponiveis = ", ".join(c["cargo"] for c in base["cargos"])
        sys.exit(f"Cargo '{cargo}' não está na base. Disponíveis: {disponiveis}.")

    cadastrado = linha.get("salario_base")
    # Piso exigido pelo edital só sobe o salário: menor que o cadastrado, vale o cadastrado.
    salario = max((v for v in (cadastrado, salario_piso) if v is not None), default=None)
    premissa = salario is None
    if premissa:
        condicao = f"{linha['cargo']} está sem salário na base de custos: o preço usa uma premissa a confirmar."
        if salario_premissa is None:
            return {
                "cargo": linha["cargo"],
                "salario_base": None,
                "condicao": condicao,
                "nota": "defina o salário como premissa identificada (P) e repita com --salario-premissa",
            }
        salario = salario_premissa

    conta = next(
        (c for c in base["custos_cargos"] if c.get("empresa") == slug and chave(c.get("cargo")) == chave(cargo)), None
    )
    if conta is None or salario != cadastrado:
        conta = conta_com_salario(base, slug, linha, salario)

    vr_desconto, vt_desconto = conta.get("vr_desconto") or 0, conta.get("vt_desconto") or 0
    saida = {
        "cargo": linha["cargo"],
        "vinculo": linha.get("vinculo") or "clt",
        "salario_base": conta["salario_base"],
        "periculosidade": conta["periculosidade"],
        "insalubridade": conta["insalubridade"],
        "insalubridade_grau": linha.get("insalubridade_grau") or 0,
        "adicionais": [a for a in conta.get("adicionais") or [] if a.get("valor")],
        "C_salario_base": conta["remuneracao"],
        "D_encargos_adicionais": conta["encargos_pct"],
        "E_beneficios": conta["beneficios"],
        "E_detalhe": {
            "vr": round((conta.get("vr") or 0) - vr_desconto, 2),
            "vr_desconto_empregado": vr_desconto,
            "vt": round((conta.get("vt") or 0) - vt_desconto, 2),
            "vt_desconto_empregado": vt_desconto,
            "uniforme": conta.get("uniforme") or 0,
        },
        "encargos_valor": conta["encargos"],
        "custo_mensal": conta["custo_mensal"],
        "horas_mes": conta.get("horas_mes"),
        "custo_hora": conta.get("custo_hora"),
    }
    if premissa:
        saida["salario_e_premissa"] = True
        saida["condicao"] = condicao
    if salario_piso is not None:
        saida["salario_e_piso"] = salario != cadastrado
        saida["salario_piso"] = salario_piso
        saida["salario_cadastrado"] = cadastrado
    return saida


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("base")
    ap.add_argument("--empresa")
    ap.add_argument("--cargo")
    ap.add_argument("--salario-premissa", type=float, help="salário (P) para cargo sem salário na base")
    ap.add_argument("--salario-piso", type=float, help="piso do sindicato, só quando o edital exige; vale se for maior que o cadastrado")
    ap.add_argument("--listar", action="store_true", help="lista empresas, cargos e referências da base")
    a = ap.parse_args()
    if a.salario_piso is not None and a.salario_piso <= 0:
        ap.error("--salario-piso precisa ser maior que zero")
    with open(a.base, encoding="utf-8") as f:
        base = json.load(f)
    conferir_versao(base)

    if a.listar or not a.empresa:
        saida = {
            "competencia": base["competencia"],
            "empresas": {k: e.get("nome") for k, e in base["empresas"].items() if not k.startswith("_")},
            "cargos": base["cargos"],
            "padroes_grupo": base["padroes_grupo"],
            "modelos_proposta": base.get("modelos_proposta", []),
            "markup_referencia": base.get("markup_referencia", []),
            "alertas": base.get("alertas", []),
        }
    else:
        slug = empresa_slug(base, a.empresa)
        saida = resumo_empresa(base, slug)
        if a.cargo:
            saida["custos_mo"] = linha_custos_mo(base, slug, a.cargo, a.salario_premissa, a.salario_piso)
    print(json.dumps(saida, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
