"""Preenche somente entradas do modelo de proposta de manutenção."""

from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

from openpyxl import load_workbook
from openpyxl.workbook.properties import CalcProperties

MODELO = Path(__file__).resolve().parents[1] / "assets/Modelo_Proposta_Comercial_Exequibilidade_Manutencao.xlsx"

PREMISSAS = dict(zip(
    (
        "edital", "contratante", "objeto", "uasg_orgao", "processo", "local", "data_proposta",
        "validade_dias", "vigencia_meses", "teto_mensal", "preco_mensal", "verba_pecas_sob_demanda",
        "tributos", "administracao", "contingencia", "margem_minima", "dias_uteis",
        "horas_jornada", "fator_produtivo", "reserva_horas", "glosa_maxima",
        "capital_giro_meses", "primeiro_ciclo_dias", "limite_desconto", "proponente", "cnpj",
        "contato", "representante_legal", "responsavel_tecnico", "parque_total",
        "primeiro_ciclo_horas", "primeiro_ciclo_capacidade",
    ),
    range(5, 37), strict=True,
))
CONTEUDO_PROPOSTA = dict(zip(
    ("preco", "pecas", "atendimento", "mobilizacao", "reajuste", "observacoes"),
    range(16, 22), strict=True,
))
OPERACAO = dict(zip(
    (
        "pecas", "cmms", "deslocamentos", "ferramentas", "ensaios", "epis", "garantias",
        "treinamentos", "residuos", "subcontratacao", "comunicacao", "mobilizacao",
        "capital_giro", "bases", "plantao", "consumiveis", "instalacao", "outro",
    ),
    range(5, 23), strict=True,
))
TABELAS = {
    "equipamentos": ("Equipamentos", 5, 104, ("A", "B", "C", "D", "F", "G", "J", "K")),
    "itens_edital": ("Itens do Edital", 5, 204, ("A", "B", "C", "D", "E", "F")),
    "mao_de_obra": ("Custos MO", 5, 14, ("A", "B", "C", "D", "E", "G")),
    "pecas": ("Peças Preventiva", 5, 54, ("B", "C", "D", "F", "G", "H")),
    "obrigacoes": ("Obrigações e SLA", 5, 34, ("A", "B", "C", "D", "E", "F", "G")),
    "fontes": ("Fontes", 5, 24, ("A", "B", "C", "D", "E", "F")),
    "pendencias": ("Fontes", 29, 30, ("A", "B", "C", "D", "E", "F")),
}
TIPOS_DE_LINHA = ("Equipamento", "Rotina", "Serviço")
NUMERICAS = set(range(12, 29)) | {34, 35, 36}
PERCENTUAIS = {"tributos", "administracao", "contingencia", "margem_minima", "fator_produtivo", "glosa_maxima", "limite_desconto"}


def campos(objeto, aceitos, contexto):
    if not isinstance(objeto, dict):
        raise ValueError(f"{contexto}: esperado um objeto JSON.")
    if desconhecidos := objeto.keys() - aceitos.keys():
        raise ValueError(f"{contexto}: campos desconhecidos: {', '.join(sorted(desconhecidos))}.")
    return objeto


def numero(valor, contexto, *, percentual=False, positivo=False):
    if valor is None:
        return
    if type(valor) not in (int, float) or not math.isfinite(valor) or valor < 0:
        raise ValueError(f"{contexto}: esperado número finito não negativo ou null.")
    if (percentual and valor > 1) or (positivo and valor == 0):
        raise ValueError(f"{contexto}: valor fora da faixa.")


def gravar(aba, endereco, valor):
    if valor is None:
        return
    celula = aba[endereco]
    if celula.data_type == "f":
        raise ValueError(f"{aba.title}!{endereco}: célula de fórmula protegida.")
    if type(valor) not in (str, int, float, date):
        raise ValueError(f"{aba.title}!{endereco}: valor deve ser texto, número ou null.")
    if isinstance(valor, str) and len(valor) > 32767:
        raise ValueError(f"{aba.title}!{endereco}: texto ultrapassa o limite de uma célula.")
    if type(valor) in (int, float):
        numero(valor, f"{aba.title}!{endereco}")
    celula.value = valor
    if isinstance(valor, str):
        celula.data_type = "s"


