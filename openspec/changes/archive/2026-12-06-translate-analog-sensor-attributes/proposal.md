# Proposal

## Why

Аналоговый сенсор показывает `nominal_min`, `nominal_max` и `out_of_range` как атрибуты состояния, и
интерфейс выводит их английские имена даже при русском языке: Home Assistant переводит имена
атрибутов только если интеграция объявила их в переводах сущности. Сейчас таких объявлений нет, и
русский пользователь видит «Nominal max», «Nominal min», «Out of range».

## What Changes

- Для каждого аналогового сенсора, у которого есть эти атрибуты, добавить в `strings.json`,
  `translations/en.json` и `translations/ru.json` блок
  `entity.sensor.<translation_key>.state_attributes` с именами `nominal_min`, `nominal_max` и
  `out_of_range`.
- Английские имена — «Nominal minimum», «Nominal maximum», «Out of range»; русские —
  «Номинальный минимум», «Номинальный максимум», «Вне диапазона».
- Ключи атрибутов в состоянии MUST остаться прежними: переводятся только подписи, а шаблоны и
  автоматизации продолжают обращаться к `nominal_min`/`nominal_max`/`out_of_range`.
- Версия остаётся 0.2.1; правка входит в тот же выпуск.
- **Breaking:** нет.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `eletechsup-analog`: имена атрибутов предела переводятся вместе с сущностью.

## Impact

- `custom_components/eletechsup/strings.json`, `translations/en.json`, `translations/ru.json`.
- `docs/releases/0.2.1.md`.
- Тест полноты переводов уже сверяет ключи; отдельный тест проверяет наличие блока у каждой
  аналоговой сущности.
