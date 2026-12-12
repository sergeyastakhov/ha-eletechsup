# Proposal

## Why

Библиотека `eletechsup-modbus-library` 0.12.0 уже поддерживает N43VD04, но интеграция его не
предлагает: семейства нет в мастере, а зависимость закреплена на 0.11.0. Версия 10 В проверена на
стенде; без поддержки в Home Assistant модуль не даёт ни одного сенсора.

## What Changes

- Добавить семейство `n43vd04` в `SUPPORTED_FAMILIES` и подписи в `strings.json`,
  `translations/en.json`, `translations/ru.json`.
- Создавать четыре сенсора напряжения `V1–V4`; версии `N43VD04 5 V`, `10 V` и `20 V` выбираются по
  маркировке, Product ID и варианта нет. Реле, дискретных входов, `binary_sensor` и action нет.
- Создавать четыре числа коррекции (configuration, disabled by default), потому что коэффициент
  читается обратно; устройство применяет его само.
- Показывать только реально существующую диагностику: адрес и скорость. Product ID, чётность,
  автоотчёт и режим связи отсутствуют.
- Разрешить в настройках шины адрес и скорость; адрес применяется сразу, скорость — после
  перезапуска. Чётности в диалоге нет.
- Проверять связь аналоговым опросом: у семейства нет цифрового состояния.
- Поднять зависимость до `eletechsup-modbus-library==0.12.0`, версию интеграции — до `0.6.0`.
- Добавить тесты мастера, сенсоров, коррекций, диагностики, bus settings, недоступности и отсутствия
  action.

Существующие записи и сущности не меняются.

## Capabilities

### New Capabilities

- `eletechsup-n43vd04`: поддержка четырёхканального измерителя N43VD04 в мастере, сущностях,
  диагностике и настройках шины.

### Modified Capabilities

Нет: общие контракты `eletechsup-family`, `eletechsup-analog`, `eletechsup-settings`,
`eletechsup-bus-settings` и `eletechsup-diagnostics` не переписываются.

## Impact

- `const.py`, `config_flow.py`, `strings.json`, `translations/en.json`, `translations/ru.json`.
- `sensor.py`, `number.py`, `coordinator.py` — только если профиль требует явной ветки; ожидается
  переиспользование существующих описаний.
- `manifest.json`, `pyproject.toml`, `requirements_test.txt`.
- README, `docs/entities.md`, `docs/live-check.md`, release notes `0.6.0`.
- Тесты: `test_n43vd04.py` и обновления `test_setup.py`, `test_config_flow.py`,
  `test_translations.py`, `test_quality_scale.py`.

Сквозные требования: `conventions/modbus-transport`, `conventions/modbus-setup`,
`conventions/entity-availability`, `conventions/entity-identity`, `conventions/diagnostics`,
`conventions/localization`, `conventions/live-verification`. Quality Scale: меняются `docs-*` и
`test-*`; `action-*` не применимы, потому что у N43VD04 нет выходов.

## Extensibility

N43VD04 добавляется как ещё одно семейство библиотеки: три профиля и их диапазоны живут в
`eletechsup-modbus-library`, а интеграция читает их через `profiles_for_family`. Платформы не
перечисляют модели и не задают число каналов константой. Следующая модель N43VD04 или другое
аналоговое семейство не меняют существующие записи; новое семейство — новые профили и, при
необходимости, новые компоненты библиотеки.
