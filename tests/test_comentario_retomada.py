"""Comentário do analista e retomada: contrato e instruções do gestor (docs são o contrato)."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ANALISADOR = RAIZ / "agentes" / "analisador-edital"
SKILL_PRECO = RAIZ / "plugins" / "realmak" / "skills" / "precificar-proposta-exequibilidade" / "SKILL.md"


def ler(caminho: Path) -> str:
    return caminho.read_text(encoding="utf-8")


def test_gestor_trata_comentario_e_retomada():
    gestor = ler(ANALISADOR / "GESTOR.md")
    secao = gestor.split("## Comentário do analista e retomada", 1)[1].split("\n## ", 1)[0]
    for trecho in (
        "Comentário de <nome> (pedido manual): <texto>",
        "fontes/comentario.json",
        "decisão humana",
        "sessão adiada",
        "Decidido com o comentário de <nome>:",
        "retomar = {tarefa_id, de}",
        "não refaça nem reabra E0/E1",
        "risco",
        "Sem comentário, nada muda",
    ):
        assert trecho in secao, trecho
    # data vencida não para a análise no G1 (Ennio, 15/12/2026)
    assert "A data da sessão ou do envio de propostas **nunca** dispara `parar`" in gestor


def test_contrato_registra_nomes_combinados_com_o_crm():
    contrato = ler(ANALISADOR / "referencias" / "card" / "CONTRATO.md")
    secao = contrato.split("### Comentário do analista e retomada", 1)[1].split("\n### ", 1)[0]
    for trecho in (
        '{"texto": "", "por": "nome de quem pediu", "em": "AAAA-MM-DDTHH:MM:SS"}',
        "retomar = {tarefa_id, de}",
        "Retomada da tarefa <tarefa_id> a partir de <de>",
        "Decidido com o comentário de <nome>",
    ):
        assert trecho in secao, trecho


def test_agente_e_precificacao_leem_o_comentario():
    agente = ler(ANALISADOR / "AGENTS.md")
    assert "Comentário do pedido manual e retomada" in agente and "fontes/comentario.json" in agente
    skill = ler(SKILL_PRECO)
    assert "Comentário de <nome> (pedido manual)" in skill and "vale como o recado" in skill
    assert "| 15 | 2026-12-01 | Comentário em disparo manual" in ler(ANALISADOR / "DECISOES.md")


def test_fluxo_nao_ganha_etapa_nem_portao_novo():
    # a retomada reaproveita E0/E1 sem mudar a ordem do fluxo; `rerodar` no G1 é só a pedido do analista
    import json

    fluxo = json.loads(ler(ANALISADOR / "fluxo.json"))
    g1 = next(e for e in fluxo["etapas"] if e["id"] == "G1")
    assert g1["decisoes"] == ["seguir", "parar", "humano", "rerodar"]
    assert [e["id"] for e in fluxo["etapas"][:3]] == ["E0", "E1", "G1"]


def test_prefixo_do_porque_e_obrigatorio_com_comentario():
    gestor = ler(ANALISADOR / "GESTOR.md")
    intro = gestor.split("## Regras que valem sempre", 1)[0]
    assert gestor.index("REGRA DE ENTRADA") < gestor.index("Em cada portão, leia o pedido")
    assert "Exemplo exato: `Decidido com o comentário de Ennio: a sessão foi adiada" in intro
    assert "decisoes.json" not in gestor
    assert 'o `porque` deve COMEÇAR, literalmente, por "Decidido com o comentário de <nome>:' in intro
