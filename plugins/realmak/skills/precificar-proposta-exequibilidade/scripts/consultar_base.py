"""Consulta a base de custos (versão 2) e devolve os valores para a planilha de proposta.

Uso:
    python consultar_base.py base-custos.json --listar
    python consultar_base.py base-custos.json --empresa aforca
    python consultar_base.py base-custos.json --empresa aforca --cargo "Técnico de manutenção"
    python consultar_base.py base-custos.json --empresa aforca --cargo "Técnico especializado" --salario-premissa 2500
    python consultar_base.py base-custos.json --empresa aforca --cargo "Técnico de manutenção" --salario-piso 2100

Sem --cargo, mostra regime tributário, tributos, encargos e os padrões do grupo.
Com --cargo, calcula o custo mensal de uma pessoa e a linha pronta para a aba Custos MO do modelo:

    custo mensal = (salário + adicional) x (1 + encargos da empresa) + (VR + VT) x dias úteis + uniforme
    adicional    = salário x percentual do grupo, só quando o cargo está marcado; periculosidade e
                   insalubridade não se somam: entra o maior (CLT, art. 193, § 2º)

C = salário + adicional, D = encargos, E = benefícios e uniforme, de modo que C x (1 + D) + E feche no custo.
Padrão do grupo em branco não entra na conta.
"""

import argparse
import json
import sys
import unicodedata

ADICIONAIS = (("periculosidade", "periculosidade_pct"), ("insalubridade", "insalubridade_pct"))


def chave(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return t.lower().strip()


def conferir_versao(base):
    if not isinstance(base.get("cargos"), list) or not isinstance(base.get("padroes_grupo"), dict):
        sys.exit(
            "Base de custos no formato antigo (sem `cargos` e `padroes_grupo`). "
            "Busque a base atual da plataforma ou gere de novo com ingerir_custos.py."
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


def linha_custos_mo(base, slug, cargo, salario_premissa=None, salario_piso=None):
    empresa = base["empresas"][slug]
    linha = next((c for c in base["cargos"] if chave(c.get("cargo")) == chave(cargo)), None)
    if linha is None:
        disponiveis = ", ".join(c["cargo"] for c in base["cargos"])
        sys.exit(
            f"Cargo '{cargo}' não está na base. Disponíveis: {disponiveis}. "
            "Honorário de prestador (PJ) fica em `modelos_proposta` (veja --listar)."
        )

    padroes = base["padroes_grupo"]
    avisos = []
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

    encargos = encargos_total(empresa)
    if encargos is None:
        sys.exit(f"{empresa.get('nome') or slug}: base sem encargos sociais; não há como calcular o custo do cargo.")

    valores = {}
    for marca, campo in ADICIONAIS:
        if linha.get(marca):
            if padroes.get(campo) is None:
                avisos.append(f"cargo marcado com {marca}, mas o percentual do grupo está em branco: não entrou na conta")
            else:
                valores[marca] = salario * padroes[campo] / 100
    adicional = max(valores.values(), default=0.0)
    if len(valores) > 1:
        avisos.append("periculosidade e insalubridade não se somam: entrou a maior")

    dias = padroes.get("dias_uteis_mes")
    diarios = (padroes.get("vr_dia") or 0) + (padroes.get("vt_dia") or 0)
    if diarios and dias is None:
        avisos.append("dias úteis em branco nos padrões do grupo: VR e VT não entraram na conta")
    vr_vt = diarios * (dias or 0)
    uniforme = padroes.get("uniforme_mes") or 0

    c = salario + adicional
    e = vr_vt + uniforme
    custo = c * (1 + encargos) + e
    horas = (base.get("parametros") or {}).get("horas_mes")
    saida = {
        "cargo": linha["cargo"],
        "salario_base": salario,
        "periculosidade": bool(linha.get("periculosidade")),
        "insalubridade": bool(linha.get("insalubridade")),
        "adicional": round(adicional, 2),
        "C_salario_base": round(c, 2),
        "D_encargos_adicionais": round(encargos, 4),
        "E_beneficios": round(e, 2),
        "E_detalhe": {"vr_vt": round(vr_vt, 2), "uniforme": round(uniforme, 2)},
        "custo_mensal": round(custo, 2),
        "custo_mensal_sem_adicional": round(salario * (1 + encargos) + e, 2),
        "custo_hora": round(custo / horas, 2) if horas else None,
        "avisos": avisos,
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
            "despesas_mensais_empresa": base.get("despesas_mensais_empresa", []),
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
