"""Testes das diretrizes da direção (ar-condicionado e gerador; registro de preços) no analisador-edital."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ANALISADOR = RAIZ / "agentes/analisador-edital"
DIRETRIZES = ANALISADOR / "referencias/DIRETRIZES-DIRECAO.md"
GERAR_ANALISE = RAIZ / "plugins/realmak/skills/analisar-edital-manutencao/scripts/gerar_analise.py"
EXEMPLO_MANUT = RAIZ / "plugins/realmak/skills/analisar-edital-manutencao/assets/exemplo-dados.json"

TEXTO_APROVADO = """# Visão estratégica

Fonte: conversa de Ennio com o dono e o engenheiro responsável da Realmak. Texto aprovado por Ennio em 09/12/2026 (seções 1 a 6) e em 10/12/2026 (seções 7 e 8).

Seções 1 a 6: objeto com ar-condicionado, climatização ou gerador. Seções 7 e 8: toda licitação. No card e nos relatórios o bloco se chama "Visão estratégica".

Desde 15/12/2026 os números (preços de referência e produtividade) e as frases de interesse (tipos de serviço e registro de preços) moram no painel do CRM: números em "Parâmetros do grupo" (`parametros.precos_referencia`, `parametros.produtividade` e `parametros.parametros_negocio` de `fontes/instrucoes_ia.json`; reserva em `assets/parametros-grupo.json` da skill `precificar-proposta-exequibilidade`) e frases em "Instruções para IA", etapa Análise. Aqui ficam o procedimento e as perguntas fixas.

## 1. Pontos de atenção no edital
- Analisar os locais de execução (alta prioridade). Quando a operação for distribuída por várias cidades, considerar a distância de cada local até a capital.
- Compressor de ar-condicionado tem valor considerável: atenção se a troca de peça ficar a cargo da empresa.
- Verificar a garantia, que pode exigir seguro.
- Verificar se a preventiva inclui peças.

## 2. Equipe de ar-condicionado
- Dimensione pelos parâmetros da direção (`parametros.parametros_negocio`, chaves `preventiva.*`, `corretiva.*` e `equipe.*`): minutos e aparelhos por dia por pessoa de cada tipo de visita, taxa de falha e horas por corretiva. A conta é do `calculo.py` da skill `analisar-edital-manutencao`, a partir de `aparelhos` no arquivo de dados. Aparelhos por dia dos ajudantes na lavagem e dias de trabalho no mês continuam em `parametros.produtividade`.
- Corretiva: 1 ajudante e 1 técnico.
- Onde as táticas da Luciene se contradizem com essa produtividade, vale a da direção.

## 3. Unidades de medida
- A capacidade do ar-condicionado aparece em três unidades: TR (tonelada de refrigeração), BTU e HP (horse power).
- Não há regra de qual usar. Em VRF, geralmente aparecem as três.
- São equivalentes: é só converter pela tabela. 1 TR = 12.000 BTU/h. Em VRF, 1 HP equivale a cerca de 9.500 BTU/h (0,8 TR).

## 4. Preços de referência
- Os valores vêm de `parametros.precos_referencia`: preventiva de ar-condicionado, split ou VRF, PMOC, gerador (preventiva mensal) e hora de corretiva do gerador (faixa de `valor` a `valor_max`). São referência, não regra de corte.

## 5. Gerador
- Levantar quais são os insumos.
- Bateria é item crítico.
- Fornecimento de combustível: atenção, pode pesar no custo. O mesmo vale para o gás de um chiller.

## 6. Tipos de serviço
- O interesse por equipamento sigiloso, chiller e instalação ou desinstalação de ar-condicionado está nas instruções de Análise do painel.

## 7. Registro de preços
- O interesse por registro de preços com adesão à ata por outros órgãos está nas instruções de Análise do painel. A resposta sobre o registro de preços vem da seção 8.

## 8. Perguntas da Visão estratégica
O item `edital` responde em `analise/edital.json.visao_estrategica`, na ordem e com o texto fixo abaixo, sem abreviar. A IA só responde: um destaque que é a resposta completa e curta ("Brasília/DF.") e um complemento de uma linha, com cerca de 12 palavras, sem tarefa, sem sigla e sem número de cláusula no texto (a cláusula vai em `fonte`). Formato e regras: `referencias/card/CONTRATO.md`, seção "Visão estratégica e texto objetivo".

| id | Pergunta | Quando entra |
|---|---|---|
| registro_precos | É registro de preços? | sempre; diz se permite adesão de outros órgãos e o limite |
| local_execucao | Onde o serviço é executado? | sempre; cidade/UF e quantos locais; fora da capital, a distância |
| especialidades | Quais profissionais o edital exige? | serviço com equipe técnica; engenheiro ou técnico, especialidade (mecânica, elétrica, industrial), quantos, conselho, quando cobra, se participa do serviço, quem temos e o que falta |
| preventiva_pecas | A preventiva inclui peças? | ar-condicionado, VRF, chiller ou gerador; "inclui", "não inclui" ou "o edital não diz", por equipamento se mudar |
| pecas_caras | Quem paga as peças de alto custo? | ar-condicionado, VRF, chiller ou gerador |
| preco_<servico> | Quanto o edital paga por <serviço>? | quando a seção 4 tem preço de referência para o serviço |
| garantia_seguro | A garantia exige seguro? | ar-condicionado, VRF, chiller ou gerador; exibida só quando o seguro for obrigatório |
| combustivel_gerador | Quem paga o combustível do gerador? | gerador; insumos do gerador e gás do chiller na mesma lógica |
| chiller | Tem chiller no contrato? | quando houver |
| equipamento_sigiloso | Tem equipamento sigiloso? | quando houver |
| instalacao_desinstalacao | Tem instalação ou desinstalação? | quando houver |

