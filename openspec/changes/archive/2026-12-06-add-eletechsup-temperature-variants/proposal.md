# Proposal

## Why

Интеграция ещё не знает аппаратных вариантов температурных считывателей: библиотека 0.8.0 описывает
каждый документированный диапазон отдельным профилем (`PT21A01 A`, `PTDNC04 B`), а тип датчика — обычным
вариантом профиля (`PT100`/`PT1000`). Пока интеграция не проводит это через мастер, запись и сущности,
пользователь не видит номинальный диапазон и не может отличить показание вне рабочего диапазона от
обычного значения; при этом старый код обращается к удалённым API библиотеки и не запускается.

## What Changes

- Мастер SHALL показывать профили диапазонов как модели (`PT21A01 A/B`, `PTA9B01 A/B`, `PTDNC04 A/B`)
  и спрашивать вариант, если профиль его объявляет (у PTDNC04 — `PT100`/`PT1000`). Отдельного выбора
  типа датчика нет: это тот же вариант.
- Шаг модели SHALL показываться, если в семействе больше одного профиля **или** профиль объявляет
  вариант; у клона PTA9B01 нет ни того, ни другого, поэтому шаг по-прежнему пропускается.
- Данные записи SHALL хранить имя профиля (с диапазоном) и выбранный вариант. Запись без варианта,
  когда профиль его требует, не запускается и получает сообщение «добавьте модуль заново».
- Аналоговый сенсор SHALL показывать `nominal_min`, `nominal_max` и `out_of_range`, если канал
  объявляет пределы; это работает для температуры, тока и напряжения одинаково. Доступность, история
  и статистика MUST NOT меняться, ремонт MUST NOT создаваться.
- Диагностика SHALL показывать выбранный вариант рядом с профилем; отдельного поля типа датчика нет.
- Поднять пин `eletechsup-modbus-library` до 0.8.0; версия интеграции остаётся 0.2.0 (общий выпуск со
  считывателями).
- **Breaking:** нет. Записи 10IOAXX и R4D7G04 не затрагиваются; записи температурных семейств в
  0.2.0 ещё не выпущены, миграция не нужна.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `eletechsup-setup`: профиль диапазона выбирается как модель, вариант спрашивается по профилю.
- `eletechsup-family`: данные записи хранят профиль с диапазоном и вариант.
- `eletechsup-diagnostics`: выгрузка показывает вариант профиля.
- `eletechsup-analog`: аналоговый сенсор показывает номинальные пределы канала и признак выхода.

## Impact

- `custom_components/eletechsup/config_flow.py` — профили диапазонов, вариант без отдельного типа.
- `custom_components/eletechsup/const.py` — без ключа типа датчика (удаляется `CONF_SENSOR_TYPE`).
- `custom_components/eletechsup/__init__.py` — объект устройства без `sensor_type`.
- `custom_components/eletechsup/sensor.py` — атрибуты пределов из `AnalogChannel`.
- `custom_components/eletechsup/diagnostics.py` — вариант вместо типа датчика.
- `custom_components/eletechsup/manifest.json` — пин `eletechsup-modbus-library==0.8.0`.
- `strings.json`, `translations/en.json`, `translations/ru.json`, README, `docs/entities.md`,
  `docs/live-check.md`, `quality_scale.yaml`, тесты.

Зависит от библиотечного изменения `replace-temperature-ranges-with-profiles` (0.8.0) и от
`add-eletechsup-temperature-readers`: считыватели дают сенсоры, это изменение — профили диапазонов и
пределы каналов. Сквозные правила: `entity-availability` (признак не делает сенсор недоступным),
`entity-identity` (идентификаторы не меняются), `localization`, `test-design`, `diagnostics`.
Quality scale: `config-flow`, `config-flow-test-coverage`, `entity-translations`,
`docs-supported-devices`, `docs-supported-functions`, `docs-known-limitations`.
