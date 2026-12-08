"""Testes do resumo estruturado e integridade MCP para respostas grandes de `cerebro_habilitacao`."""

from __future__ import annotations

import json

import httpx

from mcp_realmak.cerebro.habilitacao import formatar_habilitacao

from .helpers import call_tool
from .test_server_http import GALEED, abrir_servidor

V2 = "https://galeed.test/v2"


def _doc(
    idx: int,
    *,
    empresa: str = "SUBLIME",
    tipo: str = "atestado",
    versao: str = "vigente",
    emissao: str = "2026-11-10",
    validade: str | None = None,
    status_validade: str = "não verificado",
) -> dict:
    return {
        "documento": f"doc-{tipo}-{idx:04d}",
        "empresa": empresa,
        "tipo": tipo,
        "servico": "manutencao_hvac" if tipo == "atestado" else None,
        "periodo": "2025-12-31" if tipo == "balanco" else None,
        "campos": {
            "emissao": {
                "campo": "emissao",
                "grupo_idx": 0,
                "valor": emissao,
                "pagina": 1,
                "trecho": f"Trecho extenso de emissão do documento {idx} com texto repetitivo para simular volume real.",
                "status": "verificado",
            },
            "validade": {
                "campo": "validade",
                "grupo_idx": 0,
                "valor": validade,
                "pagina": 1 if validade else None,
                "trecho": f"Validade {validade} conforme certidão." if validade else None,
                "status": status_validade,
            },
        },
        "estado": {"versao": versao, "validade": validade or "não se aplica", "ciclo": None},
        "metadados": {
            "titular_cnpj": "31.412.428/0001-75",
            "nome": f"{tipo} - {emissao} - {idx:04d}.pdf",
            "sha256": f"{idx:064x}",
            "sigilo": "normal",
            "caminho": f"_CEREBRO/EMPRESAS/{empresa}/{tipo}/{tipo} - {emissao} - {idx:04d}.pdf",
            "caminhos_origem": [f"{empresa.lower()}/acervo/origem/subpasta/{tipo}_{idx:04d}.pdf"],
        },
    }


def _payload_habilitacao(
    empresa: str,
    contagens: dict[str, tuple[str, int]],
    *,
    n_series_core: int = 4,
    n_series_op: int = 0,
    n_lacunas_serie: int = 2,
    n_lacunas_cat: int = 0,
) -> dict:
    grupos = []
    for grupo, (tipo, qtd) in contagens.items():
        docs = [
            _doc(
                i,
                empresa=empresa,
                tipo=tipo,
                versao="vigente" if i % 2 == 0 else "acumula",
                emissao=f"2026-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}",
                validade="2027-05-11" if grupo == "FISCAL" else None,
                status_validade="verificado" if grupo == "FISCAL" else "não verificado",
            )
            for i in range(qtd)
        ]
        grupos.append({"grupo": grupo, "documentos": docs})

    series = [
        {
            "serie": f"cndt|0001|{i}",
            "tipo": "cndt",
            "documento": f"doc-cndt-{i:04d}",
            "emissao": "2026-11-12",
            "validade_ate": "2026-10-01" if i == 0 else "2027-05-11",
            "situacao": "vencida" if i == 0 else "vigente",
        }
        for i in range(n_series_core)
    ] + [
        {
            "serie": f"contrato|0001|{i}",
            "tipo": "contrato",
            "documento": f"doc-contrato-{i:04d}",
            "emissao": "2025-01-10",
            "validade_ate": None,
            "situacao": "vigente",
        }
        for i in range(n_series_op)
    ]

    lacunas_hab = [
        {
            "tipo": "serie",
            "serie": f"crf_fgts|0001|{i}",
            "documento": f"doc-fgts-{i:04d}",
            "motivo": "versão vigente vencida em 2026-06-19",
        }
        for i in range(n_lacunas_serie)
    ] + [
        {
            "tipo": "cat_ausente",
            "documento": f"doc-atestado-{i:04d}",
            "motivo": "o atestado não traz CAT vinculada: pedir CAO ou CAT",
        }
        for i in range(n_lacunas_cat)
    ]

    return {
        "contrato_versao": "1.11",
        "fonte": "cerebro",
        "cerebro": "acervo",
        "empresa": empresa,
        "cnpj": "31.412.428/0001-75",
        "data_referencia": "2026-12-08",
        "grupos": grupos,
        "lacunas": [],
        "habilitacao": {
            "series": series,
            "balancos": [{"exercicio": 2025, "documento": "doc-balanco-0000"}],
            "atestados": [f"doc-atestado-{i:04d}" for i in range(contagens.get("TECNICO", ("atestado", 0))[1])],
            "cats": [f"doc-cat-{i:04d}" for i in range(min(50, contagens.get("TECNICO", ("atestado", 0))[1]))],
            "lacunas": lacunas_hab,
        },
    }


