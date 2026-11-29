"""Инструменты MCP для сервиса ATOMNO."""

from fastmcp import Context
from fastmcp.tools import ToolResult

from .client import QUERY_PATH, DeliveryClient
from .config import ENV_PREFIX, MAX_REQUEST_BYTES
from .schemas import (
    AFTER_VERSION,
    BEFORE_VERSION,
    DATASET_URL,
    REQUEST_SCHEMA_VERSION,
    RESPONSE_SCHEMA_VERSION,
    ContractDescription,
    IdempotencyKey,
    QueryRequest,
    SourceReference,
)


async def describe_contract() -> ContractDescription:
    """Показать версии, источник и ограничения. Запрос к API и списание не выполняются."""
    return ContractDescription(
        path=QUERY_PATH,
        request_schema_version=REQUEST_SCHEMA_VERSION,
        response_schema_version=RESPONSE_SCHEMA_VERSION,
        before_version=BEFORE_VERSION,
        after_version=AFTER_VERSION,
        max_request_bytes=MAX_REQUEST_BYTES,
        api_key_env=f"{ENV_PREFIX}_API_KEY",
        source=SourceReference(
            name="Росстат, общероссийский классификатор территорий муниципальных образований",
            url=DATASET_URL,
        ),
        limits=[
            "От 1 до 100 записей с уникальными внутренними идентификаторами.",
            "Коды передаются строками из 8 или 11 цифр с сохранением начальных нулей.",
            "Составной ключ должен соответствовать коду. Контрольное число KC в код не входит.",
            "Выпуски зафиксированы. Результат содержит причины ручной проверки и сведения об источнике.",
            "Из исчезновения кода нельзя вывести код-преемник или принять налоговое решение.",
        ],
    )


async def compare_oktmo_reference(
    request: QueryRequest, ctx: Context, idempotency_key: IdempotencyKey | None = None
) -> ToolResult:
    """Сверить записи собственного справочника с двумя выпусками ОКТМО. Успешный новый запрос учитывается по ключу."""
    client: DeliveryClient = ctx.lifespan_context["client"]
    result = await client.query(request, idempotency_key)
    return ToolResult(structured_content=result.model_dump(mode="json", exclude_unset=True))
