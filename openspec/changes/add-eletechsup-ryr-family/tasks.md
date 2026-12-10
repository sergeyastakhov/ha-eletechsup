# Tasks

## 1. Зависимость и версия

- [x] 1.1 Поднять `eletechsup-modbus-library` до `0.10.0` в `manifest.json` и
      `requirements_test.txt`, версию интеграции — до `0.4.0`; проверить
      `pytest tests/test_manifest.py` и совпадение пина в обоих файлах.
- [x] 1.2 Установить 0.10.0 в тестовое окружение и проверить импорт: `profiles_for_family("ryr")`
      возвращает четыре профиля, `DOControlCommand` доступен из библиотеки.

## 2. RYR в мастере и переводах

- [x] 2.1 Добавить `ryr` в `SUPPORTED_FAMILIES`, подпись семейства — в `strings.json`,
      `translations/en.json`, `translations/ru.json`; тест: список семейств и полнота переводов.
- [x] 2.2 Проверить шаг `model_by_marking`: четыре модели, пустое поле, отсутствие Product ID,
      отказ без выбора модели; тесты мастера. 432D пометить как документированный, не проверенный
      в описании шага и в README; обновить таблицу моделей.

## 3. Сущности RYR

- [x] 3.1 Проверить `switch` для 4/8/16/32 реле и отсутствие `binary_sensor`; тесты на RYR416C и
      RYR432D, а также на то, что включение одного реле пишет одну катушку и не трогает соседей.
- [x] 3.2 Проверить сущности настроек: задержка ответа 0…1000 мс с шагом 40; отсутствие `select`
      режима, автоотчёта, коррекций и Product ID; диагностические сенсоры адреса, скорости и
      чётности. Обновить `docs/entities.md`.

## 4. Параметры шины

- [x] 4.1 В `options_flow` скрыть скорость при `baudrate_writable=False`, оставить только чётность;
      `coordinator.async_write_link_settings()` принимает `baudrate: int | None` и при `None` не
      пишет скорость. Тесты: RYR-диалог без скорости, подтверждение отправляет только чётность,
      отмена не отправляет кадров, обычные семейства работают как раньше.
- [x] 4.2 Обновить README: для RYR скорость и адрес задаются DIP, диалог меняет только чётность;
      проверить существующие тесты параметров шины.

## 5. Action команд

- [x] 5.1 Зарегистрировать `eletechsup.send_digital_output_command` в `async_setup`, добавить
      `services.yaml` с target по устройству и полями `channel`, `command`, `delay_seconds`.
      Тест: сервис зарегистрирован, target ограничен устройствами интеграции.
- [x] 5.2 Реализовать handler: разрешить ровно одну config entry по device_id, проверить канал
      1-based по профилю, команду и задержку, вызвать
      `coordinator.async_send_digital_output_command()`. Тесты: все восемь команд, канал 0/33,
      delay 0/255/256, delay без секунд, секунды у не-delay, несколько/ноль устройств,
      незагруженная запись, семейство без команд.
- [x] 5.3 Перевести поля и ошибки action в `strings.json`, `en.json`, `ru.json`; добавить примеры
      momentary, delay и all_off в README. Тест: полнота ключей и отсутствие неиспользуемых.
- [x] 5.4 Обновить `quality_scale.yaml`: `action-setup`, `action-exceptions`, `docs-actions` —
      `done` с описанием; проверить `tests/test_quality_scale.py` и `tests/test_translations.py`.

## 6. Диагностика и выпуск

- [x] 6.1 Проверить диагностику RYR: нет Product ID и автоотчёта, есть адрес, скорость, чётность,
      маска выходов и сырой дамп; тесты диагностики и обновление README.
- [x] 6.2 Обновить `quality_scale.yaml` для `docs-supported-devices`,
      `docs-supported-functions`, `docs-known-limitations`, заметки релиза `0.4.0`; проверить
      `check_translations.py`, README и таблицу сущностей.

## Workflow follow-up

- После реализации проверить в живом Home Assistant 2026.10.4+ RYR404A/408B/416C: мастер, 4/8/16
  реле, action momentary/delay/all, настройки чётности и диагностику; RYR432D отметить как
  документированный, если модуля нет. Отчёт — `docs/live-checks/<date>-v0.4.0.md`.
- Архивировать change и выпустить интеграцию 0.4.0 после живой проверки.
