"""Передача одного запроса в учётный маршрут ATOMNO."""

import asyncio
import json
import re
from typing import Literal
from uuid import uuid4

import httpx
from pydantic import ValidationError

from .config import ENV_PREFIX, MAX_REQUEST_BYTES, Settings
from .errors import McpToolError, http_error, operation_error
from .schemas import AccountedResult, DeliveryError, IdempotencyKey, QueryRequest

QUERY_PATH = "/oktmo-reference-check/v1/query"
TOTAL_TIMEOUT_SECONDS = 65.0


class DeliveryClient:
    """Клиент на срок жизни FastMCP, использующий настройки процесса."""

    def __init__(self, settings: Settings, http_client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.http_client = http_client

    async def query(
        self,
        request: QueryRequest,
        idempotency_key: IdempotencyKey | None,
        *,
        billing_source: Literal["package"] | None = None,
    ) -> AccountedResult:
        try:
            # Сервер связывает операцию с SHA256 тела; порядок полей при повторе стабилен.
            body = json.dumps(
                request.model_dump(mode="json", exclude_unset=True),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        except UnicodeError:
            raise McpToolError("Поля запроса должны быть представлены в UTF-8.") from None
        if len(body) > MAX_REQUEST_BYTES:
            raise McpToolError(f"Размер запроса превышает {MAX_REQUEST_BYTES} байт UTF-8.")

        api_key = self.settings.api_key
        if not api_key:
            raise McpToolError(f"Задайте {ENV_PREFIX}_API_KEY в окружении MCP-сервера.")
        if not re.fullmatch(r"atn_[!-~]{1,2044}", api_key):
            raise McpToolError(f"Некорректный формат ключа в {ENV_PREFIX}_API_KEY.")

        operation_id = idempotency_key or str(uuid4())
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-API-Key": api_key,
            "Idempotency-Key": operation_id,
        }
        if billing_source is not None:
            headers["X-Atomno-Billing-Source"] = billing_source
        try:
            async with asyncio.timeout(TOTAL_TIMEOUT_SECONDS):
                response = await self.http_client.post(
                    QUERY_PATH,
                    content=body,
                    headers=headers,
                )
        except (httpx.TimeoutException, TimeoutError):
            raise operation_error(
                "Истекло время ожидания API. Результат операции неизвестен.", operation_id
            ) from None
        except httpx.HTTPError:
            raise operation_error(
                "Не удалось получить ответ API. Результат операции неизвестен.", operation_id
            ) from None

        if response.status_code != 200:
            try:
                code = DeliveryError.model_validate_json(response.content).code
            except ValidationError:
                code = ""
            raise http_error(response.status_code, code, operation_id)

        try:
            return AccountedResult.model_validate_json(response.content)
        except ValidationError:
            raise operation_error(
                "Ответ API не соответствует контракту учтённой операции.", operation_id
            ) from None
