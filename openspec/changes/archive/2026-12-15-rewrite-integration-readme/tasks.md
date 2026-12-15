# Tasks

## 1. Иллюстрации

- [x] 1.1 Скопировать 12 миниатюр семейств из `docs/images/` библиотеки в `docs/images/` интеграции под именами `10ioaxx.webp`, `25io.webp`, `ryr.webp`, `r4d7g04.webp`, `n4aia.webp`, `n4via02.webp`, `n43vd04.webp`, `pwm8a04.webp`, `pt21a01.webp`, `ptdnc04.webp`, `pta9b01.webp`, `pta9b01-clone.webp`. Проверка: файлы на месте, размеры небольшие.
- [x] 1.2 Обернуть миниатюры в ссылки на полноразмерные оригиналы в репозитории библиотеки (абсолютные `raw.githubusercontent.com` URL). Проверка: 12 ссылок, все оригиналы существуют.

## 2. Руководство

- [x] 2.1 Создать `docs/guide.md`: перенести туда из README разделы Requirements, Setup, Entities, Temperature range, The input-output relation, Actions, Bus settings, What Home Assistant does not see, Data updates, Known limitations, Troubleshooting, Development, Removal. Проверка: содержание не потеряно, заголовки на месте.
- [x] 2.2 Поправить относительные ссылки в руководстве: `docs/images/family-10ioaxx.webp` → `images/family-10ioaxx.webp`; ссылки на `LICENSE` при необходимости → `../LICENSE`. Проверка: ручной просмотр, `check_text.py`.
- [x] 2.3 Перестроить раздел Supported devices в руководстве: двенадцать блоков по семействам, у каждого иллюстрация, таблица моделей и описание; убрать общую таблицу и дублирующиеся абзацы. Проверка: все 12 семейств на месте, у каждого картинка.
- [x] 2.4 Найти и исправить замечания без семейства: «the slow firmware» → 10IOAXX, B-диапазоны — PT21A01/PT22B01, PTDNC04, PTA9B01, калибровка — PT100-семейства, relation — 10IOAXX/25IO/R4D7G04, action команд — RYR и 25IO; убрать неподтверждённое «read-only» про задержку. Проверка: поиск по руководству не находит висящих формулировок.

## 3. README

- [x] 3.1 Переписать `README.md` в обзор: заголовок, описание, «What it gives you», таблицы семейств с 12 кликабельными миниатюрами, короткая установка, ссылки на `docs/guide.md` и `docs/releases/`, лицензия. Проверка: все семейства на месте; подробных разделов нет.
- [x] 3.2 Сохранить сноску о документированных, но не проверенных моделях (`RYR432D`, `25IOB16`/`25IOC32`, `N4AIB16`/`N4AIC24`, `N43VD04 5 V`/`20 V`). Проверка: сноска в README.

## 4. Документация и проверки

- [x] 4.1 `quality_scale.yaml`: комментарии документационных правил ссылаются на `docs/guide.md`; статусы не меняются. `docs/releases/0.8.0.md`: строка о новом README и руководстве.
- [x] 4.2 `scripts/check_text.py --working-tree`, `scripts/check_translations.py`, тесты, `ruff`, `mypy`. Проверка: отчёт в конце задачи.
