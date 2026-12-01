"""FastMCP-сервер и точка входа командной строки."""

import argparse
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastmcp import FastMCP

from . import __version__
from .client import DeliveryClient
from .config import ENV_PREFIX, LOOPBACK_HOSTS, Settings
from .schemas import AccountedResult
from .tools import compare_oktmo_reference, describe_contract

_COMMAND = "atomno-mcp-oktmo-reference-check"
_SUPPORTED_TRANSPORTS = ("stdio", "http", "sse", "streamable-http")
_DEFAULT_TRANSPORT = "stdio"
_DEFAULT_HTTP_HOST = "127.0.0.1"
_DEFAULT_HTTP_PORT = 8000
_VALID_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


@asynccontextmanager
async def lifespan(_server: FastMCP) -> AsyncIterator[dict[str, DeliveryClient]]:
    """Открыть и закрыть HTTP-сессию вместе с MCP-сервером."""
    settings = Settings.from_env()
    async with httpx.AsyncClient(
        base_url=settings.base_url,
        timeout=httpx.Timeout(connect=5.0, read=60.0, write=5.0, pool=5.0),
        verify=True,
        follow_redirects=False,
        trust_env=False,
    ) as http_client:
        yield {"client": DeliveryClient(settings, http_client)}


mcp = FastMCP(
    name="mcp-oktmo-reference-check",
    version=__version__,
    lifespan=lifespan,
    mask_error_details=True,
    instructions=(
        "Сверка записей собственного справочника с двумя установленными выпусками классификатора ОКТМО Росстата. "
        "Сначала вызовите describe_contract для справки о версиях и полях. "
        "Бизнес-запрос отправляется в API ATOMNO и учитывается по ключу пользователя."
    ),
)
mcp.tool(describe_contract, annotations={"readOnlyHint": True, "openWorldHint": False})
mcp.tool(
    compare_oktmo_reference,
    output_schema=AccountedResult.model_json_schema(),
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=_COMMAND,
        description="MCP для сверки кодов, наименований и полей ОКТМО между двумя выпусками Росстата.",
    )
    parser.add_argument("--version", "-V", action="version", version=f"{_COMMAND} {__version__}")
    parser.add_argument(
        "--transport",
        "-t",
        choices=_SUPPORTED_TRANSPORTS,
        default=_DEFAULT_TRANSPORT,
        help="MCP-транспорт (по умолчанию: stdio).",
    )
    parser.add_argument(
        "--host",
        default=_DEFAULT_HTTP_HOST,
        help="Локальный адрес сетевого MCP-транспорта (по умолчанию: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=_DEFAULT_HTTP_PORT,
        help="Порт сетевого MCP-транспорта (по умолчанию: 8000).",
    )
    parser.add_argument(
        "--log-level",
        "-l",
        choices=_VALID_LOG_LEVELS,
        default=None,
        help=f"Уровень логов (переопределяет {ENV_PREFIX}_LOG_LEVEL, по умолчанию: INFO).",
    )
    return parser


def _resolve_log_level(cli_value: str | None) -> str:
    if cli_value is not None:
        return cli_value
    level = os.environ.get(f"{ENV_PREFIX}_LOG_LEVEL", "INFO").strip().upper()
    if level not in _VALID_LOG_LEVELS:
        raise ValueError(f"{ENV_PREFIX}_LOG_LEVEL: допустимы {', '.join(_VALID_LOG_LEVELS)}.")
    return level


def main(argv: list[str] | None = None) -> int:
    """Запустить MCP с выбранным транспортом."""
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    try:
        log_level = _resolve_log_level(args.log_level)
    except ValueError as exc:
        parser.error(str(exc))

    if args.transport != "stdio":
        if args.host not in LOOPBACK_HOSTS:
            parser.error("--host: сетевой транспорт доступен только на loopback.")
        if not 1 <= args.port <= 65535:
            parser.error("--port: введите число от 1 до 65535.")

    logging.basicConfig(level=log_level)
    if args.transport == "stdio":
        mcp.run(transport="stdio")
    else:
        mcp.run(
            transport=args.transport,
            host=args.host,
            port=args.port,
            host_origin_protection=True,
            allowed_hosts=[],
            allowed_origins=[],
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
