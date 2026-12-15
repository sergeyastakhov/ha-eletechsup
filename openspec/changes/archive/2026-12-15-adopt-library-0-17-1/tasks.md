# Tasks

## 1. Зависимость и версия

- [x] 1.1 `manifest.json`: `eletechsup-modbus-library==0.17.1`, версия `0.8.0`; `requirements_test.txt` — та же версия библиотеки; `pyproject.toml` — `0.8.0`. Проверка: `tests/test_manifest.py`, `tests/test_setup.py`, `tests/test_stack.py`.
- [x] 1.2 `docs/releases/0.8.0.md` — заметки релиза на английском: 25IO, пауза между кадрами, шаг задержки по прошивке, диагностика. Проверка: `check_text.py`.

## 2. Семейство 25IO

- [x] 2.1 `const.py`: `25io` в `SUPPORTED_FAMILIES`. `strings.json`, `translations/en.json`, `translations/ru.json`: подпись `selector.family.options.25io`. Проверка: `test_every_family_has_a_label`.
- [x] 2.2 `switch.py`: для семейства `25io` ключ перевода `output` (имя `Output {channel}`, у реле остаётся `Relay {channel}`); `strings.json` и переводы — `entity.switch.output.name`; `icons.json` — иконка для `output`. Проверка: тест имён 25IO и неизменности имён реле.
- [x] 2.3 Тесты мастера: `25io` в списке; Product ID 2508/2516/2532 подставляет `25IOA08`/`25IOB16`/`25IOC32`, шаг модели предлагает три профиля и остаётся для подтверждения. Проверка: тесты `test_config_flow.py`/новый `test_25io.py`.
- [x] 2.4 Тесты сущностей и записей 25IO: восемь switch и восемь binary_sensor на `25IOA08` с именами Output/Input; запись в наборе команд и в наборе катушек; action команд в наборе команд и отказ `commands_unsupported` в наборе катушек без кадра. Проверка: `test_25io.py`.
- [x] 2.5 Координатор: первый опрос цифрового блока определяет набор команд; повторные опросы не пробуют шину заново; ошибки проброса не превращаются в набор команд. Проверка: тесты координатора на mock-юните.

## 3. Пауза между кадрами

- [x] 3.1 `const.py`: `CONF_MESSAGE_SPACING_MS = "message_spacing_ms"`, `DEFAULT_MESSAGE_SPACING_MS = 0`. `config_flow.py`: поле в общей схеме связи (serial/tcp) и в перенастройке, 0–60000, по умолчанию 0; переводы поля. Проверка: тесты формы и перенастройки.
- [x] 3.2 `__init__.py`: `_create_device` принимает значение из `entry.data` и передаёт `message_spacing_ms` в `EletechsupDevice`; отсутствующее значение — 0; unique id не меняется. Проверка: тест `mock_unit.message_spacing` после setup и тест unique id.
- [x] 3.3 Тесты: новая запись получает 0; перенастройка на 100 мс сохраняет значение и даёт 0.1 с на юните; старая запись без ключа работает с 0; значение вне диапазона отклоняется формой. Проверка: тесты `test_config_flow.py`/`test_setup.py`.

## 4. Шаг задержки ответа по прошивке

- [x] 4.1 `number.py`: для `IOAXXSettingsBlock` шаг из `return_time_step_ms`, предел из `max_return_time_ms`; для остальных семейств — `bus_delay_step_ms` и `max_return_time_steps`; при ещё не определённой прошивке — значения быстрой, с обновлением после определения; сообщение о неверном шаге называет фактический шаг. Проверка: тесты `test_number.py`.
- [x] 4.2 Тесты: медленная прошивка даёт шаг 40 и предел 1000, 100 мс записываются как два шага и показываются 80 мс; быстрая — шаг 1; число без поля задержки не создаётся. Проверка: `test_number.py`.

## 5. Диагностика

- [x] 5.1 `diagnostics.py`: `state.command_set` для цифрового блока, который его отдаёт; поля `firmware`, `return_time_step_ms`, `max_return_time_steps`, `max_return_time_ms`, `message_spacing_ms` попадают в `settings` через общий обход свойств; для семейств без этих свойств поля отсутствуют. Проверка: `tests/test_diagnostics.py`.
- [x] 5.2 Обновить снимки диагностики (10IOAXX, N4VIA02, PWM8A04 и остальные) и добавить сценарии про медленную/быструю прошивку, набор команд 25IO, отсутствие полей до определения и заданную паузу. Проверка: `pytest tests/test_diagnostics.py`.

## 6. Документация

- [x] 6.1 README: 25IO в статусе и таблице устройств; выходы Output; пауза между кадрами и её поле в перенастройке; актуальное ограничение про зависание медленной прошивки; шаг задержки по прошивке; версия 0.8.0 и требование 0.17.1.
- [x] 6.2 `docs/entities.md`: состав сущностей 25IO и имена Output/Input. `docs/live-check.md`: проверка 25IO (мастер, модели по Product ID, оба набора команд), поля паузы, шага задержки по прошивке и диагностики. Проверка: `check_text.py`.
- [x] 6.3 `quality_scale.yaml`: обновить комментарии о поддерживаемых устройствах и диагностике, если изменились факты.

## 7. Проверки и выпуск

- [x] 7.1 `pytest --cov`, `ruff format --check`, `ruff check`, `mypy --strict`, `scripts/check_text.py --working-tree`, `scripts/check_translations.py`, тесты hassfest и HACS action. Проверка: отчёт в конце задачи.
- [ ] 7.2 Живая проверка по `docs/live-check.md` и отчёт в `docs/live-checks/` — владельцем.
