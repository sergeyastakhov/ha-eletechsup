# Proposal

## Why

Библиотека `eletechsup-modbus-library` 0.10.0 поддерживает семейство RYR — 4/8/16/32 реле без
входов, с командными регистрами и DIP-адресом/скоростью. Интеграция закреплена на 0.9.1 и не
предлагает RYR в мастере, поэтому пользователь не может добавить эти реле, хотя платформа `switch`
уже строит сущности по числу выходов профиля. Дополнительно диалог параметров шины сейчас всегда
предлагает запись скорости, а у RYR скорость задаётся переключателями и библиотека отказывает в её
записи.

## What Changes

- Поднять зависимость до `eletechsup-modbus-library==0.10.0`, версия интеграции — 0.4.0.
- Добавить `ryr` в `SUPPORTED_FAMILIES` и подписи в переводы. Модели `RYR404A` (4), `RYR408B` (8),
  `RYR416C` (16), `RYR432D` (32) выбираются по маркировке: Product ID у семейства нет. 432D
  документирован, но на живом модуле не проверялся.
- Создавать по одному `switch` на реле профиля; входов у семейства нет, поэтому `binary_sensor`
  не создаются. Включение и выключение остаются записью одной катушки, соседние реле не меняются.
- В диалоге параметров шины не показывать скорость, если семейство объявляет её незаписываемой
  (`baudrate_writable=False`). Для RYR остаётся только чётность; адрес и скорость не пишутся,
  подтверждение и предупреждение о перезапуске питания сохраняются.
- Добавить action `eletechsup.send_digital_output_command` с `target` по устройству, полями
  `channel` (1-based), `command` (`on`, `off`, `toggle`, `interlock`, `momentary`, `delay`,
  `all_on`, `all_off`) и `delay_seconds` (0–255 только для `delay`). Action покрывает команды,
  которым не нужна отдельная сущность, и не плодит десятки кнопок на 32 канала.
- Для RYR: задержка ответа — `number` 0…1000 мс с шагом 40 мс; режима связи, автоотчёта,
  калибровки, Product ID и `select` нет. Диагностика показывает адрес, скорость и чётность из
  настроек, маску выходов и сырой дамп.
- Существующие семейства, записи, сущности и `unique_id` не меняются — **BREAKING** нет.

## Capabilities

### New Capabilities

- `eletechsup-commands`: action для команд цифровых выходов, его поля, проверки, ошибки и
  ограничения по семействам.

### Modified Capabilities

- `eletechsup-setup`: RYR в списке семейств и выбор четырёх моделей по маркировке без Product ID.
- `eletechsup-io`: RYR — только реле, без входов; число `switch` берётся из профиля.
- `eletechsup-bus-settings`: скорость, задаваемая переключателями, не предлагается к записи;
  для RYR пишется только чётность.
- `eletechsup-diagnostics`: диагностика RYR без Product ID и автоотчёта, с адресом, скоростью,
  чётностью и маской выходов.
- `eletechsup-family`: профиль объявляет записываемость скорости, и диалог настроек следует этому
  признаку.

## Impact

- `manifest.json`, `requirements_test.txt` — библиотека 0.10.0; `version` интеграции 0.4.0.
- `const.py`, `config_flow.py` — RYR в мастере; `options_flow` учитывает `baudrate_writable`.
- `coordinator.py` — запись только чётности, метод для команды цифрового выхода.
- `__init__.py`, `services.yaml`, `strings.json`, `translations/en.json`, `translations/ru.json` —
  регистрация и тексты action.
- `switch.py`, `sensor.py`, `number.py` — проверка сущностей RYR без правок под модель.
- README, `docs/entities.md`, `quality_scale.yaml`, заметки релиза 0.4.0, тесты мастера, сущностей,
  параметров шины, диагностики, action и переводов.

Сквозные правила: `modbus-transport`, `entity-identity`, `entity-availability`, `localization`,
`diagnostics`, `test-design`, `dependency-and-test-stack`, `marketplace-packaging`,
`human-actions`. Quality scale: `config-flow`, `config-flow-test-coverage`, `test-before-configure`,
`test-before-setup`, `action-setup`, `action-exceptions`, `entity-device-class`,
`entity-translations`, `test-coverage`, `docs-actions`, `docs-supported-devices`,
`docs-supported-functions`, `docs-known-limitations`.

Библиотека: `eletechsup-modbus-library==0.10.0`; её публичный API команд — `DOControlCommand` и
`async_send_digital_output_command()`. Следующие командные семейства (25IO) добавляются своим
маппингом в библиотеке и используют тот же action без правок платформ; следующие модели RYR —
строкой в реестре библиотеки и подписью в переводах.
