"""CPF não sai na radar-licitacao-concorrente: nome de MEI, fornecedor pessoa física e relatório."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/realmak/skills/radar-licitacao-concorrente/scripts"
CPF = "52998224725"  # fictício, com dígito verificador válido


def carregar(nome: str):
    spec = importlib.util.spec_from_file_location(f"radar_concorrente_{nome}", SCRIPTS / f"{nome}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_coleta_tira_o_cpf_do_nome_e_troca_o_identificador_de_pessoa_fisica():
    coletar = carregar("coletar")
    assert CPF not in coletar.nome_limpo(f"MARIA DA SILVA {CPF}")
    assert coletar.nome_limpo("12.345.678 MARIA DA SILVA (CPF: 529.982.247-25)") == "12.345.678 Maria da Silva"
    assert coletar.nome_limpo(f"MARIA DA SILVA {CPF}-MEI") == "Maria da Silva MEI"
    codigo = coletar.documento(CPF)
    assert codigo.startswith("PF") and coletar.documento("529.982.247-25") == codigo  # a mesma pessoa continua junta no ranking
    assert coletar.documento("12.345.678/0001-95") == "12345678000195"


def test_perfil_tira_o_cpf_da_razao_social(monkeypatch):
    perfil = carregar("perfil_empresas")
    monkeypatch.setattr(perfil, "baixar", lambda url, **kw: json.dumps({"razao_social": f"MARIA DA SILVA {CPF}", "qsa": []}).encode())
    assert perfil.cadastro("12345678000195")["receita"]["razao_social"] == "MARIA DA SILVA"


def test_relatorio_recusa_cpf_em_texto_visivel():
    montar = carregar("montar_relatorio")

    def erros(d):
        return [m for _, m in montar.validar(d).erros if "CPF" in m]

    assert erros({"resumo": {"frases": [f"Titular {CPF} venceu."]}})
    assert erros({"ranking": {"linhas": [{"nome": f"Maria {CPF}"}]}})
    assert erros({"ranking": {"linhas": [{"nome": f"Maria {CPF}/MEI"}]}})
    assert not erros({"ranking": {"linhas": [{"cnpj": "12345678000195", "nome": "Alfa 12.345.678/0001-95"}]},
                      "fontes": [{"url": f"https://exemplo.gov.br/{CPF}"}]})
