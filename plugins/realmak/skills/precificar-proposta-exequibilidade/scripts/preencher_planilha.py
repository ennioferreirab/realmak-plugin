"""Gera a planilha de proposta e exequibilidade (14 abas, com fórmulas) a partir de `dados.json`.

Uso:
    python preencher_planilha.py dados.json proposta-<empresa>.xlsx [--carga carga.json]

`carga.json` é o que `gerar_analise.py` grava na pasta da análise; sem `--carga`, o script procura na pasta da planilha e na dos dados.

Saem, na mesma pasta:
  - o `.xlsx` com as 14 abas, as fórmulas e o valor de cada fórmula já calculado;
  - `planilha-modelo.json`, com as fórmulas e os resultados, que o painel da análise usa para recalcular o lance
    pelo mesmo cálculo da planilha;
  - `proposta-comercial-<empresa>.xlsx`, só com a aba Proposta Comercial, sem margem, custo nem outra aba;
  - `composicao-custos-<empresa>.xlsx`, só com valores: equipe, custos operacionais e formação do preço, sem piso,
    margem mínima nem tabela de lances, para o edital que pede a composição.
    Só esses dois arquivos vão ao órgão; a planilha de 14 abas nunca.
Depois, rode `conferir_planilha.py`: ele recalcula uma cópia, procura erro em todas as fórmulas e compara com o card.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xl_base  # noqa: E402
import xl_composicao  # noqa: E402
import xl_modelo  # noqa: E402

PREMISSAS = {
    "edital", "contratante", "objeto", "uasg_orgao", "processo", "local", "data_proposta", "validade_dias", "vigencia_meses", "teto_mensal",
    "preco_mensal", "verba_pecas_sob_demanda", "tributos", "contingencia", "margem_minima", "dias_uteis", "horas_jornada", "fator_produtivo",
    "reserva_horas", "glosa_maxima", "capital_giro_meses", "primeiro_ciclo_dias", "limite_desconto", "proponente", "cnpj", "contato",
    "representante_legal", "responsavel_tecnico", "parque_total", "primeiro_ciclo_horas", "primeiro_ciclo_capacidade",
    # novos
    "caixa_livre", "meses_ate_receber", "inexequivel_pct", "diferenca_lances", "equipe_minima", "gasolina_litro", "km_mes",
    "ausencia_horas_mes", "valor_global_edital",
    # o edital manda somar a verba de peças no lance (preco_mensal e teto_mensal passam a ser o total no sistema do órgão)
    "lance_inclui_pecas", "verba_pecas_custo", "verba_pecas_tributos",
}
# `administracao` saiu do modelo (regra do grupo): quem ainda a manda não quebra, mas o valor é descartado.
DESCARTADAS = {"administracao"}
PERCENTUAIS = {"tributos", "contingencia", "margem_minima", "fator_produtivo", "glosa_maxima", "limite_desconto", "inexequivel_pct", "verba_pecas_tributos"}
OPERACAO = (
    "pecas", "cmms", "deslocamentos", "ferramentas", "ensaios", "epis", "garantias", "treinamentos", "residuos", "subcontratacao",
    "comunicacao", "mobilizacao", "capital_giro", "bases", "plantao", "consumiveis", "instalacao", "outro",
)
PROPOSTA = {"preco", "pecas", "atendimento", "mobilizacao", "reajuste", "observacoes"}
TABELAS = {  # nome: (colunas mínimas, colunas máximas)
    "equipamentos": (8, 14), "itens_edital": (6, 8), "mao_de_obra": (6, 10), "pecas": (6, 13), "obrigacoes": (7, 9), "fontes": (6, 6),
    "pendencias": (6, 6),
}
OUTROS = {"premissas", "proposta", "operacao", "parametros", "ferramentas", "especialidades", "cenarios", "temas", "cotacoes", "verba_pecas",
          "capacidade_por_local", "rastreio", "carga", "custo_ref"}
TIPOS_DE_LINHA = xl_modelo.TIPOS_LINHA


def campos(objeto, aceitos, contexto):
    if not isinstance(objeto, dict):
        raise ValueError(f"{contexto}: esperado um objeto JSON.")
    if desconhecidos := set(objeto) - set(aceitos):
        raise ValueError(f"{contexto}: campos desconhecidos: {', '.join(sorted(desconhecidos))}.")
    return objeto


def numero(valor, contexto, *, percentual=False, positivo=False):
    if valor is None:
        return
    if type(valor) not in (int, float) or not math.isfinite(valor) or valor < 0:
        raise ValueError(f"{contexto}: esperado número finito não negativo ou null.")
    if (percentual and valor > 1) or (positivo and valor == 0):
        raise ValueError(f"{contexto}: valor fora da faixa.")


def valor_da_premissa(dados, chave):
    entrada = (dados.get("premissas") or {}).get(chave)
    return entrada.get("valor") if isinstance(entrada, dict) else entrada


def validar_tabela(dados, chave):
    linhas = dados.get(chave, [])
    minimo, maximo = TABELAS[chave]
    if not isinstance(linhas, list):
        raise ValueError(f"{chave}: esperado uma lista de linhas.")
    for n, linha in enumerate(linhas, 1):
        if not isinstance(linha, list) or not minimo <= len(linha) <= maximo:
            raise ValueError(f"{chave}: linha {n} precisa ter de {minimo} a {maximo} valores.")
        if chave == "equipamentos":
            for i in (2, 3, 4):
                numero(linha[i], chave, positivo=i == 3)
            if linha[5] not in (None, "Minutos", "Horas"):
                raise ValueError("equipamentos: unidade de tempo deve ser Minutos ou Horas.")
            if linha[7] not in TIPOS_DE_LINHA:
                raise ValueError(f"equipamentos: linha {n}: o tipo deve ser {', '.join(TIPOS_DE_LINHA)}.")
        elif chave == "itens_edital":
            for i in (3, 4, 5):
                numero(linha[i], chave)
            if len(linha) > 7:
                numero(linha[7], chave)
        elif chave == "mao_de_obra":
            for i in (1, 2, 3, 4):
                numero(linha[i], chave)
        elif chave == "pecas":
            for i in (1, 2, 4):
                numero(linha[i], chave)
            for i in (6, 7, 8):
                if len(linha) > i:
                    numero(linha[i], chave)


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
    operacao = dados.get("operacao") or {}
    if not operacao and valor_da_premissa(dados, "preco_mensal") is None:
        return
    com_pecas = bool(dados.get("pecas"))
    faltam = [chave for chave in OPERACAO if not (chave == "pecas" and com_pecas)
              and not str((operacao.get(chave) or {}).get("fonte") or "").strip()]
    if faltam:
        raise ValueError(f"operacao: falta valor ou motivo em {', '.join(faltam)}. Informe mensal e fonte; se não se aplica, "
                         'mensal 0 e "Não se aplica: <motivo>"; se falta cotação, mensal estimado e "Estimado: <base da estimativa>".')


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
    verba = sum(round(linha[3] * linha[5], 2) for linha in itens if len(linha) > 6 and linha[6] == "verba")
    soma = sum(round(linha[3] * linha[5], 2) for linha in itens) - verba
    total = preco * meses
    if valor_da_premissa(dados, "lance_inclui_pecas"):  # o preço mensal é o do sistema do órgão: os itens de serviço somam o total menos a verba
        total -= valor_da_premissa(dados, "verba_pecas_sob_demanda") or 0
    # Centavos do valor unitário multiplicados pela quantidade, e os do preço mensal pela vigência.
    if abs(soma - total) > max(1, 0.01 * sum(linha[3] for linha in itens) + 0.01 * meses):
        raise ValueError(f"itens_edital: os itens somam {soma:.2f}, mas o valor global é {total:.2f}.")


def validar(dados):
    campos(dados, TABELAS.keys() | OUTROS, "dados")
    premissas = campos(dados.get("premissas", {}), PREMISSAS | DESCARTADAS, "premissas")
    for chave, entrada in premissas.items():
        valor = entrada
        if isinstance(entrada, dict):
            campos(entrada, {"valor", "fonte"}, f"premissas.{chave}")
            valor = entrada.get("valor")
        if chave in DESCARTADAS:
            continue
        if chave == "horas_jornada" and valor is not None and not 0 < valor <= 16:
            raise ValueError("horas_jornada: o turno deve ter de 0 a 16 horas.")
        if chave in PERCENTUAIS:
            numero(valor, chave, percentual=True)
        elif chave in {"validade_dias", "vigencia_meses", "teto_mensal", "preco_mensal", "verba_pecas_sob_demanda", "dias_uteis", "horas_jornada", "reserva_horas",
                       "capital_giro_meses", "primeiro_ciclo_dias", "parque_total", "primeiro_ciclo_horas", "primeiro_ciclo_capacidade", "caixa_livre",
                       "meses_ate_receber", "diferenca_lances", "equipe_minima", "gasolina_litro", "km_mes", "ausencia_horas_mes", "valor_global_edital",
                       "verba_pecas_custo"}:
            numero(valor, chave, positivo=chave == "vigencia_meses")
        if chave == "lance_inclui_pecas" and valor is not None and not isinstance(valor, bool):
            raise ValueError("lance_inclui_pecas: esperado true ou false.")
        if chave == "data_proposta" and valor is not None:
            date.fromisoformat(valor)
    if valor_da_premissa(dados, "lance_inclui_pecas") and not valor_da_premissa(dados, "verba_pecas_sob_demanda"):
        raise ValueError("lance_inclui_pecas: informe premissas.verba_pecas_sob_demanda, a verba de peças que entra no lance.")
    campos(dados.get("proposta", {}), PROPOSTA, "proposta")
    for chave, valores in campos(dados.get("operacao", {}), OPERACAO, "operacao").items():
        campos(valores, {"mensal", "fonte", "inicio", "volta_fim", "pendente", "exigido"}, f"operacao.{chave}")
        for campo in ("mensal", "inicio", "volta_fim"):
            numero(valores.get(campo), f"operacao.{chave}.{campo}")
        if chave == "pecas" and dados.get("pecas") and valores.get("mensal") is not None:
            raise ValueError("Com peças detalhadas, o custo mensal de peças vem da reserva da planilha.")
    for chave in TABELAS:
        validar_tabela(dados, chave)
    for chave, linha in (("mao_de_obra", (8, 9)),):
        for n, x in enumerate(dados.get(chave) or [], 1):
            for i in linha:
                if len(x) > i and x[i] is not None:
                    numero(x[i], f"{chave} linha {n}", percentual=i == 9)
                    if i == 8 and not 0 < x[i] <= 16:
                        raise ValueError(f"mao_de_obra linha {n}: a jornada própria deve ter de 0 a 16 horas.")
    if dados.get("carga") is not None and not isinstance(dados["carga"], dict):
        raise ValueError("carga: esperado o objeto de carga.json (gerar_analise.py).")
    custo_ref = dados.get("custo_ref")
    if custo_ref is not None and (not isinstance(custo_ref, dict) or not all(isinstance(v, list) for v in custo_ref.values())):
        raise ValueError("custo_ref: esperado {exigência: [linha de custo, ...]}.")
    conferir_parque(dados)
    conferir_custos(dados)
    conferir_itens(dados)
    ferr = dados.get("ferramentas")
    if ferr is not None:
        campos(ferr, {"compra", "vale_no_fim", "parte_deste_contrato", "aluguel_mes", "fonte"}, "ferramentas")
        for campo, v in ferr.items():
            if campo != "fonte":
                numero(v, f"ferramentas.{campo}")


def versao_do_plugin():
    for pasta in Path(__file__).resolve().parents:
        arq = pasta / ".claude-plugin" / "plugin.json"
        if arq.is_file():
            try:
                return str(json.loads(arq.read_text(encoding="utf-8")).get("version") or "")
            except (OSError, ValueError):
                return ""
    return ""


def completar_com_a_analise(dados, *pastas):
    """Põe `carga` (de `carga.json`, escrito por gerar_analise.py) e os números de versão que a análise já sabe.

    A carga vem do próprio dado, ou do primeiro `carga.json` achado nas pastas dadas. Nada do que o autor já informou é trocado."""
    if dados.get("carga") is None:
        for pasta in pastas:
            arq = Path(pasta) / "carga.json"
            if arq.is_file():
                dados["carga"] = json.loads(arq.read_text(encoding="utf-8"))
                break
    r = dados.setdefault("rastreio", {})
    carga = dados.get("carga") or {}
    if not r.get("skills") and (v := (carga.get("base_analise") or {}).get("versao_plugin") or versao_do_plugin()):
        r["skills"] = f"plugin Realmak {v}"
    versoes = carga.get("versoes") or {}
    for chave in ("instrucoes", "parametros"):
        if not r.get(chave) and versoes.get(chave) is not None:
            r[chave] = f"versão {versoes[chave]}"
    for pasta in pastas:
        completar_da_pasta_do_agente(r, Path(pasta))
    return dados


def _json(caminho):
    try:
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def commit_do_plugin():
    """Commit curto gravado pelo deploy ao lado do plugin (`.commit`); vazio se não houver."""
    for pasta in Path(__file__).resolve().parents:
        if (pasta / ".claude-plugin" / "plugin.json").is_file():
            try:
                return (pasta / ".commit").read_text(encoding="utf-8").strip()[:12]
            except OSError:
                return ""
    return ""


def completar_da_pasta_do_agente(r, pasta):
    """Rastreio que a análise já gravou na pasta do agente (`checklist.json`, `fontes/`, `analise/precificacao.json`).

    Só preenche o que está vazio. A pasta do agente é a que tem `analise/` dentro; a planilha sai em `analise/`."""
    raiz = pasta if (pasta / "analise").is_dir() else pasta.parent if pasta.name == "analise" else None
    if raiz is None:
        return
    base = (_json(raiz / "checklist.json").get("rastreio")) or {}
    plugin = base.get("plugin") if isinstance(base.get("plugin"), dict) else {}
    if not r.get("skills") and plugin.get("versao"):
        r["skills"] = f"plugin Realmak {plugin['versao']}" + (f" · commit {plugin['commit']}" if plugin.get("commit") else "")
    elif r.get("skills") and (commit := plugin.get("commit") or commit_do_plugin()) and "commit" not in str(r["skills"]):
        r["skills"] = f"{r['skills']} · commit {commit}"
    custos = base.get("custos")
    if not r.get("custos") and custos is not None:
        comp = (_json(raiz / "checklist.json").get("base_custos") or {}).get("competencia")
        r["custos"] = f"base nº {custos}" + (f", competência {comp}" if comp else "")
    ia = _json(raiz / "fontes" / "instrucoes_ia.json")
    for chave in ("instrucoes", "parametros"):
        numero_ = base.get(chave) if base.get(chave) is not None else (ia.get("versoes") or {}).get(chave)
        if not r.get(chave) and numero_ is not None:
            r[chave] = f"nº {numero_}"
    if not r.get("empresa"):
        alias = _json(raiz / "analise" / "precificacao.json").get("empresa_precificada")
        if isinstance(alias, str) and alias:
            r["empresa"] = alias
    pecas = _json(raiz / "fontes" / "pecas.json")
    if not r.get("cotacoes") and isinstance(pecas.get("pecas"), list) and pecas["pecas"]:
        cob = pecas.get("cobertura") or {}
        r["cotacoes"] = f"pesquisa de {pecas.get('data_pesquisa') or 'data não gravada'}: {len(pecas['pecas'])} peças, {cob.get('lojas', 0)} lojas"


def plano(dados):
    """Dados prontos para o modelo: `{valor, fonte}` vira valor, e a administração é descartada."""
    dados = json.loads(json.dumps(dados))
    prem = dados.get("premissas") or {}
    for k in DESCARTADAS:
        prem.pop(k, None)
    dados["premissas"] = prem
    return dados


def resultado_nomeado(abas, nomes, valores):
    """Valores únicos pelos nomes das células; intervalos e expressões ficam de fora."""
    saida = {}
    for nome, ref in nomes.items():
        if not ref or ":" in ref or "!" not in ref or not ref.startswith("'"):
            continue
        aba, cel = ref.split("!")
        v = valores.get(aba.strip("'"), {}).get(cel.replace("$", ""))
        if isinstance(v, (int, float, str)):
            saida[nome] = v
    return saida


def faixa(nomes, valores, nome):
    """Linhas de um intervalo nomeado (`'Aba'!$A$1:$C$5`), com o valor calculado de cada célula."""
    ref = nomes.get(nome)
    if not ref or ":" not in ref:
        return []
    import re

    aba, intervalo = ref.split("!")
    (c0, r0), (c1, r1) = [re.match(r"\$?([A-Z]+)\$?(\d+)", x).groups() for x in intervalo.split(":")]
    cols = [xl_base.col(i) for i in range(_num(c0), _num(c1) + 1)]
    v = valores[aba.strip("'")]
    return [[v.get(f"{c}{r}") for c in cols] for r in range(int(r0), int(r1) + 1)]


def _num(c):
    n = 0
    for x in c:
        n = n * 26 + ord(x) - 64
    return n


def numeros(x):
    return x if isinstance(x, (int, float)) else 0


def empresa_alias(dados):
    empresa = (dados.get("rastreio") or {}).get("empresa")
    return empresa.get("alias") if isinstance(empresa, dict) else (empresa if isinstance(empresa, str) else None)


def virgula(x):
    return f"{x:g}".replace(".", ",")


def muda_cenario(ln):
    atraso = f", {virgula(ln[4])} mês a mais para receber" if ln[4] else ""
    return f"corretivas ×{virgula(ln[1])}, peças ×{virgula(ln[2])}, produtividade ×{virgula(ln[3])}{atraso}"


def modelo_json(dados, abas, nomes, entradas, valores):
    r = resultado_nomeado(abas, nomes, valores)
    for e in entradas:
        e["valor"] = valores[e["aba"]].get(e["celula"])
    caixa = [[int(numeros(x)) for x in ln[:1]] + [numeros(x) for x in ln[1:]] for ln in faixa(nomes, valores, "cx.tab")]
    lance = numeros(r.get("lance"))
    formacao = [{"parcela": ln[0], "mensal": numeros(ln[1]), "parte": numeros(ln[2])} for ln in faixa(nomes, valores, "form.tab")]
    cens = [{"nome": ln[0], "muda": muda_cenario(ln),
             "lance": lance, "margem": numeros(ln[6]), "resultado": round(lance * numeros(ln[6]), 2), "situacao": ln[8]}
            for ln in faixa(nomes, valores, "cen.tab") if isinstance(ln[1], (int, float))]
    sens = [{"rotulo": ln[0], "margem": numeros(ln[2])} for ln in faixa(nomes, valores, "sen.tab")]
    descontos = [{"desconto": numeros(ln[0]), "lance": numeros(ln[1]), "margem": numeros(ln[2]), "lucro": numeros(ln[3])} for ln in faixa(nomes, valores, "tab.lances")]
    ferramentas = [{"opcao": ln[0], "compra": ln[1] if isinstance(ln[1], (int, float)) else None, "custo_mes": ln[5] if isinstance(ln[5], (int, float)) else None}
                   for ln in faixa(nomes, valores, "ferr.tab")]
    equipe = [{"funcao": ln[0], "pessoas": numeros(ln[1]), "minimo_edital": numeros(ln[2]), "horas_necessarias": numeros(ln[3]), "horas_tem": ln[4] if isinstance(ln[4], (int, float)) else None}
              for ln in faixa(nomes, valores, "eq.tab")]
    parametros = [{"grupo": "Cálculo", "nome": ln[0], "valor": ln[1], "unidade": ln[3], "origem": ln[2]} for ln in faixa(nomes, valores, "par.tab")]
    versoes = [{"o_que": ln[0], "nesta_analise": ln[1], "versao": ln[2], "situacao": {"✓": "ok", "!": "al", "✕": "ru"}.get(str(ln[4])[:1], "al"), "falta": ln[5]}
               for ln in faixa(nomes, valores, "ver.tab")]
    nomes_publicos = {k: v for k, v in nomes.items() if v and v.startswith("'")}
    inclui = bool(valor_da_premissa(dados, "lance_inclui_pecas"))
    if inclui:
        # Com a verba de peças dentro do lance, os nomes de sempre apontam para o sistema do órgão (serviços + verba de peças);
        # o que é só de serviços sai com o sufixo .srv.
        for k in ("lucro", "margem"):
            nomes_publicos[f"{k}.srv"] = nomes_publicos[k]
            r[f"{k}.srv"] = r[k]
        for k in ("lance", "teto", "lucro", "margem", "zero", "piso"):
            nomes_publicos[k] = nomes_publicos[f"{k}.sis"]
            r[k] = r[f"{k}.sis"]
        lance = numeros(r.get("lance"))
        cens = [{**c, "lance": lance, "resultado": round(lance * c["margem"], 2)} for c in cens]
    return {
        "versao": 1,
        **({"inclui_pecas": True} if inclui else {}),
        "empresa": empresa_alias(dados),
        "gerado_em": date.today().isoformat(),
        "abas": {a.nome: {k: d["v"] for k, d in a.c.items() if d["v"] is not None} for a in abas},
        "nomes": nomes_publicos,
        "valores": r,
        "entradas": entradas,
        "caixa": caixa,
        "formacao": formacao,
        "cenarios": cens,
        "sensibilidade": sens,
        "descontos": descontos,
        "ferramentas": ferramentas,
        "equipe": equipe,
        "parametros": parametros,
        "versoes": versoes,
        "elo": elo_exigencia_atividade_custo(dados),
        "verificacao": {"estado": "pendente", "formulas": sum(isinstance(d["v"], str) and d["v"][:1] == "=" for a in abas for d in a.c.values()), "erros": 0},
    }


def elo_exigencia_atividade_custo(dados):
    """Cada exigência de execução, peça ou prazo tem atividade e linha de custo? (A-48, A-87, A-90)"""
    exigencias = [x for x in ((dados.get("carga") or {}).get("exigencias") or []) if x.get("precisa_de_custo")]
    custo_ref = dados.get("custo_ref") if isinstance(dados.get("custo_ref"), dict) else None
    if not exigencias:
        return {"informado": False, "sem_atividade": [], "sem_custo": [], "exigencias": 0}
    return {"informado": True, "exigencias": len(exigencias),
            "sem_atividade": [x["id"] for x in exigencias if x["situacao"] == "sem atividade"],
            "sem_custo": [x["id"] for x in exigencias if custo_ref is not None and not custo_ref.get(x["id"])],
            "custo_ligado": custo_ref is not None}


def gravar_proposta_externa(abas, valores, saida, empresa):
    prop = next(a for a in abas if a.nome == "Proposta Comercial")
    prop.c["A2"]["v"] = "Proposta comercial"
    prop.c["A2"]["st"] = "resp"
    prop.c.pop("A1", None)
    prop.c["A1"] = dict(v="Proposta comercial", st="tit", f="t")
    for k in [k for k, d in prop.c.items() if d["st"] == "nota"]:
        prop.c.pop(k)
    v = {prop.nome: dict(valores[prop.nome])}
    v[prop.nome]["A2"] = ""
    xl_base.grava([prop], v, str(saida), titulo="Proposta comercial", autor=empresa or "Proponente", estatico=True)


def preencher(dados, saida: Path, *, modelo: Path | None = None, proposta: Path | None = None):
    if saida.suffix.lower() != ".xlsx":
        raise ValueError("Informe um destino .xlsx.")
    validar(dados)
    dados = plano(dados)
    abas, nomes, entradas = xl_modelo.montar(dados)
    valores = xl_base.valores(abas)
    erros = [(a, k, v) for a in valores for k, v in valores[a].items() if isinstance(v, str) and v.startswith("#ERRO")]
    if erros:
        raise ValueError("a planilha tem fórmula com erro: " + "; ".join(f"{a}!{k}: {v}" for a, k, v in erros[:5]))
    saida.parent.mkdir(parents=True, exist_ok=True)
    tmp = saida.with_name(saida.name + ".tmp")
    xl_base.grava(abas, valores, str(tmp), titulo="Análise de preço e execução")
    tmp.replace(saida)
    modelo = modelo or saida.with_name("planilha-modelo.json")
    corpo = modelo_json(dados, abas, nomes, entradas, valores)
    modelo.write_text(json.dumps(corpo, ensure_ascii=False, indent=1), encoding="utf-8")
    sufixo = saida.stem.removeprefix("proposta-")
    proposta = proposta or saida.with_name(f"proposta-comercial-{sufixo}.xlsx" if sufixo != saida.stem else f"{saida.stem}-proposta-comercial.xlsx")
    ptmp = proposta.with_name(proposta.name + ".tmp")
    empresa = (dados.get("premissas") or {}).get("proponente")
    gravar_proposta_externa(abas, valores, ptmp, valor_str(empresa))
    ptmp.replace(proposta)
    composicao = proposta.with_name(proposta.name.replace("proposta-comercial", "composicao-custos"))
    if composicao == proposta:
        composicao = proposta.with_name(f"{proposta.stem}-composicao-custos.xlsx")
    ctmp = composicao.with_name(composicao.name + ".tmp")
    titulo = " ".join(str(x) for x in (valor_str((dados.get("premissas") or {}).get("edital")), valor_str(empresa)) if x)
    xl_composicao.gravar(corpo, ctmp, titulo or "proposta")
    ctmp.replace(composicao)
    return {"planilha": saida, "modelo": modelo, "proposta": proposta, "composicao": composicao, "formulas": corpo["verificacao"]["formulas"]}


def valor_str(x):
    x = x.get("valor") if isinstance(x, dict) else x
    return str(x) if x else None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dados", type=Path)
    parser.add_argument("saida", type=Path)
    parser.add_argument("--modelo", type=Path, help="onde gravar planilha-modelo.json (padrão: ao lado da planilha)")
    parser.add_argument("--proposta", type=Path, help="onde gravar a proposta comercial separada (padrão: ao lado da planilha)")
    parser.add_argument("--carga", type=Path, help="carga.json de gerar_analise.py (padrão: o da pasta da planilha ou o da pasta dos dados)")
    args = parser.parse_args()
    try:
        dados = json.loads(args.dados.read_text(encoding="utf-8"))
        if args.carga:
            dados["carga"] = json.loads(args.carga.read_text(encoding="utf-8"))
        completar_com_a_analise(dados, args.saida.parent, args.dados.parent)
        r = preencher(dados, args.saida, modelo=args.modelo, proposta=args.proposta)
    except (OSError, TypeError, ValueError, KeyError) as exc:
        parser.exit(2, f"Erro ao preencher planilha: {exc}\n")
    print(f"planilha: {r['planilha']} ({r['formulas']} fórmulas)\nmodelo: {r['modelo']}\nproposta para o órgão: {r['proposta']}\n"
          f"composição de custos para o órgão: {r['composicao']}")


if __name__ == "__main__":
    main()
