# Tasks

## 1. Зависимость и сборка устройства

- [x] 1.1 Поднять `eletechsup-modbus-library` до `==0.15.0` в `manifest.json` и
      `requirements_test.txt`; версия интеграции — 0.7.0.
- [x] 1.2 Переписать `__init__.py`: `EletechsupDevice(unit, profile)` без `variant`, убрать
      `UnknownVariantError` и ключ `variant_required`; путь с неизвестной моделью не меняется.
- [x] 1.3 `helpers.py`: `async_read_product_id` и `async_check_family` сливаются в одну проверку —
      `await device.async_update(device.settings)` через временный юнит, Product ID из
      `settings.product_id`. Блок настроек есть у каждого семейства, поэтому выбор блока исчезает.
- [x] 1.4 Тесты: импорт библиотеки 0.15.0 и `manifest`; сборка устройства для семейства с цифровым
      блоком, только с аналоговым и без обоих; проверка связи семейства без Product ID.
- [x] 1.5 Добавить подпись `pwm8a04` в `selector.family.options` (`strings.json` и оба файла
      переводов): реестр 0.15.0 объявляет 11 семейств, и тест сверяет набор подписей с `families()`.
      Ключ в `SUPPORTED_FAMILIES` и сами сущности приходят следующим изменением `add-pwm8a04-support`.

## 2. Координатор: опрос блоков и записи

