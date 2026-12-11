"""Проверки MCP-протокола и границы учётного API."""

import json
from uuid import UUID, uuid4

import httpx
import pytest
import respx
from fastmcp import Client

from mcp_oktmo_reference_check.client import QUERY_PATH
from mcp_oktmo_reference_check.config import DEFAULT_BASE_URL, ENV_PREFIX, Settings
from mcp_oktmo_reference_check.schemas import AFTER_VERSION, BEFORE_VERSION
from mcp_oktmo_reference_check.server import mcp

TOOL = "compare_oktmo_reference"
URL = DEFAULT_BASE_URL + QUERY_PATH
KEY = "atn_synthetic-test-only"


@pytest.fixture(autouse=True)
def configure_env(monkeypatch):
    monkeypatch.setenv(f"{ENV_PREFIX}_API_KEY", KEY)
    monkeypatch.delenv(f"{ENV_PREFIX}_BASE_URL", raising=False)


async def test_discovery_and_exact_replay(body, response):
    operation = str(uuid4())
    with respx.mock as api:
        api.post(URL).side_effect = [
            httpx.Response(200, json=response),
            httpx.Response(200, json=response, headers={"Idempotency-Replayed": "true"}),
            httpx.Response(200, json=response),
        ]
        async with Client(mcp) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
            assert set(tools) == {TOOL, "describe_contract"}
            inputs = tools[TOOL].inputSchema["properties"]
            assert set(inputs) == {"request", "idempotency_key", "billing_source"}
            assert "billing_source" not in tools[TOOL].inputSchema["required"]
            assert all(field["description"] for field in inputs.values())
            request_fields = inputs["request"]["properties"]
            entry_fields = request_fields["entries"]["items"]["properties"]
            assert all(
                entry_fields[name]["description"]
                for name in ("internal_id", "stored_name", "stored_version")
            )
            assert tools[TOOL].outputSchema["type"] == "object"
            info = (await client.call_tool("describe_contract")).structured_content
            assert info["path"] == QUERY_PATH
            assert info["before_version"] == BEFORE_VERSION
            assert info["after_version"] == AFTER_VERSION
            assert info["max_request_bytes"] == 65_536
            assert len(api.calls) == 0
            invalid = await client.call_tool(
                TOOL, {"request": body, "billing_source": "subscription"}, raise_on_error=False
            )
            assert invalid.is_error and len(api.calls) == 0
            reversed_body = dict(reversed(list(body.items())))
            selector = {"idempotency_key": operation, "billing_source": "package"}
            for args in (
                {"request": body, **selector},
                {"request": reversed_body, **selector},
                {"request": body},
            ):
                result = await client.call_tool(TOOL, args)
                assert result.structured_content == response

        assert len(api.calls) == 3
        first, replay, fresh = (call.request for call in api.calls)
        assert first.content == replay.content == fresh.content
        assert json.loads(first.content) == body
        assert first.headers.get_list("X-API-Key") == [KEY]
        assert first.headers.get_list("Idempotency-Key") == [operation]
        assert replay.headers.get_list("Idempotency-Key") == [operation]
        assert first.headers.get_list("X-Atomno-Billing-Source") == ["package"]
        assert replay.headers.get_list("X-Atomno-Billing-Source") == ["package"]
        assert "X-Atomno-Billing-Source" not in fresh.headers
        assert UUID(fresh.headers["Idempotency-Key"]).version == 4
        assert fresh.headers["Idempotency-Key"] != operation
        assert "Authorization" not in first.headers
        assert first.headers["Content-Type"] == "application/json"


async def test_absence_is_a_success_with_source(body, negative_response):
    with respx.mock as api:
        api.post(URL).respond(200, json=negative_response)
        async with Client(mcp) as client:
            result = await client.call_tool(TOOL, {"request": body})
        assert result.structured_content == negative_response
        assert len(api.calls) == 1


