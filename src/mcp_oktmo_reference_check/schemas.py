"""Типы запроса, ответа API и справки MCP."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema

IdempotencyKey = Annotated[
    str,
    Field(
        strict=True,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
        description="Канонический UUIDv4 в нижнем регистре для повтора той же операции.",
    ),
]


class WireModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class DeliveryError(WireModel):
    schema_version: Literal["delivery-error/v1"]
    status: Literal["error"]
    code: str


class SourceReference(WireModel):
    name: str
    url: str


class ContractDescription(WireModel):
    method: Literal["POST"] = "POST"
    path: str
    request_schema_version: str
    response_schema_version: str
    before_version: str
    after_version: str
    max_request_bytes: int
    api_key_env: str
    source: SourceReference
    limits: list[str]


class AccountedResponse(WireModel):
    limitations: list[str]
    authorization_verified: Literal[True]
    billing_verified: Literal[True]

    @field_validator("authorization_verified", "billing_verified", mode="before")
    @classmethod
    def require_true(cls, value: object) -> object:
        if value is not True:
            raise ValueError("API не подтвердил авторизацию или учёт операции.")
        return value


BEFORE_VERSION = "20260901T1609"
AFTER_VERSION = "20261001T1110"
REQUEST_SCHEMA_VERSION = "oktmo-delivery-request/v1"
RESPONSE_SCHEMA_VERSION = "oktmo-delivery-result/v1"
DATASET_URL = "https://rosstat.gov.ru/opendata/7708234640-oktmo"
MAX_ENTRIES = 100

OktmoVersion = Literal["20260901T1609", "20261001T1110"]
OktmoCode = Annotated[
    str,
    Field(
        pattern=r"^(?:[0-9]{8}|[0-9]{11})$",
        description="Код из 8 или 11 цифр, включая начальные нули.",
    ),
]


class ClassifierKey(WireModel):
    """Составной ключ строки классификатора."""

    TER: Annotated[str, Field(pattern=r"^[0-9]{2}$")]
    KOD1: Annotated[str, Field(pattern=r"^[0-9]{3}$")]
    KOD2: Annotated[str, Field(pattern=r"^[0-9]{3}$")]
    KOD3: Annotated[str, Field(pattern=r"^[0-9]{3}$")]
    RAZDEL: Annotated[str, Field(pattern=r"^[0-9]$")]


class ReferenceEntry(WireModel):
    """Запись из сравниваемого справочника пользователя."""

    internal_id: Annotated[
        str,
        Field(min_length=1, max_length=128, description="Уникальный ID строки вашего справочника."),
    ]
    code: OktmoCode
    stored_name: Annotated[
        str,
        Field(
            min_length=1, max_length=2048, description="Наименование, сохранённое у этой строки."
        ),
    ]
    stored_version: Annotated[
        OktmoVersion, Field(description="Выпуск, которому соответствует сохранённое наименование.")
    ]
    classifier_key: Annotated[
        ClassifierKey | SkipJsonSchema[None],
        Field(
            description="Точный составной ключ строки Росстата, если он известен. Поле можно опустить."
        ),
    ] = None

    @field_validator("internal_id", "stored_name")
    @classmethod
    def check_visible_text(cls, value: str) -> str:
        if not value.strip() or any(ord(character) < 32 for character in value):
            raise ValueError("Укажите непустой текст без управляющих символов.")
        return value

    @field_validator("classifier_key", mode="before")
    @classmethod
    def check_optional_key(cls, value: object) -> object:
        if value is None:
            raise ValueError("Опустите classifier_key, если составной ключ неизвестен.")
        return value

    @model_validator(mode="after")
    def check_key_matches_code(self) -> "ReferenceEntry":
        if self.classifier_key is not None:
            key = self.classifier_key
            code = key.TER + key.KOD1 + key.KOD2
            if key.KOD3 != "000":
                code += key.KOD3
            if self.code != code:
                raise ValueError("classifier_key не соответствует полю code.")
        return self


class QueryRequest(WireModel):
    """Тело запроса услуги сверки ОКТМО."""

    schema_version: Annotated[
        Literal["oktmo-delivery-request/v1"], Field(description="Версия формата запроса сверки.")
    ]
    before_version: Annotated[
        Literal["20260901T1609"],
        Field(description="Ранний выпуск Росстата от 1 сентября 2026 года."),
    ]
    after_version: Annotated[
        Literal["20261001T1110"],
        Field(description="Поздний выпуск Росстата от 1 октября 2026 года."),
    ]
    entries: Annotated[
        list[ReferenceEntry],
        Field(
            min_length=1,
            max_length=MAX_ENTRIES,
            description="Строки справочника для сверки. У каждой свой internal_id.",
        ),
    ]

    @field_validator("entries")
    @classmethod
    def check_unique_ids(cls, entries: list[ReferenceEntry]) -> list[ReferenceEntry]:
        if len({entry.internal_id for entry in entries}) != len(entries):
            raise ValueError("В entries у каждой записи должен быть уникальный internal_id.")
        return entries


class SourceSnapshot(WireModel):
    bytes: int
    complete: bool
    etag: None
    finished_utc: str
    header: bool
    http_status: int
    last_modified: str
    sha256: str
    started_utc: str
    url: str
    validated_rows: int
    version: str


class SourceLocator(WireModel):
    logical_csv_record_no_header_1based: int
    physical_line_end: int
    physical_line_start: int
    row_hash_encoding: str
    row_sha256: str
    source_sha256: str
    source_version: str
    url: str


class RecordKey(WireModel):
    TER: str
    KOD1: str
    KOD2: str
    KOD3: str
    RAZDEL: str


class RecordFields(RecordKey):
    KC: str
    NAME1: str
    Centrum: str
    NomDescr: str
    NomAkt: str
    Status: str
    DateUtv: str
    DateVved: str


class SourceRecord(WireModel):
    classifier_key: RecordKey
    code_representation: str
    fields: RecordFields
    record_id: str
    source_locator: SourceLocator


class FieldChange(WireModel):
    before: str
    after: str


ChangedField = Literal[
    "TER",
    "KOD1",
    "KOD2",
    "KOD3",
    "KC",
    "RAZDEL",
    "NAME1",
    "Centrum",
    "NomDescr",
    "NomAkt",
    "Status",
    "DateUtv",
    "DateVved",
]


class ReferenceComparison(WireModel):
    after_matches: list[SourceRecord]
    after_selected_record_ids: list[str]
    automatic_reference_update: bool
    before_matches: list[SourceRecord]
    before_selected_record_ids: list[str]
    changes: dict[ChangedField, FieldChange]
    comparison: Literal[
        "fields_changed",
        "unchanged",
        "absent_in_after",
        "not_present_before",
        "ambiguous",
        "not_found_in_selected_versions",
        "key_identity_differs",
    ]
    input: ReferenceEntry
    legal_or_tax_determination: None
    manual_review_reasons: list[str]
    requires_manual_review: bool
    stored_name_matches_stored_version: bool | None
    successor_code: None


class SourceRights(WireModel):
    basis: str
    source_url: str


class AccountedResult(AccountedResponse):
    affected_internal_ids: list[str]
    results: list[ReferenceComparison]
    rights: SourceRights
    schema_version: Literal["oktmo-delivery-result/v1"]
    source_after: SourceSnapshot
    source_before: SourceSnapshot
    status: str