- [x] 2.1 Опрос по блокам: блок связи — `digital`, иначе `analog`; `analog` читается отдельно, если
      он не блок связи; коррекции — `analog.async_update_corrections()`; настройки —
      `settings.async_update()` раз в `SETTINGS_EVERY`; `device.async_update()` без аргументов в
      опросе не используется [spec:eletechsup-setup#Опрос с заданной частотой].
- [x] 2.2 Записи через блоки: `digital.write_output`, `analog.write_correction`,
      `digital.send_command`, `settings.set_relation`, `settings.set_return_time`,
      `settings.set_link`, `settings.set_address`; сопоставление ошибок `_write_error` сохраняется,
      своя проверка «записал и прочитал» (`_async_write_setting`) удаляется.
- [x] 2.3 Ремонт автоотчёта: периоды читаются типизированными свойствами, исправление пишет ноль
      через `set_auto_report_ai`/`set_auto_report_di` у `DualAutoReportSettingsBlock` и через
      `set_auto_report` у `AutoReportSettingsBlock`; ремонт снимается только после подтверждённого
      нуля, лишних кадров нет.
- [x] 2.4 Тесты: число кадров на опрос не выросло (события юнита), три неудачных опроса → недоступность
      и возврат, отказ аналогового блока не трогает реле, неудачное чтение настроек не меняет набор
      сущностей, ремонт автоотчёта включён/выключен на одиночном и двойном блоке, ошибки записи
      переводятся.

## 3. Реле и входы

- [x] 3.1 `switch.py`: состояние из `device.digital.outputs[i].value`, запись через
      `device.digital.write_output`; при `device.digital is None` платформа не создаёт сущностей
      [spec:eletechsup-family#Состав сущностей определяется профилем].
- [x] 3.2 `binary_sensor.py`: состояние из `device.digital.inputs[i].value`, та же защита от
      отсутствующего блока.
- [x] 3.3 Тесты: RYR 4/8/16/32 — только реле; 10IOA04 — реле и входы; PT21A01 — ни реле, ни входов;
      включение одного реле не переписывает маску; канал вне модели даёт прежнее сообщение.

## 4. Аналоговые сенсоры и коррекции

- [x] 4.1 `sensor.py`: каналы из `device.analog.inputs`, значение из `channel.value`, единица,
      `device_class` и пределы — из `channel.spec`; температура берёт `°F`, если
      `isinstance(settings, PT21A01SettingsBlock)` и `settings.temperature_unit is
      TemperatureUnit.FAHRENHEIT`.
- [x] 4.2 Точность: при непустых `spec.scale_values` шаг берётся из `settings.resolution`
      (`PTDNC04SettingsBlock`), иначе из `spec.scale`; `spec.scale_setting` больше не существует.
- [x] 4.3 `number.py`: коррекция читается из `channel.correction` и пишется
      `analog.write_correction`; сущность создаётся только при `family.correction` и
      `family.correction_readback` и при наличии аналогового блока.
- [x] 4.4 Тесты: R4D7G04 (три канала), N4VIA02 (четыре), N4AIA08 (восемь), PTDNC04 (восемь),
      N43VD04 (четыре); точность PTDNC04 при обоих разрешениях; чтение коррекций отдельным запросом;
      отказ коррекций не делает запись недоступной; семейство без читаемой коррекции чисел не
      получает.

## 5. Настройки: режим, задержка, единица, разрешение и таймаут

- [x] 5.1 `select.py`: режим связи при `isinstance(settings, RelationSettingsBlock)`
      (`settings.relation` / `set_relation(RelationMode)`).
- [x] 5.2 `select.py`: единица температуры при `isinstance(settings, PT21A01SettingsBlock)`
      (свойство `temperature_unit`, запись `set_temperature_unit(TemperatureUnit)`) и разрешение при
      `isinstance(settings, PTDNC04SettingsBlock)` (свойство `resolution`, запись
      `set_resolution(TemperatureResolution)`); опции списка — сами члены перечислений.
- [x] 5.3 `number.py`: задержка ответа из `settings.return_time_ms` / `set_return_time` (шаг и предел
      из семейства) — сущность только при `profile.family.has_return_time`; таймаут перезапуска при
      `isinstance(settings, PTDNC04SettingsBlock)` (`settings.timeout` / `set_timeout`) — обе
      выключены по умолчанию, категория «конфигурация»
      [spec:eletechsup-bus-settings#Задержка ответа и таймаут перезапуска].
- [x] 5.4 Сохранить переводы и иконки этих сущностей в `strings.json`, `icons.json`, `en.json`,
      `ru.json`; ключи `variant` убрать, ключи единицы, разрешения и таймаута оставить.
- [x] 5.5 Тесты: карточка PTDNC04 с разрешением и таймаутом; карточка PT21A01 с единицей; карточка
      PTA9B01 без числа задержки (`has_return_time=False`), а у PT21A01 и 10IOA04 — с ним;
      `unique_id` сущностей настроек не изменились; запись единицы, разрешения, таймаута, режима и
      задержки подтверждается чтением; несохранённое значение даёт прежнее сообщение.

## 6. Диагностика и команды

- [x] 6.1 `diagnostics.py`: значения из типизированных членов блока настроек под теми же проверками
      типа, что у платформ (перечисления — именем, разрешение и таймаут — числом), маски из
      `device.digital`, поле `variant` убрано, сырой дамп — `device.async_read_raw()` по всем блокам
      [spec:eletechsup-diagnostics#Диагностика выгружается с вырезанными идентификаторами].
- [x] 6.2 Команды: `device.digital.send_command(...)`; у семейства без цифрового блока координатор
      поднимает `UnsupportedOperationError`, действие переводит его в прежнюю ошибку валидации.
- [x] 6.3 Тесты: снимок диагностики (в том числе молчащий модуль, N4VIA02 с блоком `service`, путь к
      порту скрыт, поле `variant` отсутствует); 10IOA04 отклоняет команду, RYR416C принимает; задержка
      только у `delay`; ошибки устройства и связи переводятся.

## 7. Мастер настройки и ключ варианта

- [x] 7.1 `config_flow.py`: убрать шаг варианта и `CONF_VARIANT`, шаг модели остаётся только при
      нескольких профилях; предложенные значения — `device.settings.address`, `.baudrate`, `.parity`
      [spec:eletechsup-setup#Семейство с одной моделью не показывает шаг модели].
- [x] 7.2 Записи прежних версий: ключ `variant` в данных не читается, `VERSION`/`MINOR_VERSION` и
      `async_migrate_entry` не меняются
      [spec:eletechsup-family#Семейство и модель хранятся в данных записи].
- [x] 7.3 Тесты: мастер 10IOA04 (Product ID), R4D7G04 (один профиль без шага модели), PTDNC04 (две
      модели, без варианта), PTA9B01 (две модели по маркировке); запись с ключом `variant` грузится;
      переконфигурация и диалог параметров шины показывают значения устройства; переводы полны и без
      неиспользуемых ключей.

## 8. Документация, quality scale и релиз

- [x] 8.1 README: убрать вариант из таблиц и разделов, описать, что единица, разрешение и таймаут
      по-прежнему меняются из интерфейса; обновить раздел об опросе.
- [x] 8.2 `docs/entities.md` и `docs/live-check.md`: состав сущностей по блокам и их типам, пункт про
      отсутствующие блоки; `quality_scale.yaml` — комментарии `docs-*` и `entity-category`.
- [x] 8.3 `strings.json` → `translations/en.json`/`ru.json`: пересобрать, проверить полноту.
- [x] 8.4 Заметки релиза 0.7.0: переход на блоки, убранный вариант, сущности не изменились.
- [x] 8.5 Живая проверка по `docs/live-check.md` (мастер, сущности, диагностика, переконфигурация,
      недоступность) и отчёт `docs/live-checks/2026-12-13-v0.7.0.md` — владельцем.
