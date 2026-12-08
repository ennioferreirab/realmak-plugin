"""Regressão: análise técnica (manutenção, outro_servico e fornecimento) exige HTMLs gerados e listados."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ANALISADOR = RAIZ / "agentes/analisador-edital"
SKILLS = RAIZ / "plugins/realmak/skills"


def _carregar(caminho: Path):
    spec = importlib.util.spec_from_file_location(caminho.stem, caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vc = _carregar(SKILLS / "analisar-edital/scripts/validar_card.py")


def test_fluxo_agents_e_skills_exigem_html_na_tecnica():
    fluxo = json.loads((ANALISADOR / "fluxo.json").read_text(encoding="utf-8"))
    e2 = {i["id"]: i for etapa in fluxo["etapas"] if etapa["id"] == "E2" for i in etapa["itens"]}
    assert "passos" not in e2["tecnica"]

    agents_md = (ANALISADOR / "AGENTS.md").read_text(encoding="utf-8")
    assert "nenhuma escreve HTML" not in agents_md
    assert "analise-manutencao.html" in agents_md
    assert "analise-fornecimento.html" in agents_md

    skill_tec = (ANALISADOR / "skills/analise-tecnica/SKILL.md").read_text(encoding="utf-8")
    for termo in (
        "gerar_analise.py",
        "gerar_fornecimento.py",
        "analise/analise-manutencao.html",
        "analise/analise-manutencao-relatorio.html",
        "analise/analise-fornecimento.html",
        "validar_card.py",
        "conclusao.atencao",
        "o_que_fazer",
        "vigencia_fonte",
    ):
        assert termo in skill_tec, termo

    contrato = (ANALISADOR / "referencias/card/CONTRATO.md").read_text(encoding="utf-8")
    assert "analise/analise-manutencao-relatorio.html" in contrato
    assert "analise/analise-fornecimento.html" in contrato
    assert "conclusao.atencao" in contrato
    assert "o_que_fazer" in contrato
    assert "vigencia_fonte" in contrato


def test_validar_tecnica_manutencao_ok_e_falhas(tmp_path):
    pasta_agente = tmp_path / "agents/analisador-edital"
    analise = pasta_agente / "analise"
    analise.mkdir(parents=True)
    (analise / "analise-manutencao.html").write_text("<html><body>Painel</body></html>", encoding="utf-8")
    (analise / "analise-manutencao-relatorio.html").write_text("<html><body>Relatório</body></html>", encoding="utf-8")

    ok = {
        "versao": 1,
        "tipo": "manutencao",
        "empresa_avaliada": "realmak",
        "arquivos": [
            {"rotulo": "Painel da análise de manutenção", "caminho": "analise/analise-manutencao.html"},
            {"rotulo": "Relatório para impressão", "caminho": "analise/analise-manutencao-relatorio.html"},
        ],
    }
    assert vc.validar_tecnica(ok, pasta_agente=pasta_agente) == []

    # Ordem invertida deve acusar
    invertido = {**ok, "arquivos": list(reversed(ok["arquivos"]))}
    assert any("deve vir antes" in e for e in vc.validar_tecnica(invertido, pasta_agente=pasta_agente))

    # Sem arquivos[]
    assert any("arquivos obrigatório" in e for e in vc.validar_tecnica({"tipo": "manutencao", "arquivos": []}, pasta_agente=pasta_agente))

    # Sem relatorio HTML
    sem_rel = {**ok, "arquivos": [ok["arquivos"][0]]}
    assert any("analise-manutencao-relatorio.html" in e for e in vc.validar_tecnica(sem_rel, pasta_agente=pasta_agente))

    # HTML listado mas ausente no disco
    (analise / "analise-manutencao.html").unlink()
    assert any("não existe no disco" in e for e in vc.validar_tecnica(ok, pasta_agente=pasta_agente))

    # HTML listado mas vazio (0 bytes)
    (analise / "analise-manutencao.html").write_text("", encoding="utf-8")
    assert any("está vazio" in e for e in vc.validar_tecnica(ok, pasta_agente=pasta_agente))


def test_validar_tecnica_fornecimento_ok_e_falhas(tmp_path):
    pasta_agente = tmp_path / "agents/analisador-edital"
    analise = pasta_agente / "analise"
    analise.mkdir(parents=True)
    (analise / "analise-fornecimento.html").write_text("<html><body>Fornecimento</body></html>", encoding="utf-8")

    ok = {
        "versao": 1,
        "tipo": "fornecimento",
        "empresa_avaliada": "realmak",
        "arquivos": [{"rotulo": "Análise de fornecimento", "caminho": "analise/analise-fornecimento.html"}],
    }
    assert vc.validar_tecnica(ok, pasta_agente=pasta_agente) == []

    # Tipo inválido
    assert any("tipo deve ser" in e for e in vc.validar_tecnica({**ok, "tipo": "obra"}, pasta_agente=pasta_agente))

    # Caminho inseguro com ..
    ruim_path = {
        "tipo": "fornecimento",
        "arquivos": [{"rotulo": "HTML", "caminho": "../analise-fornecimento.html"}],
    }
    assert any("caminho inválido" in e for e in vc.validar_tecnica(ruim_path, pasta_agente=pasta_agente))

    # CLI validar_card.py valida tecnica.json dentro da pasta analise/
    (analise / "tecnica.json").write_text(json.dumps(ok), encoding="utf-8")
    script = str(SKILLS / "analisar-edital/scripts/validar_card.py")
    r_ok = subprocess.run([sys.executable, script, str(analise)], capture_output=True, text=True)
    assert r_ok.returncode == 0 and "tecnica.json: OK" in r_ok.stdout

    (analise / "tecnica.json").write_text(json.dumps({"tipo": "fornecimento", "arquivos": []}), encoding="utf-8")
    r_fail = subprocess.run([sys.executable, script, str(analise)], capture_output=True, text=True)
    assert r_fail.returncode == 1 and "arquivos obrigatório" in r_fail.stdout


def test_gerar_fornecimento_gera_html_xlsx_e_links(tmp_path):
    pasta_agente = tmp_path / "agents/analisador-edital"
    analise = pasta_agente / "analise"
    analise.mkdir(parents=True)
    (pasta_agente / "checklist.json").write_text(
        json.dumps({"lead_id": 6655, "crm_base_url": "https://stage.realmak.com.br"}),
        encoding="utf-8",
    )
    dados = {
        "ident": {
            "orgao": "Banco Central do Brasil",
            "edital": "PE 90010/2026",
            "objeto": "Fornecimento e instalação de 2 torres de arrefecimento 270 TR",
            "criterio": "Global",
            "registro_precos": "Não",
            "data": "2026-12-04",
            "valor_estimado": 1188566.10,
        },
        "conclusao": "Atende com condições",
        "justificativa": "Fornecimento viável mediante confirmação de fabricante equivalente à Alpina.",
        "condicoes": ["Confirmar prazo de fabricação dentro dos 240 dias (TR 5.1)."],
        "riscos": [
            {
                "ponto": "Dimensões restritas",
                "referencia": "Item 1",
                "motivo": "Restrição física no 26º pavimento.",
                "medida": "Validar ficha técnica com fabricante.",
            }
        ],
        "decisoes": ["Confirmar fabricante equivalente antes da sessão."],
        "itens": [
            {
                "lote": "1",
                "item": "1",
                "descricao": "Torre de arrefecimento 270 TR",
                "especificacao_restritiva": "6.080 x 2.840 x 5.510 mm, 68 dB(A)",
                "marca_referencia": "Alpina ou equivalente",
                "unidade": "UN",
                "quantidade": 2,
                "valor_unitario": 450000.0,
                "atendemos": "A confirmar",
                "fonte": "TR 4.1",
            }
        ],
        "cotacoes_online": [
            {
                "lote": "1",
                "item": "1",
                "produto": "Torre 270 TR equivalente",
                "vendedor": "Fornecedor Teste",
                "preco_unit": 380000.0,
                "unidade": "UN",
                "condicao": "BASE DE CUSTO: frete não incluso",
                "data": "2026-12-04",
                "link": "https://exemplo.com/torre-270tr",
            }
        ],
        "exigencias": [
            {
                "id": "E-01",
                "tipo": "Catálogo",
                "exigencia": "Catálogo técnico com dimensões e ruído",
                "itens": "Item 1",
                "documento_id": "D-01",
                "fonte": "TR 9.2",
                "quando": "Após convocação",
                "prazo": "Quando o pregoeiro pedir",
                "risco": "Médio",
                "pendencia": "P-01",
            }
        ],
        "entregas": [
            {
                "local": "Edifício Carlos Langoni",
                "cidade_uf": "Rio de Janeiro / RJ",
                "itens": "Todos",
                "prazo_dias": 240,
                "conta_de": "Ordem de serviço",
                "parcelada": "Sim (4 etapas)",
                "frete_descarga": "Contratada",
                "instalacao": "Instalação e comissionamento inclusos",
                "recebimento": "Provisório 15d / Definitivo 30d",
                "fonte": "TR 6.1",
            }
        ],
        "condicoes_comerciais": [
            {"condicao": "Prazo de pagamento", "texto": "30 dias após recebimento definitivo", "fonte": "Edital 12.1", "risco": "Baixo"}
        ],
        "pendencias": [
            {
                "id": "P-01",
                "tipo": "Confirmar com a equipe",
                "descricao": "Validar fabricante equivalente à Alpina",
                "fonte": "TR 4.1",
                "impacto": "Atendimento técnico",
                "acao": "Consultar representante",
                "prazo": "Antes da sessão",
            }
        ],
        "documentos": [{"id": "D-01", "arquivo": "TR.pdf", "tipo": "Termo de Referência", "versao_data": "2026-12-01"}],
    }
    arq_dados = analise / "dados-fornecimento.json"
    arq_dados.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")

    script = str(SKILLS / "analisar-edital-fornecimento/scripts/gerar_fornecimento.py")
    proc = subprocess.run([sys.executable, script, str(arq_dados), str(analise)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr

    html_path = analise / "analise-fornecimento.html"
    assert html_path.is_file() and html_path.stat().st_size > 1000
    conteudo = html_path.read_text(encoding="utf-8")
    assert "Banco Central do Brasil" in conteudo
    assert "rec condicoes" in conteudo
    assert "https://stage.realmak.com.br/realmak_licitacao/fonte/6655?" in conteudo
    assert "[ÓRGÃO]" not in conteudo

    xlsx_path = analise / "analise-fornecimento.xlsx"
    assert xlsx_path.is_file() and xlsx_path.stat().st_size > 5000

    # Validador aceita tecnica.json apontando para o HTML gerado
    tec = {
        "versao": 1,
        "tipo": "fornecimento",
        "empresa_avaliada": "realmak",
        "arquivos": [
            {"rotulo": "Análise de fornecimento", "caminho": "analise/analise-fornecimento.html"},
            {"rotulo": "Planilha da análise", "caminho": "analise/analise-fornecimento.xlsx"},
        ],
    }
    assert vc.validar_tecnica(tec, pasta_agente=pasta_agente) == []


def test_gerar_fornecimento_rejeita_dados_invalidos(tmp_path):
    arq = tmp_path / "ruim.json"
    arq.write_text(json.dumps({"ident": {"orgao": ""}}), encoding="utf-8")
    script = str(SKILLS / "analisar-edital-fornecimento/scripts/gerar_fornecimento.py")
    proc = subprocess.run([sys.executable, script, str(arq), str(tmp_path)], capture_output=True, text=True)
    assert proc.returncode == 2


def test_gerar_analise_manutencao_funciona_para_outro_servico_sem_carga(tmp_path):
    pasta_agente = tmp_path / "agents/analisador-edital"
    analise = pasta_agente / "analise"
    analise.mkdir(parents=True)
    dados = {
        "id": "obra-teste",
        "titulo_pagina": "Análise técnica — Obra elétrica e climatização",
        "rodape": "Teste",
        "capa": {"titulo": "Análise técnica", "linha2": "Concorrência 94/2026", "linha3": "CRO/11"},
        "pilulas": ["Obra / Outro serviço", "120 dias"],
        "ident": [["Órgão", "CRO/11"], ["Objeto", "Obra elétrica e split"]],
        "conclusao": "Atende com condições",
        "justificativa": "Obra executável, pendente confirmação de atestado.",
        "leitura_rapida": [["Objeto", "Obra elétrica e split em 1.660 m²."]],
        "condicoes": [["Confirmar aceite do atestado.", "Edital 9.1"]],
        "riscos": [["Atestado", "Alto", "Inabilitação", "Solicitar esclarecimento"]],
        "decisoes": [["Confirmar atestado", "Antes da sessão"]],
        "prazos": [["Sessão", "2026-12-14", "Edital 1.1"]],
        "proximos_passos": ["Obter planilha orçamentária"],
        "dados_servico": ["A. Dados gerais", ["Prazo", "120 dias", "ETP 4.1"]],
        "inventario": [],
        "requisitos": [["R-01", "Execução", "Prazo 120 dias", "ETP 4.1", "Global", "Contrato", "120d", "—", "Médio", "—"]],
        "escopo": [],
        "escopo_na": "Obra por etapas sem carga horária mensal recorrente.",
        "pecas": [],
        "premissas": [],
        "equipe": [],
        "conclusao_equipe": ["RT elétrico", "Não dimensionável por horas/mês", "Sem planilha orçamentária."],
        "base_carga": {"titulo": "Não se aplica (obra)", "linhas": []},
        "testes": {
            "ciclo": ["Não se aplica", None, None],
            "sla": ["Cronograma", "Desvio > 5%", "Gestão", "Atende com condições", "Sem planilha"],
        },
        "pontos": [["P-01", "Dado ausente", "Sem planilha", "ETP", "Impede dimensionamento", "Obter no portal", "Antes da sessão"]],
        "documentos": [["D-01", "Edital.pdf", "Edital", "2026-12-01", "Acervo"]],
    }
    arq_dados = analise / "dados-analise.json"
    arq_dados.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")

    script = str(SKILLS / "analisar-edital-manutencao/scripts/gerar_analise.py")
    proc = subprocess.run([sys.executable, script, str(arq_dados), str(analise)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert (analise / "analise-manutencao.html").is_file()
    assert (analise / "analise-manutencao-relatorio.html").is_file()

    tec = {
        "versao": 1,
        "tipo": "manutencao",
        "empresa_avaliada": "realmak",
        "arquivos": [
            {"rotulo": "Painel da análise de manutenção", "caminho": "analise/analise-manutencao.html"},
            {"rotulo": "Relatório da análise de manutenção (impressão)", "caminho": "analise/analise-manutencao-relatorio.html"},
        ],
    }
    assert vc.validar_tecnica(tec, pasta_agente=pasta_agente) == []


def test_validar_tecnica_atencao_ressalvas_legado_e_entrega_vigencia(tmp_path):
    pasta_agente = tmp_path / "agents/analisador-edital"
    analise = pasta_agente / "analise"
    analise.mkdir(parents=True)
    (analise / "analise-manutencao.html").write_text("<html>Painel</html>", encoding="utf-8")
    (analise / "analise-manutencao-relatorio.html").write_text("<html>Relatório</html>", encoding="utf-8")

    base = {
        "versao": 1,
        "tipo": "manutencao",
        "empresa_avaliada": "realmak",
        "arquivos": [
            {"rotulo": "Painel", "caminho": "analise/analise-manutencao.html"},
            {"rotulo": "Relatório", "caminho": "analise/analise-manutencao-relatorio.html"},
        ],
    }

    # Formato oficial aditivo (conclusao.atencao[] + conclusao.ressalvas[] strings + entrega.vigencia/vigencia_fonte)
    novo = {
        **base,
        "conclusao": {
            "viavel": "com_ressalvas",
            "resumo": "Escopo viável mediante confirmação de capacidade do chiller.",
            "ressalvas": ["Chiller de 120 TR acima do maior atestado (100 TR)"],
            "atencao": [
                {
                    "titulo": "Chiller de 120 TR acima do maior atestado (100 TR)",
                    "o_que_fazer": "Conferir atestados no Cérebro ou somar atestados, se o edital permitir",
                    "fonte": "TR 6.3",
                },
                {"titulo": "Confirmar estoque local de peças"},  # o_que_fazer e fonte opcionais
            ],
        },
        "entrega": {
            "prazo": "10 dias após a assinatura",
            "local": "6 edifícios",
            "fonte": "TR 9.1",
            "vigencia": "12 meses, prorrogável até 60",
            "vigencia_fonte": "Edital 14.1",
        },
    }
    assert vc.validar_tecnica(novo, pasta_agente=pasta_agente) == []

    # Formato legado (só ressalvas string e entrega sem vigencia) continua válido
    legado = {
        **base,
        "conclusao": {"viavel": "com_ressalvas", "ressalvas": ["Catálogo em 2h após convocação (Edital 7.4)"]},
        "entrega": {"prazo": "10 dias", "local": "Sede", "fonte": "TR 9.1"},
    }
    assert vc.validar_tecnica(legado, pasta_agente=pasta_agente) == []

    # Vigência sem vigencia_fonte (opcional) e vigência omissa são válidas
    sem_fonte_vig = {
        **base,
        "entrega": {"prazo": "10 dias", "local": "Sede", "fonte": "TR 9.1", "vigencia": "12 meses"},
    }
    assert vc.validar_tecnica(sem_fonte_vig, pasta_agente=pasta_agente) == []
    omisso_none = {**base, "entrega": {"prazo": "10 dias", "local": "Sede", "fonte": "TR 9.1", "vigencia": None}}
    assert vc.validar_tecnica(omisso_none, pasta_agente=pasta_agente) == []

    # Vigência > 120 chars, tipo inválido ou repetida em entrega.prazo deve falhar
    vig_longa = {**base, "entrega": {"vigencia": "v" * 121}}
    assert any("120" in e for e in vc.validar_tecnica(vig_longa, pasta_agente=pasta_agente))
    vig_tipo_ruim = {**base, "entrega": {"vigencia": 12}}
    assert any("entrega.vigencia deve ser texto" in e for e in vc.validar_tecnica(vig_tipo_ruim, pasta_agente=pasta_agente))
    prazo_com_vigencia = {
        **base,
        "entrega": {
            "prazo": "60 meses, a partir do 1º dia útil após PNCP",
            "local": "Sede",
            "fonte": "TR 9.1",
            "vigencia": "60 meses, prorrogável até 10 anos",
            "vigencia_fonte": "TR 6.1",
        },
    }
    assert any("sem repetir a vigência" in e for e in vc.validar_tecnica(prazo_com_vigencia, pasta_agente=pasta_agente))
    prazo_com_prorrogavel = {
        **base,
        "entrega": {
            "prazo": "Início imediato, prorrogável conforme edital",
            "vigencia": "12 meses",
        },
    }
    assert any("sem repetir a vigência" in e for e in vc.validar_tecnica(prazo_com_prorrogavel, pasta_agente=pasta_agente))

    # Objeto de atencao sem titulo ou acima dos limites deve falhar
    sem_titulo = {**base, "conclusao": {"atencao": [{"o_que_fazer": "Fazer algo", "fonte": "TR 6.3"}]}}
    assert any("titulo obrigatório" in e for e in vc.validar_tecnica(sem_titulo, pasta_agente=pasta_agente))

    longo = {
        **base,
        "conclusao": {
            "atencao": [
                {"titulo": "a" * 121, "o_que_fazer": "b" * 201, "fonte": "TR 6.3"},
            ]
        },
    }
    erros_longo = vc.validar_tecnica(longo, pasta_agente=pasta_agente)
    assert any("120" in e for e in erros_longo)
    assert any("200" in e for e in erros_longo)

    # Tipo inválido na lista de atencao ou ressalvas (inclusive objeto dentro de ressalvas[])
    assert any("deve ser objeto" in e for e in vc.validar_tecnica({**base, "conclusao": {"atencao": ["solto"]}}, pasta_agente=pasta_agente))
    assert any("deve ser texto" in e for e in vc.validar_tecnica({**base, "conclusao": {"ressalvas": [123]}}, pasta_agente=pasta_agente))
    assert any("conclusao.atencao[]" in e for e in vc.validar_tecnica(
        {**base, "conclusao": {"ressalvas": [{"texto": "Objeto errado", "o_que_fazer": "Mover", "fonte": "TR 1"}]}},
        pasta_agente=pasta_agente,
    ))


def test_validar_tecnica_reprova_marcadores_no_html_sem_falso_positivo_em_css_js(tmp_path):
    pasta_agente = tmp_path / "agents/analisador-edital"
    analise = pasta_agente / "analise"
    analise.mkdir(parents=True)

    # CSS e JS com chaves comuns NÃO podem dar falso positivo.
    html_limpo = (
        "<!doctype html><html><head><style>:root{--a:1}.card{margin:0} @media(max-width:600px){body{font:14px}}</style>"
        "</head><body><p>Carga de 287,5 h/mês (129,4%).</p>"
        "<script>const DADOS={\"D\":{\"justificativa\":\"Sem marcadores.\"}};\n"
        "function render(){const {D}=DADOS; return `${D.justificativa}`;}</script></body></html>"
    )
    (analise / "analise-manutencao.html").write_text(html_limpo, encoding="utf-8")
    (analise / "analise-manutencao-relatorio.html").write_text(html_limpo, encoding="utf-8")

    tec = {
        "versao": 1,
        "tipo": "manutencao",
        "empresa_avaliada": "realmak",
        "arquivos": [
            {"rotulo": "Painel", "caminho": "analise/analise-manutencao.html"},
            {"rotulo": "Relatório", "caminho": "analise/analise-manutencao-relatorio.html"},
        ],
    }
    assert vc.validar_tecnica(tec, pasta_agente=pasta_agente) == []

    # Marcador sobrando dentro de const DADOS=...; do painel deve ser reprovado.
    html_com_dados_marcador = (
        "<!doctype html><html><body><p>OK</p>"
        "<script>const DADOS={\"D\":{\"justificativa\":\"Carga de {req} h/mês ({cob}).\"}};</script></body></html>"
    )
    (analise / "analise-manutencao.html").write_text(html_com_dados_marcador, encoding="utf-8")
    erros = vc.validar_tecnica(tec, pasta_agente=pasta_agente)
    assert any("marcadores não preenchidos" in e and "{req}" in e and "{cob}" in e for e in erros)

    # Marcador sobrando no texto visível do relatório HTML também deve ser reprovado.
    (analise / "analise-manutencao.html").write_text(html_limpo, encoding="utf-8")
    (analise / "analise-manutencao-relatorio.html").write_text(
        "<!doctype html><html><body><p>Folga de {folga} h.</p></body></html>",
        encoding="utf-8",
    )
    erros_rel = vc.validar_tecnica(tec, pasta_agente=pasta_agente)
    assert any("marcadores não preenchidos" in e and "{folga}" in e for e in erros_rel)


def test_gerar_fornecimento_reprova_marcador_entre_chaves_no_html(tmp_path):
    dados = {
        "ident": {"orgao": "Órgão Teste", "edital": "PE 1/2026", "objeto": "Aquisição de {equipamento}"},
        "conclusao": "Atende",
        "justificativa": "Resumo sem marcador.",
        "itens": [{"lote": "1", "item": "1", "descricao": "Bomba", "qtd": 1, "un": "UN"}],
    }
    arq = tmp_path / "forn.json"
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    saida = tmp_path / "saida"
    script = str(SKILLS / "analisar-edital-fornecimento/scripts/gerar_fornecimento.py")
    proc = subprocess.run([sys.executable, script, str(arq), str(saida)], capture_output=True, text=True)
    assert proc.returncode == 2
    assert "{equipamento}" in proc.stderr
    assert not (saida / "analise-fornecimento.html").exists()
