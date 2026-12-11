# Proposal

## Why

Библиотека `eletechsup-modbus-library` уже поддерживает N4AIA (8, 16 и 24 аналоговых входа), но
интеграция ещё не умеет добавлять эти модули: семейства нет в мастере, его профили не создают
сущностей, а зависимость закреплена на 0.10.0. N4AIA08 проверен на стенде; N4AIB16/N4AIC24
остаются документальными профилями библиотеки.

## What Changes

- Добавить семейство `n4aia` в `SUPPORTED_FAMILIES` и подпись в `strings.json`/`en.json`/`ru.json`.
- Создавать только аналоговые сенсоры N4AIA: 8/16/24 токовых каналов и один/два канала напряжения;
  никаких реле, дискретных входов и action.
- Показать Product ID, адрес, скорость, чётность и период автоотчёта как диагностику; числа
  коррекции создаются для читаемого коэффициента (disabled by default, как у R4D7G04).
- Разрешить address/baudrate/parity в настройках шины по фактам профиля: адрес применяется сразу,
  скорость и чётность — после перезапуска питания.
- Поднять зависимость до `eletechsup-modbus-library==0.11.0`, версию интеграции — до `0.5.0`.
- Добавить тесты мастера, сущностей, диагностики, bus settings и неизменности прежних семейств.

Существующие записи и сущности не меняются.

## Capabilities

### New Capabilities

- `eletechsup-n4aia`: поддержка семейства N4AIA в мастере, сущностях и диагностике.

### Modified Capabilities

Нет: общие контракты `eletechsup-family`, `eletechsup-analog`, `eletechsup-settings`,
`eletechsup-bus-settings` и `eletechsup-diagnostics` не переписываются; N4AIA использует их
существующие механизмы.

## Impact

- `const.py`, `config_flow.py`, `strings.json`, `translations/en.json`, `translations/ru.json`.
- `sensor.py`, `number.py` и `coordinator.py` — только если профиль/сущности требуют явной ветки;
  ожидается переиспользование существующих описаний.
- `manifest.json`, `pyproject.toml`, `requirements_test.txt`.
- README, `docs/entities.md`, `docs/live-check.md`, release notes `0.5.0`.
- Тесты: `test_n4aia.py` и обновления `test_setup.py`, `test_config_flow.py`,
  `test_translations.py`, `test_quality_scale.py`.

Сквозные требования: `conventions/modbus-transport`, `conventions/modbus-setup`,
`conventions/entity-availability`, `conventions/entity-identity`, `conventions/diagnostics`,
`conventions/localization`, `conventions/live-verification`. Quality Scale: Bronze/Silver/Gold
`docs-*`, `action-*` не меняются (action у N4AIA нет); `test-before-configure` и
`test-before-setup` закрываются существующим мастером и проверкой аналогового опроса.

## Extensibility

N4AIA добавляется как ещё одно семейство библиотеки: профили и Product ID живут в
`eletechsup-modbus-library`, а интеграция читает их через `profiles_for_family` и
`profile_for_product_id`. Следующая модель N4AIA или другое аналоговое семейство не требуют
перечисления моделей в платформах: число сенсоров и их ключи берутся из профиля. Существующие
семейства и их записи не затрагиваются.
