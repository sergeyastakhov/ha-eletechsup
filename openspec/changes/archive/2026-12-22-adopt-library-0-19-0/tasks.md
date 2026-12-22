# Tasks

## 1. Зависимость, версия и документация

- [x] 1.1 Поднять `eletechsup-modbus-library` до `0.19.0` в `custom_components/eletechsup/manifest.json`, `requirements_test.txt`, `tests/test_setup.py`, `README.md` и `docs/guide.md`; поднять версию интеграции до `0.8.4` в манифесте и `pyproject.toml`; добавить `docs/releases/0.8.4.md` с требованием библиотеки 0.19.0, `SettingSpec` и новым округлением задержки. Проверка: `pytest tests/test_setup.py` и `scripts/check_text.py --working-tree`.
- [x] 1.2 Обновить `docs/live-check.md` — строки числовых сущностей задержки и таймаута должны требовать границы из `SettingSpec`, шаг 10IOAXX по прошивке и приведение значения между шагами (210 мс при шаге 40 → 200 мс). Проверка: `scripts/check_text.py --working-tree`.
- [x] 1.3 Убедиться, что переводы и `docs/guide.md` не обещают удалённое сообщение `invalid_step`, а описание числовых сущностей соответствует фактическому поведению. Проверка: `scripts/check_translations.py` и `scripts/check_text.py --working-tree`.

## 2. Числовые сущности на SettingSpec

- [x] 2.1 В `custom_components/eletechsup/number.py` получать `spec.name → SettingSpec` из `settings.writable_fields()`, создавать `EletechsupReturnTime` по наличию `return_time`, а `EletechsupRestartTimeout` — по наличию `timeout`; удалить импорты и проверки `IOAXXSettingsBlock`/`PTDNC04SettingsBlock`. Проверка: `pytest tests/test_number.py tests/test_temperature.py`.
- [x] 2.2 Перевести `native_min_value`, `native_max_value`, `native_step` и `native_unit_of_measurement` обеих числовых сущностей на `SettingSpec`; у `EletechsupReturnTime` читать актуальное описание `return_time` из `writable_fields()` при вычислении свойств, чтобы после определения прошивки 10IOAXX шаг стал 40 мс, а у быстрой — 1 мс. Проверка: тесты `test_a_family_with_a_coarser_step_scales_the_bounds`, `test_a_slow_firmware_sets_a_coarse_step` и новые проверки границ таймаута и `SettingSpec`.
- [x] 2.3 Убрать из `async_set_native_value` перехват `ValueError` для `invalid_step`; оставить обработку `ValueOutOfRangeError` (как `EletechsupError`) через `write_error`. В `tests/test_number.py` заменить ожидание ошибки для 210 мс на сценарий приведения к 200 мс (пять шагов 40 мс), а в `tests/test_temperature.py` добавить проверку `min`, `max`, `step` и единицы таймаута из `SettingSpec`. Проверка: `pytest tests/test_number.py tests/test_temperature.py`.
- [x] 2.4 Добавить или уточнить интеграционные тесты, показывающие, что сущность создаётся по `writable_fields()`, timeout имеет 0…65535 с шагом 1 и что значение вне диапазона по-прежнему отклоняется формой без записи. Проверка: `pytest tests/test_number.py tests/test_temperature.py` и `pytest --cov=custom_components/eletechsup --cov-report=term-missing`.

- [x] 2.5 После обновления тестов и документации выполнить `ruff format --check .`, `ruff check .`, `mypy custom_components scripts`, `python -m pytest --cov=custom_components/eletechsup --cov-report=term-missing`, `scripts/check_translations.py`, `scripts/check_text.py --working-tree` и из корня рабочего пространства `python tools/check_marketplace.py`. Проверка: все команды завершаются успешно; отчёт приложить к итогу реализации.

## Workflow follow-up

- После выпуска интеграции владельцем проверить на живом Home Assistant и добавить отчёт в `docs/live-checks/`.
- Заархивировать change после прохождения релизного гейта и проверки.
