"""Testes do conferidor e gerador da planilha fiel ao Termo de Referência (P1)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from openpyxl import load_workbook

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / "agentes/analisador-edital/skills/planilha-tr/scripts/planilha_tr.py"


def _carregar_modulo():
    spec = importlib.util.spec_from_file_location("planilha_tr", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MOD = _carregar_modulo()


def _base_tr() -> dict:
    return {
        "versao": 1,
        "gerado_em": "2026-12-22T10:00",
        "titulo": "PE 10/2026 · Órgão Exemplo · Cidade/UF",
        "fonte": "edital-exemplo.pdf (p. 10-20)",
        "sigiloso": False,
        "sem_tabela": False,
        "total_tr": 2700.0,
        "itens": [
            {
                "item": 1,
                "lote": None,
                "descricao": "Manutenção preventiva em equipamento de climatização tipo A.",
                "unidade": "Serviço",
                "quantidade": 10,
                "preco_unitario": 120.0,
                "total": 1200.0,
                "pagina": 12,
            },
            {
                "item": 2,
                "lote": None,
                "descricao": "Manutenção corretiva com fornecimento de componente padrão.",
                "unidade": "Serviço",
                "quantidade": 5,
                "preco_unitario": 200.0,
                "total": 1000.0,
                "pagina": 12,
            },
            {
                "item": 3,
                "lote": None,
                "descricao": "Instalação de suporte metálico com fixação.",
                "unidade": "Unidade",
                "quantidade": 2,
                "preco_unitario": 250.0,
                "total": 500.0,
                "pagina": 13,
            },
        ],
        "condicoes": [
            {"assunto": "Onde", "texto": "Sede administrativa do órgão.", "item_tr": "4.1", "pagina": 15},
            {"assunto": "Pagamento", "texto": "Até 10 dias úteis após atesto.", "item_tr": "7.2", "pagina": "18 e 19"},
        ],
    }


def test_item_faltando_acusa_e_corrigido_fecha(tmp_path):
    incompleto = _base_tr()
    item_2 = incompleto["itens"].pop(1)

    res_err = MOD.conferir_tr(incompleto)
    assert res_err["ok"] is False
    assert res_err["numeracao_faltando"] == [{"lote": None, "itens": [2]}]
    assert res_err["diferenca_total"] == -1000.0

    # Após releitura e inclusão do item 2, a soma e a numeração fecham
    incompleto["itens"].insert(1, item_2)
    res_ok = MOD.conferir_tr(incompleto)
    assert res_ok["ok"] is True
    assert res_ok["numeracao_faltando"] == []
    assert res_ok["diferenca_total"] == 0.0

    saida = tmp_path / "termo-de-referencia.xlsx"
    MOD.gerar_planilha(incompleto, saida)
    wb = load_workbook(saida)
    assert wb.sheetnames == ["Itens do TR", "Condições do TR"]
    ws = wb["Itens do TR"]
    assert ws.max_column == 6
    assert list(ws.merged_cells.ranges) == []
    assert not ws.protection.sheet
    assert ws.freeze_panes == "B4"
    assert ws["F2"].value == "=SUM(F4:F6)"
    assert ws["F4"].value == "=D4*E4"
    assert ws["B4"].font.name == "Arial" and ws["B4"].font.size == 10


def test_diferenca_que_persiste_aparece_no_topo(tmp_path):
    dados = _base_tr()
    dados["total_tr"] = 3000.0  # diferença real de -300,00 que persiste após as 3 voltas
    dados["conferencia"] = {"ok": False, "voltas": 3, "avisos": ["Soma no PDF do órgão divergente após 3 voltas."]}

    saida = tmp_path / "termo-de-referencia.xlsx"
    res = MOD.gerar_planilha(dados, saida)
    assert res["ok"] is False
    assert res["diferenca_total"] == -300.0

    wb = load_workbook(saida)
    ws = wb["Itens do TR"]
    assert ws["A2"].value == "AVISO"
    avisos_topo = [ws.cell(r, 2).value for r in range(2, 6) if ws.cell(r, 1).value == "AVISO"]
    assert any("difere do total do TR" in a for a in avisos_topo)
    assert any("3 voltas" in a for a in avisos_topo)
    assert list(ws.merged_cells.ranges) == []
    # Cabeçalho e congelamento deslocam para baixo dos avisos
    linha_cab = 2 + len(avisos_topo) + 1
    assert ws.cell(linha_cab, 1).value == "Item"
    assert ws.freeze_panes == f"B{linha_cab + 1}"


def test_avisos_longos_vao_para_a_aba_e_nao_prendem_a_tela(tmp_path):
    dados = _base_tr()
    longo = "Os itens vieram da planilha anexa do órgão, porque o termo não traz a lista. " * 6
    dados["conferencia"] = {"ok": True, "voltas": 1, "avisos": ["Total impresso na página 12.", longo, "Terceiro aviso."]}
    saida = tmp_path / "termo-de-referencia.xlsx"
    MOD.gerar_planilha(dados, saida)
    wb = load_workbook(saida)
    ws = wb["Itens do TR"]
    assert [ws["B2"].value, ws["B3"].value] == ["Total impresso na página 12.", "Mais 2 na aba Avisos."]
    assert [c.value for c in wb["Avisos"]["A"]] == ["Total impresso na página 12.", longo.strip(), "Terceiro aviso."]
    assert ws.freeze_panes == "B6"
    assert sum(ws.row_dimensions[r].height for r in range(1, 6)) < 150


def test_colunas_e_linhas_do_tamanho_do_conteudo(tmp_path):
    def gerar(descricao):
        dados = _base_tr()
        dados["itens"][0]["descricao"] = descricao
        saida = tmp_path / "termo-de-referencia.xlsx"
        MOD.gerar_planilha(dados, saida)
        ws = load_workbook(saida)["Itens do TR"]
        return ws.column_dimensions["B"].width, [ws.row_dimensions[r].height for r in (4, 5)]

    curta, (altura, _) = gerar("Limpeza de filtro.")
    assert curta < 80 and altura <= 20
    longa, (alta, vizinha) = gerar("Manutenção preventiva com limpeza química e troca de peças. " * 8)
    assert longa == 80 and 70 < alta < 130 and vizinha <= 20
    enorme, (maxima, _) = gerar("Especificação técnica completa do equipamento. " * 90)
    assert enorme == 120 and maxima <= 409


def test_preco_sigiloso_escreve_sigiloso_e_deixa_total_em_branco(tmp_path):
    dados = _base_tr()
    dados["sigiloso"] = True
    dados["total_tr"] = None
    for it in dados["itens"]:
        it["preco_unitario"] = None
        it["total"] = None

    conf = MOD.conferir_tr(dados)
    assert conf["ok"] is True
    assert conf["soma_calculada"] is None

    saida = tmp_path / "termo-de-referencia.xlsx"
    MOD.gerar_planilha(dados, saida)
    wb = load_workbook(saida)
    ws = wb["Itens do TR"]
    # Linha 2 é o aviso de orçamento sigiloso, linha 3 é TOTAL, linha 4 é cabeçalho, linhas 5..7 são itens
    assert ws["F3"].value is None
    for r in (5, 6, 7):
        assert ws.cell(r, 5).value == "Sigiloso"
        assert ws.cell(r, 5).data_type == "s"
        assert ws.cell(r, 6).value is None

    # Preço zero no JSON vale como preço ausente: a planilha sai em branco, nunca com R$ 0,00
    zerado = {**_base_tr(), "total_tr": None}
    zerado["itens"] = [{**i, "preco_unitario": 0, "total": 0} for i in zerado["itens"]]
    assert MOD.conferir_tr(zerado)["ok"] is True
    MOD.gerar_planilha(zerado, saida)
    ws = load_workbook(saida)["Itens do TR"]
    assert [ws.cell(4, c).value for c in (5, 6)] == [None, None]


def test_varios_lotes_com_numeracao_reiniciada(tmp_path):
    dados = _base_tr()
    dados["itens"] = [
        {"item": 1, "lote": "Lote 1", "descricao": "Serviço alfa.", "unidade": "Un", "quantidade": 2, "preco_unitario": 100.0, "total": 200.0, "pagina": 5},
        {"item": 2, "lote": "Lote 1", "descricao": "Serviço beta.", "unidade": "Un", "quantidade": 3, "preco_unitario": 100.0, "total": 300.0, "pagina": 5},
        {"item": 1, "lote": "Lote 2", "descricao": "Serviço gama.", "unidade": "Un", "quantidade": 4, "preco_unitario": 50.0, "total": 200.0, "pagina": 6},
        {"item": 3, "lote": "Lote 2", "descricao": "Serviço delta.", "unidade": "Un", "quantidade": 1, "preco_unitario": 100.0, "total": 100.0, "pagina": 6},
    ]
    # Falta o item 2 no Lote 2: linha perdida quando a soma não fecha, numeração do órgão quando fecha
    dados["total_tr"] = 1000.0
    conf_faltando = MOD.conferir_tr(dados)
    assert conf_faltando["ok"] is False
    assert conf_faltando["numeracao_faltando"] == [{"lote": "Lote 2", "itens": [2]}]
    dados["total_tr"] = 800.0
    assert MOD.conferir_tr(dados)["ok"] is True

    # Completando o item 2 do Lote 2 fecha e gera 7 colunas com Lote
    dados["itens"].insert(
        3,
        {"item": 2, "lote": "Lote 2", "descricao": "Serviço épsilon.", "unidade": "Un", "quantidade": 2, "preco_unitario": 100.0, "total": 200.0, "pagina": 6},
    )
    dados["total_tr"] = 1000.0
    assert MOD.conferir_tr(dados)["ok"] is True

    saida = tmp_path / "termo-de-referencia.xlsx"
    MOD.gerar_planilha(dados, saida)
    wb = load_workbook(saida)
    ws = wb["Itens do TR"]
    assert ws.max_column == 7
    assert [ws.cell(3, c).value for c in range(1, 8)] == [
        "Lote", "Item", "Descrição no TR", "Unidade", "Qtd.", "Preço unitário do órgão", "Total do órgão"
    ]
    assert ws.freeze_panes == "C4"
    assert ws["G2"].value == "=SUM(G4:G8)"
    assert ws["G4"].value == "=E4*F4"


def test_tr_sem_tabela(tmp_path):
    dados = {
        "versao": 1,
        "titulo": "PE 99/2026 · Órgão Exemplo",
        "sem_tabela": True,
        "observacao": "Anexo do TR não consta no arquivo do edital.",
        "total_tr": None,
        "itens": [],
        "condicoes": [{"assunto": "Vigência", "texto": "12 meses.", "item_tr": "3.1", "pagina": 8}],
    }
    assert MOD.conferir_tr(dados)["ok"] is True

    saida = tmp_path / "termo-de-referencia.xlsx"
    MOD.gerar_planilha(dados, saida)
    wb = load_workbook(saida)
    ws = wb["Itens do TR"]
    assert ws["A2"].value == "AVISO"
    assert "TR sem tabela" in ws["B2"].value
    assert ws["F3"].value is None
    assert wb["Condições do TR"]["B2"].value == "12 meses."


def test_texto_com_igual_e_hifen_nao_vira_formula_e_sem_apostrofo(tmp_path):
    dados = _base_tr()
    dados["titulo"] = "=HYPERLINK(\"http://exemplo.invalid\",\"Abrir\")"
    dados["itens"][0]["descricao"] = "=SUM(A1:A10) equipamento"
    dados["itens"][1]["descricao"] = "- Manutenção com traço inicial"
    dados["itens"][2]["unidade"] = "+Unidade"
    dados["condicoes"][0]["texto"] = "@orgao =1+1"

    saida = tmp_path / "termo-de-referencia.xlsx"
    MOD.gerar_planilha(dados, saida)
    wb = load_workbook(saida, data_only=False)
    ws = wb["Itens do TR"]
    ws_cond = wb["Condições do TR"]

    assert ws["A1"].data_type == "s" and ws["A1"].value == dados["titulo"]
    assert ws["B4"].data_type == "s" and ws["B4"].value == "=SUM(A1:A10) equipamento"
    assert ws["B5"].data_type == "s" and ws["B5"].value == "- Manutenção com traço inicial"
    assert ws["C6"].data_type == "s" and ws["C6"].value == "+Unidade"
    assert ws_cond["B2"].data_type == "s" and ws_cond["B2"].value == "@orgao =1+1"
    # Nenhuma célula de texto ganha apóstrofo visível
    assert not ws["B4"].value.startswith("'")
    assert not ws["B5"].value.startswith("'")
    # Apenas as células de cálculo continuam como fórmula
    assert ws["F2"].data_type == "f" and ws["F4"].data_type == "f"


def test_arredondamento_centavos_nao_acusa(tmp_path):
    # Arredondamento na linha (3 * 33,33 = 99,99 contra 100,00) e no total impresso.
    dados = _base_tr()
    dados["itens"] = [
        {"item": 1, "lote": None, "descricao": "Item A", "unidade": "Un", "quantidade": 3, "preco_unitario": 33.33, "total": 100.00, "pagina": 1},
        {"item": 2, "lote": None, "descricao": "Item B", "unidade": "Un", "quantidade": 3, "preco_unitario": 33.33, "total": 100.00, "pagina": 1},
        {"item": 3, "lote": None, "descricao": "Item C", "unidade": "Un", "quantidade": 3, "preco_unitario": 33.33, "total": 100.00, "pagina": 1},
    ]
    dados["total_tr"] = 300.40

    conf = MOD.conferir_tr(dados)
    assert conf["ok"] is True
    assert conf["linhas_divergentes"] == []
    assert conf["avisos"] == []

    # Diferença que não é arredondamento continua acusada, na linha e no total
    dados_linha_errada = _base_tr()
    dados_linha_errada["itens"][0]["total"] = 1250.0
    conf_linha = MOD.conferir_tr(dados_linha_errada)
    assert conf_linha["ok"] is False and len(conf_linha["linhas_divergentes"]) == 1

    dados["total_tr"] = 310.0
    conf_total = MOD.conferir_tr(dados)
    assert conf_total["ok"] is False and any("difere do total do TR" in a for a in conf_total["avisos"])

    # CLI --conferir retorna código 1 com erro e 0 quando fecha
    arq = tmp_path / "tr.json"
    arq.write_text(json.dumps(dados), encoding="utf-8")
    proc_err = subprocess.run([sys.executable, str(SCRIPT), "--conferir", "--entrada", str(arq)], capture_output=True, text=True)
    assert proc_err.returncode == 1
    dados["total_tr"] = 300.00
    arq.write_text(json.dumps(dados), encoding="utf-8")
    proc_ok = subprocess.run([sys.executable, str(SCRIPT), "--conferir", "--entrada", str(arq)], capture_output=True, text=True)
    assert proc_ok.returncode == 0
    # Rejeita chave insegura
    proc_bad = subprocess.run([sys.executable, str(SCRIPT), "../etc"], capture_output=True, text=True)
    assert proc_bad.returncode != 0
