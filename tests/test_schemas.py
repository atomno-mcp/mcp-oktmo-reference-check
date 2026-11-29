import pytest
from pydantic import ValidationError

from mcp_oktmo_reference_check.schemas import QueryRequest


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("stored_name", " "),
        ("internal_id", "a\nb"),
        ("code", 1001000),
        ("classifier_key", None),
        (
            "classifier_key",
            {"TER": "11", "KOD1": "001", "KOD2": "000", "KOD3": "000", "RAZDEL": "1"},
        ),
    ],
)
def test_invalid_entry_rejected(body, field, value):
    body["entries"][0][field] = value
    with pytest.raises(ValidationError, match=field):
        QueryRequest.model_validate(body)


def test_classifier_key_preserves_leading_zero(body):
    body["entries"][0]["classifier_key"] = {
        "TER": "01",
        "KOD1": "001",
        "KOD2": "000",
        "KOD3": "000",
        "RAZDEL": "1",
    }
    assert QueryRequest.model_validate(body).model_dump(exclude_unset=True) == body


def test_duplicate_id_rejected(body):
    body["entries"].append(body["entries"][0].copy())
    with pytest.raises(ValidationError, match="internal_id"):
        QueryRequest.model_validate(body)
