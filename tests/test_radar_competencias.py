"""Comportamento observável da skill radar-competencias: busca cruzada por CNPJ, região, falsos positivos, regra de prova e relatório."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SKILL = RAIZ / "plugins/realmak/skills/radar-competencias"


def carregar(nome: str):
    sys.path.insert(0, str(SKILL / "scripts"))
    spec = importlib.util.spec_from_file_location(f"radar_competencias_{nome}", SKILL / "scripts" / f"{nome}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


buscar = carregar("buscar_combinacao")
provas = carregar("provas")
montar = carregar("consolidar_relatorio")
pessoais = carregar("dados_pessoais")
montador = carregar("montar_relatorio")  # do realmak-radar: recusa frase longa, jargão, célula sem fonte e CPF
conferir = carregar("conferir_provas")

A, B, C = "11111111000111", "22222222000122", "33333333000133"


def contrato(cnpj, nome, objeto, uf, seq, sub=None):
    return {
        "document_type": "contrato", "numero_controle_pncp": f"99999999000199-2-{seq:06d}/2025", "description": objeto,
        "fornecedor_ni": cnpj, "fornecedor_nome": nome, "uf": uf, "orgao_nome": f"Órgão {uf}", "orgao_cnpj": "99999999000199",
        "data_publicacao_pncp": "2025-06-10T10:00:00", "valor_global": 1000.0, "item_url": f"/contratos/99999999000199/2025/{seq}",
        "fornecedor_subcontratado_ni": sub, "tipo_contrato_nome": "Contrato (termo inicial)", "numero_contrato_empenho": f"{seq}/2025",
    }


BASE = [
    contrato(A, "Alfa", "Prestação de serviços de manutenção preventiva e corretiva de autoclaves", "SP", 1),
    contrato(A, "Alfa", "Prestação de serviços de manutenção de grupo gerador de 500 kVA", "SP", 2),
    contrato(B, "Beta", "Prestação de serviços de manutenção de grupo gerador", "DF", 3),
    contrato(B, "Beta", "Prestação de serviços de manutenção de nobreak de 10 kVA", "DF", 4),
    contrato(C, "Gama", "Prestação de serviços de manutenção de autoclaves", "GO", 5),
    # falsos positivos
    contrato(C, "Gama", "Manutenção de autoclave com gerador de vapor e bomba de vácuo", "GO", 6),
    contrato(C, "Gama", "Aquisição de peças e componentes para manutenção da autoclave", "GO", 7),
]


EDITAIS = [{"numero_controle_pncp": f"99999999000199-1-{n:06d}/2025", "description": "Contratação de manutenção de grupo gerador"} for n in range(8)]


class FalsoPncp(buscar.Pncp):
    """Responde com os contratos de BASE sem rede; falha na 1ª tentativa de uma página para provar a nova tentativa."""

    edital_fora_do_ar = False

    def __init__(self, pasta, falhar_uma_vez=False):
        super().__init__(pasta, cache_dias=0)
        self.falhar_uma_vez = falhar_uma_vez
        self.ja_falhou = set()
        self.perguntas = []

    def buscar(self, params, tentativas=None):
        self.perguntas.append(dict(params))
        if params["tipos_documento"] == "edital":
            if self.edital_fora_do_ar:
                raise RuntimeError("portal fora do ar")
            q = params.get("q", "")
            itens = [i for i in EDITAIS if all(p in buscar.sem_acento(i["description"]) for p in buscar.sem_acento(q).split()[1:])]
            return {"total": len(itens), "items": itens if params["pagina"] == "1" else []}
        chave = (params["q"], params["pagina"])
        if self.falhar_uma_vez and chave not in self.ja_falhou and params["q"].endswith("gerador"):
            self.ja_falhou.add(chave)
            raise RuntimeError("conexão derrubada")
        q = params["q"]
        ufs = set((params.get("ufs") or "").split("|")) - {""}
        itens = [i for i in BASE if (q.isdigit() and i["fornecedor_ni"] == q) or (not q.isdigit() and all(p in buscar.sem_acento(i["description"]) for p in buscar.sem_acento(q).split()[1:]))]
        if ufs:
            itens = [i for i in itens if i["uf"] in ufs]
        tam, pg = int(params["tam_pagina"]), int(params["pagina"])
        return {"total": len(itens), "items": itens[(pg - 1) * tam:pg * tam]}


@pytest.fixture
def rodar(tmp_path, monkeypatch):
    monkeypatch.setattr(buscar.time, "sleep", lambda s: None)

    def _rodar(uf, servicos="autoclave,gerador,nobreak", extra=(), falhar_uma_vez=False):
        monkeypatch.setattr(buscar, "Pncp", lambda pasta, cache_dias=7.0, tentativas=8, trabalhadores=3: FalsoPncp(pasta, falhar_uma_vez))
        saida = tmp_path / f"rodada-{uf.replace(',', '-')}"
        assert buscar.main(["--servicos", servicos, "--uf", uf, "--saida", str(saida), "--exigir", "ordem", *extra]) == 0
        return json.loads((saida / "combinacao.json").read_text(encoding="utf-8"))

    return _rodar


def test_cruza_por_cnpj_e_ordena_pela_cobertura(rodar):
    r = rodar("BR")
    assert r["parametros"]["regiao"]["tipo"] == "nacional"
    assert r["cruzamento"]["por_numero_de_servicos"] == {"1": 1, "2": 2}
    assert r["empresas"][A]["servicos_cobertos"] == ["autoclave", "gerador"]
    assert r["empresas"][B]["servicos_cobertos"] == ["gerador", "nobreak"]
    assert r["escolha"]["matriz"][0] in (A, B) and r["escolha"]["matriz"][-1] == C
    # A e B juntas cobrem a combinação; C sozinha, não
    pares = {tuple(sorted(g["empresas"])) for g in r["escolha"]["completam"]}
    assert tuple(sorted((A, B))) in pares and (A, C) not in pares


def test_regiao_fechada_so_traz_quem_disputa_na_uf(rodar):
    nacional = rodar("BR")
    df = rodar("DF")
    assert set(df["escolha"]["matriz"]) == {B}
    assert A not in df["empresas"] and C not in df["escolha"]["matriz"]
    assert df["parametros"]["regiao"] == {"tipo": "uf", "ufs": ["DF"]}
    assert len(nacional["escolha"]["matriz"]) > len(df["escolha"]["matriz"])


def test_regiao_fechada_aceita_prova_de_outro_estado_e_marca_a_origem(rodar):
    # SP + DF: A (só SP) fica de fora; B disputa no DF e a prova dela de outro estado, se existisse, entraria marcada
    r = rodar("DF,SP")
    assert set(r["escolha"]["matriz"]) == {A, B}
    marcas = {c["uf"]: c["fora_da_regiao"] for e in r["empresas"].values() for s in e["servicos"].values() for c in s["contratos"]}
    assert marcas == {"SP": False, "DF": False}
    so_df = rodar("DF", extra=["--comparar", A])
    assert A in so_df["escolha"]["comparadas"]  # empresa citada entra pela busca por CNPJ mesmo fora da região
    contratos_a = [c for s in so_df["empresas"][A]["servicos"].values() for c in s["contratos"]]
    assert contratos_a and all(c["fora_da_regiao"] for c in contratos_a)


def test_filtra_falsos_positivos(rodar):
    r = rodar("BR")
    d = r["busca"]["descartados"]
    assert d.get("autoclave:compra_de_equipamento_ou_peca") == 1
    # "gerador de vapor" da autoclave não conta como grupo gerador
    assert "gerador" not in {s for s in r["empresas"][C]["servicos"]}
    assert r["empresas"][C]["servicos"]["autoclave"]["n_contratos"] == 2  # a manutenção real e a de "gerador de vapor" (que é de autoclave)


@pytest.mark.parametrize("servico,objeto,esperado", [
    ("gerador", "Manutenção de gerador de vapor da autoclave", None),
    ("gerador", "Usina solar e gerador fotovoltaico: manutenção", None),
    ("gerador", "Prestação de serviços de manutenção de grupo gerador", "servico"),
    ("autoclave", "Aquisição de autoclave com instalação", None),
    ("autoclave", "Concreto autoclavado, manutenção", None),
    ("gases-medicinais", "Manutenção da bomba de vácuo da autoclave", None),
    ("gases-medicinais", "Prestação de serviços de manutenção da rede de gases medicinais e vácuo clínico", "servico"),
    ("ar-condicionado", "Manutenção do ar condicionado automotivo das viaturas", None),
    ("nobreak", "Instalação de nobreak", "instalacao"),
])
def test_classificacao_do_objeto(servico, objeto, esperado):
    cat, regras = buscar.carregar_catalogo()
    natureza, _ = buscar.classificar_objeto(cat[servico], regras, objeto)
    assert natureza == esperado


def test_pagina_que_falha_e_recuperada_na_segunda_passada(rodar):
    r = rodar("BR", servicos="gerador", falhar_uma_vez=True)
    assert r["busca"]["paginas_falhas"] == []
    assert any("recuperada" in a.lower() for a in r["avisos"])
    assert r["empresas"][A]["servicos"]["gerador"]["n_contratos"] == 1


def test_pagina_que_nao_volta_vira_aviso(tmp_path, monkeypatch):
    class Quebrado(FalsoPncp):
        def buscar(self, params, tentativas=None):
            raise RuntimeError("fora do ar")

    monkeypatch.setattr(buscar, "Pncp", lambda pasta, cache_dias=7.0, tentativas=8, trabalhadores=3: Quebrado(pasta))
    monkeypatch.setattr(buscar.time, "sleep", lambda s: None)
    assert buscar.main(["--servicos", "gerador", "--uf", "BR", "--saida", str(tmp_path / "q")]) == 0
    r = json.loads((tmp_path / "q/combinacao.json").read_text(encoding="utf-8"))
    assert r["busca"]["paginas_falhas"] and any("não vieram" in a for a in r["avisos"])


# ---------------------------------------------------------------- queda do portal no meio da paginação
def rodada_paginada(tmp_path, monkeypatch, nome, cai=lambda q, pagina, vez: False, extra=()):
    """Busca inteira com 1 contrato por página (C tem 3 páginas por CNPJ; gerador, 3 por consulta). `cai` derruba pedidos."""
    pedidos: dict = {}

    class Paginado(FalsoPncp):
        def buscar(self, params, tentativas=None):
            if params["tipos_documento"] == "contrato":
                chave = (params["q"], int(params["pagina"]))
                pedidos[chave] = pedidos.get(chave, 0) + 1
                if cai(*chave, pedidos[chave]):
                    raise RuntimeError("conexão derrubada")
            return super().buscar(params, tentativas)

    monkeypatch.setattr(buscar, "TAM", 1)
    monkeypatch.setattr(buscar.time, "sleep", lambda s: None)
    monkeypatch.setattr(buscar, "Pncp", lambda pasta, cache_dias=7.0, tentativas=8, trabalhadores=3: Paginado(pasta))
    saida = tmp_path / nome
    assert buscar.main(["--servicos", "autoclave,gerador,nobreak", "--saida", str(saida), *extra]) == 0
    r = json.loads((saida / "combinacao.json").read_text(encoding="utf-8"))
    r["contratos"] = json.loads((saida / "contratos.json").read_text(encoding="utf-8"))
    return r, pedidos


def resultado(r):
    """O que a busca conclui, sem horário nem contagem de pedidos."""
    return {**{k: r[k] for k in ("contratos", "empresas", "cruzamento", "escolha", "tamanho")},
            "itens_lidos": r["busca"]["itens_lidos"], "paginas_falhas": r["busca"]["paginas_falhas"],
            "avisos": sorted(a for a in r["avisos"] if not a.startswith("Página recuperada"))}


@pytest.mark.parametrize("por_cnpj", [False, True], ids=["consulta", "cnpj"])
def test_pagina_1_recuperada_traz_as_paginas_seguintes(tmp_path, monkeypatch, por_cnpj):
    limpa, _ = rodada_paginada(tmp_path, monkeypatch, "limpa")
    caiu, pedidos = rodada_paginada(tmp_path, monkeypatch, "caiu", lambda q, pg, vez: q.isdigit() == por_cnpj and pg == 1 and vez == 1)
    assert any(q.isdigit() == por_cnpj and pg == 3 for q, pg in pedidos)
    assert any(a.startswith("Página recuperada") for a in caiu["avisos"])
    assert resultado(caiu) == resultado(limpa) and caiu["busca"]["paginas_falhas"] == []


def test_pagina_3_que_nao_volta_vira_aviso_e_o_resto_fica(tmp_path, monkeypatch):
    limpa, _ = rodada_paginada(tmp_path, monkeypatch, "limpa")
    caiu, _ = rodada_paginada(tmp_path, monkeypatch, "caiu", lambda q, pg, vez: pg == 3 or (pg == 1 and vez == 1))
    perdidas = caiu["busca"]["paginas_falhas"]
    assert perdidas and {f["pagina"] for f in perdidas} == {3}
    assert any("não vieram" in a for a in caiu["avisos"])
    assert caiu["busca"]["itens_lidos"] == limpa["busca"]["itens_lidos"] - len(perdidas)  # só a página perdida falta


def test_pagina_1_recuperada_respeita_o_teto_e_avisa_a_amostra(tmp_path, monkeypatch):
    teto = ["--teto-por-consulta", "2"]
    limpa, _ = rodada_paginada(tmp_path, monkeypatch, "limpa", extra=teto)
    caiu, pedidos = rodada_paginada(tmp_path, monkeypatch, "caiu", lambda q, pg, vez: pg == 1 and vez == 1, extra=teto)
    assert max(pg for _, pg in pedidos) == 2
    assert any("(amostra)" in a for a in caiu["avisos"]) and caiu["tamanho"]["amostra"] is True
    assert resultado(caiu) == resultado(limpa)


def test_consulta_avulsa_tambem_entrega_o_que_recuperou(tmp_path, monkeypatch):
    """Compras vizinhas e lotes pedem uma consulta por vez: o que volta na segunda passada tem de vir no retorno."""
    monkeypatch.setattr(buscar, "TAM", 1)
    monkeypatch.setattr(buscar.time, "sleep", lambda s: None)
    api = FalsoPncp(str(tmp_path), falhar_uma_vez=True)
    itens = api.varrer("manutenção gerador", "2020-01-01", "2026-12-31", None, 500, print)
    assert [i["fornecedor_ni"] for i in itens] == [A, B, C] and api.falhas == []


@pytest.mark.parametrize("quedas,modo", [(2, "contado"), (99, None)], ids=["volta na segunda passada", "não volta"])
def test_total_de_editais_tem_segunda_passada_so_no_que_falhou(tmp_path, monkeypatch, quedas, modo):
    esperas, pedidos = [], {}

    class Instavel(FalsoPncp):
        def buscar(self, params, tentativas=None):
            q = params.get("q", "")
            pedidos[q] = pedidos.get(q, 0) + 1
            if q == "manutenção gerador" and pedidos[q] <= quedas:
                raise RuntimeError("Remote end closed connection without response")
            return super().buscar(params, tentativas)

    monkeypatch.setattr(buscar.time, "sleep", esperas.append)
    medida = buscar.tamanho.medir_total(Instavel(str(tmp_path)), ["manutenção gerador", "manutenção nobreak"],
                                        lambda obj: True, set(), "DF", "2025-01-01", "2025-12-31", 2)
    assert esperas == [buscar.tamanho.ESPERA_DA_SEGUNDA_PASSADA]
    assert medida.get("modo") == modo and ("falha" in medida) == (modo is None)
    assert pedidos["manutenção nobreak"] == (2 if modo else 1)  # quem veio não é pedido de novo (total e itens)


# ---------------------------------------------------------------- regra de prova
def test_contrato_com_subcontratacao_nao_vira_provado_nem_contratado():
    assert provas.nivel_do_servico([{"tipo": "contrato", "subcontratado": True}]) == "Indício"
    assert provas.nivel_do_servico([{"tipo": "contrato"}]) == "Contratado"
    assert provas.nivel_do_servico([{"tipo": "atestado"}]) == "Provado"
    assert provas.nivel_do_servico([{"tipo": "atestado", "subcontratado": True}]) == "Indício"


def test_prova_do_responsavel_tecnico_nao_e_da_empresa():
    ev = [{"tipo": "cat", "escopo": "responsavel_tecnico", "porte": {"valor": 500, "unidade": "kVA"}}]
    cel = provas.celula(ev)
    assert cel["nivel"] == "Indício" and cel["rt"] is True and cel["so_rt"] is True  # pista, nunca prova da empresa
    assert provas.celula(ev + [{"tipo": "atestado", "escopo": "empresa"}])["nivel"] == "Provado"


def test_atestado_recusado_entra_com_motivo_como_indicio():
    cel = provas.celula([{"tipo": "atestado", "recusado": {"motivo": "sem registro no conselho"}}])
    assert cel["nivel"] == "Indício" and cel["recusas"] == ["sem registro no conselho"]


def test_maior_porte_vem_da_prova_que_sustenta_o_nivel():
    ev = [
        {"tipo": "resumo_contrato", "porte": {"valor": 900, "unidade": "kVA"}},
        {"tipo": "atestado", "porte": {"valor": 300, "unidade": "kVA", "pagina": 2, "trecho": "300 kVA"}},
        {"tipo": "atestado", "porte": {"valor": 500, "unidade": "kVA", "pagina": 3, "trecho": "500 kVA"}},
    ]
    assert provas.celula(ev)["porte"]["valor"] == 500


# ---------------------------------------------------------------- relatório
def pasta_relatorio(tmp_path, evid=None, concl=None, regiao=None):
    comb = {
        "gerado_em": "2026-12-16T10:00:00",
        "parametros": {"servicos": ["autoclave", "gerador"], "rotulos": {"autoclave": "Autoclave", "gerador": "Grupo gerador"},
                       "regiao": regiao or {"tipo": "nacional", "ufs": []}, "periodo": {"inicio": "2021-12-16", "fim": "2026-12-16"}, "comparar": []},
        "escolha": {"matriz": [A, B], "comparadas": []},
        "empresas": {
            A: {"nome": "Alfa", "ufs": {"SP": 2}, "disputa_na_regiao": True, "servicos": {
                "autoclave": {"contratos": [{"numero": "1/2025", "orgao": "Órgão SP", "uf": "SP", "link": "https://pncp.gov.br/app/contratos/1/2025/1", "porte": None}]}}},
            B: {"nome": "Beta", "ufs": {"DF": 1}, "disputa_na_regiao": True, "servicos": {}},
        },
        "busca": {"paginas_falhas": []}, "avisos": [],
    }
    (tmp_path / "combinacao.json").write_text(json.dumps(comb), encoding="utf-8")
    (tmp_path / "evidencias.json").write_text(json.dumps(evid or {}), encoding="utf-8")
    base = {
        "resposta": ["Uma empresa prova autoclave. Ninguém prova as duas."],
        "fichas": {A: {"o_que_prova": "Autoclave.", "o_que_falta": "Gerador."}},
        "nao_confirmado": [{"item": "Atestado do gerador", "caminho": "Pedir ao órgão"}],
    }
    base.update(concl or {})
    (tmp_path / "conclusao.json").write_text(json.dumps(base), encoding="utf-8")
    return tmp_path


def test_relatorio_valido_gera_html_unico_sem_scripts(tmp_path):
    pasta = pasta_relatorio(tmp_path)
    assert montar.main([str(pasta)]) == 0
    html = (pasta / "radar-competencias.html").read_text(encoding="utf-8")
    assert "<script" not in html and "{{" not in html
    assert "Não achado" in html and "Indício" in html  # contrato achado só no resumo vale Indício
    dados = json.loads((pasta / "dados-relatorio.json").read_text(encoding="utf-8"))
    assert dados["empresas"][0]["servicos"]["Autoclave"] == {"nivel": "indicio", "fontes": ["f1"]}
    assert dados["empresas"][1]["servicos"]["Autoclave"] == {"nivel": "nao"}


def test_relatorio_de_texto_longo_ou_com_jargao_nao_sai(tmp_path):
    pasta = pasta_relatorio(tmp_path, concl={"resposta": ["A empresa apresentou atestado de capacidade técnica."]})
    assert montar.main([str(pasta)]) == 1
    assert not (pasta / "radar-competencias.html").exists()


def test_exemplo_do_rio_monta_sem_erro(tmp_path):
    dados = json.loads((SKILL / "assets/dados-exemplo-rj.json").read_text(encoding="utf-8"))
    assert montador.conferir(dados) == []
    html = montador.montar(dados, (SKILL / "assets/modelo-relatorio.html").read_text(encoding="utf-8"))
    assert "Lasant" in html and "{{" not in html


def test_celula_sem_fonte_e_recusada(tmp_path):
    pasta = pasta_relatorio(tmp_path, evid={A: {"gerador": [{"tipo": "atestado", "escopo": "empresa", "fonte": {"rotulo": "Atestado"}}]}})
    assert montar.main([str(pasta), "--validar"]) == 1


def test_porte_de_documento_sem_pagina_e_recusado(tmp_path):
    ev = {"tipo": "atestado", "escopo": "empresa", "fonte": {"rotulo": "Atestado do órgão", "url": "https://exemplo.gov.br/a.pdf"},
          "porte": {"valor": 500, "unidade": "kVA", "trecho": "500 kVA"}}
    pasta = pasta_relatorio(tmp_path, evid={A: {"gerador": [ev]}})
    dados = montar.consolidar(str(pasta))
    erros, _ = montar.validar(dados)
    assert any("sem página" in e for e in erros)


def test_relatorio_recusa_cpf_resposta_longa_e_ficha_a_mais(tmp_path):
    ev = {"tipo": "atestado", "escopo": "empresa", "fonte": {"rotulo": "Atestado", "url": "https://exemplo.gov.br/a.pdf", "pagina": 1},
          "porte": {"valor": 1, "unidade": "kVA", "pagina": 1, "trecho": "responsável CPF 123.456.789-09"}}
    pasta = pasta_relatorio(tmp_path, evid={A: {"gerador": [ev]}}, concl={"resposta": ["a", "b", "c", "d"]})
    erros, _ = montar.validar(montar.consolidar(str(pasta)))
    assert any("CPF" in e for e in erros) and any("1 a 3 frases" in e for e in erros)


def test_regiao_fechada_recusa_empresa_que_nao_disputa_la(tmp_path):
    pasta = pasta_relatorio(tmp_path, regiao={"tipo": "uf", "ufs": ["DF"]})
    comb = json.loads((pasta / "combinacao.json").read_text(encoding="utf-8"))
    comb["empresas"][A]["disputa_na_regiao"] = False
    (pasta / "combinacao.json").write_text(json.dumps(comb), encoding="utf-8")
    erros, _ = montar.validar(montar.consolidar(str(pasta)))
    assert any("não disputa nas UFs" in e for e in erros)


def test_uso_externo_recusa_fonte_interna(tmp_path):
    ev = {"tipo": "atestado", "escopo": "empresa", "origem": "cerebro", "fonte": {"rotulo": "Acervo", "url": "https://exemplo.gov.br/a.pdf", "pagina": 1}}
    pasta = pasta_relatorio(tmp_path, evid={A: {"gerador": [ev]}}, concl={"uso": "externo"})
    erros, _ = montar.validar(montar.consolidar(str(pasta)))
    assert any("fonte interna" in e for e in erros)


# ---------------------------------------------------------------- versão e skill
def test_skill_registrada_com_frontmatter_e_agente():
    texto = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert texto.startswith("---\nname: radar-competencias\n")
    assert (SKILL / "agents/openai.yaml").exists()
    for parte in ("scripts/buscar_combinacao.py", "scripts/consolidar_relatorio.py", "scripts/montar_relatorio.py", "scripts/modo_mac.mjs", "assets/modelo-relatorio.html", "assets/dados-exemplo-rj.json", "references/instrucoes-de-texto.md", "references/servicos.json"):
        assert (SKILL / parte).exists(), parte
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "`radar-competencias`" in readme


def test_conferencia_acha_o_trecho_na_pagina_indicada_e_so_nela():
    paginas = ["Capa do contrato", "5.5. Grupo Motor  Gerador de 500 kVA, com\nmanutenção mensal", "Assinaturas"]
    assert conferir.confere("5.5. Grupo Motor Gerador de 500 kVA, com manutenção mensal", paginas, 2)
    assert conferir.confere("5.5. Grupo Motor Gerador de 500 kVA", paginas, 3)  # vizinha
    assert not conferir.confere("5.5. Grupo Motor Gerador de 500 kVA", paginas, None)
    assert not conferir.confere("Sistema Ininterrupto de Energia 100 KVA", paginas, 2)  # trecho de outro documento


def test_compras_vizinhas_acha_o_vencedor_de_outro_lote():
    catalogo, regras = buscar.carregar_catalogo()
    compra = "00000000000191-1-000001/2025"

    def item(cnpj, nome, objeto, n):
        return {"numero_controle_pncp": f"x-{n}", "numero_contratacao": compra, "fornecedor_ni": cnpj, "fornecedor_nome": nome, "uf": "RJ",
                "description": objeto, "data_publicacao_pncp": "2025-06-01T00:00:00", "orgao_nome": "Órgão", "item_url": f"/app/contratos/{n}"}

    class Api:
        def varrer(self, q, ini, fim, ufs, teto, aviso):
            assert q == f'"{compra}"'  # frase exata: só os contratos desta compra
            return [item(A, "Alfa", "Manutenção de grupo gerador", 1), item(B, "Beta", "Manutenção de grupo gerador, lote 2", 2),
                    item(C, "Gama", "Lote 3, serviços diversos", 3), dict(item(C, "Gama", "Outra compra", 4), numero_contratacao="outra")]

    aceitos = {}
    buscar.processar_itens([item(A, "Alfa", "Manutenção de grupo gerador", 1)], catalogo, regras, ["gerador"], None, "2020-01-01", "2026-12-31", aceitos, {})
    novos, resumo = buscar.compras_vizinhas(Api(), aceitos, catalogo, regras, ["gerador"], None, "2020-01-01", "2026-12-31", {}, print, {A}, 5, 1)
    assert novos == 1 and aceitos[("x-2", "gerador")]["via_mesma_compra"] is True
    assert [o["cnpj"] for o in resumo[0]["outros_vencedores"]] == [C]  # Gama ganhou outro lote: o subagente lê o contrato completo


# ---------------------------------------------------------------- rodada em uma UF: quem entra e quem não entra
OBJ_GERADOR = "Manutenção preventiva e corretiva de grupo gerador de 500 kVA, com peças"
OBJ_AR = "Manutenção preventiva e corretiva de ar-condicionado e chillers do hospital"
OBJ_AUTO = "Manutenção preventiva e corretiva de autoclaves do hospital"
OBJ_GASES = "Manutenção da rede de gases medicinais e vácuo clínico do hospital"
OBJ_NOBREAK = "Manutenção preventiva de nobreak do hospital"


def contrato_rj(cnpj, nome, objeto, n):
    return {"numero_controle_pncp": f"{cnpj}-{n}", "numero_contratacao": f"compra-{n}", "fornecedor_ni": cnpj, "fornecedor_nome": nome, "uf": "RJ",
            "description": objeto, "data_publicacao_pncp": "2025-06-01T00:00:00", "orgao_nome": "Hospital", "item_url": f"/app/contratos/{n}"}


def rodada_rj():
    cat, regras = buscar.carregar_catalogo()
    chaves = ["autoclave", "gases-medicinais", "ar-condicionado", "nobreak", "gerador"]
    itens, n = [], 0
    fortes = {"30000000000130": ("Alfa", [OBJ_GASES, OBJ_AR, OBJ_NOBREAK, OBJ_GERADOR]), "30000000000231": ("Beta", [OBJ_GASES, OBJ_AR, OBJ_GERADOR]),
              "30000000000332": ("Gama", [OBJ_AR, OBJ_NOBREAK, OBJ_GERADOR]), "30000000000433": ("Delta", [OBJ_AR, OBJ_GERADOR, OBJ_NOBREAK])}
    for cnpj, (nome, objs) in fortes.items():
        for o in objs:
            n += 1
            itens.append(contrato_rj(cnpj, nome, o, n))
    for k in range(8):  # muitas empresas com dois serviços: sem a reserva, o especialista de autoclave ficaria fora dos 10
        for o in (OBJ_AR, OBJ_NOBREAK):
            n += 1
            itens.append(contrato_rj(f"7000000000{k:04d}", f"Dupla {k}", o, n))
    for cnpj, nome, qtd in (("40000000000140", "Especialista A", 11), ("40000000000241", "Especialista B", 5), ("40000000000342", "Especialista C", 1)):
        for _ in range(qtd):
            n += 1
            itens.append(contrato_rj(cnpj, nome, OBJ_AUTO, n))
    # falsos positivos: gestão de frota e gases medicinais descritos como "gerador"
    for objeto in ("Gerenciamento de frota com cartão de combustível, manutenção de veículos, ar-condicionado e gerador",
                   "Serviços de gerenciamento do abastecimento de combustíveis, veículos, ar-condicionado e gerador do posto"):
        n += 1
        itens.append(contrato_rj("50000000000150", "Empresa de frota", objeto, n))
    for objeto in ("Locação e manutenção de centrais geradoras de ar comprimido medicinal e de vácuo clínico",
                   "Locação, instalação e manutenção de equipamentos geradores, acondicionadores e distribuidores de gases medicinais",
                   "Locação e manutenção do sistema gerador de vácuo clínico"):
        n += 1
        itens.append(contrato_rj("60000000000160", "Empresa de gases", objeto, n))
    aceitos, descartes = {}, {}
    buscar.processar_itens(itens, cat, regras, chaves, {"RJ"}, "2020-01-01", "2026-12-31", aceitos, descartes)
    empresas = buscar.cruzar(list(aceitos.values()), chaves, {"RJ"}, [])
    return chaves, empresas, buscar.escolher(empresas, chaves, {"RJ"}, "ordem", []), aceitos


def test_rodada_em_uf_traz_especialista_do_servico_que_falta_e_barra_falso_positivo():
    chaves, empresas, escolha, aceitos = rodada_rj()
    matriz = escolha["matriz"]
    assert {"30000000000130", "30000000000231", "30000000000332"} <= set(matriz)  # as mais completas vêm na frente
    assert escolha["especialistas"] == {"autoclave": ["40000000000140", "40000000000241"]}  # os 2 com mais contratos de autoclave, não o C
    assert "40000000000342" not in matriz and len(matriz) <= 10
    assert "40000000000140" in escolha["leitura_de_documentos"]  # o primeiro especialista é lido
    assert any("40000000000140" in g["empresas"] for g in escolha["completam"])  # agora "quem pode completar" existe
    gerador = {c["cnpj"] for c in aceitos.values() if c["servico"] == "gerador"}
    assert "50000000000150" not in gerador and "60000000000160" not in gerador  # frota e gerador de vácuo ou de ar não são grupo gerador
    assert "50000000000150" not in empresas  # gestão de frota não entra por serviço nenhum
    assert "gerador" not in empresas["60000000000160"]["servicos"]  # a empresa de gases entra só no que faz: gases


def test_contrato_guarda_o_trecho_que_casou_mesmo_com_objeto_longo():
    cat, regras = buscar.carregar_catalogo()
    objeto = "Contratação de empresa " + "para serviços diversos de apoio administrativo, " * 20 + "com manutenção de grupo gerador de 500 kVA no hospital."
    aceitos = {}
    buscar.processar_itens([contrato_rj("30000000000130", "Alfa", objeto, 1)], cat, regras, ["gerador"], None, "2020-01-01", "2026-12-31", aceitos, {})
    c = aceitos[("30000000000130-1", "gerador")]
    assert "gerador" not in c["objeto"].lower()  # o corte de 400 letras deixou o serviço de fora
    assert "grupo gerador de 500 kVA" in c["trecho_que_casou"]


# ---------------------------------------------------------------- relatório: fontes, nomes, porte, ordem
LINK_PREGAO = "https://compras.exemplo.gov.br/acompanhamento?compra=1"


def atestado(rotulo, pagina=1, porte=None, **extra):
    ev = {"tipo": "atestado", "escopo": "empresa", "fonte": {"rotulo": rotulo, "url": LINK_PREGAO, "pagina": pagina}}
    if porte:
        ev["porte"] = porte
    ev.update(extra)
    return ev


def relatorio_de(tmp_path, evid, concl=None):
    pasta = pasta_relatorio(tmp_path, evid=evid, concl=concl)
    assert montar.main([str(pasta)]) == 0
    return json.loads((pasta / "dados-relatorio.json").read_text(encoding="utf-8"))


def test_atestados_no_mesmo_link_nao_viram_uma_fonte_so(tmp_path):
    evid = {A: {"gerador": [atestado("Declaração do Hospital X sobre a Alfa, 2022", pagina=3)]},
            B: {"gerador": [atestado("Declaração do Hospital Y sobre a Beta, 2023", pagina=7)]}}
    r = relatorio_de(tmp_path, evid)
    por_id = {f["id"]: f["texto"] for f in r["fontes"]}
    alfa, beta = (e["servicos"]["Gerador"] for e in r["empresas"])
    assert alfa["fontes"] != beta["fontes"]  # mesmo endereço, rótulos diferentes
    assert sum(1 for f in r["fontes"] if f["url"] == LINK_PREGAO) == 2
    assert "Hospital X sobre a Alfa" in por_id[alfa["fontes"][0]] and "Hospital Y sobre a Beta" in por_id[beta["fontes"][0]]


def test_paginas_do_mesmo_documento_viram_uma_fonte_com_a_lista(tmp_path):
    evid = {A: {"gerador": [atestado("Declaração do Hospital X sobre a Alfa", pagina=3), atestado("Declaração do Hospital X sobre a Alfa", pagina=5)]}}
    r = relatorio_de(tmp_path, evid)
    do_documento = [f for f in r["fontes"] if f["url"] == LINK_PREGAO]
    assert len(do_documento) == 1 and do_documento[0]["texto"].endswith("páginas 3 e 5")


def test_celula_com_fonte_que_nao_e_a_da_prova_e_recusada(tmp_path):
    evid = {A: {"gerador": [atestado("Declaração sobre a Alfa")]}, B: {"gerador": [atestado("Declaração sobre a Beta")]}}
    pasta = pasta_relatorio(tmp_path, evid=evid)
    dados = montar.consolidar(str(pasta))
    relatorio, origem = montar.para_formato_radar(dados)
    assert montar.conferir_fontes(dados, relatorio, origem) == []
    alfa, beta = relatorio["empresas"][0]["servicos"]["Gerador"], relatorio["empresas"][1]["servicos"]["Gerador"]
    alfa["fontes"] = list(beta["fontes"])  # a fonte da Beta na célula da Alfa: foi o erro do endereço repetido
    assert any("não é a da prova" in e for e in montar.conferir_fontes(dados, relatorio, origem))


def test_nome_curto_sigla_porte_e_data_em_portugues():
    assert montar.nome_da_empresa("LASANT CONSTRUCOES LTDA") == "Lasant Construcoes"
    assert montar.nome_da_empresa("seminter servicos de manutencao e comercio ltda - me") == "Seminter Servicos de Manutencao e Comercio"
    assert montar.nome_da_empresa("S.T.T.R. INDUSTRIA E COMERCIO S.A.") == "S.T.T.R. Industria e Comercio"
    assert montar.nome_da_empresa("IRMAOS HADDAD CONSTRUTORA LTDA", "Irmãos Haddad") == "Irmãos Haddad"
    assert montar.numero_br(1350) == "1.350" and montar.numero_br(1.5) == "1,5" and montar.numero_br(235) == "235"
    assert montar.nome_do_orgao("SUBPREFEITURA CIDADE ADEMAR") == "Subprefeitura Cidade Ademar"


def test_relatorio_usa_nomes_curtos_porte_e_estado_por_extenso(tmp_path):
    evid = {A: {"gerador": [atestado("Declaração sobre a Alfa", porte={"valor": 1350, "unidade": "kVA", "pagina": 1, "trecho": "1.350 kVA"},
                                     porte_texto="3 geradores de 450 kVA")],
                "autoclave": [atestado("Declaração sobre a Alfa", porte={"valor": 1350, "unidade": "kVA", "pagina": 1, "trecho": "1.350 kVA"})]}}
    r = relatorio_de(tmp_path, evid, concl={"nome_curto": {A: "Alfa Serviços"}})
    alfa = r["empresas"][0]
    assert alfa["nome"] == "Alfa Serviços" and r["servicos"] == ["Autoclave", "Gerador"]  # rótulo curto do catálogo
    assert alfa["servicos"]["Gerador"]["porte"] == "3 geradores de 450 kVA"  # porte_texto vence o número
    assert alfa["servicos"]["Autoclave"]["porte"] == "1.350 kVA"  # milhar com ponto
    assert "Rio de Janeiro" not in r["linha_data"] and "todo o brasil" in r["linha_data"].lower()


def test_estado_por_extenso_e_contrato_em_outra_uf_sem_porte(tmp_path):
    pasta = pasta_relatorio(tmp_path, regiao={"tipo": "uf", "ufs": ["RJ"]})
    comb = json.loads((pasta / "combinacao.json").read_text(encoding="utf-8"))
    comb["empresas"][A]["servicos"]["autoclave"]["contratos"][0]["fora_da_regiao"] = True
    (pasta / "combinacao.json").write_text(json.dumps(comb), encoding="utf-8")
    assert montar.main([str(pasta)]) == 0
    r = json.loads((pasta / "dados-relatorio.json").read_text(encoding="utf-8"))
    assert r["linha_data"].startswith("Rio de Janeiro.")
    assert r["empresas"][0]["servicos"]["Autoclave"]["porte"] == "contrato em SP"
    assert r["fontes"][0]["texto"] == "Contrato com Órgão SP (SP), só o resumo"  # sem PNCP e sem número


def test_tabela_ordena_por_prova_e_deixa_especialista_no_fim(tmp_path):
    evid = {B: {"gerador": [atestado("Declaração sobre a Beta"), ], "autoclave": [atestado("Declaração da autoclave sobre a Beta")]}}
    pasta = pasta_relatorio(tmp_path, evid=evid)
    comb = json.loads((pasta / "combinacao.json").read_text(encoding="utf-8"))
    comb["escolha"]["matriz"] = [A, B]
    comb["escolha"]["especialistas"] = {"autoclave": [B]}  # Beta é a especialista: vai para o fim mesmo provando mais
    (pasta / "combinacao.json").write_text(json.dumps(comb), encoding="utf-8")
    dados = montar.consolidar(str(pasta))
    assert [e["cnpj"] for e in dados["empresas"]] == [A, B]
    comb["escolha"]["especialistas"] = {}
    (pasta / "combinacao.json").write_text(json.dumps(comb), encoding="utf-8")
    assert [e["cnpj"] for e in montar.consolidar(str(pasta))["empresas"]] == [B, A]  # quem prova mais vem antes


@pytest.mark.parametrize("objeto,entra", [
    ("Substituição da rede de distribuição de gás do setor de aprovisionamento, manutenção", False),
    ("Manutenção da rede de distribuição de gás do hospital universitário", True),
    ("Manutenção da rede de gases medicinais, vácuo clínico e ar comprimido medicinal", True),
])
def test_gas_de_cozinha_ou_quartel_nao_e_rede_de_gases_medicinais(objeto, entra):
    cat, regras = buscar.carregar_catalogo()
    assert (buscar.classificar_objeto(cat["gases-medicinais"], regras, objeto)[0] is not None) is entra


# ---------------------------------------------------------------- CPF e porte livre
CPF_FICTICIO = "52998224725"  # CPF fictício com dígito verificador válido


def test_cpf_so_com_digito_verificador_e_fora_de_cnpj_e_de_endereco():
    assert pessoais.cpf_valido(CPF_FICTICIO) and not pessoais.cpf_valido("12345678901") and not pessoais.cpf_valido("11111111111")
    assert pessoais.achar_cpf(f"Titular {CPF_FICTICIO}") == [CPF_FICTICIO]
    assert pessoais.achar_cpf("Titular 529.982.247-25") == ["529.982.247-25"]
    assert pessoais.achar_cpf("CNPJ 12345678000195 e 12.345.678/0001-95 e protocolo 12345678901") == []  # CNPJ e número comum não são CPF
    assert pessoais.achar_cpf(f"https://exemplo.gov.br/arquivo/{CPF_FICTICIO}/1") == []  # dentro de endereço
    assert pessoais.limpar_nome(f"MARIA DA SILVA {CPF_FICTICIO}") == "MARIA DA SILVA"


def test_busca_tira_o_cpf_do_nome_do_mei_e_ignora_pessoa_fisica():
    cat, regras = buscar.carregar_catalogo()
    mei = contrato_rj("30000000000130", f"MARIA DA SILVA {CPF_FICTICIO}", OBJ_GERADOR, 1)
    pf = contrato_rj(CPF_FICTICIO, "JOSE DE SOUSA", OBJ_GERADOR, 2)  # pessoa física: o identificador é o CPF
    aceitos, descartes = {}, {}
    buscar.processar_itens([mei, pf], cat, regras, ["gerador"], None, "2020-01-01", "2026-12-31", aceitos, descartes)
    assert [c["nome"] for c in aceitos.values()] == ["MARIA DA SILVA"]
    assert descartes["fornecedor_pessoa_fisica"] == {pf["numero_controle_pncp"]}
    assert CPF_FICTICIO not in json.dumps(list(aceitos.values()))


def test_relatorio_recusa_cpf_de_11_digitos_em_qualquer_texto_visivel(tmp_path):
    ficha = {A: {"o_que_prova": f"Titular {CPF_FICTICIO} provou o gerador.", "o_que_falta": "Falta autoclave."}}
    pasta = pasta_relatorio(tmp_path, concl={"fichas": ficha})
    assert montar.main([str(pasta)]) == 1
    assert not (pasta / "radar-competencias.html").exists()
    # o mesmo número dentro de um endereço, no CNPJ e em número comum não é CPF
    ev = {"tipo": "atestado", "escopo": "empresa", "fonte": {"rotulo": "Declaração do hospital", "url": f"https://exemplo.gov.br/doc/{CPF_FICTICIO}", "pagina": 1}}
    (tmp_path / "ok").mkdir()
    assert montar.main([str(pasta_relatorio(tmp_path / "ok", evid={A: {"gerador": [ev]}}))]) == 0


def test_cpf_no_rotulo_da_fonte_e_no_nome_da_empresa_tambem_e_recusado(tmp_path):
    ev = {"tipo": "atestado", "escopo": "empresa", "fonte": {"rotulo": f"Declaração para {CPF_FICTICIO}", "url": "https://exemplo.gov.br/a.pdf", "pagina": 1}}
    pasta = pasta_relatorio(tmp_path, evid={A: {"gerador": [ev]}})
    assert montar.main([str(pasta)]) == 1  # o rótulo vira texto visível da fonte
    (tmp_path / "b").mkdir()
    assert montar.main([str(pasta_relatorio(tmp_path / "b", concl={"nome_curto": {A: f"Alfa {CPF_FICTICIO}"}}))]) == 1


def test_porte_texto_vale_sozinho_sem_porte_numerico(tmp_path):
    ev = atestado("Declaração sobre a Alfa", porte_texto="oxigênio, ar e vácuo")
    r = relatorio_de(tmp_path, {A: {"gerador": [ev]}})
    assert r["empresas"][0]["servicos"]["Gerador"]["porte"] == "oxigênio, ar e vácuo"


# ---------------------------------------------------------------- compra dividida em lotes
def itens_da_compra(compra, objeto, *donos):
    return [{"numero_controle_pncp": f"{compra}-{cnpj}", "numero_contratacao": compra, "fornecedor_ni": cnpj, "fornecedor_nome": f"Empresa {i}",
             "uf": "MG", "description": objeto, "data_publicacao_pncp": "2025-06-01T00:00:00", "item_url": f"/app/contratos/{compra}/{cnpj}"}
            for i, cnpj in enumerate(donos)]


def marcar(itens, chave, confirmados=frozenset()):
    cat, regras = buscar.carregar_catalogo()

    class Api:
        def varrer(self, q, ini, fim, ufs, teto, aviso):
            return [i for i in itens if i["numero_contratacao"] == q.strip('"')]

    aceitos = {}
    buscar.processar_itens(itens[:1], cat, regras, [chave], None, "2020-01-01", "2026-12-31", aceitos, {})  # a busca só achou o primeiro
    lotes = buscar.marcar_lotes(Api(), aceitos, cat, [chave], None, "2020-01-01", "2026-12-31", "ordem", [], print, 1, confirmados)
    return aceitos, lotes


@pytest.mark.parametrize("chave,objeto", [
    ("ar-condicionado", "Manutenção preventiva e corretiva de equipamentos de saúde incluindo equipamentos médicos, odontológicos e sistemas de ar condicionado"),
    ("gerador", "Manutenção e calibração de equipamentos Médico-Hospitalares, Odontológicos, Máquinas da Lavanderia, Gerador do Hospital e Câmaras de Conservação de Vacinas"),
    ("ar-condicionado", "Instalação e manutenção em equipamentos odontológicos, hospitalares e sistemas de climatização"),
])
def test_resumo_copiado_entre_lotes_nao_conta_o_servico(chave, objeto):
    aceitos, lotes = marcar(itens_da_compra("compra-1", objeto, A, B), chave)
    assert aceitos == {} and [c["cnpj"] for c in lotes.values()] == [A]
    assert lotes[(f"compra-1-{A}", chave)]["lote_a_confirmar"] is True
    lido, sem_lote = marcar(itens_da_compra("compra-1", objeto, A, B), chave, {f"compra-1-{A}"})  # contrato e ata lidos
    assert sem_lote == {} and len(lido) == 1


@pytest.mark.parametrize("chave,objeto,donos", [
    ("ar-condicionado", "Manutenção predial das instalações elétricas, de gases e de ar condicionado das unidades de saúde", (A, B)),  # lote por unidade
    ("gerador", "Manutenção preventiva e corretiva de grupos geradores", (A, B)),  # um serviço só: todo lote é dele
    ("gerador", "Manutenção de grupo gerador e de equipamentos médicos e odontológicos", (A,)),  # um vencedor só
])
def test_quando_o_resumo_vale_o_servico_continua_contando(chave, objeto, donos):
    aceitos, lotes = marcar(itens_da_compra("compra-1", objeto, *donos), chave)
    assert lotes == {} and len(aceitos) == 1


def test_relatorio_avisa_o_lote_que_falta_saber(tmp_path):
    pasta = pasta_relatorio(tmp_path)
    comb = json.loads((pasta / "combinacao.json").read_text(encoding="utf-8"))
    comb["lotes_a_confirmar"] = [{"cnpj": A, "servico": "gerador", "id": "x"}]
    (pasta / "combinacao.json").write_text(json.dumps(comb), encoding="utf-8")
    assert montar.main([str(pasta)]) == 0
    r = json.loads((pasta / "dados-relatorio.json").read_text(encoding="utf-8"))
    assert any(f.startswith("Não sabemos o lote de Alfa (gerador)") for f in r["faltou"])


# ---------------------------------------------------------------- ordem da tabela da busca e troca à mão
def empresa(cnpj, servicos, valor):
    contratos = [{"cnpj": cnpj, "nome": cnpj, "servico": s, "uf": "SP", "valor": valor / len(servicos), "publicacao": "2025-01-01"} for s in servicos]
    return contratos


def test_no_empate_quem_tem_o_servico_raro_vem_antes_do_maior_valor():
    chaves = ["autoclave", "gases-medicinais", "ar-condicionado", "nobreak", "gerador"]
    comuns = [c for k in range(12) for c in empresa(f"7000000000{k:04d}", ["ar-condicionado", "nobreak", "gerador"], 1_000_000)]
    raras = empresa(A, ["autoclave", "gases-medicinais", "gerador"], 1000) + empresa(B, ["gases-medicinais", "ar-condicionado", "gerador"], 2000)
    empresas = buscar.cruzar(comuns + raras + empresa(C, ["gases-medicinais"], 1) + empresa("44444444000144", ["autoclave"], 1), chaves, None, [])
    matriz = buscar.escolher(empresas, chaves, None, "ordem", [])["matriz"]
    assert matriz[:2] == [A, B]  # as duas entram, à frente de doze com mais valor e serviços comuns
    assert len(matriz) == 10
    assert buscar.raridade(empresas, chaves)[:2] == ["autoclave", "gases-medicinais"]


def test_especialista_continua_quando_so_uma_empresa_menos_completa_tem_o_servico_raro():
    chaves = ["autoclave", "gases-medicinais", "gerador"]
    contratos = empresa(A, ["gases-medicinais", "gerador"], 100) + empresa(B, ["autoclave"], 50) + empresa(C, ["autoclave"], 10)
    empresas = buscar.cruzar(contratos, chaves, None, [])
    empresas["55555555000155"] = dict(empresas[B], cnpj="55555555000155", servicos={"autoclave": empresas[B]["servicos"]["autoclave"]})
    assert buscar.escolher(empresas, chaves, None, "ordem", [])["especialistas"]["autoclave"]


def test_tabela_pode_ser_trocada_na_conclusao_com_motivo(tmp_path):
    pasta = pasta_relatorio(tmp_path, concl={"matriz": [B, A], "matriz_motivo": "Beta tem o serviço raro", "fichas": {}})
    assert montar.consolidar(str(pasta))["matriz_motivo"] == "Beta tem o serviço raro"
    so_b = pasta_relatorio(tmp_path, concl={"matriz": [B], "matriz_motivo": "só a Beta", "fichas": {}})
    assert [e["cnpj"] for e in montar.consolidar(str(so_b))["empresas"]] == [B]
    for ruim in ({"matriz": [B]}, {"matriz": [C], "matriz_motivo": "fora da busca"}):
        with pytest.raises(SystemExit):
            montar.consolidar(str(pasta_relatorio(tmp_path, concl=ruim)))


def test_gerador_de_cortina_de_ar_nao_e_grupo_gerador():
    cat, regras = buscar.carregar_catalogo()
    objeto = "Manutenção preventiva em condicionadores de ar, geradores de cortina de ar, moto-ventiladores e acessórios"
    assert buscar.classificar_objeto(cat["gerador"], regras, objeto)[0] is None
    assert buscar.classificar_objeto(cat["ar-condicionado"], regras, objeto)[0] == "servico"


@pytest.mark.parametrize("nome", [
    "FULANA DE TAL (CPF: 529.982.247-25)",
    "FULANA DE TAL (CPF 529.982.247-25)",
    "FULANA DE TAL ( CPF/MF nº 529.982.247-25 )",
    "FULANA DE TAL - CPF: 529.982.247-25",
    "FULANA DE TAL 529.982.247-25",
    "FULANA DE TAL 529982247-25",
    f"FULANA DE TAL (CPF: {CPF_FICTICIO})",
])
def test_nome_sai_sem_cpf_formatado(nome):
    assert pessoais.limpar_nome(nome) == "FULANA DE TAL"


def test_limpeza_de_texto_nao_mexe_em_cnpj_nem_em_texto_sem_cpf():
    for texto in ("Contrato 12.345.678/0001-95 - lote 2 (dois) -", "Processo 23000.012345/2024-11", "12.345.678 FULANA DE TAL", "Sala ( )"):
        assert pessoais.limpar_texto(texto) == texto
    assert pessoais.limpar_texto("Manutenção (fiscal Fulano, CPF: 529.982.247-25) de autoclave") == "Manutenção (fiscal Fulano) de autoclave"


def test_contrato_nao_guarda_cpf_formatado_no_nome_no_objeto_nem_no_trecho():
    catalogo, _ = buscar.carregar_catalogo()
    item = {"numero_controle_pncp": "x", "fornecedor_ni": "12345678000195", "fornecedor_nome": "12.345.678 FULANA DE TAL (CPF: 529.982.247-25)",
            # o CPF cai em cima do corte de 400 letras do objeto: cortar antes de limpar deixaria a metade dele
            "description": "Manutenção de autoclave, fiscal CPF 529.982.247-25. " + "x" * 335 + " CPF: 529.982.247-25 fim"}
    c = buscar.montar_contrato(item, "autoclave", "servico", catalogo["autoclave"])
    assert c["nome"] == "12.345.678 FULANA DE TAL"
    assert not pessoais.varrer_cpf(c) and "529" not in json.dumps(c)


@pytest.mark.parametrize("escrita", [
    "FULANO 52998224725-MEI",
    "FULANO 52998224725-ME",
    "FULANO 52998224725/MEI",
    "FULANO-52998224725",
    "FULANO 529 982 247 25",
    "FULANO 529.982.247/25",
])
def test_cpf_colado_no_sufixo_ou_com_espaco_e_limpo_e_recusado(escrita):
    assert pessoais.achar_cpf(escrita)
    for limpo in (pessoais.limpar_nome(escrita), pessoais.limpar_texto(escrita)):
        assert limpo.startswith("FULANO") and not pessoais.achar_cpf(limpo) and not any(ch.isdigit() for ch in limpo)


def test_nome_perde_11_digitos_mesmo_sem_digito_verificador():
    assert pessoais.limpar_nome("FULANA D. DA R. 12345678901") == "FULANA D. DA R."
    assert pessoais.limpar_nome("12.345.678 FULANO 52998224725-MEI") == "12.345.678 FULANO MEI"
    assert pessoais.limpar_texto("Processo 12345678901") == "Processo 12345678901"  # em texto livre vale o dígito verificador


@pytest.mark.parametrize("texto", [
    "CNPJ 12.345.678/0001-95", "CNPJ 12345678000195", "12.345.678 FULANO LTDA",
    "Processo 23000.012345/2024-11", "Processo 23000012345202411", "Contrato 00012345678/2024", "Contrato 52998224725/2024",
    "Contrato 2024/52998224725", "Valor de R$ 52.998.224.725,00", "https://exemplo.gov.br/arquivos/52998224725",
])
def test_cnpj_processo_contrato_e_endereco_nao_sao_cpf(texto):
    assert not pessoais.achar_cpf(texto)
    assert pessoais.limpar_texto(texto) == texto


def test_montador_recusa_cpf_colado_no_sufixo(tmp_path):
    dados = json.loads((SKILL / "assets" / "dados-exemplo-rj.json").read_text(encoding="utf-8"))
    dados["empresas"][0]["nome"] = f"FULANO {CPF_FICTICIO}-MEI"
    assert any("CPF" in e for e in montador.conferir(dados))


# ---------------------------------------------------------------- tamanho da pesquisa
tamanho = carregar("tamanho")
MEDIDAS = {"contratos_lidos": 6597, "contratos_dos_servicos": 1320, "contratos_na_regiao": 990, "empresas": 442,
           "licitacoes_de_origem": 681, "total_editais": {"modo": "contado", "total": 1847, "base": 1847, "com_contrato": 564,
                                                          "todos_os_assuntos": 202000}}


def linhas(medidas, onde=("Rio de Janeiro",)):
    b = tamanho.bloco(medidas, list(onde) if onde else None, ("2021-12-15", "2026-12-15"), "cerca de 12 min", (18, 4))
    return dict(b["linhas"])


def test_porcentagem_so_sai_quando_o_total_foi_medido():
    assert "564 deles, perto de 31%" in linhas(MEDIDAS)["Parte do total"]  # só as licitações que estão no total contado
    for total in ({"falha": "portal fora do ar"}, {}):
        assert "%" not in " ".join(linhas({**MEDIDAS, "total_editais": total}).values())
    estimado = {"modo": "estimado", "total": 41873, "base": 2000, "com_contrato": 290, "periodos": 20, "dias": 4}
    saiu = linhas({**MEDIDAS, "total_editais": estimado}, onde=None)
    assert "cerca de 42 mil" in saiu["Parte do total"] and "perto de 15%" in saiu["Parte do total"]
    assert "estimado" in saiu["Como contamos"]


def test_busca_mede_o_total_e_o_relatorio_sai_sem_porcentagem_se_a_medida_falhar(rodar, monkeypatch):
    medidas = rodar("SP")["tamanho"]
    assert medidas["total_editais"] == {"modo": "contado", "total": 8, "base": 8, "com_contrato": 0, "todos_os_assuntos": 8}
    assert medidas["licitacoes_de_origem"] == 0 and medidas["contratos_lidos"] >= medidas["contratos_dos_servicos"] > 0
    monkeypatch.setattr(FalsoPncp, "edital_fora_do_ar", True)
    assert "falha" in rodar("DF")["tamanho"]["total_editais"]


def test_tempo_vem_dos_horarios_gravados_na_pasta(tmp_path):
    hora = lambda h, m: dt.datetime(2026, 1, 5, h, m, tzinfo=dt.UTC)  # noqa: E731
    pasta = str(tmp_path)
    tamanho.marcar_inicio(pasta, hora(9, 0))
    tamanho.marcar_inicio(pasta, hora(9, 40))  # busca repetida na mesma rodada não zera o relógio
    assert tamanho.duracao(tamanho.marcar_fim(pasta, hora(10, 14))) == "cerca de 1h15"
    assert tamanho.duracao(tamanho.marcar_fim(pasta, hora(9, 0) + dt.timedelta(days=3))) == "cerca de 1h15"
    assert tamanho.duracao({}) is None


def test_bloco_e_a_ultima_secao_e_passa_no_montador(tmp_path):
    dados = json.loads((SKILL / "assets/dados-exemplo-rj.json").read_text(encoding="utf-8"))
    dados["tamanho"] = tamanho.bloco(MEDIDAS, ["Rio de Janeiro"], ("2021-12-15", "2026-12-15"), "cerca de 12 min", (18, 4))
    assert montador.conferir(dados) == []
    html = montador.montar(dados, (SKILL / "assets/modelo-relatorio.html").read_text(encoding="utf-8"))
    assert html.index("<h2>Fontes</h2>") < html.index("<h2>Tamanho da pesquisa</h2>") and html.count("<h2>") == html[:html.index("Tamanho da pesquisa")].count("<h2>")


# ---------------------------------------------------------------- quem pode completar e resumo da linha
def dados_de_combinacao(niveis: dict[str, str], piso="Contratado"):
    """Matriz de teste: uma letra por serviço (P provado, C contratado, I indício, - não achado) e os grupos calculados."""
    nomes = {"P": "Provado", "C": "Contratado", "I": "Indício", "-": "Não achado"}
    servicos = [{"chave": f"s{i}", "rotulo": f"Serviço {i}"} for i in range(1, len(next(iter(niveis.values()))) + 1)]
    empresas = [{"cnpj": c, "nome": c, "celulas": {s["chave"]: {"nivel": nomes[x]} for s, x in zip(servicos, v, strict=True)}} for c, v in niveis.items()]
    grupos = provas.completam({e["cnpj"]: {k: v["nivel"] for k, v in e["celulas"].items()} for e in empresas},
                              [s["chave"] for s in servicos], minimo=piso)
    return {"servicos": servicos, "empresas": empresas, "completam": [{"empresas": g["empresas"], "piso": piso} for g in grupos]}


def test_desenho_junta_quem_cumpre_o_mesmo_papel_para_qualquer_quantidade_de_servicos():
    c = montar.desenho_da_combinacao(dados_de_combinacao({"Alfa": "PP--", "Beta": "PC--", "Gama": "--C-", "Delta": "---C", "Solta": "I---"}))
    assert [p["empresas"] for p in c["parcelas"]] == [["Alfa", "Beta"], ["Gama"], ["Delta"]]
    assert [p["servicos"] for p in c["parcelas"]] == [["Serviço 1", "Serviço 2"], ["Serviço 3"], ["Serviço 4"]]
    html = montador.desenho(c)
    assert "Alfa ou Beta" in html and "Juntas, cobrem os quatro" in html and "Solta" not in html
    pistas = montar.desenho_da_combinacao(dados_de_combinacao({"Alfa": "I-", "Beta": "-I"}, piso="Indício"))
    assert "cobririam" in montador.desenho(pistas)


def test_sem_combinacao_nao_ha_desenho_nem_secao():
    assert montar.desenho_da_combinacao(dados_de_combinacao({"Alfa": "P-", "Beta": "C-"})) is None
    dados = json.loads((SKILL / "assets/dados-exemplo-rj.json").read_text(encoding="utf-8"))
    for chave in ("completar", "combinacao"):
        dados.pop(chave, None)
    html = montador.montar(dados, (SKILL / "assets/modelo-relatorio.html").read_text(encoding="utf-8"))
    assert "Quem pode completar" not in html and 'class="soma"' not in html


def test_resumo_sob_o_nome_e_contado_da_linha_e_o_nome_leva_a_ficha():
    dados = json.loads((SKILL / "assets/dados-exemplo-rj.json").read_text(encoding="utf-8"))
    dados["empresas"][0]["servicos"]["Gerador"] = {"nivel": "nao"}
    html = montador.montar(dados, (SKILL / "assets/modelo-relatorio.html").read_text(encoding="utf-8"))
    linha = html[html.index("<tbody>"):html.index("</tr>", html.index("<tbody>"))]
    assert "3 provados" in linha
    ancora = linha.split('href="#', 1)[1].split('"', 1)[0]
    assert f'id="{ancora}"' in html


def test_palavras_tecnicas_so_do_recorte_pesquisado():
    assert [t for t, _ in montar.glossario(["autoclave"])] == ["Autoclave"]
    assert [t for t, _ in montar.glossario(["nobreak", "gerador"])] == ["Nobreak", "Gerador", "kVA"]


def test_sem_porcentagem_nao_ha_barra():
    bloco = lambda total: tamanho.bloco({**MEDIDAS, "total_editais": total}, None, ("2021-12-15", "2026-12-15"), None, (0, 0))  # noqa: E731
    assert bloco(MEDIDAS["total_editais"])["parte"] == {"pct": 31, "estimada": False}
    sem = bloco({"falha": "portal fora do ar"})
    assert sem["parte"] is None and "barra" not in montador.tamanho_da_pesquisa(sem)
