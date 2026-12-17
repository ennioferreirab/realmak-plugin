"""Gera as saídas da análise de manutenção a partir de um arquivo de dados JSON.

Uso:
    python gerar_analise.py dados.json pasta_de_saida [--instrucoes instrucoes_ia.json] [--preco planilha-modelo.json]

Os parâmetros de negócio (minutos e aparelhos por dia por pessoa, taxa de falha) vêm de `instrucoes_ia.json`
(`--instrucoes`; sem ele, `fontes/instrucoes_ia.json` ao lado da pasta `analise/`; sem esse, a reserva da skill).
O preço vem de `planilha-modelo.json` (escrito pela precificação). Sem `--preco`, o script usa
`<pasta_de_saida>/planilha-modelo.json` quando ele existe; sem preço, as seções de preço dizem que falta.

Saídas na pasta: analise-manutencao.html (painel com abas e filtros),
analise-manutencao-relatorio.html (relatório para impressão), analise-manutencao.pdf
(se houver Chrome ou Chromium), analise-manutencao.md e carga.json (horas por função e por mês, aparelhos,
exigências e parâmetros: a precificação lê este arquivo).
Requer Python 3.10+, só a biblioteca padrão. O formato do JSON está em assets/exemplo-dados.json.
"""

import inspect
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import calculo  # noqa: E402
import carga  # noqa: E402
import entrada  # noqa: E402
import fontes  # noqa: E402
import painel  # noqa: E402
import relatorio  # noqa: E402
import visao_carga  # noqa: E402

NAVEGADORES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "chromium",
    "chromium-browser",
    "chrome",
    "msedge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def gerar_pdf(html, pdf):
    for nav in NAVEGADORES:
        exe = nav if Path(nav).exists() else shutil.which(nav)
        if not exe:
            continue
        try:
            subprocess.run(
                [
                    exe,
                    "--headless",
                    "--disable-gpu",
                    "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}",
                    Path(html).resolve().as_uri(),
                ],
                check=True,
                capture_output=True,
                timeout=120,
            )
            return Path(pdf).exists()
        except (subprocess.SubprocessError, OSError):
            continue
    return False


