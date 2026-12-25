# Kompatibilita s Home Assistantem

[Úvod](../README.md) · [Architektura](design.md) · [Datový kontrakt](export.md#kompatibilita-při-každém-ručním-exportu)

**Stav:** ověřeno jen na syntetických vstupech podle zdrojového kódu Core, ne na instalaci. Podporu nové verze deklaruj teprve po ověření.

## Ověřené verze

| HAI | Formát ZIP | Core (nejstarší / nejnovější) | Druh ověření | HA OS / Supervisor | Výsledek |
|---|---|---|---|---|---|
| 0.1.0 (prototyp) | 1.0 (návrh) | 2026.12.2 / 2026.12.3 | simulované | — | testy prošly na Linuxu (Python 3.12) a Windows (Python 3.13) |

Druh ověření: `simulované` (syntetické vstupy v testech) nebo `instalace` (oddělená testovací instalace HA OS). Verze HA OS a Supervisoru se uvádějí jen u instalačních testů.

## Podporované verze registrů

| Zdroj | `version` | `minor_version` | Syntetické fixtures (před a po migraci) | Poznámka |
|---|---|---|---|---|
| `core.entity_registry` | 1 | 24 | jen aktuální verze | |
| `core.device_registry` | 3 | 4 | jen aktuální verze | včetně `child_devices` |
| `core.area_registry` | 1 | 9 | jen aktuální verze | |
| `core.floor_registry` | — | — | — | |
| `core.label_registry` | — | — | — | |
| `person`, `zone` | — | — | — | |
| pomocníci `input_*`, `counter`, `timer`, `schedule` | 1 | 1, `input_select` také 2 | jen aktuální verze | |
| `core.config_entries` (jen pomocníci) | 1 | 5 | jen aktuální verze | jiná verze se vynechá a vykáže |

## Syntaxe YAML

| Prvek | Podporované zápisy | Normalizace výstupu |
|---|---|---|
| Spouštěče | `trigger`/`triggers`, `platform:`/`trigger:` | současný zápis |
| Podmínky | `condition`/`conditions` | současný zápis |
| Akce | `action`/`actions`, `service:`/`action:` | současný zápis |

## Postup při novém vydání Core

1. Projít [poznámky k vydání HA Core](https://github.com/home-assistant/core/releases) od poslední ověřené verze: změny YAML, migrace registrů a jejich zdrojový kód.
2. Přidat syntetické fixtures nové struktury a spustit celou sadu testů.
3. Doplnit řádky výše. Ukončení podpory uvést s dotčenými verzemi a důvodem v poznámkách k vydání.
