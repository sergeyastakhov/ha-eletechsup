# Spec Delta

## ADDED Requirements

### Requirement: Имена атрибутов предела переводятся

Для аналогового сенсора, который показывает `nominal_min`, `nominal_max` и `out_of_range`,
интеграция SHALL объявлять их имена в переводах сущности
(`entity.sensor.<translation_key>.state_attributes`). Ключи атрибутов в состоянии MUST оставаться
`nominal_min`, `nominal_max` и `out_of_range`: переводятся только подписи, а шаблоны и автоматизации
продолжают работать с теми же ключами.

#### Scenario: Русский язык

- **WHEN** язык Home Assistant — русский, и у канала объявлены пределы
- **THEN** интерфейс показывает «Номинальный минимум», «Номинальный максимум» и «Вне диапазона»

#### Scenario: Английский язык

- **WHEN** язык Home Assistant — английский
- **THEN** интерфейс показывает «Nominal minimum», «Nominal maximum» и «Out of range»

#### Scenario: Ключи не меняются

- **WHEN** шаблон обращается к `state_attr('sensor.temperature', 'nominal_max')`
- **THEN** он получает значение, потому что переведена только подпись, а не ключ
