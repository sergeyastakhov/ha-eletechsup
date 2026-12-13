# Design

## Context

`eletechsup-modbus-library` 0.15.0 переписала объект устройства: вместо плоского набора методов и
снимка настроек — блоки (`digital`, `analog`, `pwm`, `settings`, `service`) и каналы-объекты, а
настройки — иерархия блоков, где возможности семейства видны по типу блока. Контракт библиотеки
описан в её собственном корне
(`libraries/eletechsup-modbus-library/openspec/specs/eletechsup-modbus-device/spec.md`), история
изменения — в её `CHANGELOG.md`; здесь контракт не пересказывается, а показывается, что интеграция
вызывает.

Интеграция закреплена на 0.12.0 и обращается к удалённым именам (`Layout`, `SettingsSnapshot`,
`variant`, `async_update_*`, `async_set_*`, `async_write_*`, `digital_output()`, `analog_input()`,
`correction()`, `pwm_frequency()`, `pwm_duty()`). Задача — привести её к фактическому API, не меняя
поведения Home Assistant. Мотивация — `proposal.md`, требования — в дельтах спецификаций.

Транспорт не меняется: юнит по-прежнему берётся у интеграции `modbus` в `async_setup_entry`
(`async_get_unit`), временный — в мастере (`async_get_temporary_unit`). Своего соединения у
интеграции нет, и это изменение его не добавляет.

## Goals / Non-Goals

**Goals:**

- Интеграция запускается и работает на `eletechsup-modbus-library==0.15.0`.
- Состав сущностей, `unique_id`, категории, единицы, доступность и способы записи остаются прежними.
- Набор кадров на опрос не растёт: блок связи — каждый опрос, `analog` — каждый опрос, коррекции —
  отдельным чтением, `settings` — раз в минуту, как и раньше.

**Non-Goals:**

- Новые устройства, семейства и платформы (ШИМ, платформа `number` для частоты и скважности).
- Правка библиотеки протокола: у неё свой корень и своё изменение.
- Новые поля настроек и новые действия.
- Смена схемы данных записи.

## Decisions

### Опрос идёт по блокам, а не по методам устройства

Блок связи — тот, что доказывает, что модуль жив: `digital`, если семейство его создаёт, иначе
`analog`. Остальные блоки читаются своим чередом, и их отказ не делает запись недоступной.

```python
async def _async_update_data(self) -> None:
    liveness = self._liveness_block()           # digital или analog
    if not await self._async_poll_liveness(liveness):
        return                                  # терпим одиночные потери до порога
    if self.device.analog is not None and self.device.analog is not liveness:
        await self._async_update_analog()       # отказ = недоступны только аналоговые сущности
    await self._async_update_corrections()      # analog.async_update_corrections()
    await self._async_update_settings()         # settings.async_update() раз в SETTINGS_EVERY
```

| Блок | Что доказывает | Как читается | Что при отказе |
|---|---|---|---|
| `digital` | связь у 10IOAXX, R4D7G04, RYR | `async_update(device.digital)` | порог из трёх опросов → `UpdateFailed` |
| `analog` | связь у измерительных семейств | `async_update(device.analog)` | то же, если блок связи; иначе только `analog_ok = False` |
| `analog` (коррекции) | ничего | `device.analog.async_update_corrections()` | значения коррекций остаются прежними |
| `settings` | ничего (связь уже доказана) | `device.settings.async_update()` | прежние значения, состав сущностей не меняется |
| `service` | не опрашивается | — | — |

`device.async_update()` без аргументов (все блоки сразу) в опросе не используется: он прочитал бы
настройки на каждом цикле и утроил бы трафик. Он остаётся запасным путём для семейства, у которого
нет ни цифрового, ни аналогового блока, — сегодня мастер таких семейств не предлагает.

Проверка связи в мастере читает только блок `settings`: он есть у всех одиннадцати семейств — у
девяти это окно `0x00F7–0x00FF` или его вариант, у `PTA9B01` и клона компактная карта `0x0000–0x0006`, —
поэтому выбор блока не зависит от профиля и не требует перебора. Тот же блок мастер читает и дальше,
для проверки Product ID и параметров связи. Для мастера важно, что модуль отвечает, а не какое
состояние показывать.

