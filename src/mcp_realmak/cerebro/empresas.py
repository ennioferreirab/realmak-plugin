"""Descoberta de empresas liberadas no Cérebro v2, sem conteúdo e com falha fechada.

Consulta `GET /v2/cerebro/entidades/buscar?empresa=todas&tipo=ata&limite=1` (zero chamadas a rotas v1)
e lê `filtro.empresas`, devolvido pelo próprio Brain conforme o escopo da chave ou da pessoa (`X-Galeed-Act-As`).

Cada resultado definitivo (200/403) tem TTL próprio. Falhas nunca substituem uma negativa por uma
liberação, nem são armazenadas. O cache de identidade usa apenas hashes de e-mail/token; nenhuma
chave aparece em diagnósticos.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from typing import Literal

import httpx
from fastmcp.server.auth import AccessToken

from ..config import EMPRESAS, NOMES_EMPRESAS_V2, Settings, load_settings
from .client import GaleedApiError, GaleedClient

Empresa = Literal["realmak", "aforca", "nortfort", "una", "sublime"]
EMPRESA_DESC = (
    "Empresa do grupo cujo cérebro consultar (obrigatória, sem empresa padrão: "
    "realmak, aforca, nortfort, una, sublime ou alfa). Veja cerebro_empresas."
)

# Parâmetros leves para descobrir o escopo de empresas no v2 sem varrer todas as menções.
PARAMS_DESCOBERTA_V2 = {"empresa": "todas", "tipo": "ata", "limite": 1}


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True)
class EmpresaLiberada:
    empresa: str
    nome: str
    nivel: str = "total"
    areas: tuple[str, ...] = ("*",)
    registros: bool = False

    def publico(self) -> dict:
        result = {
            "empresa": self.empresa,
            "nome": self.nome,
            "nivel": self.nivel,
            "registros": self.registros,
        }
        if self.nivel == "parcial":
            result["areas"] = list(self.areas)
        return result


@dataclass
class Descoberta:
    empresas: list[EmpresaLiberada]
    indisponiveis: list[str]
    chave_recusada: bool = False

    def publico(self) -> dict:
        ids = [e.empresa for e in self.empresas]
        padrao = ids[0] if len(ids) == 1 else None
        return {
            "empresas": [e.publico() for e in self.empresas],
            "indisponiveis": self.indisponiveis,
            "padrao": padrao,
        }


def _interpretar_empresas_v2(data: object) -> list[EmpresaLiberada]:
    if not isinstance(data, dict):
        raise GaleedApiError(502, "Resposta do v2 inválida")
    filtro = data.get("filtro")
    if not isinstance(filtro, dict):
        raise GaleedApiError(502, "Resposta do v2 sem campo filtro")
    brutas = filtro.get("empresas")
    if not isinstance(brutas, list) or not all(isinstance(e, str) and e.strip() for e in brutas):
        raise GaleedApiError(502, "Resposta do v2 com lista de empresas inválida")
    liberadas: list[EmpresaLiberada] = []
    vistas: set[str] = set()
    for nome_bruto in brutas:
        slug = nome_bruto.strip().lower()
        if slug in vistas:
            continue
        vistas.add(slug)
        nome = NOMES_EMPRESAS_V2.get(slug, nome_bruto.strip())
        liberadas.append(EmpresaLiberada(empresa=slug, nome=nome, nivel="total", areas=("*",), registros=False))
    return liberadas


class Empresas:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.transport = transport
        # Cache por identidade (hash): (expira_em, lista de empresas liberadas)
        self._cache: dict[str, tuple[float, list[EmpresaLiberada]]] = {}

    def client_v2(self, token: str, email: str = "") -> GaleedClient:
        return GaleedClient(
            self.settings.galeed_v2_url,
            token,
            self.settings.galeed_timeout_s,
            self.transport,
            email,
        )

    def invalidar(self, access: AccessToken, empresa: str | None = None) -> None:
        del empresa  # descoberta v2 é única por identidade
        email = (access.claims or {}).get("email")
        self._cache.pop(_hash(email if email else access.token), None)

    async def descobrir(self, access: AccessToken) -> Descoberta:
        email = (access.claims or {}).get("email") or ""
        identity = _hash(email if email else access.token)
        now = time.monotonic()
        hit = self._cache.get(identity)
        if hit and hit[0] > now:
            return Descoberta(list(hit[1]), [])

        if email:
            if not self.settings.galeed_v2_service_key:
                return Descoberta([], list(EMPRESAS))
            token = self.settings.galeed_v2_service_key
        else:
            token = access.token

        try:
            data = await self.client_v2(token, email).buscar_entidades(PARAMS_DESCOBERTA_V2)
            liberadas = _interpretar_empresas_v2(data)
        except GaleedApiError as exc:
            if exc.status == 403:
                self._guardar(identity, now, [])
                return Descoberta([], [])
            self._cache.pop(identity, None)
            return Descoberta([], list(EMPRESAS), chave_recusada=(exc.status == 401))

        self._guardar(identity, now, liberadas)
        return Descoberta(liberadas, [])

    def _guardar(self, identity: str, now: float, liberadas: list[EmpresaLiberada]) -> None:
        if len(self._cache) >= 2048 and identity not in self._cache:
            self._cache.clear()
        self._cache[identity] = (now + self.settings.token_cache_ttl_s, list(liberadas))

    async def empresas_liberadas(self, access: AccessToken) -> list[EmpresaLiberada]:
        return (await self.descobrir(access)).empresas


_instances: dict[str, Empresas] = {}


def get_empresas(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None) -> Empresas:
    settings = settings or load_settings()
    key = _hash(
        repr(
            (
                settings.galeed_v2_url,
                bool(settings.galeed_v2_service_key),
                _hash(settings.galeed_v2_service_key) if settings.galeed_v2_service_key else "",
                settings.token_cache_ttl_s,
                settings.galeed_timeout_s,
                id(transport),
            )
        )
    )
    if key not in _instances:
        _instances[key] = Empresas(settings, transport)
    return _instances[key]


async def empresas_liberadas(access: AccessToken) -> list[EmpresaLiberada]:
    return await get_empresas().empresas_liberadas(access)
