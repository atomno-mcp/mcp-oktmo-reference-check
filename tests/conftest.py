"""Синтетические данные для проверки ответа ОКТМО."""

import pytest

from mcp_oktmo_reference_check.schemas import AFTER_VERSION, BEFORE_VERSION


@pytest.fixture
def body():
    return {
        "schema_version": "oktmo-delivery-request/v1",
        "before_version": BEFORE_VERSION,
        "after_version": AFTER_VERSION,
        "entries": [
            {
                "internal_id": "mock-entry",
                "code": "01001000",
                "stored_name": "Условная запись",
                "stored_version": BEFORE_VERSION,
            },
        ],
    }


def source(version):
    return {
        "bytes": 1200,
        "complete": True,
        "etag": None,
        "finished_utc": "2026-10-01T12:00:30+00:00",
        "header": False,
        "http_status": 200,
        "last_modified": "Thu, 01 Oct 2026 11:10:00 GMT",
        "sha256": "a" * 64,
        "started_utc": "2026-10-01T12:00:00+00:00",
        "url": "https://example.invalid/test-only.csv",
        "validated_rows": 10,
        "version": version,
    }


def record(version, name):
    key = {"TER": "01", "KOD1": "001", "KOD2": "000", "KOD3": "000", "RAZDEL": "1"}
    return {
        "classifier_key": key,
        "code_representation": "01001000",
        "fields": {
            **key,
            "KC": "1",
            "NAME1": name,
            "Centrum": "",
            "NomDescr": "",
            "NomAkt": "",
            "Status": "",
            "DateUtv": "",
            "DateVved": "",
        },
        "record_id": f"test-{version}",
        "source_locator": {
            "logical_csv_record_no_header_1based": 1,
            "physical_line_end": 1,
            "physical_line_start": 1,
            "row_hash_encoding": "test-content",
            "row_sha256": "b" * 64,
            "source_sha256": "a" * 64,
            "source_version": version,
            "url": "https://example.invalid/test-only.csv",
        },
    }


@pytest.fixture
def response(body):
    old, new = "Условная запись", "Новая условная запись"
    return {
        "schema_version": "oktmo-delivery-result/v1",
        "status": "ok",
        "authorization_verified": True,
        "billing_verified": True,
        "limitations": ["Синтетические данные"],
        "rights": {"basis": "Тест", "source_url": "https://example.invalid"},
        "source_before": source(BEFORE_VERSION),
        "source_after": source(AFTER_VERSION),
        "affected_internal_ids": ["mock-entry"],
        "results": [
            {
                "input": body["entries"][0],
                "after_matches": [record(AFTER_VERSION, new)],
                "after_selected_record_ids": [f"test-{AFTER_VERSION}"],
                "automatic_reference_update": False,
                "before_matches": [record(BEFORE_VERSION, old)],
                "before_selected_record_ids": [f"test-{BEFORE_VERSION}"],
                "changes": {"NAME1": {"before": old, "after": new}},
                "comparison": "fields_changed",
                "legal_or_tax_determination": None,
                "manual_review_reasons": ["Сверить новое наименование"],
                "requires_manual_review": True,
                "stored_name_matches_stored_version": True,
                "successor_code": None,
            },
        ],
    }


@pytest.fixture
def negative_response(response):
    response["results"][0].update(
        after_matches=[],
        after_selected_record_ids=[],
        before_matches=[],
        before_selected_record_ids=[],
        changes={},
        comparison="not_found_in_selected_versions",
        stored_name_matches_stored_version=None,
    )
    return response


@pytest.fixture
def oversized_body(body):
    entry = body["entries"][0]
    body["entries"] = [
        {**entry, "internal_id": str(index), "stored_name": "Я" * 2048} for index in range(20)
    ]
    return body