def resumo(calc):
    """Linhas do que a conta calculou além do total mensal: parâmetros, funções, mês mais pesado, ciclo e agenda."""
    linhas = []
    if calc["aparelhos"]:
        usados = {c: p for c, p in calc["parametros"].items() if c.startswith(("preventiva.", "corretiva.", "equipe."))}
        linhas.append("parâmetros: " + "; ".join(f"{c}={p['valor']:g}" if isinstance(p["valor"], (int, float)) else f"{c}={p['valor']}"
                                                  + f" ({p['origem']})" for c, p in sorted(usados.items())))
        avisos = sorted({p["aviso"] for p in usados.values() if p.get("aviso")})
        linhas += [f"aviso: {a}" for a in avisos]
        for d in calc["aparelhos"]:
            dias = ", ".join(f"{t} {v:g} dias" for t, v in d["dias_equipe"].items())
            falhas = f" · falhas {d['falhas_mes']:g} por mês ({d['falhas_faixa'][0]} a {d['falhas_faixa'][1]})" if "falhas_mes" in d else ""
            linhas.append(f"{d['grupo']}: {d['quantidade']:g} aparelhos, {d['pessoas']:g} pessoas em campo · {dias}{falhas}")
    for f in calc["por_funcao"]:
        if not (f["demanda_h_mes"] or f["oferta_h_mes"]):
            continue
        linhas.append(f"função {f['funcao']}: precisa {f['demanda_h_mes']:.1f} h/mês, equipe dá {f['oferta_h_mes']:.1f} h "
                      f"({f['pessoas_equipe']:g} pessoas; a carga pede {f['pessoas_necessarias'] if f['pessoas_necessarias'] is not None else '—'}) · {f['status']}")
    if calc["limita"]:
        linhas.append(f"função que limita: {calc['limita']} · capacidade {'OK' if calc['capacidade_ok'] else 'REVER'}")
    mp = calc["mes_pesado"]
    if mp:
        linhas.append(f"mês mais pesado: mês {mp['mes']} ({', '.join(mp['visitas']) or 'sem visita maior'}) {mp['horas']:.1f} h contra "
                      f"{mp['capacidade']:.1f} h · {'cabe' if mp['cabe'] else 'não cabe: espalhar a visita maior pelos meses'}")
    pc = calc["primeiro_ciclo"]
    if pc:
        linhas.append(f"primeiro ciclo: {pc['carga']:.1f} h contra {pc['capacidade']:.1f} h · {pc['resultado']}")
    ag = calc["agenda"]
    if ag:
        trava = ag["trava"]
        linhas.append(f"agenda: termina em {ag['termina_em']}" + (f"; trava {trava['profissional']} (último dia {trava['ultimo_dia']})" if trava else ""))
        linhas += [f"agenda, ponto a verificar: {p}" for p in ag["pontos_a_verificar"]]
    ed = calc["equipe_edital"]
    linhas.append("equipe do edital: " + (f"fixada ({ed['fonte']})" if ed["fixada"] else "não fixa equipe" if ed["busca"] else "busca NÃO registrada"))
    sem = [x["id"] for x in calc["exigencias"] if x["situacao"] == "sem atividade"]
    if sem:
        linhas.append("exigências de execução sem atividade: " + ", ".join(sem))
    if calc["parcial"]["atividades_sem_duracao"]:
        linhas.append(f"horas PARCIAIS: {len(calc['parcial']['atividades_sem_duracao'])} atividade(s) sem duração: "
                      + "; ".join(calc["parcial"]["atividades_sem_duracao"][:5]))
    return linhas


def ler_preco(caminho):
    """`planilha-modelo.json` como dicionário; arquivo ausente ou inválido vira erro de entrada."""
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if not isinstance(dados, dict):
        raise ValueError("planilha-modelo.json: esperado um objeto JSON.")
    return dados


def cotacoes_da_pasta(saida):
    """Pesquisa de peças já gravada em `fontes/pecas.json` (ao lado de `analise/`), no formato de `cotacoes.py`."""
    arquivo = Path(saida).resolve().parent / "fontes" / "pecas.json"
    try:
        fonte = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    pecas = fonte.get("pecas") if isinstance(fonte, dict) else None
    if not isinstance(pecas, list) or not pecas:
        return None
    return {"data": fonte.get("data_pesquisa"), "observacao": fonte.get("observacao_pesquisa") or "", "pecas": pecas}


def rastreio_da_rodada(saida):
    """Números de versão que a rodada já gravou em `checklist.json` (ao lado de `analise/`), no formato de `base_analise`."""
    raiz = Path(saida).resolve().parent if Path(saida).name == "analise" else None
    try:
        r = json.loads((raiz / "checklist.json").read_text(encoding="utf-8")).get("rastreio") if raiz else None
    except (OSError, ValueError):
        return {}
    if not isinstance(r, dict):
        return {}
    plugin = r.get("plugin") if isinstance(r.get("plugin"), dict) else {}
    saida_ = {}
    if plugin.get("versao"):
        saida_["versao_plugin"] = str(plugin["versao"]) + (f" · commit {plugin['commit']}" if plugin.get("commit") else "")
    for chave, rotulo in (("custos", "base nº"), ("instrucoes", "nº"), ("parametros", "nº")):
        if r.get(chave) is not None:
            saida_[f"versao_{chave}"] = f"{rotulo} {r[chave]}"
    return saida_


def com_preco(funcao, *args, preco, **kw):
    """Passa `preco=` só a quem aceita (o painel pode ainda não aceitar)."""
    if "preco" in inspect.signature(funcao).parameters:
        kw["preco"] = preco
    return funcao(*args, **kw)


