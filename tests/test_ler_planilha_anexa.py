"""Itens do termo que o órgão pôs numa planilha anexa: lidos certos, e termo sem preço não passa com a lista no card."""

import importlib.util
import json
from pathlib import Path

import pytest
from openpyxl import Workbook

PASTA = Path(__file__).resolve().parents[1] / "agentes/analisador-edital/skills/planilha-tr/scripts"


def modulo(nome):
    spec = importlib.util.spec_from_file_location(nome, PASTA / f"{nome}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ANEXA, PLANILHA = modulo("ler_planilha_anexa"), modulo("planilha_tr")
SERVICOS = [["01.0", None, "Serviços preliminares", None, None, None, 300],
            ["01.1", "X-1", "Limpeza de terreno", "M2", 10, 10, 100],
            ["01.2", "X-2", "Tapume de obra", "M2", 4, 50, 200],
            ["02.0", None, "Elétrica", None, None, None, 60],
            ["02.1", "X-3", "Troca de lâmpada", "UN", 3, 20, 60],
            ["02.3", "X-4", "Troca de tomada", "UN", 2, 5.5, 11]]


def planilha(caminho, linhas=SERVICOS, rodape=(("SUBTOTAL", 371), ("BDI", 74.2), ("TOTAL", 445.2)),
             cabecalho=("Item", "Cód.", "Descrição do Serviço", "Un.", "Quant.", "V.Unit. R$", "V.Total R$"), abas=("Plan1",)):
    livro = Workbook()
    livro.remove(livro.active)
    for nome in abas:
        aba = livro.create_sheet(nome)
        aba.append(["MANUTENÇÃO PREDIAL"])
        aba.append(list(cabecalho))
        for linha in linhas:
            aba.append(linha)
        for rotulo, v in rodape:
            aba.append([None] * (len(cabecalho) - 2) + [rotulo, v])
    livro.save(caminho)
    return caminho


def card(tmp_path, planilhas, texto="Valor estimado: R$ 445,20", **tr):
    """Pasta do agente com o mapa de leitura e um `tr.json` de item global sem preço."""
    (tmp_path / "analise").mkdir()
    (tmp_path / "fontes").mkdir()
    (tmp_path / "edital.txt").write_text(texto, encoding="utf-8")
    documentos = [{"arquivo": "edital.pdf", "tipo": "edital", "original": "x.pdf", "texto": str(tmp_path / "edital.txt")}]
    documentos += [{"arquivo": p.name, "tipo": "planilha_precos", "original": str(p)} for p in planilhas]
    (tmp_path / "fontes/mapa_leitura.json").write_text(json.dumps({"documentos": documentos}), encoding="utf-8")
    dados = {"versao": 1, "titulo": "PE 1", "sigiloso": False, "sem_tabela": False, "total_tr": None,
             "itens": [{"item": 1, "lote": None, "descricao": "Manutenção predial", "unidade": "Mês", "quantidade": 24,
                        "preco_unitario": None, "total": None, "pagina": 9}],
             "condicoes": [{"assunto": "Vistoria", "texto": "Facultativa.", "item_tr": "2", "pagina": 10}], **tr}
    (tmp_path / "analise/tr.json").write_text(json.dumps(dados), encoding="utf-8")
    return tmp_path / "analise/tr.json"


def conferir(entrada, capsys):
    codigo = PLANILHA.main(["--conferir", "--entrada", str(entrada)])
    return codigo, json.loads(capsys.readouterr().out)


def test_termo_sem_preco_nao_passa_e_a_planilha_do_orgao_resolve(tmp_path, capsys):
    outra = planilha(tmp_path / "desonerada.xlsx", rodape=(("SUBTOTAL", 371), ("BDI", 90), ("TOTAL", 461)))
    certa = planilha(tmp_path / "onerada.xlsx")
    entrada = card(tmp_path, [outra, certa])
    codigo, res = conferir(entrada, capsys)
    assert codigo == 1 and "planilha anexa" in res["avisos"][0]
    assert [Path(p["arquivo"]).name for p in res["planilhas_do_orgao"]] == ["onerada.xlsx", "desonerada.xlsx"]
    assert res["planilhas_do_orgao"][0]["total_citado_no_edital"] is True

    assert ANEXA.main(["--planilha", str(certa), "--saida", str(entrada)]) == 0
    capsys.readouterr()
    dados = json.loads(entrada.read_text(encoding="utf-8"))
    assert [i["item"] for i in dados["itens"]] == ["01.1", "01.2", "02.1", "02.3"]  # o órgão pulou o 02.2 e a soma fecha
    assert dados["total_tr"] == 371 and "BDI R$ 74,20" in dados["observacao"] and "TOTAL R$ 445,20" in dados["observacao"]
    assert dados["titulo"] == "PE 1" and dados["condicoes"]
    assert conferir(entrada, capsys)[0] == 0


@pytest.mark.parametrize("mudanca", [{"sigiloso": True}, {"itens": [{"item": 1, "descricao": "Serviço", "quantidade": 2,
                                                                       "preco_unitario": 5.0, "total": 10.0}]}])
def test_sigiloso_ou_termo_com_preco_nao_e_barrado(tmp_path, capsys, mudanca):
    entrada = card(tmp_path, [planilha(tmp_path / "a.xlsx")], **mudanca)
    assert conferir(entrada, capsys)[0] == 0


def test_modelo_em_branco_nao_conta_como_lista_do_orgao(tmp_path, capsys):
    branco = planilha(tmp_path / "preencher.xlsx", [[*s[:5], None, 0] for s in SERVICOS], (("TOTAL", 0),))
    assert conferir(card(tmp_path, [branco]), capsys)[1]["planilhas_do_orgao"] == []


def test_linha_perdida_ou_aba_a_escolher_vira_duvida(tmp_path, capsys):
    saida = tmp_path / "tr.json"
    faltando = planilha(tmp_path / "f.xlsx", SERVICOS[:-1])
    assert ANEXA.main(["--planilha", str(faltando), "--saida", str(saida)]) == 1
    assert "não aparece no rodapé" in capsys.readouterr().out
    duas = planilha(tmp_path / "d.xlsx", abas=("Lote A", "Lote B"))
    assert ANEXA.main(["--planilha", str(duas), "--saida", str(saida)]) == 1
    assert "Confirme com --aba" in capsys.readouterr().out
    assert ANEXA.main(["--planilha", str(duas), "--aba", "Lote B", "--saida", str(saida)]) == 0


def test_um_arquivo_por_lote_com_preco_sem_e_com_bdi_e_quantidade_zerada(tmp_path, capsys):
    titulos = ("IDENTIFICAÇÃO", "TIPO", "SERVIÇO", "UND", "QTDE", "VALOR S/BDI", "VALOR C/BDI", "PARCELA")
    linhas = [["A-1", "PRÓPRIA", "Taxa de deslocamento", "UN", 0, 100, 132, 0], ["A-2", "PRÓPRIA", "Troca de disjuntor", "UN", 0, 10, 13.2, 0]]
    arquivos = [planilha(tmp_path / f"PLANILHA LOTE {n}.xlsx", linhas, (("TOTAL GERAL", 0),), titulos) for n in (1, 2)]
    saida = tmp_path / "tr.json"
    assert ANEXA.main(["--planilha", *map(str, arquivos), "--saida", str(saida)]) == 0
    dados = json.loads(saida.read_text(encoding="utf-8"))
    assert [(i["lote"], i["item"], i["preco_unitario"], i["total"]) for i in dados["itens"]] == [
        ("LOTE 1", "A-1", 132, None), ("LOTE 1", "A-2", 13.2, None), ("LOTE 2", "A-1", 132, None), ("LOTE 2", "A-2", 13.2, None)]
    assert "2 de 2 itens com quantidade zero" in dados["observacao"]
