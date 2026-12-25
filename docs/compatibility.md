# Kompatibilita s Home Assistantem

[Úvod](../README.md) · [Architektura](design.md) · [Datový kontrakt](export.md#kompatibilita-při-každém-ručním-exportu)

**Stav:** zatím nic neověřeno. Tabulky se plní až na základě testů. Podporu nové verze deklaruj teprve po ověření.

## Ověřené verze

| HAI | Formát ZIP | Core (nejstarší / nejnovější) | Druh ověření | HA OS / Supervisor | Výsledek |
|---|---|---|---|---|---|
| — | 1.0 (návrh) | — | — | — | — |

Druh ověření: `simulované` (syntetické vstupy v testech) nebo `instalace` (oddělená testovací instalace HA OS). Verze HA OS a Supervisoru se uvádějí jen u instalačních testů.

## Podporované verze registrů

| Zdroj | `version` | `minor_version` | Syntetické fixtures (před a po migraci) | Poznámka |
|---|---|---|---|---|
| `core.entity_registry` | — | — | — | |
| `core.device_registry` | — | — | — | |
| `core.area_registry` | — | — | — | |
| `core.floor_registry` | — | — | — | |
| `core.label_registry` | — | — | — | |
| `person`, `zone` | — | — | — | |
| pomocníci `input_*`, `counter`, `timer`, `schedule` | — | — | — | |
| `core.config_entries` (jen pomocníci) | — | — | — | Core 2026.12.3 zapisuje `1` / `5` (zdrojový kód, netestováno) |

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