def test_resposta_pequena_passa_intacta_sem_resumo():
    payload = _payload_habilitacao(
        "ALFA",
        {
            "JURIDICO": ("ato_constitutivo", 0),
            "FISCAL": ("cndt", 0),
            "ECONOMICO": ("balanco", 0),
            "TECNICO": ("atestado", 5),
            "CONTRATOS": ("contrato", 2),
            "ATAS": ("ata_rp", 0),
        },
    )
    saida = formatar_habilitacao(payload, limit=100_000)
    assert len(saida) <= 100_000
    assert json.loads(saida) == payload
    assert "resumo" not in json.loads(saida)


def test_resposta_media_compacta_campos_mantendo_todos_os_documentos_e_nao_verificado():
    # Simula SUBLIME (~200 docs, >200k identado, cabe compacto sem omitir documentos)
    payload = _payload_habilitacao(
        "SUBLIME",
        {
            "JURIDICO": ("ato_constitutivo", 2),
            "FISCAL": ("cndt", 5),
            "ECONOMICO": ("balanco", 3),
            "TECNICO": ("atestado", 40),
            "CONTRATOS": ("contrato", 80),
            "ATAS": ("ata_rp", 60),
        },
        n_series_core=20,
        n_lacunas_serie=10,
    )
    assert len(json.dumps(payload, ensure_ascii=False, indent=2)) > 100_000

    saida = formatar_habilitacao(payload, limit=100_000)
    assert len(saida) <= 100_000
    assert "[Resultado cortado em " not in saida
    dados = json.loads(saida)

    assert dados["resumo"]["ativo"] is True
    assert dados["resumo"]["nivel"] == "campos_compactados"
    assert dados["resumo"]["documentos_omitidos"] == 0
    assert dados["resumo"]["total_documentos"] == 190
    assert dados["resumo"]["documentos_exibidos"] == 190

    # `não verificado` deve ser preservado intacto (nunca virar `não consta`).
    jur = next(g for g in dados["grupos"] if g["grupo"] == "JURIDICO")
    assert jur["documentos"][0]["campos"]["validade"]["status"] == "não verificado"


