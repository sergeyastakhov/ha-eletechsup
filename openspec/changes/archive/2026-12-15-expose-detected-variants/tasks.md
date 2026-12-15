# Tasks

## 1. Диагностика: один раздел для определённых особенностей

- [x] 1.1 `diagnostics.py`: вынуть из `settings` свойства `firmware`, `return_time_step_ms`, `max_return_time_steps`, `max_return_time_ms` и положить их в `state`; `command_set` оставить в `state`; значения до определения не писать. Проверка: для 10IOAXX в `state`, для 25IO `command_set` в `state`, `settings` без этих полей.
- [x] 1.2 Тесты `tests/test_diagnostics.py`: быстрая и медленная прошивка — поля в `state`, не в `settings`; до определения — `firmware` отсутствует, шаг по умолчанию в `state`; пауза остаётся в `settings`. Проверка: каждый сценарий покрыт тестом.
- [x] 1.3 Обновить снимок `tests/snapshots/test_diagnostics.ambr`; проверить, что остальные снимки не изменились. Проверка: `pytest --snapshot-update` для нужного снимка и полный прогон.

## 2. Диагностические сущности на карточке

- [x] 2.1 `sensor.py`: добавить `EletechsupSensorDescription` для `firmware_variant` (10IOAXX) и `command_set` (25IO), категория «диагностика», `SensorDeviceClass.ENUM`, состояния `fast`/`slow` и `default`/`m0_shorted`, `entity_registry_enabled_default=False`; создать сущности по типу блока (`IOAXXSettingsBlock`, `DualCommandSetDigitalBlock`), значения брать из библиотеки 0.18.0 напрямую, без маппинга. Проверка: только у этих семейств, значение из уже определённого состояния.
- [x] 2.2 Переводы и иконки: `strings.json`, `translations/en.json`, `translations/ru.json`, `icons.json` — названия, состояния (`Default` и `M0 Shorted` как в официальном описании), `mdi:information`. Проверка: `scripts/check_translations.py`, тест иконок.
- [x] 2.3 Тесты: сущности отключены по умолчанию и имеют категорию «диагностика»; после включения показывают `fast`/`slow` и `default`/`m0_shorted` (в интерфейсе `Default`/`M0 Shorted`); до определения — `unknown`; у других семейств сущностей нет. Проверка: сценарии из спеки покрыты.
- [x] 2.4 `quality_scale.yaml`: дополнить `entity-disabled-by-default` и `diagnostics`; при необходимости `docs-supported-functions`. Проверка: статусы не меняются без причины.

## 3. Документация и версия

- [x] 3.1 Руководство `docs/guide.md`: строка о новых сущностях и обновлённое описание разделов файла диагностики; `docs/live-check.md`: строки про сущности и разделы `state`/`settings`. Проверка: семейства и разделы названы явно.
- [x] 3.2 Версия: `manifest.json` и `pyproject.toml` → `0.8.1`; новый `docs/releases/0.8.1.md` (новые сущности, перенос полей диагностики в `state`, официальные термины 25IO, что изменилось для существующих записей). Проверка: `tools/release.py check --pre-release` после архивации.
- [x] 3.3 `docs/entities.md`: добавить диагностические сущности определения в состав и таблицу идентификаторов. Проверка: описания совпадают с кодом.
- [x] 3.4 Зависимость: `manifest.json`, `requirements_test.txt`, `tests/test_setup.py`, README и `docs/guide.md` → `eletechsup-modbus-library==0.18.0`; библиотека 0.18.0 выпускается до интеграции. Проверка: пин совпадает везде, интеграция не содержит старых значений `commands`/`coils`.

## 4. Проверки

- [x] 4.1 `ruff format --check`, `ruff check`, `mypy`, `pytest --cov`, `scripts/check_translations.py`, `scripts/check_text.py --working-tree`, `tools/check_marketplace.py`. Проверка: отчёт в конце задачи.
