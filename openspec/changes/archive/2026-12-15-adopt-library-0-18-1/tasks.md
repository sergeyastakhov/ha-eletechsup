# Tasks

## 1. Зависимость и версия

- [x] 1.1 `manifest.json`, `requirements_test.txt`, `tests/test_setup.py`, README и `docs/guide.md` → `eletechsup-modbus-library==0.18.1`; версия интеграции → `0.8.2`; новый `docs/releases/0.8.2.md` (исправление определения прошивки при паузе, требование библиотеки 0.18.1, pre-release). Проверка: пин совпадает везде.
- [x] 1.2 Временный прогон интеграции на локальной библиотеке 0.18.1 (editable) до публикации; после релиза библиотеки — проверка против PyPI. Проверка: `eletechsup-modbus-library==0.18.1` импортируется из нужного источника.

## 2. Регрессия в интеграции

- [x] 2.1 `tests/test_diagnostics.py`: тест с паузой 100 мс и задержкой транспорта внутри чтения проверяет `state.firmware == "fast"`, шаг 1 мс, `settings.message_spacing_ms == 100` и сущность **Firmware variant** (`fast` после включения). Проверка: на библиотеке 0.18.1 проходит; на 0.18.0 детектирование по времени ошибочно даёт `slow`.
- [x] 2.2 Проверить, что тест не дублирует библиотечный: он проходит через настройку записи, диагностику и сенсор интеграции. Проверка: сценарий «Быстрая прошивка с паузой» покрыт.

## 3. Проверки

- [x] 3.1 `ruff format --check`, `ruff check`, `mypy`, `pytest --cov`, `scripts/check_translations.py`, `scripts/check_text.py --working-tree`, `tools/check_marketplace.py`, `tools/release.py check --version 0.8.2 --pre-release`. Проверка: отчёт в конце задачи.