def preencher_tabela(planilha, dados, chave, especificacao):
    aba, inicio, fim, colunas = especificacao
    linhas = dados.get(chave, [])
    if not isinstance(linhas, list) or len(linhas) > fim - inicio + 1:
        raise ValueError(f"{chave}: esperado até {fim - inicio + 1} linhas.")
    for n, linha in enumerate(linhas, inicio):
        if not isinstance(linha, list) or len(linha) != len(colunas):
            raise ValueError(f"{chave}: linha {n - inicio + 1} precisa ter {len(colunas)} valores.")
        if chave == "equipamentos":
            for i in (2, 3, 4):
                numero(linha[i], chave, positivo=i == 3)
            if linha[5] not in (None, "Minutos", "Horas"):
                raise ValueError("equipamentos: unidade de tempo deve ser Minutos ou Horas.")
            if linha[7] not in TIPOS_DE_LINHA:
                raise ValueError(f"equipamentos: linha {n - inicio + 1}: o tipo deve ser {', '.join(TIPOS_DE_LINHA)}.")
        elif chave == "itens_edital":
            for i in (3, 4, 5):
                numero(linha[i], chave)
        elif chave == "mao_de_obra":
            for i in (1, 2, 3, 4):
                numero(linha[i], chave)
        elif chave == "pecas":
            for i in (1, 2, 4):
                numero(linha[i], chave)
        for col, valor in zip(colunas, linha, strict=True):
            gravar(planilha[aba], f"{col}{n}", valor)


def valor_da_premissa(dados, chave):
    entrada = (dados.get("premissas") or {}).get(chave)
    return entrada.get("valor") if isinstance(entrada, dict) else entrada


def conferir_parque(dados):
    """Cada aparelho conta uma vez, e a soma é a quantidade do edital."""
    linhas = dados.get("equipamentos") or []
    if not linhas:
        return
    itens = [str(linha[0]).strip().casefold() for linha in linhas if linha[7] == "Equipamento"]
    if repetidos := sorted({item for item in itens if itens.count(item) > 1}):
        raise ValueError(f"equipamentos: item repetido como Equipamento ({', '.join(repetidos)}). Some as quantidades ou marque a outra visita como Rotina.")
    total = valor_da_premissa(dados, "parque_total")
    if total is None:
        raise ValueError("premissas.parque_total: informe o total de equipamentos do edital, com a fonte.")
    soma = sum(linha[2] or 0 for linha in linhas if linha[7] == "Equipamento")
    if soma != total:
        raise ValueError(f"equipamentos: as linhas Equipamento somam {soma:g}, mas o edital tem {total:g} (premissas.parque_total).")
    if valor_da_premissa(dados, "reserva_horas") and any(linha[7] == "Serviço" for linha in linhas):
        raise ValueError("premissas.reserva_horas: as linhas de Serviço já trazem essas horas. Use só uma das duas formas.")


def conferir_custos(dados):
    """Custo sem valor precisa de motivo: em branco, a margem parece maior do que é."""
    if valor_da_premissa(dados, "administracao"):
        raise ValueError("premissas.administracao: a administração da empresa fica fora do preço (regra do grupo). Use 0.")
    operacao = dados.get("operacao") or {}
    if not operacao and valor_da_premissa(dados, "preco_mensal") is None:
        return
    com_pecas = bool(dados.get("pecas"))
    faltam = [chave for chave in OPERACAO if not (chave == "pecas" and com_pecas)
              and not str((operacao.get(chave) or {}).get("fonte") or "").strip()]
    if faltam:
        raise ValueError(f"operacao: falta valor ou motivo em {', '.join(faltam)}. Informe mensal e fonte; se não se aplica, "
                         'mensal 0 e "Não se aplica: <motivo>"; se falta cotação, mensal estimado e "A cotar: <base da estimativa>".')


