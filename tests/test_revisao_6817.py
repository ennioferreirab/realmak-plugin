"""Revisão do card 6817 (análise completa v3): lance com a verba de peças, nota de lucro, peça muito acima do máximo,
declaração que só se assina, painel, carga mês a mês, mapa de leitura e quantitativo de atestado.

Só o que tem risco real: contas de lance e margem, validadores e a carga. Números do 6817 usados como exemplo.
"""

import copy
import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
CARD = RAIZ / "agentes/analisador-edital/referencias/card"
SCORE = runpy.run_path(str(RAIZ / "agentes/analisador-edital/skills/score/scripts/score.py"))
VC = runpy.run_path(str(RAIZ / "plugins/realmak/skills/analisar-edital/scripts/validar_card.py"))
PEDIDO = runpy.run_path(str(RAIZ / "plugins/realmak/skills/precificar-proposta-exequibilidade/scripts/aplicar_pedido.py"))
LOCALIZAR = RAIZ / "agentes/analisador-edital/skills/guia-leitura-edital/scripts/localizar.py"
COTACOES = RAIZ / "plugins/realmak/skills/cotar-pecas-materiais-licitacoes/scripts/cotacoes.py"
MANUTENCAO = RAIZ / "plugins/realmak/skills/analisar-edital-manutencao"


def lance_misto(**mudancas):
    """Precificação do 6817 com a verba de peças somada ao lance: serviços R$ 117.337,03 + verba de R$ 632.564,51 por ano."""
    servicos = {"preco_mensal": 117337.03, "preco_global": 1408044.36, "custo_mensal": 64607.36, "tributos_pct": 22.5, "margem_pct": 22.44,
                "teto_mensal": 147001.73}
    pecas = {"preco_mensal": 52713.71, "preco_global": 632564.51, "custo_mensal": 60205.0, "tributos_pct": 28.54, "fonte": "TR 9.6 e 9.7"}
    preco = servicos["preco_mensal"] + pecas["preco_mensal"]
    custo = servicos["custo_mensal"] + pecas["custo_mensal"]
    tributos = (22.5 * servicos["preco_mensal"] + 28.54 * pecas["preco_mensal"]) / preco
    margem = (preco * (1 - tributos / 100) - custo) / preco * 100
    prec = {
        "versao": 1, "empresa_precificada": "realmak", "lance_inclui_pecas": True, "servicos": servicos, "pecas_no_lance": pecas,
        "valor_estimado": 2396385.29, "valor_estimado_disputado": 2396385.29, "servico_engenharia": True,
        "custo_mensal": round(custo, 2), "preco_mensal": round(preco, 2), "preco_global": round(preco * 12, 2),
        "tributos_pct": round(tributos, 2), "margem_pct": round(margem, 2), "margem_minima_pct": 5,
        "vigencia_precificacao": {"meses_iniciais": 12},
        "faixas_lance": [
            {"tipo": "teto", "rotulo": "Teto do edital", "preco_mensal": 199698.77, "preco_global": 2396385.29, "lucro_mensal": 1, "margem_pct": 1,
             "explicacao": "Valor máximo do lance, serviços e verba de peças."},
            {"tipo": "alvo", "rotulo": "Preço-alvo", "preco_mensal": round(preco, 2), "preco_global": round(preco * 12, 2), "lucro_mensal": 1, "margem_pct": 1,
             "explicacao": "Desconto de 20% nos serviços; peças pelo máximo."}],
        "cenarios": [{"nome": "Preço-alvo", "preco_mensal": round(preco, 2), "preco_global": round(preco * 12, 2), "margem_pct": round(margem, 2)}],
    }
    prec.update(mudancas)
    return prec


@pytest.fixture
def analise(tmp_path):
    destino = tmp_path / "agente"
    shutil.copytree(CARD / "exemplo-v3", destino)
    return destino


