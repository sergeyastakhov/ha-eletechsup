# Tasks

## 1. Ошибка и переводы

- [x] 1.1 В `_async_check` выбирать `device_refused_read` для семейства с Product ID и
      `device_refused_check` для семейства без него.
- [x] 1.2 Добавить `device_refused_check` в `strings.json`, `en.json`, `ru.json`; проверить полноту
      ключей.
- [x] 1.3 Тест: отказ проверочного чтения у PT21A01 даёт новый ключ и текст без Product ID; отказ
      Product ID у 10IOAXX остаётся прежним.

## 2. Выпуск

- [x] 2.1 Поднять версию до 0.2.1 и добавить `docs/releases/0.2.1.md`.
- [x] 2.2 Проверить, что README и качество не упоминают старую версию.
