"""Registro de preços e adesão à ata (diretrizes da direção, seção 7; Ennio, 10/12/2026)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ANALISADOR = RAIZ / "agentes/analisador-edital"
VALIDAR = RAIZ / "plugins/realmak/skills/analisar-edital/scripts/validar_card.py"
SCORE = ANALISADOR / "skills/score/scripts/score.py"
PARAMS = {
    "score": {"pontos": {"triagem": 30, "lote": 30, "margem": 40},
              "faixas_nota": {"baixa": 0, "media": 30, "oportunidade": 55, "alta": 75}},
    "precificacao": {"margem_minima_pct": 10, "tributos_pct": 15},
}


def _carregar(caminho: Path):
    spec = importlib.util.spec_from_file_location(caminho.stem, caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vc = _carregar(VALIDAR)
score = _carregar(SCORE)

COM_ADESAO = {
    "e_registro_precos": True,
    "fonte": "Edital, preâmbulo e item 1.1 (p. 1)",
    "adesao": "sim",
    "adesao_fonte": "Edital 21.1 (p. 30)",
    "limite_adesao": "Até 50% por órgão; no total, o dobro do registrado",
    "limite_adesao_fonte": "Edital 21.3 (p. 30)",
    "vigencia_ata": "12 meses",
    "vigencia_ata_fonte": "Minuta da ata, cláusula 3 (p. 45)",
    "resumo": "Registro de preços com adesão de outros órgãos permitida, até 50% por órgão.",
}
SEM_REGISTRO = {
    "e_registro_precos": False,
    "fonte": "Edital 1.1 (p. 1)",
    "adesao": None,
    "resumo": "Não é registro de preços: licitação comum, contrato de 12 meses.",
}


def test_formato_valido_com_e_sem_registro():
    assert vc.validar_registro_precos(COM_ADESAO) == []
    assert vc.validar_registro_precos(SEM_REGISTRO) == []
    assert vc.validar_registro_precos(None) == []
    nao_diz = {**COM_ADESAO, "adesao": "edital_nao_diz", "adesao_fonte": None}
    assert vc.validar_registro_precos(nao_diz) == []


def test_formato_invalido():
    erros = vc.validar_registro_precos({**COM_ADESAO, "fonte": "Edital 1.1", "adesao": "talvez"})
    assert any("fonte" in e and "página" in e for e in erros)
    assert any("adesao deve ser" in e for e in erros)
    erros = vc.validar_registro_precos({**SEM_REGISTRO, "adesao": "sim"})
    assert any("null quando não é registro" in e for e in erros)
    erros = vc.validar_registro_precos({**COM_ADESAO, "resumo": "SRP com adesão permitida (Edital 21.1, p. 30)."})
    assert any("por extenso" in e for e in erros)
    erros = vc.validar_registro_precos({**COM_ADESAO, "adesao_fonte": ""})
    assert any("adesao_fonte" in e for e in erros)
    erros = vc.validar_registro_precos({**COM_ADESAO, "limite_adesao_fonte": None})
    assert any("limite_adesao_fonte" in e for e in erros)
    assert vc.validar_registro_precos({**SEM_REGISTRO, "resumo": "x" * 161 + " registro de preços"})
    # Texto objetivo (especificação v1): a cláusula e a página ficam nos campos de fonte, não no resumo.
    erros = vc.validar_registro_precos({**SEM_REGISTRO, "resumo": "Não é registro de preços (Edital 1.1, p. 1)."})
    assert any("sem cláusula nem página" in e for e in erros)


def test_validar_edital_confere_registro_precos():
    assert vc.validar_edital({"registro_precos": COM_ADESAO}) == []
    assert vc.validar_edital({"registro_precos": {**COM_ADESAO, "resumo": ""}})


def test_relatorio_da_tecnica_traz_a_resposta(tmp_path):
    edital = {"registro_precos": SEM_REGISTRO}
    (tmp_path / "dados-analise.json").write_text(json.dumps({"leitura_rapida": [["Objeto", "x"]]}), encoding="utf-8")
    assert vc.validar_registro_no_relatorio(edital, tmp_path)
    (tmp_path / "dados-analise.json").write_text(
        json.dumps({"leitura_rapida": [["Registro de preços", SEM_REGISTRO["resumo"]]]}), encoding="utf-8")
    assert vc.validar_registro_no_relatorio(edital, tmp_path) == []
    (tmp_path / "dados-fornecimento.json").write_text(json.dumps({"ident": {"orgao": "x"}}), encoding="utf-8")
    assert vc.validar_registro_no_relatorio(edital, tmp_path)
    (tmp_path / "dados-fornecimento.json").write_text(
        json.dumps({"ident": {"registro_precos": SEM_REGISTRO["resumo"]}}), encoding="utf-8")
    assert vc.validar_registro_no_relatorio(edital, tmp_path) == []
    # Análise antiga sem o campo no edital: nada a cobrar.
    (tmp_path / "dados-fornecimento.json").write_text(json.dumps({"ident": {}}), encoding="utf-8")
    assert vc.validar_registro_no_relatorio({}, tmp_path) == []


def _pasta(tmp_path, registro):
    analise = tmp_path / "analise"
    analise.mkdir(parents=True)
    edital = {"prazos": [{"prazo": "Sessão pública", "data": "2099-01-10T09:00", "fonte": "Edital 1.1"}]}
    if registro is not None:
        edital["registro_precos"] = registro
    (analise / "edital.json").write_text(json.dumps(edital), encoding="utf-8")
    return tmp_path


def test_score_poe_motivo_a_favor_e_copia_o_resumo_sem_mudar_o_score(tmp_path):
    com = score.calcular(_pasta(tmp_path / "a", COM_ADESAO), PARAMS)
    sem = score.calcular(_pasta(tmp_path / "b", SEM_REGISTRO), PARAMS)
    antigo = score.calcular(_pasta(tmp_path / "c", None), PARAMS)
    assert com["score"] == sem["score"] == antigo["score"]
    assert com["nota"] == sem["nota"] == antigo["nota"]
    assert {"sinal": "+", "texto": score.MOTIVO_REGISTRO_PRECOS} in com["motivos_nota"]
    assert not any("registro de preço" in m["texto"].lower() for m in sem["motivos_nota"])
    assert com["registro_precos"] == COM_ADESAO["resumo"]
    assert sem["registro_precos"] == SEM_REGISTRO["resumo"]
    assert antigo["registro_precos"] is None
    assert len(score.MOTIVO_REGISTRO_PRECOS) <= score.MOTIVO_TEXTO_MAX
    assert score.validar_motivos_nota(com["motivos_nota"]) == []
    sem_adesao = score.calcular(_pasta(tmp_path / "d", {**COM_ADESAO, "adesao": "nao"}), PARAMS)
    assert not any("registro de preço" in m["texto"].lower() for m in sem_adesao["motivos_nota"])


def test_validar_cobra_o_motivo_a_favor_depois_do_g3(tmp_path):
    pasta = _pasta(tmp_path, COM_ADESAO)
    (pasta / "relatorio").mkdir()
    motivos = [{"sinal": "-", "texto": "Habilitação ainda não analisada"},
               {"sinal": "-", "texto": "Análise técnica sem conclusão"},
               {"sinal": "-", "texto": "Preço ainda não calculado"}]
    (pasta / "relatorio" / "topo.json").write_text(json.dumps({"motivos_nota": motivos}), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCORE), "--dados", str(pasta), "--validar"],
                          capture_output=True, text=True)
    assert proc.returncode == 1 and "Registro de preços" in proc.stdout
    motivos.append({"sinal": "+", "texto": score.MOTIVO_REGISTRO_PRECOS})
    (pasta / "relatorio" / "topo.json").write_text(json.dumps({"motivos_nota": motivos}), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCORE), "--dados", str(pasta), "--validar"],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout


def test_secao_7_vale_para_toda_licitacao_nas_instrucoes():
    agents = (ANALISADOR / "AGENTS.md").read_text(encoding="utf-8")
    assert "Visão estratégica, seção 7: registro de preços (toda licitação, qualquer objeto)" in agents
    assert "edital.json.registro_precos" in agents
    fluxo = json.loads((ANALISADOR / "fluxo.json").read_text(encoding="utf-8"))
    edital = next(i for e in fluxo["etapas"] for i in e.get("itens", []) if i["id"] == "edital")
    # Sem `passos`: o daemon os transforma em "Faça só esta parte" e o item gravaria só a Visão estratégica.
    assert "passos" not in edital
    assert "seções 7 e 8" in agents or "seção 8" in agents
    assert "registro_precos" in (ANALISADOR / "GESTOR.md").read_text(encoding="utf-8")
    assert "registro_precos" in (ANALISADOR / "skills/analise-tecnica/SKILL.md").read_text(encoding="utf-8")
    contrato = (ANALISADOR / "referencias/card/CONTRATO.md").read_text(encoding="utf-8")
    assert "#### `edital.json.registro_precos`" in contrato
    skill = (RAIZ / "plugins/realmak/skills/analisar-edital/SKILL.md").read_text(encoding="utf-8")
    assert "## Registro de preços e adesão à ata" in skill and "nunca a sigla" in skill
    decisoes = (ANALISADOR / "DECISOES.md").read_text(encoding="utf-8")
    assert "| 18 | 2026-12-10 |" in decisoes
    exemplo = json.loads((ANALISADOR / "referencias/card/exemplo/analise/edital.json").read_text(encoding="utf-8"))
    assert vc.validar_registro_precos(exemplo["registro_precos"]) == []
