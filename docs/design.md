# Rozhodnutí, architektura a plán

[Úvod](../README.md) · [Bezpečnostní model](security.md) · [Datový kontrakt](export.md) · [Kompatibilita](compatibility.md) · [Pokyny agentům](../AGENTS.md)

## Požadavky vlastníka

- AI má umět navrhnout novou automatizaci, upravit stávající a doporučit chybějící. K tomu potřebuje skutečné názvy a ID entit, oblasti a schopnosti zařízení.
- AI nesmí mít přístup k instalaci: žádný účet, token, API, síťový kanál ani běžící služba. Nesmí dostat historii, aktuální stavy, polohu ani tajemství.
- Export pouze na výslovné vyžádání. Žádný časovač, sledování změn ani automatický start po restartu.
- Uživatel rozhoduje o předání dat i o každé aplikované změně. Žádný zpětný kanál do HA.
- Export je použitelný bez konkrétního poskytovatele AI. HAI samo model nevolá.

## Záznam rozhodnutí

Každé rozhodnutí měnící rozsah dat, oprávnění nebo formát se zapisuje sem s datem a důvodem. Změnu dolož testy.

| Datum | Rozhodnutí | Důvod a důsledek |
|---|---|---|
| 2026-12-22 | **Původní názvy a ID konfigurace jsou výchozí.** Pseudonymizace osob a vynechání volných textů zapíná profil `strict`. | Bez skutečných ID nelze vytvořit vložitelný YAML ani doporučení pro konkrétní místnost. Ochrana se přesouvá z anonymizace na vyloučení tříd S a L ([třídy dat](security.md#třídy-dat)). Díky stabilním ID lze porovnat dva exporty. |
| 2026-12-22 | **Registry zařízení, oblastí, pater, štítků, osob a zón patří do první použitelné verze.** | Požadavky typu „obývák“ potřebují oblasti. Automatizace z UI používají device triggery a akce, bez registru zařízení by zůstaly nevyřešené. |
| 2026-12-22 | **Schopnosti entit se čtou z registru entit, ne ze stavů.** | Registr obsahuje třídu zařízení, jednotky, podporované funkce a statické schopnosti. Živé atributy nejsou potřeba. |
| 2026-12-22 | **`core.config_entries` se neotevírá.** *Nahrazeno rozhodnutím z 2026-12-25.* | Soubor obsahuje přihlašovací údaje integrací. Pomocníci vytvoření v UI jako config entries (template, group, utility_meter aj.) budou vidět jako entity bez definice. Omezení se vykazuje v reportu. |
| 2026-12-22 | **Archiv obsahuje pokyny pro AI (`AGENTS.md`) a souhrn `context.md`.** | Agenti pokyny načítají automaticky. Souhrn se vejde do chatu bez rozbalování archivu. |
| 2026-12-25 | **Třídy dat mají anglické zkratky C, P, S, L** (Configuration, Personal, Secrets, Live) místo K, O, S, Ž. | Zkratky se shodují s kódem (`DataClass.C/P/S/L`) a tabulkami projekce. Výklad zůstává česky. |
| 2026-12-25 | **Offline náhled změn od AI s přijetím nebo odmítnutím (fáze 3).** AI vrací strukturovaný balíček `changes.yaml` (nové, upravené, smazané objekty podle ID). Statická stránka `review.html` bez sítě ukáže rozdíl proti exportu, upozorní na citlivé domény, více zapisovatelů a neexistující `entity_id` a vytvoří YAML jen z přijatých změn. | Uživatel vidí, co se mění, a rozhoduje o každé změně. Do HA se nic nezapisuje, výsledek vloží uživatel ručně. Zpětný kanál ani import tím nevzniká. |
| 2026-12-25 | **Definice pomocníků z UI se čtou z `core.config_entries`, ve výchozím stavu zapnuto (`ui_helpers`).** Exportují se jen vyjmenované typy a pole. Nahrazuje rozhodnutí z 2026-12-22. | Skupiny a šablony tvoří asi polovinu pomocníků vlastníka a bez definic by AI neviděla jejich logiku. Vlastník přijímá, že HAI soubor s přihlašovacími údaji přečte, pokud se z něj do exportu pro AI nic dalšího nedostane. Záruka zde stojí na filtru a jeho testech, ne na neotevření souboru. |
| 2026-12-25 | **Profil `strict` se odkládá, první verze má jen `standard`.** | Jména jsou i v názvech zařízení, místností a šablonách, česky navíc skloňovaná, takže úplné skrytí nelze zaručit. YAML s pseudonymy nejde přímo vložit do HA. |
| 2026-12-25 | **Zástupci se číslují** (`<url_1>`). | Uživatel i náhled změn rozliší, kterou hodnotu doplnit. Nevyplněný zástupce blokuje export z `review.html`. |
| 2026-12-25 | **`review.html` se dodává mimo archiv pro AI.** `changes.yaml` nese otisk výchozího exportu. Upřesňuje rozhodnutí o náhledu změn. | Agent s právem zápisu do rozbaleného archivu by mohl upravit nástroj, který ho má kontrolovat. Otisk odhalí návrh vytvořený nad jiným exportem. |
| 2026-12-25 | **Před kódem proběhne krok 0 na syntetické domácnosti.** Zařízení a oblasti se přesouvají do prototypu. | Levně ověří, zda formát AI stačí. Bez oblastí nelze otestovat základní scénář s obývákem. |

| 2026-12-25 | **Osoby, zóny, patra, štítky a zbylí pomocníci z UI se exportují** podle [projekce polí](export.md#projekce-polí). `otp` se vynechává. | Vlastník požádal o doplnění chybějících částí. Poloha, účty a obrázky osob zůstávají zakázané. Definice `otp` obsahuje tajný klíč. |
| 2026-12-25 | **Repozitář je zároveň repozitářem aplikací HA.** Manifest a `Dockerfile` jsou v kořeni a obraz sestaví Supervisor u uživatele. | Vlastník chce repozitář zveřejnit. Není potřeba registr obrazů ani účet navíc. Základní obraz a PyYAML jsou připnuté otiskem. |
| 2026-12-25 | **Podporuje se amd64 i aarch64.** | Kód nezávisí na architektuře a základní obraz existuje pro obě. |
| 2026-12-26 | **Šablony se čtou i z `configuration.yaml`, `templates.yaml` a `template.yaml`.** Z `configuration.yaml` jen klíč `template`. Řídí to volba `ui_helpers`. | Vlastník schválil doplnění chybějících definic šablon. Soubor může obsahovat přihlašovací údaje, proto ho čte jediný modul a ostatní klíče zahazuje. |
| 2026-12-26 | **Cizí majáky iBeacon se neexportují**, pokud nejsou pojmenované, zařazené nebo použité v pravidle. | Jde o zařízení cizích lidí a v prvním skutečném exportu tvořily pětinu řádků souhrnu. |
| 2026-12-26 | **Dashboardy se exportují volitelně (`dashboards`, výchozí vypnuto).** Obrázky, adresy, účty a styly se nahradí nebo vynechají. | Vlastník chce od AI rady i ke vzhledu. Obsahují ale volné texty a adresy, proto se zapínají výslovně. |
| 2026-12-26 | **Čtou se blueprinty, které používá některé pravidlo.** Vstupy se dosadí a výsledek je v `blueprint-rules.yaml`. | V prvním skutečném exportu chyběl obsah čtvrtiny automatizací. Cesta pochází z pravidla, proto ji hlídá přísný vzor bez `..` a skrytých složek. |
| 2026-12-26 | **Náhled změn je panel v aplikaci místo samostatné `review.html`.** Aplikace po ručním spuštění exportuje a pak obsluhuje panel přes ingress. Po 30 minutách bez použití skončí. Nahrazuje rozhodnutí o `review.html` a `changes.yaml` z 2026-12-25. | Vlastník chce pohodlnější práci přímo v HA. AI vrací obyčejný YAML, HAI ho spáruje podle `id` nebo názvu. Do HA se dál nic nezapisuje a aplikace nemá žádné API. Nevyplněný zástupce a `hai_omitted` v návrhu blokují přijetí. |

## Technická rozhodnutí pro první verzi

| Volba | Důvod a důsledek |
|---|---|
| Ručně spouštěná aplikace HA OS v Pythonu | Oddělený proces mimo HA Core. Panel se bez použití sám vypne. |
| Lokální čtení vyjmenovaných souborů | Bez tokenů, REST, WebSocket, MCP a dotazů na živé stavy. Registry jsou interní formát HA, proto se ověřuje verze i struktura. |
| Nový datový model s povolenými poli | Žádné kopírování vstupních souborů. Neznámé pole se do výstupu nedostane. Projekce jsou deklarativní tabulky (typ → pole → třída → pravidlo). |
| ZIP s JSON, YAML a Markdown v UTF-8 | Ruční kontrola a přenos. Deterministický obsah (seřazené klíče, pevné časy položek) kromě ID a času běhu. |
| Jediný poslední úspěšný výstup | Omezuje hromadění dat. Při chybě zůstává předchozí archiv. |
| Jediný profil `standard` | Rozsah zužují jen volby sekcí a vyloučení. `strict` je odložený. |

### Oprávnění a spuštění

Manifest je v [`config.yaml`](../config.yaml). Aplikace se nikdy nespouští sama (`boot: manual_only`), nemá přístup k API HA ani Supervisoru a konfiguraci má připojenou jen pro čtení. Testy hlídají, že tato oprávnění nikdo nerozšíří.

Konfigurace je v kontejneru pod `/homeassistant`. Výsledky se zapisují jen do `/share/ha-ai/`, zámek a dočasná data do soukromého `/data`. Nepovolovat privilegovaný režim, Docker socket, přístup k zařízením ani zveřejněné porty. Žádná telemetrie, aktualizace ani stahování za běhu.

**Hranice důvěry.** Připojení konfigurace pouze pro čtení chrání před zápisem, ale aplikace technicky vidí i tajné soubory. Ochranu proto zajišťuje kód exportéru, který zakázané soubory neotevírá, a testy, které to dokazují. Výjimkou je `core.config_entries`, kde ochranu zajišťuje oddělený modul s allowlistem typů a polí. Vypnutí hostitelské sítě samo nezablokuje odchozí provoz. Možnost síťové izolace ověř na cílovém systému zvlášť. K share mohou mít přístup další aplikace a uživatelé Samby.

**Spuštění.** Pro první test stačí tlačítko Start v detailu aplikace. Pro Lovelace slouží akce `hassio.app_start` (dříve `hassio.addon_start`), viz [návod](../DOCS.md#tlačítko-na-nástěnce). Akci volá HA, exportér Supervisor API nepotřebuje. Přijetí požadavku nepotvrzuje úspěšný export, výsledek ukazuje log aplikace a ID běhu v archivu.

### Průběh jednoho běhu

1. Ověřit volby a získat výhradní zámek v `/data`. Druhý běh odmítnout.
2. Otevřít jen vyjmenované zdroje přes bezpečnou vrstvu souborů, ověřit cesty a číst s limity. Při změně zdroje během čtení běh ukončit, protože soubory HA netvoří transakční snímek.
3. Parsovat bezpečným YAML a JSON parserem. Ověřit verze registrů a strukturu.
4. Promítnout vstupy na povolená pole podle tříd dat. Nahradit tajemství zástupci.
5. Z filtrovaného modelu odvodit graf vazeb, index podle oblastí a souhrn `context.md`.
6. Sestavit archiv v paměti s limitem velikosti. Znovu jej otevřít a ověřit jména, schémata, konzistenci a detektor úniků. Neověřená data nikdy nezapisovat do share.
7. Zapsat do nového dočasného souboru s omezenými právy ve stejném adresáři, synchronizovat a atomicky nahradit `hai-context.zip`. Neuklízet cizí soubory.
8. Zalogovat jen výsledek, ID běhu, počty a bezpečné kódy chyb. Při chybě vrátit nenulový kód, uklidit vlastní dočasná data a uvolnit zámek.

### Moduly

Čisté funkce bez závislosti na HA OS. Cesty se předávají explicitně.

| Modul | Odpovědnost |
|---|---|
| `safe_fs` | Allowlist zdrojů, bezpečné otevření (POSIX `O_NOFOLLOW`, `dir_fd`), limity, kontrola změny souboru |
| `yaml_loader` | Bezpečný loader s detekcí duplicitních klíčů, limitem aliasů a hloubky a obsluhou tagů HA |
| `yaml_templates` | Jediné místo, které čte `configuration.yaml`. Vrací jen šablonové entity |
| `blueprints` | Čtení použitých blueprintů a dosazení vstupů |
| `dashboards` | Projekce dashboardů |
| `sources` | Čtení a ověření verzí jednotlivých registrů a YAML souborů |
| `config_entries` | Jediné místo, které čte `core.config_entries`. Vrací jen povolené definice pomocníků a počty vynechaných, chyby převádí na kódy bez obsahu |
| `projection` | Deklarativní tabulky povolených polí, čistič hodnot, číslování zástupců |
| `graph` | Vazby, index oblastí, zapisovatelé na entitu, neúplnost |
| `render` | `context.md`, `AGENTS.md`, `README.md` archivu |
| `validate` | Schémata výstupu, detektor úniků, kontrola konzistence |
| `publish` | ZIP v paměti, atomické nahrazení, zámek |
| `compare` | Čtení návrhu od AI, rozdíl proti exportu a upozornění |
| `panel` | HTTP server pro ingress a stránka v `static/` |
| `cli`, `app` | Vstupní body pro vývoj a pro aplikaci HA, volby, bezpečné kódy chyb |

## Pořadí práce

0. **Ověření přínosu.** Ručně napsaný syntetický [`context.md`](../examples/krok-0/context.md) a [úlohy](../examples/krok-0/ukoly.md) pro AI. Podle výsledků upravit formát před kódováním.
1. **Offline prototyp.** `safe_fs`, `yaml_loader`, projekce registrů entit, zařízení a oblastí a automatizací, `context.md`, validace a ZIP nad syntetickými soubory. Testy audit hookem a kanárky, CI na Linuxu. Bez instalace HA.
2. **První použitelná verze.** Patra, štítky, osoby, zóny bez souřadnic, skripty, scény, pomocníci z `.storage` včetně skupin a šablon z UI, graf vazeb a `AGENTS.md` archivu. Balení pro HA OS, ruční spuštění, návod pro uživatele, tabulka kompatibility.
3. **Rozšíření pokrytí a náhled změn.** Bezpečná podmnožina `!include` s explicitními cestami, detekce packages. Každý nový zdroj vyžaduje vlastní projekci a testy. Náhled změn v panelu (hotovo pro automatizace a skripty, dashboardy později).
4. **Pozdější možnosti.** Výběr sekcí v UI aplikace, porovnání dvou ručně získaných exportů (`diff`), profil `strict`. Přístup k API, živé řízení a síťové služby jsou mimo zadání.

Před vydáním doplnit otestované verze HA a registrů do [tabulky kompatibility](compatibility.md), limity podle měření, instalační postup a ověřené chování při chybě. Nevydávat návrh za otestovanou funkci.

## Otevřené otázky

- **YAML konfigurace mimo standardní soubory.** Packages a `!include_dir_*` v `configuration.yaml`. Varianta: číst z `configuration.yaml` jen klíče nejvyšší úrovně a typy tagů bez hodnot a vykázat nepodporované zdroje.
- **Vývoj na Windows.** Bezpečné otevírání souborů stojí na POSIX funkcích. Testy symlinků a souběhu poběží v Linuxu (WSL, kontejner, CI). Na Windows se výslovně přeskočí.

## Primární zdroje

- [Manifest, oprávnění a mapování adresářů aplikace](https://contributors.home-assistant.io/apps/reference/configuration/)
- [Akce integrace Supervisor](https://www.home-assistant.io/integrations/hassio/)
- [Syntaxe automatizací](https://www.home-assistant.io/docs/automation/yaml/)
