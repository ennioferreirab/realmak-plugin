"""Regra geral de credenciamento, carta de solidariedade, autorização e certificado emitido por terceiro."""

from __future__ import annotations

import importlib.util
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ANALISAR_EDITAL = RAIZ / "plugins/realmak/skills/analisar-edital/SKILL.md"
ANALISAR_HABILITACAO = RAIZ / "plugins/realmak/skills/analisar-habilitacao/SKILL.md"
CONFERIR_HABILITACAO = RAIZ / "agentes/analisador-edital/skills/conferir-habilitacao/SKILL.md"
CONTRATO = RAIZ / "agentes/analisador-edital/referencias/card/CONTRATO.md"
VALIDAR_CARD = RAIZ / "plugins/realmak/skills/analisar-edital/scripts/validar_card.py"


def _carregar_validador():
    spec = importlib.util.spec_from_file_location("validar_card", VALIDAR_CARD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vc = _carregar_validador()


def test_analisar_edital_documenta_regra_completa_de_terceiro():
    texto = ANALISAR_EDITAL.read_text(encoding="utf-8")
    assert "### Credenciamento, autorização ou certificado emitido por terceiro" in texto
    assert "carta de solidariedade" in texto.lower()
    assert "cbmdf" in texto.lower()
    assert "inventário de equipamentos" in texto.lower()
    assert "sem tetos de busca" in texto.lower()
    assert "quantidade, capacidade" in texto.lower()
    assert "itens da planilha" in texto.lower()
    assert '"marca não informada no edital"' in texto
    assert "confirmar a marca com o órgão" in texto.lower()
    assert "habilitacao[].rotulo" in texto
    assert "atencao[].o_que_fazer" in texto
    assert "Socomec" in texto and "Trane" in texto


def test_analisar_habilitacao_preserva_nomes_e_regra_de_terceiro():
    texto = ANALISAR_HABILITACAO.read_text(encoding="utf-8")
    assert "credenciamento, carta de solidariedade, autorização ou certificado emitido por terceiro" in texto.lower()
    assert "inventário de equipamentos" in texto.lower()
    assert "sem tetos de busca" in texto.lower()
    assert '"marca não informada no edital"' in texto
    assert "confirmar a marca instalada com o órgão" in texto.lower()
    assert "acao.o_que" in texto and "acao.onde" in texto
    assert "depende_lance: false" in texto


def test_conferir_habilitacao_preserva_nomes_e_regra_de_terceiro():
    texto = CONFERIR_HABILITACAO.read_text(encoding="utf-8")
    assert "credenciamento, carta de solidariedade, autorização ou certificado emitido por terceiro" in texto.lower()
    assert '"marca não informada no edital"' in texto
    assert "confirmar a marca com o órgão" in texto.lower()
    assert "acao.o_que" in texto and "acao.onde" in texto


def test_contrato_documenta_regra_sem_campo_novo_no_crm():
    texto = CONTRATO.read_text(encoding="utf-8")
    assert "credenciamento, carta de solidariedade, autorização ou certificado emitido por terceiro" in texto.lower()
    assert "sem campo novo no crm" in texto.lower()
    assert "inventário de equipamentos" in texto.lower()
    assert "sem tetos de busca" in texto.lower()
    assert '"marca não informada no edital"' in texto
    assert "depende_lance: false" in texto


def test_validar_card_aceita_credenciamento_nomeado_e_cbmdf():
    edital = {
        "convocacao": {"modo": "separada", "fonte": "Edital 7.1 e 8.1"},
        "habilitacao": [
            {
                "id": "hab-019",
                "rotulo": "Credenciamento no CBMDF (NT 19)",
                "grupo": "tecnica",
                "exigencia": "Comprovação de credenciamento (NT 19) junto ao CBMDF para os serviços do certame.",
                "fonte": "TR 9.43.2 (p. 60)",
            },
            {
                "id": "hab-020",
                "rotulo": "Carta de credenciamento do fabricante: Socomec (nobreaks) e Trane (chillers)",
                "grupo": "tecnica",
                "exigencia": (
                    "Carta de credenciamento expedida pela Socomec (3 nobreaks de 160 kVA cada, 480 kVA no total) "
                    "e pela Trane (2 chillers modelo R1HD de 230 TR cada, 460 TR no total) — "
                    "itens 2 e 4 da planilha de serviços especializados, R$ 289 mil por ano."
                ),
                "fonte": "TR 5.13, 5.14; Anexo VII (itens 1.6 e 3); planilha de serviços especializados",
            },
        ],
        "atencao": [
            {
                "titulo": "Carta de credenciamento: Socomec (nobreaks) e Trane (chillers)",
                "ponto": "Exigida com a proposta para itens 2 e 4 da planilha de serviços especializados (R$ 289 mil/ano).",
                "gravidade": "alta",
                "fonte": "TR 5.13, 5.14; Anexo VII (itens 1.6 e 3)",
                "o_que_fazer": "Pedir a carta à Socomec e à Trane, ou a uma assistência autorizada de cada uma.",
                "situacao": "aberto",
                "destino": {"tipo": "exigencia", "ref": "hab-020"},
            }
        ],
    }
    hab = {
        "empresas": [
            {
                "empresa": "aforca",
                "exigencias": [
                    {
                        "id": "hab-019",
                        "rotulo": "Credenciamento no CBMDF (NT 19)",
                        "exigencia": edital["habilitacao"][0]["exigencia"],
                        "etapa_envio": "habilitacao",
                        "depende_lance": False,
                        "acao": {
                            "tipo": "consultar",
                            "onde": "CBMDF (NT 19)",
                            "o_que": "Confirmar credenciamento NT 19 no CBMDF ou avaliar impugnação.",
                            "quem": "Analista de licitações",
                            "ate": "2026-12-17",
                        },
                    },
                    {
                        "id": "hab-020",
                        "rotulo": edital["habilitacao"][1]["rotulo"],
                        "exigencia": edital["habilitacao"][1]["exigencia"],
                        "etapa_envio": "proposta",
                        "depende_lance": False,
                        "acao": {
                            "tipo": "localizar_prova",
                            "onde": "Socomec e Trane (ou assistências autorizadas)",
                            "o_que": "Pedir a carta à Socomec e à Trane, ou a uma assistência autorizada de cada uma.",
                            "quem": "Analista de licitações",
                            "ate": "",
                        },
                    },
                ],
            }
        ]
    }
    assert vc.validar_edital(edital) == []
    assert vc.validar_habilitacao(hab) == []


def test_validar_card_nao_marca_credenciamento_como_depende_lance_por_citar_planilha():
    item_sem_flag = {
        "id": "hab-020",
        "rotulo": "Carta de credenciamento do fabricante: Socomec (nobreaks) e Trane (chillers)",
        "exigencia": "Itens 2 e 4 da planilha de serviços especializados, R$ 289 mil por ano.",
        "etapa_envio": "proposta",
    }
    assert vc.depende_do_lance(item_sem_flag) is False
    assert vc.validar_habilitacao({"empresas": [{"exigencias": [item_sem_flag]}]}) == []


def test_validar_card_rejeita_mandar_descobrir_ou_confirmar_marca_sem_constatar_ausencia():
    edital_ruim = {
        "atencao": [
            {
                "titulo": "Carta do fabricante (UPS e Chiller)",
                "ponto": "Exigida com a proposta.",
                "gravidade": "alta",
                "o_que_fazer": "Descobrir marca/modelo no Anexo VII e pedir a carta ao fabricante.",
            }
        ],
        "perguntas_tecnico": [
            {"pergunta": "Identificar o fabricante do chiller no anexo para pedir a carta.", "fonte": "TR 5.14"}
        ],
    }
    erros_ed = vc.validar_edital(edital_ruim)
    assert len(erros_ed) == 2
    assert any("atencao[0].o_que_fazer" in e for e in erros_ed)
    assert any("perguntas_tecnico[0].pergunta" in e for e in erros_ed)

    hab_ruim = {
        "empresas": [
            {
                "exigencias": [
                    {
                        "id": "hab-020",
                        "rotulo": "Carta de credenciamento do fabricante (UPS e Chiller)",
                        "exigencia": "Carta do fabricante para UPS e Chiller.",
                        "etapa_envio": "proposta",
                        "depende_lance": False,
                        "acao": {
                            "o_que": "Pedir a carta ao fabricante; confirmar a marca instalada com o órgão",
                            "quem": "Analista",
                            "ate": "",
                        },
                    }
                ]
            }
        ]
    }
    erros_hab = vc.validar_habilitacao(hab_ruim)
    assert len(erros_hab) == 1
    assert "empresas[0].exigencias[0].acao.o_que" in erros_hab[0]


def test_validar_card_aceita_esclarecimento_quando_marca_nao_informada_no_edital():
    edital_ok = {
        "atencao": [
            {
                "titulo": "Carta de credenciamento do fabricante (nobreak — marca não informada no edital)",
                "ponto": "Exige carta do fabricante para manutenção do nobreak; marca não informada no edital, TR nem anexos.",
                "gravidade": "alta",
                "o_que_fazer": "Protocolar esclarecimento para confirmar a marca instalada com o órgão (marca não informada no edital).",
            }
        ]
    }
    hab_ok = {
        "empresas": [
            {
                "exigencias": [
                    {
                        "id": "hab-020",
                        "rotulo": "Carta de credenciamento do fabricante (nobreak — marca não informada no edital)",
                        "exigencia": "Carta do fabricante para nobreak (marca não informada no edital, TR ou anexos).",
                        "etapa_envio": "proposta",
                        "depende_lance": False,
                        "acao": {
                            "o_que": "Enviar esclarecimento para confirmar a marca instalada com o órgão.",
                            "quem": "Analista",
                            "ate": "",
                        },
                    }
                ]
            }
        ]
    }
    assert vc.validar_edital(edital_ok) == []
    assert vc.validar_habilitacao(hab_ok) == []
