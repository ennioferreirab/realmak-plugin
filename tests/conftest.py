"""Fixtures globais: ambiente limpo e sem rede real."""

from __future__ import annotations

import pytest

VARS = [
    "GALEED_API_URL", "GALEED_TIMEOUT_MS", "CONLICITACAO_URL", "CONLICITACAO_TOKEN",
    "CONLICITACAO_LOGIN", "CONLICITACAO_SITE_PASSWORD", "CONLICITACAO_SESSION_FILE",
    "MCP_REALMAK_TOKEN_CACHE_SECONDS", "MCP_REALMAK_MAX_RESULT_CHARS",
    "MCP_REALMAK_PUBLIC_URL", "MCP_REALMAK_OAUTH_SECRET", "MCP_REALMAK_OAUTH_REDIRECT_HOSTS",
    "GALEED_SERVICE_KEY", "GALEED_SERVICE_KEYS", "GALEED_LOGIN_URL", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
    "GOOGLE_WORKSPACE_DOMAIN", "SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM",
    "ODOO_MCP_URL", "ODOO_MCP_SECRET", "ODOO_MCP_SECRET_FILE", "ODOO_MCP_TIMEOUT_MS", "MCP_REALMAK_ARQUIVO_MAX_MB",
    "MCP_REALMAK_LINKS_DB", "MCP_CEREBRO_MODO", "GALEED_V2_SERVICE_KEY",
]


@pytest.fixture(autouse=True)
def ambiente_limpo(monkeypatch: pytest.MonkeyPatch, tmp_path):
    for name in VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MCP_REALMAK_LINKS_DB", str(tmp_path / "links.sqlite"))
    # Zera os clientes únicos entre testes.
    from mcp_realmak.cerebro.empresas import _instances
    from mcp_realmak.conlicitacao import tools as clt

    _instances.clear()
    clt._site = None
    clt._site_key = None
    yield