def conferir_itens(dados):
    """Os itens do edital fecham com o valor global e respeitam o máximo unitário."""
    itens = dados.get("itens_edital") or []
    if not itens:
        return
    nomes = [str(linha[0]).strip() for linha in itens]
    if repetidos := sorted({nome for nome in nomes if nomes.count(nome) > 1}):
        raise ValueError(f"itens_edital: item repetido ({', '.join(repetidos)}).")
    for linha in itens:
        if linha[3] is None or linha[5] is None:
            raise ValueError(f"itens_edital: item {linha[0]} sem quantidade ou sem valor proposto.")
        if linha[4] is not None and linha[5] > linha[4]:
            raise ValueError(f"itens_edital: item {linha[0]}: proposto {linha[5]:.2f} acima do máximo {linha[4]:.2f}.")
    preco, meses = valor_da_premissa(dados, "preco_mensal"), valor_da_premissa(dados, "vigencia_meses")
    if preco is None or meses is None:
        raise ValueError("itens_edital: informe premissas.preco_mensal e premissas.vigencia_meses.")
    soma, total = sum(round(linha[3] * linha[5], 2) for linha in itens), preco * meses
    # Centavos do valor unitário multiplicados pela quantidade, e os do preço mensal pela vigência.
    if abs(soma - total) > max(1, 0.01 * sum(linha[3] for linha in itens) + 0.01 * meses):
        raise ValueError(f"itens_edital: os itens somam {soma:.2f}, mas o valor global é {total:.2f}.")


def preencher(dados, saida: Path):
    campos(dados, {**TABELAS, "premissas": None, "proposta": None, "operacao": None}, "dados")
    if saida.resolve() == MODELO or saida.suffix.lower() != ".xlsx":
        raise ValueError("Informe um destino .xlsx diferente do modelo.")
    planilha = load_workbook(MODELO)
    premissas = campos(dados.get("premissas", {}), PREMISSAS, "premissas")
    for chave, entrada in premissas.items():
        valor = entrada
        if isinstance(entrada, dict):
            campos(entrada, {"valor": None, "fonte": None}, f"premissas.{chave}")
            valor = entrada.get("valor")
            gravar(planilha["Premissas"], f"E{PREMISSAS[chave]}", entrada.get("fonte"))
        linha = PREMISSAS[chave]
        if linha in NUMERICAS:
            numero(valor, chave, percentual=chave in PERCENTUAIS, positivo=chave == "vigencia_meses")
        if chave == "data_proposta" and valor is not None:
            valor = date.fromisoformat(valor)
        gravar(planilha["Premissas"], f"B{linha}", valor)

    for chave, valor in campos(dados.get("proposta", {}), CONTEUDO_PROPOSTA, "proposta").items():
        gravar(planilha["Proposta Comercial"], f"B{CONTEUDO_PROPOSTA[chave]}", valor)
    for chave, valores in campos(dados.get("operacao", {}), OPERACAO, "operacao").items():
        campos(valores, {"mensal": None, "fonte": None}, f"operacao.{chave}")
        mensal = valores.get("mensal")
        numero(mensal, chave)
        if chave == "pecas" and dados.get("pecas") and mensal is not None:
            raise ValueError("Com peças detalhadas, o custo mensal de peças vem da reserva da planilha.")
        linha = OPERACAO[chave]
        gravar(planilha["Custos Operacionais"], f"B{linha}", mensal)
        gravar(planilha["Custos Operacionais"], f"E{linha}", valores.get("fonte"))
    for chave, especificacao in TABELAS.items():
        preencher_tabela(planilha, dados, chave, especificacao)
    conferir_parque(dados)
    conferir_custos(dados)
    conferir_itens(dados)
    if dados.get("itens_edital"):
        gravar(planilha["Proposta Comercial"], "C12", "Valor unitário e total de cada item: aba Itens do Edital.")
    if dados.get("pecas"):
        planilha["Custos Operacionais"]["B5"] = "='Peças Preventiva'!E56"
    if planilha.calculation is None:
        planilha.calculation = CalcProperties()
    planilha.calculation.fullCalcOnLoad = True

    with NamedTemporaryFile(dir=saida.parent, suffix=".xlsx", delete=False) as temporario:
        tmp = Path(temporario.name)
    try:
        planilha.save(tmp)
        tmp.replace(saida)
    finally:
        tmp.unlink(missing_ok=True)
        planilha.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dados", type=Path)
    parser.add_argument("saida", type=Path)
    args = parser.parse_args()
    try:
        preencher(json.loads(args.dados.read_text(encoding="utf-8")), args.saida)
    except (OSError, TypeError, ValueError) as exc:
        parser.exit(2, f"Erro ao preencher planilha: {exc}\n")


if __name__ == "__main__":
    main()
