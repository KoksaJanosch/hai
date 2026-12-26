# Kompatibilita s Home Assistantem

[Úvod](../README.md) · [Architektura](design.md) · [Datový kontrakt](export.md#kompatibilita-při-každém-ručním-exportu)

**Stav:** ověřeno na syntetických vstupech a na souborech, které vytvořil skutečný HA Core v kontejneru se smyšlenou domácností. Verzi 0.2.0 si vlastník nainstaloval přes HA OS. Podporu nové verze deklaruj teprve po ověření.

## Ověřené verze

| HAI | Formát ZIP | Core (nejstarší / nejnovější) | Druh ověření | HA OS / Supervisor | Výsledek |
|---|---|---|---|---|---|
| 0.1.0 (prototyp) | 1.0 (návrh) | 2026.12.2 / 2026.12.3 | simulované | — | testy prošly na Linuxu (Python 3.12) a Windows (Python 3.13) |
| 0.2.0 | 1.1 | 2026.12.2 / 2026.12.3 | simulované | — | testy prošly na Linuxu a Windows |
| 0.2.0 | 1.1 | 2026.12.2 | kontejner | — / 2026.12.4 | HA Core v izolovaném kontejneru, domácnost vytvořená přes jeho API. Export aplikací na amd64 i aarch64 (emulace) prošel. Manifest přijal validátor Supervisoru. |
| 0.2.0 | 1.1 | 2026.12.2 | instalace | 18.4 / 2026.12.4 | Instalace z veřejného repozitáře a ruční export u vlastníka prošly. Nalezené chyby opravuje 0.2.1. |
| 0.2.1 | 1.2 | 2026.12.2 / 2026.12.3 | simulované | — | testy prošly na Linuxu a Windows |
| 0.3.0 | 1.3 | 2026.12.2 / 2026.12.3 | simulované | — | testy prošly na Linuxu a Windows, blueprinty i na dvou vzorech z Core 2026.12.2 |
| 0.4.0 | 1.3 | 2026.12.2 / 2026.12.3 | simulované | — | testy prošly na Linuxu a Windows. Obraz a panel vyzkoušené v kontejneru se síťovou adresou Supervisoru a v prohlížeči, v HA OS zatím ne. |

Druh ověření: `simulované` (syntetické vstupy v testech), `kontejner` (skutečný HA Core bez HA OS) nebo `instalace` (oddělená testovací instalace HA OS). Verze HA OS a Supervisoru se uvádějí jen u instalačních testů.

## Podporované verze registrů

| Zdroj | `version` | `minor_version` | Syntetické fixtures (před a po migraci) | Poznámka |
|---|---|---|---|---|
| `core.entity_registry` | 1 | 24 | jen aktuální verze | |
| `core.device_registry` | 3 | 4 | jen aktuální verze | včetně `child_devices` |
| `core.area_registry` | 1 | 9 | jen aktuální verze | |
| `core.floor_registry` | 1 | 3 | jen aktuální verze | jiná verze se vynechá a vykáže |
| `core.label_registry` | 1 | 2 | jen aktuální verze | jiná verze se vynechá a vykáže |
| `person` | 2 | 1 | jen aktuální verze | jiná verze se vynechá a vykáže |
| `zone` | 1 | 1 | jen aktuální verze | jiná verze se vynechá a vykáže |
| pomocníci `input_*`, `counter`, `timer`, `schedule` | 1 | 1, `input_select` také 2 | jen aktuální verze | |
| `lovelace`, `lovelace_dashboards`, `lovelace.<id>` | 1 | 1 | jen aktuální verze | jiná verze se vynechá a vykáže |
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