def gravar(pasta, nome, dados):
    (pasta / "analise" / f"{nome}.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def calcular(pasta):
    params, _ = SCORE["parametros"](SCORE["RAIZ"])
    return SCORE["calcular_v2"](pasta, params)


def conta(topo, chave):
    return next(c for c in topo["contas"] if c["chave"] == chave)


# ---------------------------------------------------------------------------------------------- 1 e 2: lance total e nota de lucro


def test_numeros_do_6817_lance_total_e_margem_da_verba_toda_usada():
    prec = lance_misto()
    assert prec["preco_mensal"] == pytest.approx(170050.74, abs=0.01)  # o lance do compras.gov, não os R$ 117.337 só de serviços
    assert prec["preco_global"] == pytest.approx(2040608.88, abs=0.02)
    assert prec["margem_pct"] == pytest.approx(2.23, abs=0.01)  # margem do total com a verba toda usada ao custo de varejo
    assert VC["validar_lance_com_pecas"](prec) == []


def test_nota_de_lucro_usa_a_margem_do_lance_e_a_decisao_vira_ressalva(analise):
    gravar(analise, "precificacao", lance_misto())
    topo = calcular(analise)
    lucro = conta(topo, "lucro")
    assert lucro["pontos"] == 20  # margem de 2,2% do lance, abaixo da mínima de 5%: metade dos pontos
    assert lucro["justificativas"][0]["numero"] == "2,23%"  # não a margem do teto (33,55%)
    assert topo["decisao"]["codigo"] == "disputar" and topo["decisao"]["rotulo"] == "Disputar com ressalva"
    assert topo["decisao"]["lance_recomendado"] == pytest.approx(170050.74, abs=0.01)
    assert topo["limite_nota"] is None  # prejuízo só no teto trava; aqui o teto dá lucro
    assert SCORE["validar_topo_v2"](topo) == []


def test_premissa_decisiva_que_derruba_a_margem_tira_pontos_mesmo_com_o_lance_acima_da_minima(analise):
    prec = lance_misto(lance_inclui_pecas=False)  # sem o total: a margem do arquivo é a do lance
    prec.update(margem_pct=22.4, premissa_decisiva=True, premissa_motivo="Verba toda usada ao custo de varejo: margem de 3,2%")
    gravar(analise, "precificacao", prec)
    assert conta(calcular(analise), "lucro")["pontos"] == 40  # sem o número da premissa, nada muda
    prec["margem_premissa_pct"] = 3.2
    gravar(analise, "precificacao", prec)
    topo = calcular(analise)
    assert conta(topo, "lucro")["pontos"] == 20
    assert topo["decisao"]["rotulo"] == "Disputar com ressalva" and "3,2%" in topo["decisao"]["ressalva"]
    assert any("3,2%" in j.get("numero", "") for j in conta(topo, "lucro")["justificativas"])
    # o validador exige o número quando a premissa é decisiva
    del prec["margem_premissa_pct"]
    assert any("margem_premissa_pct" in e for e in VC["validar_precificacao_v3"](prec))


SENSIBILIDADE_6817 = [
    {"rotulo": "Nenhuma peça da verba usada", "margem_pct": 22.66},
    {"rotulo": "Todos os custos sobem juntos (equipe, gasolina, peças, plantão)", "margem_pct": -4.05},
    {"rotulo": "Verba de peças usada pela metade", "margem_pct": 12.96},
    {"rotulo": "Custo das peças da verba 20% mais caro", "margem_pct": -0.04},
    {"rotulo": "Uma pessoa a mais em campo", "margem_pct": 3.82},
    {"rotulo": "Equipe 5% mais cara", "margem_pct": 5.42},
    {"rotulo": "Plantão de R$ 1.000 por mês", "margem_pct": 5.66},
    {"rotulo": "Gasolina 20% mais cara", "margem_pct": 6.13},
]


def test_teste_de_estresse_tira_parte_dos_pontos_e_nao_zera_o_lucro(analise):
    """6817 (0.48.0): margem do lance 6,26% (verba toda usada), mas a 'premissa' era o teste das peças 20% mais caras: 0 de 40."""
    gravar(analise, "precificacao", lance_misto(margem_pct=6.26, sensibilidade=SENSIBILIDADE_6817, premissa_decisiva=True,
                                                premissa_motivo="Custo das peças da verba sem cotação firme: a +20%, a margem cai a -0,04%",
                                                margem_premissa_pct=-0.04))
    topo = calcular(analise)
    lucro = conta(topo, "lucro")
    assert lucro["pontos"] == 35  # 3 dos 6 testes que pioram a margem ficam abaixo da mínima: metade de 1/4 do peso
    assert [j["efeito_pontos"] for j in lucro["justificativas"]] == [0, -5]
    assert topo["decisao"]["rotulo"] == "Vale disputar" and not topo["falta_confirmar"]
    assert SCORE["validar_topo_v2"](topo) == []


def test_validador_recusa_teste_de_estresse_gravado_como_premissa_decisiva():
    prec = lance_misto(margem_pct=6.26, sensibilidade=SENSIBILIDADE_6817, premissa_decisiva=True, premissa_motivo="Peças sem cotação: a margem cai a -0,04%",
                       margem_premissa_pct=-0.04)
    assert any("teste de estresse" in e for e in VC["validar_precificacao_v3"](prec))
    prec["margem_premissa_pct"] = 3.7
    assert not any("estresse" in e for e in VC["validar_precificacao_v3"](prec))


def test_caso_esperado_sobre_dado_nao_confirmado_continua_tirando_pontos(analise):
    """Premissa decisiva de verdade (fora da tabela de estresse): se ela se confirma e a margem cai abaixo da mínima, perde pontos."""
    gravar(analise, "precificacao", lance_misto(margem_pct=6.26, sensibilidade=SENSIBILIDADE_6817, premissa_decisiva=True,
                                                premissa_motivo="Salário do operador sem base: a R$ 3.500, a margem cai a 3,7%",
                                                margem_premissa_pct=3.7))
    topo = calcular(analise)
    assert conta(topo, "lucro")["pontos"] == 20 and topo["falta_confirmar"]


def test_garantia_do_contrato_pedida_so_na_assinatura_e_so_emitir_e_nao_tira_ponto(analise):
    hab = json.loads((analise / "analise/habilitacao.json").read_text(encoding="utf-8"))
    x = hab["empresas"][0]["exigencias"][1]  # a exigência de depende de terceiro do exemplo (-8)
    x.update(rotulo="Garantia de execução de 5%", momento="contrato", entrega="na assinatura do contrato")
    x["justificativa"]["edital_pede"] = "Garantia de 5% do valor anual, em caução, seguro-garantia, fiança ou título de capitalização."
    gravar(analise, "habilitacao", hab)
    assert conta(calcular(analise), "participar")["pontos"] == 30
    assert any("garantia" in e for e in VC["validar_habilitacao"](hab))  # o validador manda corrigir o nível
    x["momento"], x["entrega"] = "ate_convocacao", "na sessão"  # garantia de proposta, antes do contrato: segue como estava
    gravar(analise, "habilitacao", hab)
    assert conta(calcular(analise), "participar")["pontos"] == 22


def test_margem_boa_do_lance_continua_vale_disputar(analise):
    prec = lance_misto()
    prec["margem_pct"] = 12.0
    gravar(analise, "precificacao", prec)
    topo = calcular(analise)
    assert conta(topo, "lucro")["pontos"] == 40 and topo["decisao"]["rotulo"] == "Vale disputar"


def test_validador_recusa_lance_so_de_servicos_e_texto_de_fora_do_lance():
    so_servicos = lance_misto()
    so_servicos.update(preco_mensal=117337.03, preco_global=1408044.36)
    so_servicos["faixas_lance"][1]["preco_mensal"] = 117337.03
    erros = " | ".join(VC["validar_lance_com_pecas"](so_servicos))
    assert "serviços + peças" in erros and "não passa da verba de peças" not in erros.split("preco_mensal")[0]
    faixa_baixa = lance_misto()
    faixa_baixa["faixas_lance"][0].update(preco_mensal=147001.73, preco_global=1764020.76)
    assert any("teto deve ser o valor orçado" in e for e in VC["validar_lance_com_pecas"](faixa_baixa))
    texto = lance_misto(resumo="Preço-alvo de R$ 117,3 mil nos serviços, com a verba de peças fora do lance.")
    assert any("fora do lance" in e for e in VC["validar_lance_com_pecas"](texto))


def test_edital_manda_somar_pecas_e_a_precificacao_nao_grava_a_flag():
    edital = {"cabecalho": {"unidade_lance": {"unidade": "mensal", "inclui_pecas": True}}}
    assert VC["validar_lance_x_edital"](edital, {"preco_mensal": 117337.03})
    assert VC["validar_lance_x_edital"](edital, lance_misto()) == []
    assert VC["validar_lance_x_edital"]({"cabecalho": {"unidade_lance": {"inclui_pecas": False}}}, lance_misto())


def test_pedido_de_nova_precificacao_no_lance_total_mantem_a_margem_exata():
    atual = lance_misto()
    r = PEDIDO["calcular"](atual, {"modo": "preco", "preco_mensal": atual["preco_mensal"]}, margem_minima=5)
    assert r["margem_pct"] == pytest.approx(atual["margem_pct"], abs=0.01)  # mesmo preço, mesma margem
    assert r["servicos"]["preco_mensal"] + r["pecas_no_lance"]["preco_mensal"] == pytest.approx(r["preco_mensal"], abs=0.01)
    r5 = PEDIDO["calcular"](atual, {"modo": "margem", "margem_pct": 5}, margem_minima=5)
    assert r5["margem_pct"] == 5.0 and r5["preco_mensal"] > atual["preco_mensal"]  # para ganhar 5% o lance total tem de subir
    assert VC["validar_lance_com_pecas"](r5) == []


# ---------------------------------------------------------------------------------------------- 3: peça muito acima do máximo


def peca(**mudancas):
    base = {"grupo": "Compressores", "item": "41", "nome": "Compressor 24.000 BTU inverter", "quantidade_anual": 4, "unidade": "un",
            "maximo_edital": 720.43, "custo_unitario": 3936.68, "origem": "anuncio"}
    return {**base, **mudancas}


def test_peca_acima_do_dobro_do_maximo_exige_nova_pesquisa_e_conferencia():
    prec = {"pecas_grupos": [{"rotulo": "Compressores", "itens": 1, "valor_anual": 4 * 3936.68}], "pecas_itens": [peca()]}
    assert any("5.5× o máximo" in e and "mesmo produto e a mesma unidade" in e for e in VC["validar_pecas_itens"](prec))
    prec["pecas_itens"][0]["conferencia"] = {"pesquisado_de_novo": True, "mesmo_produto": True, "mesma_unidade": True,
                                             "base": "Compressor inverter de 24 mil BTU, unidade, em duas lojas."}
    assert VC["validar_pecas_itens"](prec) == []
    prec["pecas_itens"][0]["conferencia"]["mesma_unidade"] = False  # era pacote: não vale
    assert VC["validar_pecas_itens"](prec)
    barato = {"pecas_grupos": [{"rotulo": "Compressores", "itens": 1, "valor_anual": 4 * 1000.0}], "pecas_itens": [peca(custo_unitario=1000.0)]}
    assert VC["validar_pecas_itens"](barato) == []  # até 2× o máximo, nada a conferir


def test_cotacoes_anuncio_acima_do_dobro_sem_conferencia_fica_fora_da_mediana(tmp_path):
    def pesquisa(**extra):
        return {"data": "2026-12-17", "pecas": [{"peca": "Filtro secador", "tipo": "exata", "maximo_edital": 9.98,
                                                  "lojas": [{"loja": "A", "preco": 44.95, "url": "https://a.com.br/produto/filtro", "como": "página"}], **extra}]}
    arq, saida = tmp_path / "p.json", tmp_path / "c.json"
    arq.write_text(json.dumps(pesquisa()), encoding="utf-8")
    r = subprocess.run([sys.executable, str(COTACOES), str(arq), str(saida)], capture_output=True, text=True)
    assert r.returncode == 0 and "fora da mediana" in r.stdout and "4.5× o máximo" in r.stdout
    peca = json.loads(saida.read_text(encoding="utf-8"))["pecas"][0]
    assert peca["regra_custo"] == "sem_anuncio" and peca["custo_posto"] == round(9.98 * 1.05, 2)  # o anúncio de outro produto não puxa o custo
    conferida = pesquisa(conferencia={"pesquisado_de_novo": True, "mesmo_produto": True, "mesma_unidade": True, "base": "Filtro de 1/4 solda, unidade."})
    arq.write_text(json.dumps(conferida), encoding="utf-8")
    r = subprocess.run([sys.executable, str(COTACOES), str(arq), str(saida)], capture_output=True, text=True)
    assert r.returncode == 0
    peca = json.loads(saida.read_text(encoding="utf-8"))["pecas"][0]
    assert peca["acima_do_dobro_do_maximo"] is True and peca["regra_custo"] == "anuncio_unico"


# ---------------------------------------------------------------------------------------------- 4: declaração que só se assina


def test_declaracao_do_escritorio_e_so_emitir_e_nao_tira_ponto(analise):
    hab = json.loads((analise / "analise/habilitacao.json").read_text(encoding="utf-8"))
    x = hab["empresas"][0]["exigencias"][1]  # a exigência de depende de terceiro do exemplo (-8)
    x["justificativa"]["edital_pede"] = "Declaração de que possui ou instalará escritório a até 50 km do órgão, com prova em até 60 dias da vigência."
    gravar(analise, "habilitacao", hab)
    assert conta(calcular(analise), "participar")["pontos"] == 30  # score trata como "só emitir"
    assert any("só uma declaração" in e for e in VC["validar_habilitacao"](hab))  # o validador manda corrigir o nível
    x["justificativa"]["edital_pede"] = "Declaração do fabricante autorizando a empresa a prestar a manutenção."
    gravar(analise, "habilitacao", hab)
    assert conta(calcular(analise), "participar")["pontos"] == 22  # de terceiro continua tirando ponto


# ---------------------------------------------------------------------------------------------- 5: painel


def test_painel_cenarios_iguais_nao_viram_melhor_e_pior_e_lucro_positivo_nao_e_vermelho():
    sys.path.insert(0, str(MANUTENCAO / "scripts"))
    try:
        import painel
        import painel_app
    finally:
        sys.path.remove(str(MANUTENCAO / "scripts"))
    iguais = [{"nome": "Difícil", "margem": 0.2244}, {"nome": "Como está", "margem": 0.2244}, {"nome": "Favorável", "margem": 0.2244}]
    assert "Melhor" not in painel.frase_cenarios(iguais) and "mesma margem" in painel.frase_cenarios(iguais)
    variados = [{"nome": "Difícil", "margem": 0.05}, {"nome": "Favorável", "margem": 0.30}]
    frase = painel.frase_cenarios(variados)
    assert "Melhor cenário: Favorável" in frase and "Pior: Difícil" in frase
    assert ".gr b{color:var(--ru)}" not in painel_app.CSS and ".gr b.ok{color:var(--ok)}" in painel_app.CSS


# ---------------------------------------------------------------------------------------------- 6: carga mês a mês


def dados_quadrimestral(tmp_path):
    dados = json.loads((MANUTENCAO / "assets/exemplo-dados-v3.json").read_text(encoding="utf-8"))
    for g in dados["aparelhos"]:
        g["frequencias"] = ["quadrimestral", "semestral", "anual"]
    arq = tmp_path / "dados.json"
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    return arq


def test_carga_mes_a_mes_com_visita_quadrimestral_sai_completa_e_o_validador_aceita(tmp_path):
    saida = tmp_path / "analise"
    r = subprocess.run([sys.executable, str(MANUTENCAO / "scripts/gerar_analise.py"), str(dados_quadrimestral(tmp_path)), str(saida)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "CARGA INCOMPLETA" not in r.stderr
    carga = json.loads((saida / "carga.json").read_text(encoding="utf-8"))
    assert len(carga["meses"]) == 12 and carga["mes_pesado"]["cabe"]  # visitas escalonadas: nenhum mês passa da média
    assert carga["mes_pesado"]["se_concentrado"]["mes"] == 12  # todas no mesmo mês, só para comparar
    assert {f["distribuicao"] for f in carga["familias"]} == {"escalonada"}
    assert carga["familias"] and carga["tipos_de_visita"] and carga["parametros"] and carga["versoes"]
    assert VC["validar_carga"](carga) == []
    explicadas = {f["funcao"]: f["motivo"] for f in carga["por_funcao"]}
    assert all(m for f, m in explicadas.items() if any(x["funcao"] == f and x["demanda_h_mes"] and not x["oferta_h_mes"] for x in carga["por_funcao"]))


def test_carga_vazia_como_a_do_6817_e_recusada():
    vazia = {"exige_calendario": True, "necessario_h_mes": 520.1, "meses": [], "mes_pesado": None, "familias": [], "tipos_de_visita": [],
             "parametros": {}, "versoes": {},
             "por_funcao": [{"funcao": "Engenheiro", "demanda_h_mes": 26.0, "oferta_h_mes": 0.0, "status": "fora da capacidade"}]}
    erros = " | ".join(VC["validar_carga"](vazia))
    for campo in ("meses", "mes_pesado", "familias", "tipos_de_visita", "parametros", "versoes", "Engenheiro"):
        assert campo in erros
    assert VC["validar_carga"]({**vazia, "exige_calendario": False, "por_funcao": []}) == []  # sem preventiva, não há calendário


def test_carga_concentrada_sem_a_clausula_do_edital_e_recusada(tmp_path):
    saida = tmp_path / "analise"
    r = subprocess.run([sys.executable, str(MANUTENCAO / "scripts/gerar_analise.py"), str(dados_quadrimestral(tmp_path)), str(saida)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    carga = json.loads((saida / "carga.json").read_text(encoding="utf-8"))
    carga["familias"][0]["distribuicao"] = "concentrada"
    assert any("concentradas" in e for e in VC["validar_carga"](carga))
    carga["familias"][0]["concentrada_fonte"] = "TR 5.3"
    assert VC["validar_carga"](carga) == []


def test_dados_sem_equipamentos_sao_recusados(tmp_path):
    dados = json.loads((MANUTENCAO / "assets/exemplo-dados.json").read_text(encoding="utf-8"))
    for campo in ("inventario", "aparelhos", "nobreaks", "geradores"):
        dados.pop(campo, None)
    arq = tmp_path / "dados.json"
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([sys.executable, str(MANUTENCAO / "scripts/gerar_analise.py"), str(arq), str(tmp_path / "saida")], capture_output=True, text=True)
    assert r.returncode == 2 and "Sem equipamentos" in r.stderr


# ---------------------------------------------------------------------------------------------- 7: mapa de leitura


def test_arquivo_enviado_pela_equipe_fica_fora_do_mapa_do_edital(tmp_path, monkeypatch):
    licitacao = tmp_path / "123"
    (licitacao / "extraidos/anexos/x").mkdir(parents=True)
    (licitacao / "extraidos/agents/mcp/dominio").mkdir(parents=True)
    (licitacao / "manifesto.json").write_text("{}", encoding="utf-8")
    (licitacao / "extraidos/anexos/x/Edital.pdf.txt").write_text("--- Página 1 ---\nDATA DA SESSÃO PÚBLICA 10/12\n", encoding="utf-8")
    (licitacao / "extraidos/agents/mcp/dominio/proposta-realmak-v2.xlsx.txt").write_text("--- Página 1 ---\nDATA DA SESSÃO PÚBLICA\nplanilha\n", encoding="utf-8")
    monkeypatch.setenv("PASTA_LICITACOES", str(tmp_path))
    r = subprocess.run([sys.executable, str(LOCALIZAR), "123"], env={**__import__("os").environ, "PASTA_LICITACOES": str(tmp_path)},
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    mapa = json.loads((licitacao / "agents/analisador-edital/fontes/mapa_leitura.json").read_text(encoding="utf-8"))
    tipos = {d["arquivo"]: d["tipo"] for d in mapa["documentos"]}
    assert tipos["proposta-realmak-v2.xlsx"] == "documento_interno" and tipos["Edital.pdf"] == "edital"
    achados = [a["arquivo"] for i in mapa["informacoes"].values() for a in i["achados"]]
    assert "proposta-realmak-v2.xlsx" not in achados and "Edital.pdf" in achados


# ---------------------------------------------------------------------------------------------- 8a: quantitativo de atestado


def test_anexo_que_exige_quantitativo_de_atestado_nao_pode_sumir_da_leitura(tmp_path):
    extraidos = tmp_path / "extraidos/anexos/x"
    extraidos.mkdir(parents=True)
    (extraidos / "ANEXO_XIII.pdf.txt").write_text(
        "--- Página 8 ---\nTexto\n--- Página 9 ---\nSERÁ exigida a comprovação de quantitativos mínimos nos atestados, correspondentes\n"
        "aos seguintes serviços: 50% (cinquenta por cento) dos quantitativos licitados.\n", encoding="utf-8")
    sem = {"habilitacao": [{"texto": "Atestado de serviço similar, 2 anos. Sem quantitativo mínimo."}], "divergencias": []}
    erros = VC["validar_quantitativo_nos_documentos"](sem, tmp_path / "extraidos")
    assert erros and "ANEXO_XIII.pdf.txt, p. 9" in erros[0]
    com = {"habilitacao": [{"texto": "Atestado com 50% dos quantitativos licitados (Anexo XIII, item 14)."}], "divergencias": []}
    assert VC["validar_quantitativo_nos_documentos"](com, tmp_path / "extraidos") == []
    (extraidos / "ANEXO_XIII.pdf.txt").write_text("(   ) SERÁ exigida a comprovação de quantitativos mínimos nos atestados\n", encoding="utf-8")
    assert VC["validar_quantitativo_nos_documentos"](sem, tmp_path / "extraidos") == []  # alternativa não marcada do modelo


# ---------------------------------------------------------------------------------------------- versões da análise na planilha


def test_rastreio_da_planilha_vem_do_registro_da_rodada(tmp_path):
    sys.path.insert(0, str(RAIZ / "plugins/realmak/skills/precificar-proposta-exequibilidade/scripts"))
    try:
        import preencher_planilha
    finally:
        sys.path.pop(0)
    agente = tmp_path / "agente"
    (agente / "analise").mkdir(parents=True)
    (agente / "fontes").mkdir()
    (agente / "checklist.json").write_text(json.dumps({"rastreio": {"plugin": {"versao": "0.47.0", "commit": "f01a9d3"}, "custos": 36, "instrucoes": 2,
                                                                      "parametros": 3, "empresa": None}, "base_custos": {"competencia": "2025-05"}}), encoding="utf-8")
    (agente / "analise/precificacao.json").write_text(json.dumps({"empresa_precificada": "realmak"}), encoding="utf-8")
    dados = preencher_planilha.completar_com_a_analise({"premissas": {}}, agente / "analise")
    r = dados["rastreio"]
    assert r["skills"].startswith("plugin Realmak") and "f01a9d3" in r["skills"] and r["custos"].startswith("base nº 36") and r["instrucoes"] == "nº 2" and r["parametros"] == "nº 3"
    assert r["empresa"] == "realmak"
    copia = copy.deepcopy(dados)
    preencher_planilha.completar_com_a_analise(copia, agente / "analise")
    assert copia["rastreio"] == r  # não troca o que já está gravado
