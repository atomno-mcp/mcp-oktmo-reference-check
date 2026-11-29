"""Настройки локального MCP-сервера."""

import os
from dataclasses import dataclass, field

import httpx

ENV_PREFIX = "MCP_OKTMO_REFERENCE_CHECK"
DEFAULT_BASE_URL = "https://cabinet.atomno-api.ru"
CABINET_HOSTS = {"cabinet.atomno-api.ru", "cabinet.atomno-data.ru"}
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
MAX_REQUEST_BYTES = 65_536


@dataclass(frozen=True)
class Settings:
    api_key: str = field(repr=False)
    base_url: str

    @classmethod
    def from_env(cls) -> "Settings":
        raw_url = os.environ.get(f"{ENV_PREFIX}_BASE_URL", DEFAULT_BASE_URL)
        error = f"{ENV_PREFIX}_BASE_URL: укажите HTTPS-адрес кабинета ATOMNO или тестовый loopback."
        try:
            url = httpx.URL(raw_url)
        except httpx.InvalidURL:
            raise ValueError(error) from None

        https_cabinet = (
            url.scheme == "https" and url.host in CABINET_HOSTS and url.port in (None, 443)
        )
        loopback = url.scheme in {"http", "https"} and url.host in LOOPBACK_HOSTS
        if (
            not (https_cabinet or loopback)
            or url.path != "/"
            or url.query
            or url.fragment
            or url.userinfo
        ):
            raise ValueError(error)
        return cls(
            api_key=os.environ.get(f"{ENV_PREFIX}_API_KEY", ""),
            base_url=str(url),
        )