### Отсутствующий блок — отсутствие сущностей

Блок, которого у семейства нет, — `None`, а не заглушка. Платформа спрашивает блок, а не профиль:

| Семейство | `digital` | `analog` | `settings` | `service` |
|---|---|---|---|---|
| `10ioaxx` | да | — | да | — |
| `ryr` | да | — | да | — |
| `r4d7g04` | да | да | да | — |
| `n4aia`, `n4via02`, `n43vd04` | — | да | да | только `n4via02` |
| `pt21a01`, `pta9b01`, `pta9b01_clone`, `ptdnc04` | — | да | да | — |

Отсюда: у `10ioaxx` нет аналоговых сенсоров и чисел коррекции, у PT-семейств нет реле и входов.
Число каналов внутри блока по-прежнему даёт профиль — `device.digital.outputs`,
`device.analog.inputs`, и платформы не содержат перечислений моделей.

### Возможности настроек видны по типу блока

Блок настроек — класс, и настройка, которой нет у большинства семейств, объявлена наследником.
Интеграция не ищет поля по имени и не выводит состав сущностей из данных: она проверяет тип блока.
Это статический признак, поэтому неудачное чтение окна настроек не меняет ни загрузку записи, ни
набор сущностей.

| Семейство | Класс блока настроек | Что он добавляет | Сущности, зависящие от типа |
|---|---|---|---|
| `10ioaxx` | `IOAXXSettingsBlock(RelationSettingsBlock, AutoReportSettingsBlock)` | режим связи, период автоотчёта | `select` режима, сенсор периода |
| `r4d7g04` | `R4D7G04SettingsBlock(RelationSettingsBlock, DualAutoReportSettingsBlock)` | режим связи, два периода | `select` режима, сенсоры аналогового и дискретного периода |
| `pt21a01` | `PT21A01SettingsBlock(AutoReportSettingsBlock)` | единица температуры, период автоотчёта | `select` единицы, сенсор периода |
| `ptdnc04` | `PTDNC04SettingsBlock(AutoReportSettingsBlock)` | разрешение, таймаут перезапуска, период автоотчёта | `select` разрешения, число таймаута, сенсор периода |
| `n4aia`, `n4via02`, `pta9b01`, `pta9b01_clone` | `AutoReportSettingsBlock` | период автоотчёта | сенсор периода |
| `n43vd04`, `ryr` | `SettingsBlock` | ничего | — |

Правила платформ:

- `eletechsup_modbus_library.families.family_pt21a01.PT21A01SettingsBlock` — `select` единицы
  температуры;
- `…family_ptdnc04.PTDNC04SettingsBlock` — `select` разрешения и число таймаута перезапуска;
- `RelationSettingsBlock` — `select` режима связи;
- `DualAutoReportSettingsBlock` → сенсоры `auto_report_ai` и `auto_report_di`, иначе
  `AutoReportSettingsBlock` → сенсор `auto_report`. Проверять надо двойной блок первым: он наследник
  одиночного, а в карте R4D7G04 общего поля `auto_report` нет;
- остальные сущности настроек (Product ID, адрес, скорость, чётность, задержка) объявлены базовым
  блоком и создаются у каждого семейства с блоком настроек, но три из них следуют за фактами
  описания семейства: Product ID — `has_product_id`, чётность — непустые `parity_codes`, задержка —
  `has_return_time`. Так у PTA9B01 и клона числа задержки нет, как и сегодня: базовый блок объявляет
  `return_time_ms` у всех, а флаг семейства говорит, есть ли регистр в карте.

### Настройки: типизированные сеттеры вместо записи по имени поля

Запись одного слова по имени поля новая библиотека не предоставляет. Единица температуры,
разрешение и таймаут перезапуска пишутся типизированными сеттерами, а значение берётся из
типизированного свойства:

