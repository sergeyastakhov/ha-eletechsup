# Proposal

## Why

При добавлении PT21A01 мастер показывает «устройство отказалось читать Product ID», хотя у этого
семейства регистра Product ID нет и интеграция его не читает. Отказ приходит от проверочного чтения
аналогового блока, а текст сообщения привязан к Product ID и вводит в заблуждение: пользователь ищет
несуществующую проблему и не понимает, что устройство не похоже на выбранное семейство.

## What Changes

- Текст отказа при проверке связи SHALL зависеть от семейства: для семейства с Product ID — отказ
  чтения Product ID; для семейства без него — отказ проверочного чтения, с подсказкой проверить
  выбранное семейство и адрес.
- В `config_flow.py` выбирать ключ ошибки по `family.has_product_id`, а не один общий.
- Добавить переводы `device_refused_check` в `strings.json`, `en.json`, `ru.json`.
- Обновить тест причин отказа: отдельный сценарий для семейства без Product ID.
- Версия интеграции — 0.2.1, заметки релиза отдельным файлом.
- **Breaking:** нет, меняется только текст ошибки ветки без Product ID.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `eletechsup-setup`: текст отказа различает Product ID и проверочное чтение семейства без него.

## Impact

- `custom_components/eletechsup/config_flow.py` — ключ ошибки по семейству.
- `strings.json`, `translations/en.json`, `translations/ru.json` — новый ключ.
- `tests/test_config_flow.py` — сценарий отказа для семейства без Product ID.
- `manifest.json`, `pyproject.toml`, `docs/releases/0.2.1.md`.
