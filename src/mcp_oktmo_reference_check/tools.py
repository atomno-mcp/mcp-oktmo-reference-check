"""Инструменты MCP для сервиса ATOMNO."""

from typing import Annotated, Literal

from fastmcp import Context
from fastmcp.tools import ToolResult
from pydantic import Field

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
    request: Annotated[
        QueryRequest, Field(description="Фиксированная пара выпусков и строки вашего справочника.")
    ],
    ctx: Context,
    idempotency_key: Annotated[
        IdempotencyKey | None,
        Field(description="UUIDv4 исходной операции для повтора. По умолчанию создаётся новый."),
    ] = None,
    billing_source: Annotated[
        Literal["package"] | None,
        Field(description="Укажите package, если пользователь явно выбрал предоплаченный пакет."),
    ] = None,
) -> ToolResult:
    """Сверить до 100 записей собственного справочника с двумя фиксированными выпусками ОКТМО.

    Передайте внутренний ID, код, сохранённое название и версию каждой строки.
    Пару выпусков Росстата вернёт describe_contract. Ответ показывает совпадения,
    изменённые поля, отсутствие или неоднозначность и причины ручной проверки.
    Код-преемник и налоговые последствия проверяют отдельно.

    Требуется API-ключ. Новая успешная операция расходует квоту API. Для получения
    сохранённого результата без нового списания повторите тот же запрос с прежним
    idempotency_key, API-ключом и API-хостом.
    """
    client: DeliveryClient = ctx.lifespan_context["client"]
    result = await client.query(request, idempotency_key, billing_source=billing_source)
    return ToolResult(structured_content=result.model_dump(mode="json", exclude_unset=True))