| Сущность | Член блока | Запись |
|---|---|---|
| единица температуры PT21A01/PT22B01 | `settings.temperature_unit: TemperatureUnit \| None` | `set_temperature_unit(TemperatureUnit)` |
| разрешение PTDNC04 | `settings.resolution: TemperatureResolution \| None` | `set_resolution(TemperatureResolution)` |
| таймаут перезапуска PTDNC04 | `settings.timeout: int \| None` | `set_timeout(seconds)` |
| режим связи | `settings.relation: RelationMode \| None` | `set_relation(RelationMode)` |
| задержка ответа | `settings.return_time_ms` | `set_return_time(ms)` |
| периоды автоотчёта | `auto_report_seconds`, `auto_report_ai_seconds`, `auto_report_di_seconds` | `set_auto_report`, `set_auto_report_ai`, `set_auto_report_di` |

Сеттеры принимают перечисление, а не код: `select` держит в опциях сами члены `TemperatureUnit` и
`TemperatureResolution`, поэтому приведение `int` ↔ `str` живёт в одном месте платформы. Проверку
значения, кадр, чтение окна обратно и `ValueNotStoredError` делает библиотека, а координатор
переводит ошибку в сообщение пользователю. Своя проверка «записал и прочитал» из
`_async_write_setting` удаляется вместе с ней.

Ремонт автоотчёта тоже становится типизированным: для двойного блока исправление пишет ноль в
`set_auto_report_ai` и `set_auto_report_di`, для одиночного — в `set_auto_report`. Проглатывать
`UnsupportedOperationError` больше не нужно: тип блока говорит, какие сеттеры существуют, и ни одного
лишнего кадра не уходит.

### Коррекции читаются отдельным запросом

`analog.async_update_corrections()` вызывается, когда семейство объявляет коррекцию и её чтение
(`family.correction is not None and family.correction_readback`) — те же семейства, что и раньше
(R4D7G04, N4AIA, N43VD04). Отказ чтения не делает запись недоступной: числа коррекции показывают
прежнее подтверждённое значение, а следующая попытка повторится. Число коррекции пишется через
`analog.write_correction(channel, value)`; для канала вне профиля блок поднимает
`ChannelOutOfRangeError` до кадра, и пользователь видит прежнее сообщение о неверном канале.

### Точность аналогового сенсора берётся из типизированной настройки

Профиль канала больше не называет настройку строкой: у `AnalogChannelSpec` нет `scale_setting`,
остались `scale` и `scale_values`. Разбор значения делает библиотека — блок аналоговых каналов
получает от семейства читатель шага (`scale=lambda: settings.resolution`), поэтому значение
PTDNC04 уже учитывает разрешение устройства. Интеграции остаётся отображение: если у канала есть
`scale_values`, шаг берётся из `settings.resolution` (только у `PTDNC04SettingsBlock`), иначе из
`spec.scale`; из шага считается число знаков после запятой.

### Диагностика: один сырой дамп по всем блокам

`device.async_read_raw()` читает регистры всех блоков семейства прямо с юнита: значения кэша не
меняются, слушатели не уведомляются. Блок `service` (N4VIA02) попадает в дамп только так, потому что
в обычном опросе не участвует. Маски состояния берутся из `device.digital.outputs_mask` /
`.inputs_mask` (у семейства без цифрового блока ключа `state` в файле нет), значения настроек — из
типизированных членов блока под теми же проверками типа, что и у платформ: перечисления пишутся
именем (`parity`, `relation`), число таймаута и разрешение — числом, как и раньше. Поле `variant` из
файла уходит. Отказ дампа попадает в файл как `raw_error`, не ломая сам файл.

### Команды и `UnsupportedOperationError`

Команда цифрового выхода — `device.digital.send_command(channel, command, delay_seconds=...)`.
Метод объявлен на любом цифровом блоке, поэтому вызывающему коду не нужно проверять его наличие:
семейство без командных регистров поднимает `UnsupportedOperationError` до кадра, а действие
переводит его в `ServiceValidationError` с прежним ключом `commands_unsupported`. У семейства без
цифрового блока (PT21A01) координатор поднимает то же исключение сам — иначе пришлось бы объяснять
пользователю `AttributeError`.