- Situação de cada pergunta aplicável: sem alerta, atenção, não verificado ou não se aplica (não exibe).
- Em `pecas_caras`, "peças de alto custo" inclui exemplos como compressor, bateria, placa eletrônica, motor e similares.
- Comparação de preço só entre o mesmo serviço e a mesma unidade, sempre com o valor do edital e o de referência, cada um com a unidade. O de referência vem sempre rotulado "Referência desejada: R$ …". Quando o edital paga um pacote maior que a referência, diga o valor, o que inclui e a referência, sem multiplicador e sem veredito.
- Preços e preferências da direção são só comparação: não são regra de corte e não mudam score nem nota.
"""

TRECHOS_PROIBIDOS_GERAIS = tuple(
    "".join(partes)
    for partes in (
        ("split ", "grande"),
        ("split ", "pequeno"),
        ("verba ", "separada"),
        ("por equipamento ", "por mês"),
        ("por aparelho ", "por mês"),
        ("TR = ", "equipamento"),
        ("inter", "pretação"),
        ("tática ", "8"),
        ("é o ", "piso"),
        ("não paga um ", "contrato inteiro"),
        ("confirmado pelo ", "engenheiro"),
    )
)

TRECHOS_PROIBIDOS_DIRETRIZES = (
    *TRECHOS_PROIBIDOS_GERAIS,
    "".join(("a ", "confirmar")),
    "".join(("08/12/", "2026")),
)


def test_arquivo_diretrizes_direcao_e_fiel_ao_texto_literal_aprovado():
    assert DIRETRIZES.is_file()
    texto = DIRETRIZES.read_text(encoding="utf-8")
    assert texto == TEXTO_APROVADO
    for secao in (
        "## 1. Pontos de atenção no edital",
        "## 2. Equipe de ar-condicionado",
        "## 3. Unidades de medida",
        "## 4. Preços de referência",
        "## 5. Gerador",
        "## 6. Tipos de serviço",
        "## 7. Registro de preços",
        "## 8. Perguntas da Visão estratégica",
    ):
        assert secao in texto


def test_nenhum_trecho_antigo_nos_arquivos_do_analisador_edital():
    arquivos_atualizados = (
        DIRETRIZES,
        ANALISADOR / "AGENTS.md",
        ANALISADOR / "DECISOES.md",
        ANALISADOR / "GESTOR.md",
        ANALISADOR / "fluxo.json",
        ANALISADOR / "skills/analise-tecnica/SKILL.md",
        ANALISADOR / "visao-notas.json",
        ANALISADOR / "visao.json",
    )
    for arq in arquivos_atualizados:
        texto = arq.read_text(encoding="utf-8").lower()
        for proibido in TRECHOS_PROIBIDOS_GERAIS:
            assert proibido.lower() not in texto, f"{arq.name} contém trecho antigo proibido: {proibido!r}"

    # Nos arquivos/blocos específicos de diretrizes, também não pode haver menção antiga a data/pendência
    for arq in (
        DIRETRIZES,
        ANALISADOR / "GESTOR.md",
        ANALISADOR / "fluxo.json",
        ANALISADOR / "skills/analise-tecnica/SKILL.md",
        ANALISADOR / "visao-notas.json",
        ANALISADOR / "visao.json",
    ):
        texto = arq.read_text(encoding="utf-8").lower()
        for proibido in TRECHOS_PROIBIDOS_DIRETRIZES:
            assert proibido.lower() not in texto, f"{arq.name} contém trecho antigo proibido: {proibido!r}"

    agents = (ANALISADOR / "AGENTS.md").read_text(encoding="utf-8")
    linha_diretrizes = next(ln for ln in agents.splitlines() if "**Visão estratégica (ar-condicionado" in ln)
    for proibido in TRECHOS_PROIBIDOS_DIRETRIZES:
        assert proibido.lower() not in linha_diretrizes.lower(), f"AGENTS.md (diretrizes) contém {proibido!r}"

    decisoes = (ANALISADOR / "DECISOES.md").read_text(encoding="utf-8")
    linha_dec17 = next(ln for ln in decisoes.splitlines() if ln.startswith("| 17 |"))
    for proibido in TRECHOS_PROIBIDOS_DIRETRIZES:
        assert proibido.lower() not in linha_dec17.lower(), f"DECISOES.md (#17) contém {proibido!r}"


def test_referencias_e_instrucoes_no_analisador_edital():
    agents = (ANALISADOR / "AGENTS.md").read_text(encoding="utf-8")
    linhas_mapa = agents.splitlines()
    idx_luciene = next(i for i, ln in enumerate(linhas_mapa) if "TATICAS-LUCIENE.md" in ln)
    idx_direcao = next(i for i, ln in enumerate(linhas_mapa) if "DIRETRIZES-DIRECAO.md" in ln)
    assert idx_direcao == idx_luciene + 1, "DIRETRIZES-DIRECAO.md deve ficar ao lado de TATICAS-LUCIENE.md na tabela"

    for trecho in (
        "referencias/DIRETRIZES-DIRECAO.md",
        "ar-condicionado, climatização ou gerador",
        'bloco `"Visão estratégica"`',
        "comparar com o valor do edital",
        "base-custos.json",
        "não é regra de corte",
        "relatorio/topo.json",
    ):
        assert trecho in agents, f"AGENTS.md sem {trecho!r}"

    tec_skill = (ANALISADOR / "skills/analise-tecnica/SKILL.md").read_text(encoding="utf-8")
    for trecho in (
        "referencias/DIRETRIZES-DIRECAO.md",
        "ar-condicionado, climatização ou gerador",
        'bloco **"Visão estratégica"**',
        "dados_servico",
        "leitura_rapida",
        "comparar com o valor do edital",
        "não é regra de corte",
        'viavel = "nao"',
    ):
        assert trecho in tec_skill, f"analise-tecnica/SKILL.md sem {trecho!r}"

    fluxo = json.loads((ANALISADOR / "fluxo.json").read_text(encoding="utf-8"))
    e2 = {i["id"]: i for etapa in fluxo["etapas"] if etapa["id"] == "E2" for i in etapa["itens"]}
    e3 = {i["id"]: i for etapa in fluxo["etapas"] if etapa["id"] == "E3" for i in etapa["itens"]}
    assert "passos" not in e2["tecnica"]
    assert "DIRETRIZES-DIRECAO.md" in e3["precificacao"]["passos"]
    assert len(e3["precificacao"]["passos"]) <= 200

    gestor = (ANALISADOR / "GESTOR.md").read_text(encoding="utf-8")
    assert "referencias/DIRETRIZES-DIRECAO.md" in gestor
    assert "não são regra de corte" in gestor
    assert "sem descartar o edital" in gestor

    decisoes = (ANALISADOR / "DECISOES.md").read_text(encoding="utf-8")
    assert "referencias/DIRETRIZES-DIRECAO.md" in decisoes
    assert "| 17 | 2026-12-09 |" in decisoes
    assert "09/12/2026" in decisoes

    visao = json.loads((ANALISADOR / "visao.json").read_text(encoding="utf-8"))
    itens = {
        item["id"]: item
        for etapa in visao["etapas"]
        for grupo in etapa["grupos"]
        for item in grupo["itens"]
    }
    assert any("DIRETRIZES-DIRECAO.md" in c for c in itens["tecnica"]["criterios"])
    assert any("DIRETRIZES-DIRECAO.md" in c for c in itens["precificacao"]["criterios"])


def test_bloco_diretrizes_direcao_renderiza_nos_htmls_e_md_de_manutencao(tmp_path):
    dados = json.loads(EXEMPLO_MANUT.read_text(encoding="utf-8"))
    dados["leitura_rapida"].append(
        [
            "Diretrizes da direção",
            "Operação distribuída (7 cidades); preventiva inclui peças e bateria; garantia de 3%.",
        ]
    )
    dados["dados_servico"].extend(
        [
            "E. Diretrizes da direção",
            [
                "Locais de execução",
                "Operação distribuída por 7 municípios em Goiás, até Campos Belos (~600 km de Goiânia).",
                "TR 4.1.1 (p. 12)",
            ],
            [
                "Peças e compressor",
                "Preventiva inclui troca de peças (inclusive compressor) até o teto anual.",
                "TR 3.5 e 4.3 (p. 9)",
            ],
            [
                "Garantia",
                "Exige garantia contratual de 3% (~R$ 10.565,44), admitindo seguro-garantia.",
                "TR 8.17 (p. 21)",
            ],
            [
                "Gerador (insumos, bateria e combustível)",
                "Baterias incluídas no teto anual; TR não atribui expressamente o diesel dos testes.",
                "TR 4.3.1 e 4.4 (p. 13-14)",
            ],
        ]
    )
    arq_dados = tmp_path / "dados-analise.json"
    arq_dados.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(GERAR_ANALISE), str(arq_dados), str(tmp_path)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr

    for nome in ("analise-manutencao.html", "analise-manutencao-relatorio.html", "analise-manutencao.md"):
        conteudo = (tmp_path / nome).read_text(encoding="utf-8")
        assert "Diretrizes da direção" in conteudo, f"{nome} não trouxe o bloco Diretrizes da direção"
        # o painel e o relatório escrevem "TR 4.1.1" por extenso ("Termo, 4.1.1"), sem a sigla
        assert "4.1.1 (p. 12)" in conteudo, f"{nome} não trouxe página/trecho"
        assert "Peças e compressor" in conteudo, f"{nome} não trouxe item de peças e compressor"
