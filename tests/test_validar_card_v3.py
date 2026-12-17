"""validar_card.py na análise de edital v3: coerência que o card e o score pressupõem."""

import copy
import json
import runpy
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
VC = runpy.run_path(str(RAIZ / "plugins/realmak/skills/analisar-edital/scripts/validar_card.py"))
EXEMPLO = RAIZ / "agentes/analisador-edital/referencias/card/exemplo-v3/analise"


def exemplo(nome):
    return json.loads((EXEMPLO / f"{nome}.json").read_text(encoding="utf-8"))


def edital_com_erros():
    return VC["validar_edital_completo"](exemplo("edital")) + VC["validar_edital"](exemplo("edital"))


def test_exemplo_valido():
    assert edital_com_erros() == []
    assert VC["validar_habilitacao"](exemplo("habilitacao")) == []


def test_14_temas_fixos_na_ordem():
    edital = exemplo("edital")
    edital["cruzamento_termo_contrato"] = edital["cruzamento_termo_contrato"][:-1]
    assert any("14 temas fixos" in e for e in VC["validar_edital"](edital))
    edital["cruzamento_termo_contrato"] = None
    assert any("cruzamento_termo_contrato ausente" in e for e in VC["validar_edital"](edital))
    edital["cruzamento_motivo"] = "A minuta de contrato não foi publicada."
    assert not any("cruzamento" in e for e in VC["validar_edital"](edital))


def test_fator_10_no_valor_estimado_e_acusado():
    edital = exemplo("edital")
    edital["cabecalho"]["valor_estimado"] = 5584939.1  # vírgula no lugar errado: 10 vezes maior
    assert any("separador decimal" in e for e in VC["validar_edital"](edital))


def test_divergencia_so_pergunta_com_prazo_aberto():
    edital = exemplo("edital")
    edital["divergencias"][0]["pergunta_orgao"] = {"texto": "Qual vale?", "prazo_esclarecimento": "2026-12-15", "prazo_aberto": False}
    assert any("prazo de esclarecimento aberto" in e for e in VC["validar_edital"](edital))


def test_falta_que_so_emite_nao_tira_ponto_e_nivel_combina():
    hab = copy.deepcopy(exemplo("habilitacao"))
    exigencias = hab["empresas"][0]["exigencias"]
    exigencias[0]["justificativa"]["efeito_pontos"] = -8
    exigencias[1]["nivel"] = "inabilita"  # terceiro pede 'atencao'
    erros = " | ".join(VC["validar_habilitacao"](hab))
    assert "não tira ponto" in erros and "não combina com nivel_falta" in erros


def test_exigencia_a_fazer_sem_justificativa_em_analise_nova():
    hab = copy.deepcopy(exemplo("habilitacao"))
    del hab["empresas"][0]["exigencias"][1]["justificativa"]
    assert any("sem justificativa em campos" in e for e in VC["validar_habilitacao"](hab))
    hab["gerado_em"] = "2026-12-10T10:00"  # análise antiga continua válida sem os campos novos
    assert not any("sem justificativa" in e for e in VC["validar_habilitacao"](hab))


def test_decisao_do_preco_sem_lance_quando_nao_disputa():
    prec = exemplo("precificacao")
    prec["decisao_preco"]["lance_recomendado"] = 34980
    assert any("nenhum lance é recomendado" in e for e in VC["validar_precificacao_v3"](prec))


def test_custo_mensal_com_tributos_dentro_e_acusado():
    prec = exemplo("precificacao")
    assert not any("custo_mensal" in e for e in VC["validar_precificacao_v3"](prec))
    prec["custo_mensal"] += 7020  # custo somado aos tributos: a margem gravada deixa de bater
    assert any("sem tributos" in e for e in VC["validar_precificacao_v3"](prec))
