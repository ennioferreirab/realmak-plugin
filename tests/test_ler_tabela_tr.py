"""Leitor da tabela do termo de referência: certo quando se declara conferido, e nunca errado calado."""

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "agentes/analisador-edital/skills/planilha-tr/scripts/ler_tabela_tr.py"
spec = importlib.util.spec_from_file_location("ler_tabela_tr", SCRIPT)
LEITOR = importlib.util.module_from_spec(spec)
spec.loader.exec_module(LEITOR)
pytestmark = pytest.mark.skipif(not (shutil.which("pdftotext") and shutil.which("pdftocairo")), reason="poppler ausente")

COLUNAS = [40, 80, 300, 350, 390, 470, 560]  # item, descrição, unidade, quantidade, unitário, total
CABECALHO = ["ITEM", "ESPECIFICACAO", "UN", "QUANT", "V. UNIT", "V. TOTAL"]


def pdf(caminho, paginas):
    """PDF mínimo: cada página é `(textos [(x, y, t)], traços [(x0, y0, x1, y1)])`, com y a partir do topo."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            f"<< /Type /Pages /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(len(paginas)))}] /Count {len(paginas)} >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, (textos, tracos) in enumerate(paginas):
        corpo = "".join(f"{a} {842 - b} m {c} {842 - d} l S\n" for a, b, c, d in tracos)
        corpo += "".join(f"BT /F1 8 Tf {x} {842 - y} Td ({t}) Tj ET\n" for x, y, t in textos)
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>")
        objs.append(f"<< /Length {len(corpo)} >>\nstream\n{corpo}endstream")
    saida, posicoes = "%PDF-1.4\n", []
    for n, o in enumerate(objs, 1):
        posicoes.append(len(saida))
        saida += f"{n} 0 obj\n{o}\nendobj\n"
    xref = len(saida)
    saida += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{p:010d} 00000 n \n" for p in posicoes)
    saida += f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF"
    caminho.write_bytes(saida.encode("latin-1"))
    return caminho


def tabela(linhas, topo=60, fecha=True, abre=True):
    """Linhas `(altura, [textos por coluna; lista = várias linhas])`; sem `fecha`/`abre`, a borda de baixo/cima não é desenhada."""
    textos, tracos, y = [], [], topo
    if abre:
        tracos.append((COLUNAS[0], y, COLUNAS[-1], y))
    for n, (altura, celulas) in enumerate(linhas):
        for x, conteudo in zip(COLUNAS, celulas, strict=False):
            for k, t in enumerate(conteudo if isinstance(conteudo, list) else [conteudo]):
                if t:
                    textos.append((x + 3, y + 12 + 10 * k, t))
        y += altura
        if fecha or n < len(linhas) - 1:
            tracos.append((COLUNAS[0], y, COLUNAS[-1], y))
    tracos += [(x, topo, x, y) for x in COLUNAS]
    return textos, tracos


def item(n, desc, q, u, total, altura=30):
    return altura, [str(n), desc, "UN", str(q), f"R$ {u}", f"R$ {total}"]


def rodar(tmp_path, paginas, capsys):
    arquivo = pdf(tmp_path / "tr.pdf", paginas)
    codigo = LEITOR.main(["--pdf", str(arquivo), "--saida", str(tmp_path / "tr.json"), "--texto", str(tmp_path / "c.txt")])
    return codigo, json.loads(capsys.readouterr().out), json.loads((tmp_path / "tr.json").read_text(encoding="utf-8"))


def test_tabela_com_item_cortado_na_virada_e_rodape_por_cima(tmp_path, capsys):
    rodape = [(45, 800, "Modelo de termo de referencia para servicos"), (45, 810, "Atualizacao MAI/2026")]
    p1 = tabela([(20, CABECALHO), item(1, "Limpeza de filtro", 2, "10,00", "20,00"),
                 (30, ["", "Troca de motor do", "", "", "R$", "R$"])], topo=720, fecha=False)
    p2 = tabela([(30, ["2", "ventilador", "UN", "3", "100,00", "300,00"]), item(3, "Recarga", 1, "1.180,00", "1.180,00"),
                 (20, ["", "TOTAL", "", "", "", "R$ 1.500,00"])], topo=20, abre=False)
    p3 = ([(45, 60, "5.1. O atendimento sera em 24 horas.")], [])
    codigo, diag, dados = rodar(tmp_path, [(t + rodape, r) for t, r in (p1, p2, p3)], capsys)
    assert codigo == 0 and diag["conferido"], diag
    assert [i["descricao"] for i in dados["itens"]] == ["Limpeza de filtro", "Troca de motor do ventilador", "Recarga"]
    assert [(i["item"], i["quantidade"], i["preco_unitario"], i["total"]) for i in dados["itens"]] == [
        (1, 2, 10.0, 20.0), (2, 3, 100.0, 300.0), (3, 1, 1180.0, 1180.0)]
    assert dados["total_tr"] == 1500.0
    condicoes = (tmp_path / "c.txt").read_text(encoding="utf-8")
    assert "24 horas" in condicoes and "Atualizacao" not in condicoes


@pytest.mark.parametrize(("linhas", "motivo"), [
    ([item(1, "Limpeza geral", 2, "10,00", "20,00"), item(3, "Recarga", 1, "30,00", "30,00")], "Numeração faltando"),
    ([item(1, "Limpeza geral", 2, "10,00", "25,00"), item(2, "Recarga", 1, "25,00", "25,00")], "diferença"),
    ([(30, ["1", "Limpeza geral", "UN", "2", "", ""]), item(2, "Recarga", 1, "50,00", "50,00")], "preço não lido"),
    ([item(1, "Limpeza geral", 2, "10,00", "20,00"), (30, ["", "Servico solto", "UN", "", "", ""]), item(2, "Recarga", 1, "30,00", "30,00")],
     "fora da numeração"),
])
def test_na_duvida_nao_se_declara_conferido(tmp_path, capsys, linhas, motivo):
    pagina = tabela([(20, CABECALHO), *linhas, (20, ["", "TOTAL", "", "", "", "R$ 50,00"])])
    codigo, diag, _ = rodar(tmp_path, [pagina], capsys)
    assert codigo == 1 and any(motivo in d["motivo"] for d in diag["duvidas"]), diag


def test_sem_total_impresso_ou_sem_tabela_nao_confere(tmp_path, capsys):
    codigo, diag, dados = rodar(tmp_path, [tabela([(20, CABECALHO), item(1, "Limpeza", 2, "10,00", "20,00"), item(2, "Recarga", 1, "30,00", "30,00")])], capsys)
    assert codigo == 1 and dados["total_tr"] is None and any("soma lida" in d["motivo"] for d in diag["duvidas"])
    codigo, diag, dados = rodar(tmp_path, [([(45, 60, "Os itens constam do Anexo IV.")], [])], capsys)
    assert codigo == 1 and dados["sem_tabela"] and dados["itens"] == []


def test_completar_so_mexe_no_que_foi_pedido(tmp_path, capsys):
    pagina = tabela([(20, CABECALHO), item(1, "Limpeza", 2, "10,00", "20,00"), (30, ["2", "Recarga", "UN", "", "R$ 30,00", ""]),
                     (20, ["", "TOTAL", "", "", "", "R$ 50,00"])])
    _, _, antes = rodar(tmp_path, [pagina], capsys)
    (tmp_path / "a.json").write_text(json.dumps({
        "titulo": "PE 1/2026", "total_tr": 50.0, "itens": [{"item": 2, "quantidade": 1, "total": 30.0}],
        "lotes": [{"de": 2, "ate": 2, "lote": "Lote 2"}], "condicoes": [{"assunto": "Prazo", "texto": "24 horas"}]}), encoding="utf-8")
    assert LEITOR.main(["--completar", str(tmp_path / "a.json"), "--saida", str(tmp_path / "tr.json")]) == 0
    depois = json.loads((tmp_path / "tr.json").read_text(encoding="utf-8"))
    assert depois["itens"][0] == antes["itens"][0]
    assert depois["itens"][1] == {**antes["itens"][1], "quantidade": 1, "total": 30.0, "lote": "Lote 2"}
    assert depois["titulo"] == "PE 1/2026" and depois["condicoes"]