@pytest.mark.parametrize(
    ("status", "code", "message"),
    [
        (302, KEY, "Неожиданный ответ"),
        (400, "invalid_request", "отклонил параметры"),
        (401, KEY, "не принял ключ"),
        (403, "product_not_included", "Услуга недоступна по подписке"),
        (403, "wrong_storefront", "Ключ от другого кабинета"),
        (409, "idempotency_conflict", "уже использован с другим запросом"),
        (410, "result_expired", "Срок хранения результата операции истёк"),
        (429, "rate_day", "дневной лимит"),
        (429, "rate_period", "Исчерпан лимит"),
        (502, None, "Шлюз не получил ответ"),
        (503, "source_unavailable", "временно недоступны"),
        (503, "operation_in_progress", "ещё выполняется"),
    ],
)
async def test_http_errors_are_safe_without_retry(body, status, code, message):
    operation = str(uuid4())
    with respx.mock as api:
        reply = {"schema_version": "delivery-error/v1", "status": "error", "code": code}
        content = {"json": reply} if code else {"text": KEY}
        api.post(URL).respond(
            status, headers={"Location": "https://example.invalid/testing"}, **content
        )
        async with Client(mcp) as client:
            result = await client.call_tool(
                TOOL, {"request": body, "idempotency_key": operation}, raise_on_error=False
            )
        assert result.is_error
        error = result.content[0].text
        assert f"HTTP {status}" in error and message in error
        assert KEY not in error and operation in error
        assert len(api.calls) == 1


@pytest.mark.parametrize("issue", [False, 1, "true", None, "omitted"])
async def test_unaccounted_response_is_an_error(body, response, issue):
    if issue == "omitted":
        del response["billing_verified"]
    else:
        response["billing_verified"] = issue
    with respx.mock as api:
        api.post(URL).respond(200, json=response)
        async with Client(mcp) as client:
            result = await client.call_tool(TOOL, {"request": body}, raise_on_error=False)
        assert result.is_error
        assert "не соответствует контракту" in result.content[0].text
        assert len(api.calls) == 1


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (httpx.ReadTimeout, "Истекло время ожидания"),
        (httpx.ConnectError, "Не удалось получить ответ"),
    ],
)
async def test_network_failure_retains_operation(body, error, message):
    operation = str(uuid4())
    with respx.mock as api:
        api.post(URL).mock(side_effect=error(KEY))
        async with Client(mcp) as client:
            result = await client.call_tool(
                TOOL, {"request": body, "idempotency_key": operation}, raise_on_error=False
            )
        assert result.is_error
        assert message in result.content[0].text
        assert operation in result.content[0].text and KEY not in result.content[0].text
        assert len(api.calls) == 1


async def test_bad_schema_and_idempotency_are_local(body):
    with respx.mock as api:
        async with Client(mcp) as client:
            for args in (
                {"request": {**body, "schema_version": "wrong"}},
                {"request": body, "idempotency_key": "00000000-0000-1000-8000-000000000000"},
            ):
                result = await client.call_tool(TOOL, args, raise_on_error=False)
                assert result.is_error
                assert "HTTP" not in result.content[0].text
        assert len(api.calls) == 0


async def test_body_cap_counts_utf8_bytes(oversized_body):
    with respx.mock as api:
        async with Client(mcp) as client:
            result = await client.call_tool(TOOL, {"request": oversized_body}, raise_on_error=False)
        assert result.is_error
        assert "65536 байт UTF-8" in result.content[0].text
        assert len(api.calls) == 0


@pytest.mark.parametrize("value", ["", "bad_secret", "atn_\ninvalid"])
async def test_key_error_preserves_discovery(body, monkeypatch, value):
    monkeypatch.setenv(f"{ENV_PREFIX}_API_KEY", value)
    with respx.mock as api:
        async with Client(mcp) as client:
            assert len(await client.list_tools()) == 2
            assert not (await client.call_tool("describe_contract")).is_error
            result = await client.call_tool(TOOL, {"request": body}, raise_on_error=False)
        assert result.is_error
        assert f"{ENV_PREFIX}_API_KEY" in result.content[0].text
        if value:
            assert value not in result.content[0].text
        assert len(api.calls) == 0


@pytest.mark.parametrize(
    "url",
    [
        "http://cabinet.atomno-api.ru",
        "https://cabinet.atomno-api.ru.evil.example",
        "https://atn_hidden@cabinet.atomno-data.ru",
        "https://cabinet.atomno-data.ru/private",
        "https://cabinet.atomno-data.ru?query=1",
        "http://127.0.0.1:bad-port",
    ],
)
def test_unsafe_api_url_is_rejected(monkeypatch, url):
    monkeypatch.setenv(f"{ENV_PREFIX}_BASE_URL", url)
    with pytest.raises(ValueError) as exception:
        Settings.from_env()
    assert f"{ENV_PREFIX}_BASE_URL" in str(exception.value)
    assert url not in str(exception.value)


@pytest.mark.parametrize("url", ["https://cabinet.atomno-data.ru", "http://127.0.0.1:9999"])
def test_approved_api_url(monkeypatch, url):
    monkeypatch.setenv(f"{ENV_PREFIX}_BASE_URL", url)
    settings = Settings.from_env()
    assert settings.base_url == url
    assert KEY not in repr(settings)
