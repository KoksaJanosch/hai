# HAI

Vytvoří jednorázový balíček s popisem tvé konfigurace Home Assistantu pro AI. Balíček neobsahuje hesla, aktuální stavy, historii ani polohu. Nic nikam neodesílá, předáváš ho sám.

## Použití

1. Na kartě **Informace** klikni na **Spustit**. Aplikace za několik sekund sama skončí, to je v pořádku.
2. Na kartě **Protokol** zkontroluj, že je tam `Export hotový`.
3. Přes Sambu nebo jinou správu souborů otevři složku `share/ha-ai` a zkopíruj `hai-context.zip` do počítače.
4. Rozbal ho a projdi `context.md`. Jsou v něm názvy místností, zařízení a zón i jména osob.
5. Do chatu s AI vlož `context.md`. Když má AI upravit existující automatizaci, přidej i `automations.yaml`. Když má upravit dashboard, zapni volbu `dashboards` a přidej `dashboards.yaml`.
6. Návrh zkontroluj a vlož do HA sám: **Nastavení → Automatizace → Vytvořit → Upravit v YAML**.

Po změně konfigurace spusť aplikaci znovu. Starý archiv se přepíše. Až ho nebudeš potřebovat, smaž ho.

## Volby

| Volba | Výchozí | Význam |
|---|---|---|
| `ui_helpers` | zapnuto | Definice skupin, šablon a dalších pomocníků. Patří sem i šablony z `configuration.yaml`. HAI kvůli nim čte dva soubory, ve kterých mohou být i přihlašovací údaje. Převezme z nich jen vyjmenovaná pole pomocníků. Po vypnutí se soubory vůbec neotevřou. |
| `dashboards` | vypnuto | Přidá dashboardy, aby AI mohla poradit i se vzhledem. Obrázky, adresy a účty se skryjí, neznámá nastavení doplňkových karet se vynechají. |
| `include_disabled_entities` | vypnuto | Exportuje i entity vypnuté v HA. |
| `exclude_domains` | prázdné | Domény, které v exportu nebudou. Pro osoby a zóny napiš `person` a `zone`. |
| `exclude_entities` | prázdné | Jednotlivé entity, například `lock.vchod`. |

## Tlačítko na nástěnce

Aplikaci lze spustit akcí `hassio.app_start`. ID aplikace je v adrese její stránky v HA, například `a1b2c3d4_hai`.

```yaml
type: button
name: Export pro AI
tap_action:
  action: perform-action
  perform_action: hassio.app_start
  data:
    app: a1b2c3d4_hai
```

Tlačítko export jen spustí. Jestli se povedl, ukáže protokol aplikace.

## Když export selže

Nový archiv nevznikne a předchozí zůstane. V protokolu je jeden z kódů:

| Kód | Co s tím |
|---|---|
| `source_changed` | HA soubor během čtení změnil. Spusť export znovu. |
| `registry_version_unsupported` | Tvoje verze HA používá formát, který HAI ještě nezná. Počkej na novou verzi HAI. |
| `yaml_…`, `rule_…` | Uvedený soubor má chybu nebo zápis, který HAI nezná. Zkontroluj ho v HA. |
| `leak_detected` | Kontrola našla v hotovém archivu hodnotu, která tam nesmí být, a archiv zahodila. |
| `options_invalid` | Neplatná volba. Zkontroluj kartu Konfigurace. |
| `already_running` | Jeden export už běží. |
| `output_write_failed`, `output_unavailable` | Do `share/ha-ai` nejde zapsat. Zkontroluj volné místo. |
| `internal_error` | Chyba v HAI. Nahlas verzi HA a HAI, nikdy ne svoji konfiguraci. |

Varování nejsou chyby. Říkají, co v exportu chybí, a podrobnosti jsou v `export-report.json`. Dvě stojí za pozornost:

- `rules_with_missing_targets`: některé pravidlo míří na odstraněné zařízení nebo entitu. V `automations.yaml` najdi `<unknown_id_…>` a v HA vyber cíl znovu.
- `blueprints_incomplete`: některý použitý blueprint se nepodařilo přečíst. AI uvidí jen část jeho nastavení.
- `yaml_templates_incomplete`: část šablon je v souborech, které HAI nečte (`packages`, `!include_dir_…`).

## Co HAI nedělá

Nemá přístup k ovládání HA, k API ani k internetovým službám, nespouští se samo a nic do HA nezapisuje. Celou konfiguraci má připojenou jen pro čtení. Soubory s hesly technicky vidí, ale neotevírá je, s výjimkou popsanou u volby `ui_helpers`. Archiv ve složce `share` mohou číst i ostatní aplikace a uživatelé Samby.