def main(argv):
    argv = list(argv)
    instrucoes = None
    if "--instrucoes" in argv:
        i = argv.index("--instrucoes")
        instrucoes = argv[i + 1] if i + 1 < len(argv) else None
        if instrucoes is None:
            print(__doc__)
            return 2
        del argv[i : i + 2]
    caminho_preco = None
    if "--preco" in argv:
        i = argv.index("--preco")
        if i + 1 >= len(argv):
            print(__doc__)
            return 2
        caminho_preco = argv[i + 1]
        del argv[i : i + 2]
    if len(argv) != 3:
        print(__doc__)
        return 2
    try:
        dados = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        entrada.validar(dados)
        entrada.normalizar(dados)
    except (OSError, ValueError) as exc:
        print(f"Dados de análise inválidos: {exc}", file=sys.stderr)
        return 2
    saida = Path(argv[2])
    if not dados.get("cotacoes") and (achadas := cotacoes_da_pasta(saida)):
        dados["cotacoes"] = achadas
    try:
        if caminho_preco is None and (saida / "planilha-modelo.json").is_file():
            caminho_preco = saida / "planilha-modelo.json"
        preco = ler_preco(caminho_preco) if caminho_preco else None
    except (OSError, ValueError) as exc:
        print(f"Preço inválido: {exc}", file=sys.stderr)
        return 2
    try:
        rota = fontes.contexto(saida)
        pasta_agente = saida.resolve().parent if saida.name == "analise" else None
        parametros, versoes = (None, None)
        if dados.get("aparelhos"):
            parametros, versoes = carga.resolver_parametros(dados, pasta_agente, instrucoes)
        calc = calculo.calcular(dados, parametros, versoes)
        base_analise = dados.setdefault("base_analise", {})
        for chave, valor in rastreio_da_rodada(saida).items():
            base_analise.setdefault(chave, valor)
        base_analise.setdefault("versao_plugin", visao_carga.versao_plugin())
        html_rel, md_rel = com_preco(relatorio.render, dados, calc, rota=rota, preco=preco)
        html_painel = com_preco(painel.render, dados, calc, rota=rota, preco=preco)
    except ValueError as exc:
        print(f"Erro ao gerar análise: {exc}", file=sys.stderr)
        return 2
    carga_json = visao_carga.carga_para_planilha(dados, calc)
    faltas = visao_carga.carga_incompleta(carga_json, dados.get("escopo"))
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "analise-manutencao-relatorio.html").write_text(html_rel, encoding="utf-8")
    (saida / "analise-manutencao.md").write_text(md_rel, encoding="utf-8")
    (saida / "carga.json").write_text(json.dumps(carga_json, ensure_ascii=False, indent=1), encoding="utf-8")
    (saida / "analise-manutencao.html").write_text(html_painel, encoding="utf-8")
    pdf = gerar_pdf(saida / "analise-manutencao-relatorio.html", saida / "analise-manutencao.pdf")
    n = calc["num"]
    alertas = [c for c in calc["checks"] if c[2] == "ALERTA"]
    print(
        f"carga {n['req']:.1f} h/mês · disponível {n['disp']:.1f} h/mês · cobertura {n['cob'] * 100:.1f}% · folga {n['folga']:.1f} h"
        + (" · PARCIAL (há atividade sem duração)" if n["parcial"] else "")
    )
    for linha in resumo(calc):
        print(linha)
    if faltas:  # o validador (validar_card.py) recusa a análise com a carga assim
        print("CARGA INCOMPLETA: " + "; ".join(faltas), file=sys.stderr)
    print("checks: " + ("OK" if not alertas else "; ".join(f"{a[0]} ({a[1]})" for a in alertas)))
    print(
        "pdf: "
        + (
            "gerado"
            if pdf
            else "não gerado (sem Chrome/Chromium); imprima o relatório HTML como PDF"
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
