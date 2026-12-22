# Proposal

## Why

Библиотека `eletechsup-modbus-library` 0.19.0 уже опубликована и предоставляет публичное описание
числовых настроек: `SettingSpec` и `SettingsBlock.writable_fields()`. Интеграция всё ещё закрепляет
0.18.2 и повторяет пределы в `number.py`: отдельно разбирает `IOAXXSettingsBlock`, вычисляет предел
задержки по семейству и жёстко задаёт `0xFFFF` для таймаута. Из-за этого новое числовое семейство
потребует правок платформы, а описание и проверка могут разойтись с библиотекой.

## What Changes

- Зависимость интеграции: `eletechsup-modbus-library` **0.18.2 → 0.19.0** в `manifest.json`,
  `requirements_test.txt`, `tests/test_setup.py`, README и `docs/guide.md`. Версия интеграции —
  **0.8.4**; новый `docs/releases/0.8.4.md`.
- `number.py`: сущности задержки ответа и таймаута перезапуска создаются по наличию
  `return_time`/`timeout` в `SettingsBlock.writable_fields()`; `min`, `max`, `step` и единица
  берутся из `SettingSpec`. Для 10IOAXX описание читается после определения прошивки и показывает
  актуальный шаг 1 или 40 мс; ветки `IOAXXSettingsBlock`/`PTDNC04SettingsBlock` и жёсткий
  `0xFFFF` из платформы уходят.
- Запись значения между шагами остаётся обязанностью библиотеки: 0.19.0 приводит его к шагу
  (например, 210 мс при шаге 40 мс стало 200 мс). Интеграция больше не перехватывает
  `ValueError` для отдельного сообщения `invalid_step`; сущность показывает фактически сохранённое
  значение. Значения вне диапазона по-прежнему отклоняются формой до записи.
- Тесты интеграции проверяют границы и шаг числовых сущностей из `SettingSpec`, включая таймаут
  PTDNC04, медленную 10IOAXX и приведение значения к шагу; пин и версия интеграции проверяются
  тестами упаковки.
- Документация: README, руководство, `docs/releases/0.8.4.md` и строка живой проверки числовых
  сущностей описывают новую зависимость и поведение.

## Capabilities

### New Capabilities

- Нет новых capability.

### Modified Capabilities

- `eletechsup-bus-settings`: числовые сущности задержки ответа и таймаута получают диапазон, шаг
  и единицу из публичного `SettingSpec` библиотеки; отдельный сценарий фиксирует приведение
  значения между шагами и актуальность шага после определения прошивки 10IOAXX.

## Impact

- Код: `custom_components/eletechsup/number.py`, тесты `tests/test_number.py`,
  `tests/test_temperature.py`, `tests/test_setup.py`, манифест, зависимости и документация.
- Зависимость: `eletechsup-modbus-library==0.19.0`; библиотека уже выпущена. Порядок выпуска:
  библиотека **0.19.0**, затем интеграция **0.8.4**.
- Существующие записи, `unique_id`, категории, единицы и имена сущностей не меняются; пересоздавать
  записи не нужно. Платформа остаётся без собственного транспорта и получает `ModbusUnit` от
  интеграции `modbus`, как требует `conventions/modbus-transport`.
- Расширяемость: следующее семейство с задержкой ответа или таймаутом достаточно описать в
  библиотеке; если его `writable_fields()` содержит `return_time` или `timeout`, интеграция
  получает числовую сущность без правки семейственной ветки. Новые имена настроек по-прежнему
  требуют сущности и переводов, а семейства — записей в реестре библиотеки.
- Сквозные правила: `conventions/modbus-transport`, `conventions/entity-category`,
  `conventions/entity-translations`, `conventions/dependency-and-test-stack`,
  `conventions/pypi-packaging`, `conventions/release-gate`, `conventions/test-platform-matrix`,
  `conventions/single-source-values`. Quality Scale: изменение сохраняет выполненные
  `entity-category`, `entity-device-class`, `entity-disabled-by-default`, `entity-translations` и
  `strict-typing`; новых правил не закрывает.
