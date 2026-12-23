"""Pasta pública do Google Drive: a listagem traz o link de download, que a página comum da pasta esconde."""

import runpy
from pathlib import Path

import pytest

DRIVE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "plugins/realmak/skills/analisar-edital/scripts/listar_pasta_drive.py"))


def entrada(caminho, nome):
    return f'<div class="flip-entry"><a href="https://{caminho}" target="_blank"><div class="flip-entry-title">{nome}</div></a></div>'


PAGINAS = {
    "raiz0000000": entrada("drive.google.com/file/d/termo-1_A/view?usp=drive_web", "TERMO &amp; ANEXOS.pdf")
    + entrada("docs.google.com/spreadsheets/d/plan2/edit", "Quantidades")
    + entrada("drive.google.com/drive/folders/sub00000000", "Orçamentos") + entrada("drive.google.com/drive/folders/privada0000", "Interna"),
    # A subpasta aponta de volta para a raiz: a leitura termina.
    "sub00000000": entrada("drive.google.com/file/d/curva3/view", "CURVA ABC.pdf") + entrada("drive.google.com/drive/folders/raiz0000000", "Volta"),
}


def abrir(identificador):
    if identificador not in PAGINAS:
        raise OSError("404")
    return PAGINAS[identificador]


def test_lista_com_subpastas_e_diz_o_que_nao_abriu():
    arquivos, falhas = DRIVE["listar"]("raiz0000000", abrir)
    assert arquivos == [
        ("TERMO & ANEXOS.pdf", "https://drive.usercontent.google.com/download?id=termo-1_A&export=download&confirm=t"),
        ("Quantidades.xlsx", "https://docs.google.com/spreadsheets/d/plan2/export?format=xlsx"),
        ("Orçamentos/CURVA ABC.pdf", "https://drive.usercontent.google.com/download?id=curva3&export=download&confirm=t"),
    ]
    assert falhas == ["Interna/"]


def test_pasta_que_nao_abre_e_erro_e_nao_lista_vazia():
    with pytest.raises(OSError):
        DRIVE["listar"]("privada0000", abrir)
    assert DRIVE["main"](["https://exemplo.gov.br/edital"]) == 2