Для записей настроек `UnsupportedOperationError` — отказ по факту семейства (нет регистра задержки,
адрес на переключателях, сброс кодом скорости): он попадает в общий переводимый ответ
`library_error`, а кадр не уходит.

### Аппаратные варианты удалены, схема данных записи не меняется

Библиотека больше не объявляет `variants`, и ключ `variant` в данных записи становится мёртвым.
Миграция не нужна: ключ необязательный и просто не читается — так же, как добавление необязательного
ключа не требует миграции. `VERSION`/`MINOR_VERSION` записи остаются прежними, `async_migrate_entry`
не меняется. Мастер больше не спрашивает вариант, потому что спрашивать нечего: диапазон — это
профиль (`PTDNC04 A`, `PTDNC04 B`), а тип датчика (PT100/PT1000) библиотека не различает и по
документации не влияет ни на карту, ни на разбор.

### Идентификаторы не меняются

| Что | Значение | Меняется ли |
|---|---|---|
| запись конфигурации | `serial:<порт>:<скорость>:<чётность>:<стопбиты>#<адрес>` или `tcp:<хост>:<порт>#<адрес>` | нет |
| устройство | `{(DOMAIN, entry.entry_id)}` | нет |
| реле, входы | `<entry_id>_relay_<n>`, `<entry_id>_input_<n>` | нет |
| аналоговый сенсор, коррекция | `<entry_id>_analog_<ключ>`, `<entry_id>_correction_<ключ>`; ключ канала приходит из профиля и не переименован | нет |
| режим, задержка, единица, разрешение, таймаут | `<entry_id>_relation`, `_return_time`, `_temperature_unit`, `_temperature_resolution`, `_restart_timeout` | нет |
| диагностические значения | `<entry_id>_product_id`, `_bus_address`, `_baudrate`, `_parity`, `_auto_report*` | нет |

## Mapping: что меняется в каждом модуле

| Модуль | Было | Стало |
|---|---|---|
| `__init__.py` | `EletechsupDevice(unit, profile, variant=...)`, `UnknownVariantError` → `variant_required` | `EletechsupDevice(unit, profile)`; ветка ошибки варианта удалена |
| `helpers.py` | `async_read_product_id()` по `HOLDING_PRODUCT_ID`, `async_update_analog/settings/state` | одна проверка: `await device.async_update(device.settings)`, Product ID из `settings.product_id` |
| `coordinator.py` | `device.state`, `async_update_state/analog/corrections/settings`, `settings_snapshot`, `async_set_*`, `async_write_*` | `device.digital/analog/settings`, `async_update(block)`, типизированные члены и сеттеры блоков |
| `switch.py` | `device.digital_output(i)` | `device.digital.outputs[i].value`; запись — `device.digital.write_output(i, on=...)` |
| `binary_sensor.py` | `device.digital_input(i)` | `device.digital.inputs[i].value` |
| `sensor.py` | `settings_snapshot.*`, `device.baudrate/parity`, `device.analog_input(i)`, `hasattr(settings, field)` | `settings.product_id/.address/.baudrate/.parity`, `device.analog.inputs[i].value`, `isinstance` типа блока для периода автоотчёта, `settings.resolution` для точности |
| `number.py` | `settings_snapshot.return_time_ms`, `getattr(settings, "timeout")`, `device.correction(i)`, `async_set_restart_timeout` | `settings.return_time_ms` (сущность — только при `family.has_return_time`), `settings.timeout` + `set_timeout`, `analog.inputs[i].correction` |
| `select.py` | `device.relation`, `getattr(settings, "temperature_unit"/"resolution")` | `settings.relation` + `set_relation`, `settings.temperature_unit` + `set_temperature_unit`, `settings.resolution` + `set_resolution` |
| `diagnostics.py` | `settings_snapshot`, `digital_outputs_mask/inputs_mask`, `device.variant`, `async_read_raw()` | типизированные члены блока настроек, `digital.outputs_mask/inputs_mask`, `async_read_raw()` без варианта |
| `config_flow.py` | `device.settings_snapshot.address`, `device.baudrate/parity`, `profile.variants` | `device.settings.address`, `device.settings.baudrate/parity`, вариантов нет |
| `services.py` | ошибки `UnsupportedOperationError` | без изменений |

