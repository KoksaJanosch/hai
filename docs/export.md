# Datový kontrakt a ochrana soukromí

[Architektura](design.md) · [Testy](../AGENTS.md)

## Obsah archivu

Návrh schématu v1. Všechny názvy položek jsou pevné. Nepoužívej uživatelské názvy cest, komentáře ZIP, původní časy souborů ani metadata hostitele.

| Výstup | Povolený vstup a význam |
|---|---|
| README.md | Statické pokyny pro příjemce, omezení, význam zástupných hodnot. |
| system.json | Verze schématu a exportéru, náhodné ID běhu, čas exportu UTC a seznam zahrnutých sekcí. |
| entities.json | Z registru .storage/core.entity_registry jen prověřené ID, doména, technická platforma, bezpečný název, odkazy na oblast a zařízení. |
| automations.yaml | Z automations.yaml spouštěče, podmínky, akce, větvení, režimy, proměnné a statické odkazy podle podporovaných schémat. |
| scripts.yaml, scenes.yaml | Ze stejnojmenných souborů filtrované sekvence a deklarované cílové hodnoty scén. |
| helpers.json | Z jednotlivě podporovaných registrů pomocníků typ, ID, deklarované meze, krok a prověřené volby. Žádné poslední ani textové výchozí hodnoty. |
| dependencies.json | Staticky rozpoznané vazby filtrovaných objektů a označení neúplnosti. |
| export-report.json | ID běhu, sekce, počty zahrnutí, vynechání a náhrad, kódy důvodů a omezení. Bez původních řetězců. |
| devices.json, areas.json | Později z core.device_registry a core.area_registry jen náhradní ID, bezpečné názvy, výrobce, model a vazby. |
| integrations.json | Později přehled platforem odvozený z povolených zdrojů. Nemusí zachytit všechny instalované integrace. |
| templates.yaml, blueprints/, dashboards/ | Později samostatně filtrované části konfigurace. Dashboardy ve výchozím stavu vypnuté. |

Povinné jsou README, system, report a vybrané podporované sekce. Rozlišuj prázdnou sekci, vypnutou sekci, chybějící volitelný zdroj a nepodporovanou funkci. Neznámou verzi povinného registru odmítni. Nikdy nedoplňuj chybějící možnosti entity z živého stavu ani odhadem.

Příklad syntetické entity a vazeb v JSON, každý blok patří do samostatného souboru.

```json
[{"entity_id":"climate.room_1","domain":"climate","platform":"mqtt"}]
```

```json
[{"source":"automation.rule_1","relation":"reads","target":"input_select.mode_1"},
 {"source":"automation.rule_1","relation":"writes","target":"climate.room_1"}]
```

Rozlišuj spouštěč, čtení v podmínce, zápis akce a volání skriptu. U dynamického cíle uveď nevyřešenou vazbu bez původního výrazu. Vyloučené cíle nesmějí být dohledatelné přes graf. Dva zápisy na stejnou entitu indikují možný konflikt. Graf nedokazuje skutečné pořadí ani nepoužívání entity.

## Pravidla vstupu

- Čti pouze konkrétní povolené soubory pod kořenem konfigurace. Žádné procházení celé .storage, globy nebo kopírování celých registrů.
- Nikdy neotvírej secrets.yaml, .storage/auth*, core.config_entries, core.restore_state, databáze včetně WAL, logy, traces, historii, zálohy, klíče, certifikáty, média ani záznamy kamer.
- Odmítni absolutní cesty od uživatele, únik přes .., symbolické odkazy v libovolné části cesty, speciální soubory a záměnu cesty mezi ověřením a otevřením. Stejně chraň výstup.
- Bezpečný YAML parser bez konstrukce objektů a vykonávání kódu. !secret nahraď bez vyhledání hodnoty i bez zachování názvu tajemství. !include ve výchozím stavu nerozbaluj. Později povol pouze explicitní cesty a typy s kontrolou cyklů. Žádné vykonávání Jinja, příkazů či požadavků.
- Nastav konečné limity počtu a velikosti vstupů, hloubky, YAML aliasů, času a paměti. Duplicitní klíče, nejednoznačné parsování a překročení limitů zastaví běh.

## Pravidla výstupu

1. Vytvoř nový objekt podle konkrétního typu akce nebo entity. Nikdy nepřenášej celé data, attributes, options ani libovolné vnořené slovníky. Nepodporovanou akci označ jako vynechanou bez jejího obsahu.
2. Vynech živé i obnovené hodnoty, historii, GPS, adresy, skutečnou přítomnost, časy posledního spuštění, síťové a hardwarové identifikátory. Deklarovaná teplota akce je pravidlo. Naměřená teplota je soukromý stav.
3. Prověř i klíče, názvy, ID, popisy, aliasy, volby pomocníků a odkazy. Standardně vynech volné texty, URL, webhooky, hlavičky, MQTT payloady, příkazy, obsah notifikací a neznámé literály. U šablon zachovej jen bezpečně rozpoznanou strukturu a odkazy. Neověřitelný výraz nahraď celý.
4. Výchozí vyloučení zahrnuje camera, device_tracker a calendar. Osoby převáděj na person.person_1 apod. Citlivé identifikátory nahrazuj konzistentně ve všech souborech. Mapování platí jen v jednom běhu a zůstává v paměti. Žádné reverzní mapy ani hashe tajných hodnot. Pro tajné literály použij REDACTED_001 apod.
5. Ověř celý hotový archiv včetně metadat a reportu. Povol jen očekávaná jména, typy a pole. Detektory tokenů, URL a osobních údajů jsou doplňková kontrola. Při podezření na únik nebo selhání validace nepublikuj nic.

## Návrh voleb aplikace

```yaml
export:
  entities: true
  automations: true
  scripts: true
  scenes: true
  helpers: true
  dependencies: true
exclude_domains: [camera, device_tracker, calendar]
exclude_entities: []
```

Volby mohou rozsah zúžit. Povinné ochrany nelze vypnout, uživatelská vyloučení se přičítají k výchozím. Neznámé volby odmítej. Další přepínače přidej až s podporou zdroje.

**Zbytkové riziko** — i názvy zařízení, rozvrhy a kombinace pravidel mohou identifikovat domácnost. Pseudonymizace není zárukou anonymity. Před předáním zkontroluj obsah, sdílej jen potřebné části a odstraň nepotřebné kopie.

## Kompatibilita při každém ručním exportu

- Povol samostatné čtení `/homeassistant/.HA_VERSION` podle [implementace HA Core](https://github.com/home-assistant/core/blob/dev/homeassistant/config.py). Do system.json ulož pouze validovanou verzi v poli `ha_core_version_hint`. Jde o údaj z konfiguračního adresáře, který může být po obnově zastaralý. Chybějící či neplatný údaj nahraď null a vydej varování bez původního obsahu. Nezjišťuj verzi přes síť.
- Nezávisle ověř u každého použitého registru klíč, podporovanou kombinaci `version` a `minor_version` a skutečnou strukturu dat. U YAML ověř syntaxi a podporované tvary pravidel. Verze Core sama kompatibilitu nezaručuje.
- Neotestované vydání Core označ v export-report.json varováním. Pokračuj jen při úspěšné validaci všech povinných vstupů. Nepodporovaný volitelný zdroj vynech a vykazuj jako neúplný. Při nepodporovaném povinném zdroji nebo pochybnosti o bezpečnosti nevytvářej nový ZIP.
- README v archivu má příjemci připomenout, aby návrhy YAML přizpůsobil uvedené verzi Core, respektoval varování a při neznámé verzi výslovně uvedl předpoklady.
