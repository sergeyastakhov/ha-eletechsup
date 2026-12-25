[English](README.md) | [Русский](README.ru.md)

# Модули Eletechsup RS485

Интеграция Home Assistant для модулей Eletechsup на одной линии RS485, подключаемых напрямую по
Modbus RTU или через шлюз Modbus TCP. Она превращает модули в выключатели, бинарные сенсоры,
температурные и аналоговые сенсоры, открывает настройки, которые меняют поведение модуля,
отправляет команды выходам через действие, выгружает диагностику и создаёт ремонты. Она никогда
не открывает порт сама: соединение принадлежит собственной интеграции
[Modbus](https://www.home-assistant.io/integrations/modbus/) Home Assistant, поэтому несколько
модулей на одной линии используют одно соединение.

## Что вы получаете

- **Двенадцать семейств устройств** в одном мастере настройки: дискретные входы и реле, полевые
  выходы, аналоговые измерения и измерения напряжения, датчики температуры PT100 и генератор ШИМ.
- **Сущности из профиля.** Модель создаёт ровно те выключатели, бинарные сенсоры, аналоговые и
  температурные сенсоры, числа и списки, которые объявляет её профиль; подсистема, которой нет у
  семейства, не создаёт сущностей.
- **Настройки без ноутбука.** Связь входов и выходов, задержка ответа, периоды автоотчёта, единица
  и разрешение температуры, таймаут перезапуска и уставки ШИМ доступны с карточки устройства там,
  где их поддерживает семейство.
- **Действия для команд выходам.** `eletechsup.send_digital_output_command` отправляет команды
  on, off, toggle, interlock, momentary, delay и all-on/all-off там, где у семейства есть регистры
  команд.
- **Диагностика и ремонты.** Файл диагностики скрывает последовательный порт и содержит
  определённый вариант прошивки или набор команд; они также показаны в диагностических сенсорах,
  отключённых по умолчанию. Ремонты охватывают включённый автоотчёт, несовпадение параметров
  связи, неизвестную модель и перенесённый адрес на шине.
- **Локальный опрос через `modbus`.** Одно соединение общее для всех модулей на линии, поэтому
  запись не владеет портом или сокетом.

## Поддерживаемые семейства

Каждое семейство показано с небольшой фотографией; полная таблица моделей и все проверенные и
только задокументированные подробности — в [руководстве пользователя](docs/guide.ru.md).

### Дискретный ввод-вывод и реле

| Фото | Семейство | Что даёт |
|---|---|---|
| [![Модули 10IOAXX](docs/images/10ioaxx.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/10ioaxx/images/family-10ioaxx.webp) | **10IOAXX** | 1, 2, 4, 8 или 12 оптоизолированных входов с таким же числом реле. Выключатели и бинарные сенсоры, список режима связи входов и выходов, задержка ответа и диагностика. Поддерживаются обе версии прошивки, быстрая и медленная; библиотека определяет, какая из них на шине. |
| [![Модули 25IO](docs/images/25io.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/25io/images/family-25io.webp) | **25IO** | 8, 16 или 32 входа с таким же числом выходов на полевых транзисторах. Выходы — выключатели с именами «Выход», входы — бинарные сенсоры; доступны связь входов и выходов, автоотчёт и задержка. Набор команд, выбранный перемычкой M0 — **Default** или **M0 Shorted**, — определяется при первом опросе. |
| [![Релейные модули RYR](docs/images/ryr.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/ryr/images/ryr-family.png) | **RYR** | 4, 8, 16 или 32 реле без входов. Выключатели, задержка ответа и действие отправки команд; адрес и скорость задаются DIP-переключателями и не записываются из Home Assistant. |
| [![Модуль R4D7G04](docs/images/r4d7g04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/r4d7g04/images/R4D7G04.webp) | **R4D7G04** | 4 реле, 2 дискретных входа и 3 аналоговых входа (ток 0–20 мА, напряжение 0–10 В и 0–24 В). Реле, бинарные сенсоры, аналоговые сенсоры и коррекции, два отдельных периода автоотчёта и связь входов и выходов. |

### Измерения

| Фото | Семейство | Что даёт |
|---|---|---|
| [![Модули N4AIA](docs/images/n4aia.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/n4aia/images/n4aia-family.webp) | **N4AIA** | 8, 16 или 24 аналоговых входа тока и напряжения. Аналоговые сенсоры и читаемые числа коррекции; цифровых сущностей нет. Модель определяется по Product ID. |
| [![Модуль N4VIA02](docs/images/n4via02.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/n4via02/images/n4via02-board-front.png) | **N4VIA02** | Два канала измерения напряжения и тока в диапазонах 1 А, 2 А и 5 А. Четыре аналоговых сенсора и задержка ответа; регистра Product ID и режима связи нет. |
| [![Модуль N43VD04](docs/images/n43vd04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/n43vd04/images/n43vd04-board.png) | **N43VD04** | Четыре входа напряжения в диапазонах 5 В, 10 В и 20 В. Аналоговые сенсоры и читаемые числа коррекции; нет Product ID, чётности и автоотчёта. |

### Температура

| Фото | Семейство | Что даёт |
|---|---|---|
| [![Модули PT21A01 и PT22B01](docs/images/pt21a01.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pt21a01/images/PT21A01-PT22B01.webp) | **PT21A01 / PT22B01** | Одноканальные считыватели PT100 с сенсорами температуры и сопротивления, списком единицы температуры и задержкой ответа. |
| [![Модуль PTDNC04](docs/images/ptdnc04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/ptdnc04/images/PTDNC04.webp) | **PTDNC04** | Четырёхканальный считыватель PT100/PT1000 с сенсорами температуры и сопротивления, списком разрешения, таймаутом перезапуска и задержкой ответа. |
| [![Модуль PTA9B01](docs/images/pta9b01.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pta9b01/images/PTA9B01.webp) | **PTA9B01** | Одноканальный считыватель PT100 на компактной ранней карте регистров. Сенсоры температуры и сопротивления; у семейства нет настроек чётности, связи входов и выходов или задержки ответа. |
| [![Клоны PTA9B01](docs/images/pta9b01-clone.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pta9b01/images/PTA9B01-clone.webp) | **Клон PTA9B01** | Немаркированный клон PTA9B01 с теми же сущностями и картой регистров, но со своей скоростью и без программного сброса. |

### Выходы ШИМ

| Фото | Семейство | Что даёт |
|---|---|---|
| [![Модули PWM8A04](docs/images/pwm8a04.webp)](https://raw.githubusercontent.com/sergeyastakhov/eletechsup-modbus-library/main/docs/pwm8a04/images/pwm8a04-variants.png) | **PWM8A04** | Три выхода ШИМ, у каждого своя частота и скважность в виде двух чисел, а также задержка ответа. Уставки не сохраняются после отключения питания. |

Модели, проверенные только по документации производителя, отмечены как таковые в
[руководстве пользователя](docs/guide.ru.md): `RYR432D`, `25IOB16`, `25IOC32`, `N4AIB16`,
`N4AIC24`, `N43VD04 5 V` и `N43VD04 20 V`.

## Установка

Интеграция распространяется через
[Marketplace](https://www.home-assistant.io/integrations/marketplace): добавьте репозиторий
`https://github.com/sergeyastakhov/ha-eletechsup`, установите **Eletechsup** и перезапустите Home
Assistant. Требуется Home Assistant 2026.10.4 или новее и интеграция `modbus`;
`eletechsup-modbus-library==0.19.0` устанавливается автоматически.

[![Откройте свой экземпляр Home Assistant и начните настройку новой интеграции.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=eletechsup)

## Документация

- [Руководство пользователя](docs/guide.ru.md) — настройка, сущности, режим связи, действия,
  параметры шины, обновление данных, ограничения и устранение неполадок.
- [Заметки о выпусках](docs/releases/) — что изменилось в каждой версии.
- [Библиотека протокола](https://github.com/sergeyastakhov/eletechsup-modbus-library) — карты
  регистров и документация устройств.

## Лицензия

MIT — см. [LICENSE](LICENSE).
