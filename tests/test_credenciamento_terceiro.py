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
    # Item 5: ligação ao item/lote/grupo, efeito na disputa, subcontratação e condição de exibição
    assert "ligação ao item, lote ou grupo e efeito na disputa" in texto.lower()
    assert "vários lotes/grupos" in texto.lower()
    assert "disputável com a carta da trane" in texto.lower()
    assert "grupo único" in texto.lower()
    assert "subcontratar o fabricante" in texto.lower()
    assert "carta do subcontratado" in texto.lower()
    assert "mais de uma parte" in texto.lower() and "mais de um emissor" in texto.lower()


def test_analisar_habilitacao_preserva_nomes_e_regra_de_terceiro():
    texto = ANALISAR_HABILITACAO.read_text(encoding="utf-8")
    assert "credenciamento, carta de solidariedade, autorização ou certificado emitido por terceiro" in texto.lower()
    assert "inventário de equipamentos" in texto.lower()
    assert "sem tetos de busca" in texto.lower()
    assert '"marca não informada no edital"' in texto
    assert "confirmar a marca instalada com o órgão" in texto.lower()
    assert "acao.o_que" in texto and "acao.onde" in texto
    assert "depende_lance: false" in texto
    assert "ligação ao item, lote ou grupo e efeito na disputa" in texto.lower()
    assert "subcontratação do fabricante" in texto.lower()
    assert "carta do subcontratado" in texto.lower()


def test_conferir_habilitacao_preserva_nomes_e_regra_de_terceiro():
    texto = CONFERIR_HABILITACAO.read_text(encoding="utf-8")
    assert "credenciamento, carta de solidariedade, autorização ou certificado emitido por terceiro" in texto.lower()
    assert '"marca não informada no edital"' in texto
    assert "confirmar a marca com o órgão" in texto.lower()
    assert "acao.o_que" in texto and "acao.onde" in texto
    assert "item/lote/grupo" in texto.lower()
    assert "subcontratação do fabricante" in texto.lower()


def test_contrato_documenta_regra_sem_campo_novo_no_crm():
    texto = CONTRATO.read_text(encoding="utf-8")
    assert "credenciamento, carta de solidariedade, autorização ou certificado emitido por terceiro" in texto.lower()
    assert "sem campo novo no crm" in texto.lower()
    assert "inventário de equipamentos" in texto.lower()
    assert "sem tetos de busca" in texto.lower()
    assert '"marca não informada no edital"' in texto
    assert "depende_lance: false" in texto
    assert "ligação ao item, lote ou grupo e o efeito na disputa" in texto.lower()
    assert "subcontratação do fabricante" in texto.lower()
    assert "carta do subcontratado" in texto.lower()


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


def test_validar_card_aceita_desdobramento_por_lotes_com_marcas_em_partes_diferentes():
    """Item 5/6: edital com vários lotes e marcas em lotes distintos mostra o que é disputável com cada carta."""
    edital = {
        "convocacao": {"modo": "separada", "fonte": "Edital 8.1 e 9.1"},
        "habilitacao": [
            {
                "id": "hab-010",
                "rotulo": "Carta de credenciamento: Trane (Lote 2) e Socomec (Lote 3)",
                "grupo": "tecnica",
                "exigencia": (
                    "Lote 2 (chillers Trane — 2 unidades R1HD de 230 TR, 460 TR, R$ 148,6 mil/ano): "
                    "disputável com a carta da Trane. "
                    "Lote 3 (nobreaks Socomec — 3 unidades de 160 kVA, 480 kVA, R$ 140,6 mil/ano): "
                    "exige a carta da Socomec; sem ela, apenas o Lote 3 fica de fora."
                ),
                "fonte": "TR 5.13, 5.14; Anexo VII (itens 1.6 e 3); Edital 1.2 (menor preço por lote)",
            }
        ],
        "atencao": [
            {
                "titulo": "Cartas por lote: Trane (Lote 2) e Socomec (Lote 3)",
                "ponto": (
                    "Disputa por lote. Lote 2 (chillers Trane): disputável com a carta da Trane. "
                    "Lote 3 (nobreaks Socomec): exige a carta da Socomec; sem ela, fica de fora só o Lote 3."
                ),
                "gravidade": "alta",
                "fonte": "TR 5.13, 5.14; Edital 1.2; Anexo VII",
                "o_que_fazer": (
                    "Pedir carta à Trane para disputar o Lote 2 e à Socomec para disputar o Lote 3 "
                    "(ou assistências autorizadas de cada fabricante)."
                ),
                "situacao": "aberto",
                "destino": {"tipo": "exigencia", "ref": "hab-010"},
            }
        ],
    }
    hab = {
        "empresas": [
            {
                "empresa": "aforca",
                "exigencias": [
                    {
                        "id": "hab-010",
                        "rotulo": edital["habilitacao"][0]["rotulo"],
                        "exigencia": edital["habilitacao"][0]["exigencia"],
                        "fonte": edital["habilitacao"][0]["fonte"],
                        "etapa_envio": "proposta",
                        "depende_lance": False,
                        "acao": {
                            "tipo": "emitir",
                            "onde": "Trane (Lote 2) e Socomec (Lote 3)",
                            "o_que": (
                                "Pedir carta à Trane (disputa o Lote 2 mesmo sem Socomec) e à Socomec "
                                "(necessária apenas para o Lote 3)."
                            ),
                            "quem": "Analista de licitações",
                            "ate": "",
                        },
                    }
                ],
            }
        ]
    }
    assert vc.validar_edital(edital) == []
    assert vc.validar_habilitacao(hab) == []