## Карта «функция → платформа → категория»

Все сущности и их свойства остаются прежними:

| Функция устройства | Платформа | Категория, по умолчанию | Статус |
|---|---|---|---|
| реле | `switch` | —, включено | без изменений |
| дискретный вход | `binary_sensor` | —, включено | без изменений |
| аналоговый канал | `sensor` (`current`/`voltage`/`temperature`, сопротивление без `device_class`) | —, включено (сопротивление выключено) | без изменений |
| коррекция канала | `number` | конфигурация, выключено | без изменений |
| режим связи входов и выходов | `select` | конфигурация | без изменений |
| задержка ответа | `number`, мс, шаг семейства | конфигурация, выключено | без изменений |
| единица температуры PT21A01 | `select`, °C/°F | конфигурация | без изменений |
| разрешение PTDNC04 | `select`, 0,1/0,01 °C | конфигурация | без изменений |
| таймаут перезапуска PTDNC04 | `number`, секунды | конфигурация, выключено | без изменений |
| Product ID, адрес, скорость, чётность, периоды автоотчёта | `sensor` | диагностика | без изменений |

## Risks / Trade-offs

- **Интеграция знает классы блоков настроек двух семейств** → чтобы показать единицу температуры и
  разрешение, платформа импортирует `PT21A01SettingsBlock` и `PTDNC04SettingsBlock` из пакетов этих
  семейств. Это цена отказа от поиска поля по имени: состав сущностей статичен, но новое семейство со
  своей настройкой добавляет одну проверку `isinstance` в интеграции. Типизированный поиск по имени
  поля вернул бы динамику, которую библиотека сознательно убрала.
- **Опрос остаётся прежним по числу кадров** → проверяется тестом на события юнита, а не на
  количество вызовов: `async_update()` без аргументов прочитал бы настройки на каждом цикле и утроил
  бы трафик, поэтому в опросе он не используется.
- **Перечисления в сущностях** → `select` хранит в опциях члены `TemperatureUnit` и
  `TemperatureResolution`, а перевод в строку для интерфейса делает одна таблица платформы; иначе
  сравнение `int` с перечислением разъехалось бы между чтением и записью.
- **Ключ `variant` в старых записях** → остаётся мёртвым. Удалять его миграцией не нужно, но и
  опираться на него больше нельзя; это записано в спецификации семейства.
- **Набор подписей семейств сверяется с реестром библиотеки** → в 0.15.0 в реестре 11 семейств, а
  мастер предлагает 10: `pwm8a04` приходит следующим изменением (`add-pwm8a04-support`). Чтобы тест
  подписей не падал уже после подъёма версии, подпись `pwm8a04` добавляется здесь, хотя ключа в
  `SUPPORTED_FAMILIES` и сущностей ещё нет.

## Migration Plan

1. Поднять пин и версию, переписать `__init__.py`, `helpers.py`, `coordinator.py`.
2. Перевести платформы на блоки, каналы и типизированные члены блока настроек; точность — из
   `settings.resolution`.
3. Переписать `diagnostics.py` на сырой дамп и типизированные члены.
4. Убрать вариант из мастера, данных записи и переводов.
5. Обновить тесты и снимки: сценарии — по дельтам спецификаций, снимки — по новому набору сущностей.
6. Обновить README, `docs/entities.md`, `docs/live-check.md`, `quality_scale.yaml`, заметки релиза.
7. Живая проверка по `docs/live-check.md`: мастер, сущности, диагностика, переконфигурация.

## Open Questions

- Стоит ли вывести в интеграцию семейство `pwm8a04`, которое библиотека уже поддерживает: у него есть
  блок `pwm` и нет цифрового и аналогового блоков, поэтому понадобится новая платформа и отдельное
  изменение.
