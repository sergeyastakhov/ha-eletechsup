# Tasks

## 1. Зависимость и версия

- [x] 1.1 `manifest.json`, `requirements_test.txt`, `tests/test_setup.py`, README и `docs/guide.md` → `eletechsup-modbus-library==0.18.2`; версия интеграции → `0.8.3`; новый `docs/releases/0.8.3.md` (исправление эха записи 26, требование библиотеки 0.18.2, pre-release). Проверка: пин совпадает везде.
- [x] 1.2 Временный прогон интеграции на локальной библиотеке 0.18.2 (editable) до публикации; после релиза библиотеки — проверка против PyPI. Проверка: импортируется 0.18.2.

## 2. Регрессия в интеграции

- [x] 2.1 `tests/test_diagnostics.py` и `tests/test_number.py`: `slow_probe` после записи 26 ставит регистр в 0 и бросает `ModbusProtocolError`; медленные сценарии проверяют `firmware: slow`, шаг 40 мс, настройки и отсутствие `last_error` об эхе. Проверка: на библиотеке 0.18.1 тесты падают с неизвестным вариантом, на 0.18.2 проходят.
- [x] 2.2 `docs/live-check.md`: строка про медленную 10IOAXX с эхом 0. Проверка: сценарий из спеки покрыт.

## 3. Проверки

- [x] 3.1 `ruff format --check`, `ruff check`, `mypy`, `pytest --cov`, `scripts/check_translations.py`, `scripts/check_text.py --working-tree`, `tools/check_marketplace.py`, `tools/release.py check --version 0.8.3 --pre-release`. Проверка: отчёт в конце задачи.
