"""Pasta pública do Google Drive: a listagem traz o link de download, que a página comum da pasta esconde."""

import io
import json
import runpy
import urllib.request
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCRIPTS = RAIZ / "plugins/realmak/skills/analisar-edital/scripts"
DRIVE = runpy.run_path(str(SCRIPTS / "listar_pasta_drive.py"))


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


def test_mapa_traz_a_pasta_e_o_validador_recusa_falta_do_que_esta_nela(tmp_path, monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout: io.BytesIO(abrir(url.split("id=")[1]).encode()))
    mapa = runpy.run_path(str(RAIZ / "agentes/analisador-edital/skills/guia-leitura-edital/scripts/localizar.py"))
    link = "https://drive.google.com/drive/folders/raiz0000000?usp=drive_link"
    nuvem = mapa["pastas_nuvem"]([f"Anexos em {link}", f"Ver também {link}", "https://drive.google.com/file/d/avulso00000/view"])
    assert [(p["link"], len(p["arquivos"])) for p in nuvem] == [(link, 3)]
    assert "não abriu" in mapa["pastas_nuvem"](["https://drive.google.com/drive/folders/privada0000"])[0]["erro"]

    agente = tmp_path / "123/agents/analisador-edital"
    (agente / "fontes").mkdir(parents=True)
    (tmp_path / "123/extraidos").mkdir()
    (agente / "fontes/mapa_leitura.json").write_text(json.dumps({"pastas_nuvem": nuvem}), encoding="utf-8")
    validar = runpy.run_path(str(SCRIPTS / "validar_card.py"))["validar_falta_x_pasta"]

    def conferir(completo):
        return validar({"dados_essenciais": {"completo": completo}}, tmp_path / "123", agente / "fontes/mapa_leitura.json")

    erros = conferir(False)
    assert len(erros) == 1 and "Orçamentos/CURVA ABC.pdf" in erros[0]
    assert conferir(True) == []
    (tmp_path / "123/extraidos/CURVA_ABC.pdf.txt").write_text("quantidades", encoding="utf-8")
    assert conferir(False) == []  # baixado e lido, a falta pode ser real