def test_resposta_muito_grande_resume_por_grupo_preservando_grupos_centrais_e_habilitacao():
    # Simula REALMAK (milhares de docs em TECNICO/CONTRATOS/ATAS + centenas de series e lacunas)
    payload = _payload_habilitacao(
        "REALMAK",
        {
            "JURIDICO": ("ato_constitutivo", 15),
            "FISCAL": ("cndt", 30),
            "ECONOMICO": ("balanco", 8),
            "TECNICO": ("atestado", 400),
            "CONTRATOS": ("contrato", 900),
            "ATAS": ("ata_rp", 200),
        },
        n_series_core=40,
        n_series_op=260,
        n_lacunas_serie=60,
        n_lacunas_cat=350,
    )
    assert len(json.dumps(payload, ensure_ascii=False, indent=2)) > 1_500_000

    saida = formatar_habilitacao(payload, limit=100_000)
    assert len(saida) <= 100_000
    assert "[Resultado cortado em " not in saida
    dados = json.loads(saida)

    assert dados["resumo"]["ativo"] is True
    assert dados["resumo"]["nivel"] == "grupos_resumidos"
    assert dados["resumo"]["habilitacao_resumida"] is True
    assert dados["resumo"]["documentos_omitidos"] > 0

    por_grupo = {g["grupo"]: g for g in dados["grupos"]}
    # Grupos centrais de habilitação vêm completos
    for central, esperado in (("JURIDICO", 15), ("FISCAL", 30), ("ECONOMICO", 8)):
        assert por_grupo[central]["resumido"] is False
        assert por_grupo[central]["exibidos"] == esperado
        assert por_grupo[central]["omitidos"] == 0

    # Grupos volumosos vêm resumidos com contagem total, por_tipo e instrução clara
    for grande, esperado in (("TECNICO", 400), ("CONTRATOS", 900), ("ATAS", 200)):
        assert por_grupo[grande]["resumido"] is True
        assert por_grupo[grande]["total_documentos"] == esperado
        assert por_grupo[grande]["omitidos"] == esperado - por_grupo[grande]["exibidos"]
        assert por_grupo[grande]["por_tipo"]
        assert "cerebro_buscar_fichas" in por_grupo[grande]["como_detalhar"]

    # Balanços preservados; séries priorizam habilitação core (cndt) sobre contrato; lacunas priorizam serie sobre cat_ausente
    hab = dados["habilitacao"]
    assert hab["balancos"] == [{"exercicio": 2025, "documento": "doc-balanco-0000"}]
    assert hab["series"][0]["tipo"] == "cndt"
    assert hab["series"][0]["situacao"] == "vencida"
    assert hab["resumo"]["series"]["total"] == 300
    assert hab["lacunas"][0]["tipo"] == "serie"
    assert hab["resumo"]["lacunas"]["total"] == 410
    assert hab["resumo"]["lacunas"]["por_tipo"]["cat_ausente"] == 350


def test_limite_muito_pequeno_ainda_mantem_json_valido():
    payload = _payload_habilitacao(
        "REALMAK",
        {
            "JURIDICO": ("ato_constitutivo", 10),
            "FISCAL": ("cndt", 10),
            "ECONOMICO": ("balanco", 5),
            "TECNICO": ("atestado", 50),
            "CONTRATOS": ("contrato", 50),
            "ATAS": ("ata_rp", 20),
        },
        n_series_core=20,
        n_lacunas_serie=20,
    )
    for limite in (4000, 1200, 400):
        saida = formatar_habilitacao(payload, limit=limite)
        assert len(saida) <= limite
        parsed = json.loads(saida)
        assert parsed["empresa"] == "REALMAK"
        assert parsed["resumo"]["ativo"] is True


async def test_cerebro_habilitacao_grande_via_http_mcp_mantem_structured_content_e_json_integro(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", GALEED)
    monkeypatch.setenv("GALEED_V2_SERVICE_KEY", "gld_live_v2_servico")

    payload = _payload_habilitacao(
        "SUBLIME",
        {
            "JURIDICO": ("ato_constitutivo", 2),
            "FISCAL": ("cndt", 5),
            "ECONOMICO": ("balanco", 3),
            "TECNICO": ("atestado", 40),
            "CONTRATOS": ("contrato", 90),
            "ATAS": ("ata_rp", 70),
        },
        n_series_core=30,
        n_lacunas_serie=20,
    )

    async with abrir_servidor() as c:
        c.galeed.get(f"{V2}/cerebro/habilitacao").mock(return_value=httpx.Response(200, json=payload))
        r = await call_tool(c, "cerebro_habilitacao", {"empresa": "SUBLIME", "data": "2026-12-08"})

    assert not r.get("isError"), r
    texto = r["content"][0]["text"]
    assert len(texto) <= 100_000
    assert "[Resultado cortado em " not in texto
    assert r.get("structuredContent") == {"result": texto}
    parsed = json.loads(texto)
    assert parsed["empresa"] == "SUBLIME"
    assert len(parsed["grupos"]) == 6
    assert parsed["habilitacao"]["balancos"] == [{"exercicio": 2025, "documento": "doc-balanco-0000"}]
