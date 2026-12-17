"""Painel v3: 11 abas, um só script de código fixo, preço recalculado com o cálculo da planilha."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parents[1] / "plugins/realmak/skills"
MANUTENCAO = SKILLS / "analisar-edital-manutencao"
ABAS = [
    "Resumo", "Preço e cenários", "Dados do serviço", "Equipamentos", "Requisitos", "Escopo e carga",
    "Dimensionamento", "Peças e materiais", "Pontos de atenção", "Documentos", "Parâmetros e versões",
]
RE_DADOS = re.compile(r"^const DADOS=.*;$", re.M)


def preco_de_teste():
    """Planilha mínima, com as mesmas fórmulas de lance, custo, tributos e caixa que o painel recalcula."""
    resumo = {"A9": "Lance", "B9": 34979.86, "A10": "Já tem as ferramentas?", "B10": "Não", "A11": "Plantão por mês", "B11": 0}
    prem = {"B5": 34979.86, "B6": 12, "B7": 138735.59, "B8": 0.2007, "B9": 0.05, "B10": 0.04}
    conta = {
        "B5": 15000, "B6": 6500, "B7": 4800, "B8": "=IF('Resumo Executivo'!B10=\"Sim\",0,2500)",
        "B9": "=B5+B6+B7+B8+'Resumo Executivo'!B11", "B10": "=B9*Premissas!B10", "B11": "=B9+B10",
        "B12": "='Resumo Executivo'!B9*Premissas!B8", "B13": "='Resumo Executivo'!B9-B12-B11",
        "B14": "=IF('Resumo Executivo'!B9=0,0,B13/'Resumo Executivo'!B9)", "B15": "=B11/(1-Premissas!B8)",
        "B16": "=B11/(1-Premissas!B8-Premissas!B9)", 
    }
    caixa = {"A5": 0, "E5": "=-(8000+IF('Resumo Executivo'!B10=\"Sim\",0,30000))"}
    for m in range(1, 14):
        caixa[f"A{5 + m}"] = m
        caixa[f"E{5 + m}"] = (f"=E{4 + m}+IF(A{5 + m}<=Premissas!B6,-(Custos!B11-Custos!B8-8000/Premissas!B6),0)"
                              f"+IF(A{5 + m}>1,'Resumo Executivo'!B9-Custos!B12,0)")
    caixa["B20"] = "=MIN(E5:E18)"
    caixa["B21"] = "=INDEX(A5:A18,MATCH(B20,E5:E18,0))"
    abas = {"Resumo Executivo": resumo, "Premissas": prem, "Custos": conta, "Caixa": caixa}
    nomes = {
        "lance": "'Resumo Executivo'!$B$9", "teto": "Premissas!$B$5", "meses": "Premissas!$B$6", "verba": "Premissas!$B$7",
        "trib.pct": "Premissas!$B$8", "marg.min": "Premissas!$B$9", "cont.pct": "Premissas!$B$10", "mo": "Custos!$B$5",
        "opt": "Custos!$B$6", "op.pec": "Custos!$B$7", "cont": "Custos!$B$10", "custo": "Custos!$B$11", "trib": "Custos!$B$12",
        "lucro": "Custos!$B$13", "margem": "Custos!$B$14", "zero": "Custos!$B$15", "piso": "Custos!$B$16",
        "cx.min": "Caixa!$B$20", "cx.mes": "Caixa!$B$21", "cx": "Caixa!$E$5:$E$18",
    }
    mo, opt, pec, lance = 15000, 6500, 4800, 34979.86
    ferr = 2500
    cd = mo + opt + pec + ferr
    custo = cd * 1.04
    trib = lance * 0.2007
    lucro = lance - trib - custo
    cx = [-(8000 + 30000)]
    for m in range(1, 14):
        cx.append(cx[-1] + (-(custo - ferr - 8000 / 12) if m <= 12 else 0) + (lance - trib if m > 1 else 0))
    valores = {
        "lance": lance, "teto": lance, "meses": 12, "verba": 138735.59, "trib.pct": 0.2007, "marg.min": 0.05, "cont.pct": 0.04,
        "mo": mo, "opt": opt + ferr, "op.pec": pec, "cont": cd * 0.04, "custo": custo, "trib": trib, "lucro": lucro,
        "margem": lucro / lance, "zero": custo / 0.7993, "piso": custo / 0.7493, "cx.min": min(cx), "cx.mes": cx.index(min(cx)),
    }
    entradas = [
        {"nome": "lance", "rotulo": "Lance por mês, em R$", "tipo": "numero", "valor": lance, "aba": "Resumo Executivo", "celula": "B9"},
        {"nome": "q.ferr", "rotulo": "A empresa já tem as ferramentas?", "tipo": "simnao", "valor": "Não", "aba": "Resumo Executivo", "celula": "B10",
         "ajuda": "Tira a compra da lista"},
        {"nome": "plantao", "rotulo": "Plantão por mês, em R$", "tipo": "numero", "valor": 0, "aba": "Resumo Executivo", "celula": "B11"},
    ]
    return {
        "versao": 1, "empresa": "realmak", "abas": abas, "nomes": nomes, "valores": valores, "entradas": entradas,
        "caixa": [[m, 0, 0, 0, v] for m, v in enumerate(cx)],
        "formacao": [{"parcela": "Equipe", "mensal": mo, "parte": mo / lance}],
        "cenarios": [
            {"nome": "Difícil", "muda": "O dobro de corretivas", "lance": lance, "margem": -0.08, "resultado": -2800, "situacao": "prejuízo"},
            {"nome": "Como está", "muda": "Nada", "lance": lance, "margem": valores["margem"], "resultado": lucro, "situacao": "fecha"},
        ],
        "sensibilidade": [{"rotulo": "Gás em dobro", "margem": valores["margem"] - 0.05}, {"rotulo": "Gás pela metade", "margem": valores["margem"] + 0.02}],
        "descontos": [{"desconto": d, "lance": lance * (1 - d), "margem": valores["margem"] - d, "lucro": lucro - d * lance} for d in (0, 0.05, 0.1)],
        "ferramentas": [{"opcao": "Comprar só para este contrato", "compra": 30000, "custo_mes": 2500}],
        "parametros": [{"grupo": "Preventiva", "nome": "Mensal, por pessoa", "valor": "16", "unidade": "aparelhos por dia", "origem": "Ennio"}],
        "versoes": [{"o_que": "Skills de análise", "versao": "v0.45.0, registro abc1234", "situacao": "ok"},
                    {"o_que": "Instruções para a IA", "versao": None, "situacao": "ru", "falta": "Numerar cada gravação"}],
    }


def gerar(dados, pasta, preco=None):
    entrada = pasta / "dados.json"
    entrada.write_text(json.dumps(dados), encoding="utf-8")
    cmd = [sys.executable, str(MANUTENCAO / "scripts/gerar_analise.py"), str(entrada), str(pasta)]
    if preco is not None:
        (pasta / "planilha-modelo.json").write_text(json.dumps(preco), encoding="utf-8")
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return (pasta / "analise-manutencao.html").read_text(encoding="utf-8")


class Visivel(HTMLParser):
    def __init__(self):
        super().__init__()
        self.pular, self.texto = 0, []

    def handle_starttag(self, tag, attrs):
        self.pular += tag in ("script", "style")

    def handle_endtag(self, tag):
        self.pular -= tag in ("script", "style")

    def handle_data(self, data):
        if not self.pular:
            self.texto.append(data)


def texto_visivel(html):
    p = Visivel()
    p.feed(html)
    return " ".join(p.texto)


def carregar(nome):
    return json.loads((MANUTENCAO / "assets" / nome).read_text(encoding="utf-8"))


def test_abre_sem_preco_e_sem_campos_novos(tmp_path):
    html = gerar(carregar("exemplo-dados.json"), tmp_path)
    assert "Ainda sem preço: a precificação não rodou." in html
    assert len(re.findall(r"<script>", html)) == 1 and len(RE_DADOS.findall(html)) == 1
    for aba in ABAS:
        assert f">{aba}" in html


def test_onze_abas_script_unico_e_texto_sem_codigo_interno(tmp_path):
    html = gerar(carregar("exemplo-dados-v3.json"), tmp_path, preco_de_teste())
    assert re.findall(r'data-pa="\d+"', html) == [f'data-pa="{i}"' for i in range(11)]
    assert len(re.findall(r"<script", html)) == 1 and len(RE_DADOS.findall(html)) == 1
    assert len(html.encode()) < 4 * 1024 * 1024
    texto = texto_visivel(html)
    assert not re.search(r"\b[RPD]-\d+\b|\bhab-\d+\b|\bETP\b|\(P\)|\(C\)", texto)
    assert "administra" not in texto.lower()
    for trecho in ("Sinal de alerta", "Quem cuida", "Custo do controle", "Ferramentas: comprar, alugar ou dividir",
                   "Termo de referência contra minuta do contrato: 14 temas", "Citados e não publicados",
                   "O que a verba de um ano compra", "Parâmetros usados", "Versões usadas", "Peça exata"):
        assert trecho in texto
    assert "sem registro" in texto  # versão que a análise não gravou


def test_script_fixo_nao_muda_com_a_analise(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    um = gerar(carregar("exemplo-dados.json"), tmp_path / "a")
    dois = gerar(carregar("exemplo-dados-v3.json"), tmp_path / "b", preco_de_teste())

    def fixo(html):
        codigo = re.search(r"<script>(.*?)</script>", html, re.S)[1]
        return hashlib.sha256(RE_DADOS.sub("const DADOS=null;", codigo).encode()).hexdigest()

    assert fixo(um) == fixo(dois)


def test_preco_ao_vivo_usa_o_calculo_da_planilha(tmp_path):
    """O recálculo do navegador (mesmo XLCalc da planilha) dá o resultado das fórmulas do modelo."""
    if shutil.which("node") is None:
        pytest.skip("sem node")
    html = gerar(carregar("exemplo-dados-v3.json"), tmp_path, preco_de_teste())
    codigo = re.search(r"<script>(.*?)</script>", html, re.S)[1]
    dados = json.loads(re.search(r"^const DADOS=(.*);$", codigo, re.M)[1])
    js = (codigo.strip("\n").split("\n", 1)[1].split("(()=>{", 1)[0]
          + "const P=" + json.dumps(dados["preco"]) + ";const c=XLCalc(P.abas);"
          "const v=n=>{const m=/^'?(.+?)'?!\\$?([A-Z]+)\\$?(\\d+)$/.exec(P.nomes[n]);return c.val(m[1],m[2]+m[3])};"
          "c.muda('Resumo Executivo','B9',27983.89);c.muda('Resumo Executivo','B10','Sim');"
          "console.log(JSON.stringify([v('lucro'),v('margem'),v('custo')]))")
    saida = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert saida.returncode == 0, saida.stderr
    lucro, margem, custo = json.loads(saida.stdout)
    esperado_custo = (15000 + 6500 + 4800) * 1.04
    assert custo == pytest.approx(esperado_custo)
    assert lucro == pytest.approx(27983.89 * (1 - 0.2007) - esperado_custo)
    assert margem == pytest.approx(lucro / 27983.89)