def test_validar_card_aceita_grupo_unico_com_subcontratacao_e_esclarecimento():
    """Item 5/6: grupo único exige todas as cartas, cita subcontratação (TR 4.2.2/4.2.4) e prazo de esclarecimento."""
    edital = {
        "convocacao": {"modo": "separada", "fonte": "Edital 7.17 e 8.1"},
        "habilitacao": [
            {
                "id": "hab-020",
                "rotulo": "Carta de credenciamento do fabricante: Socomec (UPS) e Trane (chiller)",
                "grupo": "tecnica",
                "exigencia": (
                    "Socomec (3 nobreaks de 160 kVA, 480 kVA; item 2, R$ 140,6 mil/ano) e "
                    "Trane (2 chillers R1HD de 230 TR, 460 TR; item 4, R$ 148,6 mil/ano): "
                    "ambas exigidas por ser grupo único com 17 itens (menor preço do grupo único). "
                    "Saída por subcontratação do fabricante (TR 4.2.2 e 4.2.4); esclarecer até 17/12 "
                    "se vale a carta do subcontratado."
                ),
                "fonte": "Edital 1.2; TR 4.2.2, 4.2.4, 5.13, 5.14; Anexo VII itens 1.6 e 3",
            }
        ],
        "atencao": [
            {
                "titulo": "Cartas Socomec e Trane: ambas exigidas (grupo único)",
                "ponto": (
                    "Grupo único com 17 itens exige as cartas da Socomec e da Trane com a proposta (TR 5.13, 5.14). "
                    "TR 4.2.2 e 4.2.4 permitem subcontratar com o respectivo fabricante, mas não dizem se vale "
                    "carta do subcontratado."
                ),
                "gravidade": "alta",
                "fonte": "Edital 1.2; TR 4.2.2, 4.2.4, 5.13, 5.14",
                "o_que_fazer": (
                    "Pedir a carta à Socomec e à Trane (ambas exigidas por ser grupo único), usar saída por "
                    "subcontratação do fabricante (TR 4.2.2 e 4.2.4) e esclarecer até 17/12 se vale a carta do subcontratado."
                ),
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
                        "id": "hab-020",
                        "rotulo": edital["habilitacao"][0]["rotulo"],
                        "exigencia": edital["habilitacao"][0]["exigencia"],
                        "fonte": edital["habilitacao"][0]["fonte"],
                        "etapa_envio": "proposta",
                        "depende_lance": False,
                        "acao": {
                            "tipo": "emitir",
                            "onde": "Socomec e Trane (ou subcontratada credenciada) + esclarecimento ao órgão",
                            "o_que": (
                                "Pedir a carta à Socomec e à Trane (ambas exigidas por ser grupo único); "
                                "saída por subcontratação do fabricante (TR 4.2.2 e 4.2.4) e esclarecer até 17/12 "
                                "se vale a carta do subcontratado."
                            ),
                            "quem": "Analista de licitações",
                            "ate": "2026-12-17",
                        },
                    }
                ],
            }
        ]
    }
    assert vc.validar_edital(edital) == []
    assert vc.validar_habilitacao(hab) == []
