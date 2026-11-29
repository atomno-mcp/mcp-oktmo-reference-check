<!-- mcp-name: io.github.atomno-mcp/mcp-oktmo-reference-check -->
# Сверка справочника ОКТМО

[![PyPI](https://img.shields.io/pypi/v/atomno-mcp-oktmo-reference-check)](https://pypi.org/project/atomno-mcp-oktmo-reference-check/)
[![CI](https://github.com/atomno-mcp/mcp-oktmo-reference-check/actions/workflows/ci.yml/badge.svg)](https://github.com/atomno-mcp/mcp-oktmo-reference-check/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Сверяет записи вашего справочника с двумя выпусками общероссийского классификатора территорий муниципальных образований (ОКТМО) Росстата. Показывает различия в исходных полях и объясняет, какие записи требуют ручной проверки.

## Подключение

Создайте ключ `atn_…` с доступом к услуге в [кабинете ATOMNO API](https://cabinet.atomno-api.ru/) или в [кабинете ATOMNO Data](https://cabinet.atomno-data.ru/). Передайте ключ только через окружение процесса MCP. Для ключа ATOMNO Data задайте адрес его кабинета через `MCP_OKTMO_REFERENCE_CHECK_BASE_URL`.

Установка из PyPI требует Python 3.11 или выше.

```bash
pip install atomno-mcp-oktmo-reference-check
atomno-mcp-oktmo-reference-check --help
```

Cursor использует `.cursor/mcp.json`, Claude Desktop — `claude_desktop_config.json`. Укажите в локальном файле ваш ключ вместо значения `ВАШ_КЛЮЧ_АТОМНО`. Для команды `uvx` нужен установленный uv. Если пакет установлен через pip, укажите `atomno-mcp-oktmo-reference-check` в поле `command` и уберите `args`.

```json
{
  "mcpServers": {
    "mcp-oktmo-reference-check": {
      "command": "uvx",
      "args": [
        "atomno-mcp-oktmo-reference-check"
      ],
      "env": {
        "MCP_OKTMO_REFERENCE_CHECK_API_KEY": "ВАШ_КЛЮЧ_АТОМНО"
      }
    }
  }
}
```

| Переменная | Назначение |
| --- | --- |
| `MCP_OKTMO_REFERENCE_CHECK_API_KEY` | Ключ выбранного кабинета с правом на услугу. Нужен для сверки. |
| `MCP_OKTMO_REFERENCE_CHECK_BASE_URL` | По умолчанию `https://cabinet.atomno-api.ru`. Для ключа ATOMNO Data используйте `https://cabinet.atomno-data.ru`. Loopback-адрес допускается для тестов. |
| `MCP_OKTMO_REFERENCE_CHECK_LOG_LEVEL` | По умолчанию `INFO`. Параметр `--log-level` имеет приоритет. |

Транспорт по умолчанию — stdio. Для локального Streamable HTTP запустите `atomno-mcp-oktmo-reference-check --transport http` и подключите клиент к `http://127.0.0.1:8000/mcp`. Для SSE используйте `--transport sse` и `http://127.0.0.1:8000/sse`. Сетевые транспорты слушают только loopback, поскольку вызовы используют права ключа из окружения процесса.

## Инструменты

| Имя | Что возвращает |
| --- | --- |
| `describe_contract` | Поддерживаемые версии, источник, поля контракта и ограничения. Запрос не обращается к API и не расходует квоту. |
| `compare_oktmo_reference` | Сверяет до 100 записей, возвращает совпадения до и после, изменённые поля и причины ручной проверки. |

Пример с публичной записью Росстата для Ирбитского. `internal_id` обозначает запись в вашем справочнике. Передайте в `compare_oktmo_reference` следующие аргументы.

```json
{
  "request": {
    "schema_version": "oktmo-delivery-request/v1",
    "before_version": "20260901T1609",
    "after_version": "20261001T1110",
    "entries": [
      {
        "internal_id": "example-irbit",
        "code": "65530000",
        "stored_name": "Ирбитский",
        "stored_version": "20260901T1609",
        "classifier_key": {
          "TER": "65",
          "KOD1": "530",
          "KOD2": "000",
          "KOD3": "000",
          "RAZDEL": "1"
        }
      }
    ]
  }
}
```

## Учёт и повтор

Каждый вызов сверки отправляет один запрос в API. API проверяет доступ к услуге и учитывает успешный новый запрос по квоте ключа. При ошибке MCP возвращает причину, а при неопределённом исходе сообщает ключ повтора. Чтобы повторить ту же операцию без повторного списания, передайте прежний `idempotency_key` в аргументах инструмента и сохраните тот же ключ API, адрес кабинета и тело `request`. Для новой операции используйте новый UUIDv4 в нижнем регистре или оставьте поле пустым. Период хранения результата определяется API. Клиент не повторяет запросы автоматически.

## Источник и границы

Сверка охватывает выпуски `20260901T1609` и `20261001T1110`. Ведущие нули сохраняются. В составной ключ входят `TER`, `KOD1`, `KOD2`, `KOD3` и `RAZDEL`. Контрольное число `KC` — отдельное поле. Совпадение названий само по себе не связывает разные коды. При исчезновении записи проверьте её вручную. Результат является справкой для проверки собственного справочника. Он не определяет налоги, не назначает преемников и не обновляет записи.

[Открытые данные Росстата об ОКТМО](https://rosstat.gov.ru/opendata/7708234640-oktmo).

Код клиента распространяется под [лицензией MIT](LICENSE). Условия использования данных указаны в `rights` ответа API.
