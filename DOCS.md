# HAI

Vytvoří jednorázový balíček s popisem tvé konfigurace Home Assistantu pro AI. Balíček neobsahuje hesla, aktuální stavy, historii ani polohu. Nic nikam neodesílá, předáváš ho sám.

## Použití

1. Na kartě **Informace** klikni na **Spustit** a potom na **Otevřít webové rozhraní**. Zapni si i **Zobrazit v postranním panelu**, ať máš HAI po ruce.
2. Na kartě **Zeptat se AI** napiš, co chceš, a klikni na **Zkopírovat pro AI**. Když má AI upravit existující automatizace, zaškrtni je.
3. Text vlož do chatu. Před prvním použitím si ho projdi: jsou v něm názvy místností, zařízení a zón i jména osob.
4. Odpověď vlož na kartě **Zkontrolovat návrh** a klikni na **Porovnat**. Uvidíš rozdíly a upozornění.
5. U změny, kterou chceš, klikni na **Přijmout: zkopírovat YAML** a na **Otevřít editor v HA**. Tam zvol **⋮ → Upravit v YAML**, text vlož a ulož.

HAI sám nic neukládá do HA ani neodesílá na internet. Po změně konfigurace klikni v panelu na **Obnovit export**. Aplikace se po 30 minutách bez použití vypne, příště ji znovu spusť.

Celý archiv je i ve složce `share/ha-ai` jako `hai-context.zip`. Až ho nebudeš potřebovat, smaž ho.

## Volby

| Volba | Výchozí | Význam |
|---|---|---|
| `ui_helpers` | zapnuto | Definice skupin, šablon a dalších pomocníků. Patří sem i šablony z `configuration.yaml`. HAI kvůli nim čte dva soubory, ve kterých mohou být i přihlašovací údaje. Převezme z nich jen vyjmenovaná pole pomocníků. Po vypnutí se soubory vůbec neotevřou. |
| `dashboards` | vypnuto | Přidá dashboardy, aby AI mohla poradit i se vzhledem. Obrázky, adresy a účty se skryjí, neznámá nastavení doplňkových karet se vynechají. |
| `panel` | zapnuto | Po exportu nechá běžet panel. Po vypnutí aplikace skončí hned po exportu. |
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
| `yaml_invalid` v panelu | Návrh od AI má chybu na uvedeném řádku. Popros AI o opravu. |
| `internal_error` | Chyba v HAI. Nahlas verzi HA a HAI, nikdy ne svoji konfiguraci. |

Varování nejsou chyby. Říkají, co v exportu chybí, a podrobnosti jsou v `export-report.json`. Dvě stojí za pozornost:

- `rules_with_missing_targets`: některé pravidlo míří na odstraněné zařízení nebo entitu. V `automations.yaml` najdi `<unknown_id_…>` a v HA vyber cíl znovu.
- `blueprints_incomplete`: některý použitý blueprint se nepodařilo přečíst. AI uvidí jen část jeho nastavení.
- `yaml_templates_incomplete`: část šablon je v souborech, které HAI nečte (`packages`, `!include_dir_…`).

## Co HAI nedělá

Nemá přístup k ovládání HA, k API ani k internetovým službám, nespouští se samo a nic do HA nezapisuje. Panel je dostupný jen přes HA a jen správcům. Celou konfiguraci má připojenou jen pro čtení. Soubory s hesly technicky vidí, ale neotevírá je, s výjimkami popsanými u volby `ui_helpers`. Archiv ve složce `share` mohou číst i ostatní aplikace a uživatelé Samby.
