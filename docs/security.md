# Bezpečnostní model a třídy dat

[Úvod](../README.md) · [Architektura](design.md) · [Datový kontrakt](export.md) · [Pokyny agentům](../AGENTS.md)

## Cíl ochrany

AI má rozumět tomu, **jak je domácnost nastavená**, aby mohla navrhovat a opravovat automatizace. Nesmí se dozvědět, **co se v domácnosti děje**, ani získat **cestu do instalace**. Ochrana stojí na architektuře: AI dostane statický soubor vytvořený na pokyn uživatele. Nedostane účet, token, síťový kanál ani běžící službu.

## Třídy dat

Každý zdroj a každé pole patří do jedné třídy. Třída určuje, zda a jak se pole exportuje. Nové pole bez přiřazené třídy se neexportuje.

| Třída | Příklady | Pravidlo |
|---|---|---|
| **C — Configuration (konfigurace)** | ID a názvy entit, zařízení, oblastí, pater, štítků; třída zařízení, jednotky, podporované režimy a rozsahy; pravidla, šablony, deklarované hodnoty akcí; výrobce a model zařízení | Exportuje se v původní podobě po filtraci polí. Je to účel nástroje. |
| **P — Personal (osoby a domácnost)** | Jména osob, názvy entit obsahující jméno, názvy zón, rozvrhy pomocníka `schedule`, volné texty (popisy, texty notifikací) | Profil `standard`: exportuje se a volné texty projdou čističem. Profil `strict`: osoby se nahradí pseudonymy, volné texty a rozvrhy se vynechají. |
| **S — Secrets (tajemství a identifikátory)** | `secrets.yaml`, `!secret`, `!env_var`, hesla, tokeny, API klíče, webhook ID, URL, IP, MAC, sériová čísla, `unique_id`, identifikátory a připojení zařízení, `configuration_url`, e-maily, telefonní čísla, nastavení integrací | **Nikdy.** Zdroj se neotevírá, nebo se hodnota nahradí zástupcem bez původního obsahu i názvu. Profilem nelze změnit. |
| **L — Live (živá a historická data)** | Aktuální i obnovené stavy, atributy, historie, logbook, statistiky, energie, traces, `last_triggered`, poloha, souřadnice, přítomnost, kamery, média, záznamy, zálohy | **Nikdy.** Zdroje se neotevírají. Profilem nelze změnit. |

Rozlišuj deklaraci od měření: „nastav topení na 22 °C“ v akci je konfigurace C. Naměřených 21,4 °C je živý stav L. Uložená scéna je deklarace, ale editor do ní ukládá i atributy okamžitého stavu. Proto se u scén exportují jen vyjmenované cílové atributy (viz [datový kontrakt](export.md#scény)).

## Model hrozeb

| Hrozba | Opatření | Zbytkové riziko |
|---|---|---|
| AI nebo poskytovatel modelu získá přístup k ovládání či čtení HA | Žádné API, token ani síť; jen statický archiv | Uživatel dá agentovi jiný kanál (MCP, token). Upozornění v README a v archivu. |
| Tajemství unikne do cloudu | Zakázané zdroje se neotevírají, pole S se nahrazují, čistič hodnot, závěrečný detektor úniků nad celým archivem | Neznámý formát tajemství ve volném textu. Profil `strict` volné texty vynechá. |
| Profilování režimu domácnosti z historie | Třída L se nečte, ani pro odvození | Časy v pravidlech a rozvrhy prozradí plánovaný režim (třída P). |
| Prompt injection v názvech a textech ovlivní model příjemce | `AGENTS.md` v archivu označí obsah za data; limit délky a znaků u názvů; agent nemá nástroje k HA | Model může vrátit zavádějící návrh. Uživatel kontroluje každou změnu. |
| Prompt injection ovlivní exportér | Exportér nic nevykonává: bezpečný YAML, žádná Jinja, žádné příkazy ani síť | — |
| AI navrhne nebezpečnou automatizaci (odemčení, vypnutí alarmu, vrata, topení) | `AGENTS.md` v archivu vyžaduje u citlivých domén výslovné varování a potvrzení | Uživatel varování přehlédne. |
| Útok na dodavatelský řetězec exportéru | Minimum závislostí s pevnými verzemi, žádné stahování za běhu, čtení jen pro čtení | Kompromitovaný obraz kontejneru. Ověřovat zdroj a kód. |
| Archiv unikne ze share | Jediný poslední archiv, omezená práva souboru, žádná www ani veřejná URL | Jiné aplikace a uživatelé Samby se share. Archiv po použití smaž. |
| Částečný nebo neověřený archiv | Sestavení v paměti, validace, atomické nahrazení | — |

## Mimo rozsah ochrany

- Důvěrnost vůči správci HA OS a ostatním aplikacím se stejnými oprávněními.
- Anonymita: i bez jmen může kombinace místností, zařízení a pravidel domácnost identifikovat.
- Správnost návrhů AI. HAI dodává podklady, za změny odpovídá uživatel.

## Doporučené použití

1. Pro běžné návrhy stačí profil `standard`. Pokud nechceš poskytovateli modelu prozradit jména členů domácnosti, použij `strict`.
2. Modelu dávej jen potřebné části. Na otázku o obýváku obvykle stačí `context.md`.
3. Agentovi s přístupem k souborům dej rozbalený archiv v prázdném adresáři. Nedávej mu současně token, MCP pro HA, SSH ani přístup ke konfiguraci HA.
4. Před vložením zkontroluj každou změnu. U citlivých domén ji nejdřív vyzkoušej ručně.
5. Po skončení smaž kopie archivu, které už nepotřebuješ.

## Kontrolní seznam před sdílením archivu

- [ ] `export-report.json` neobsahuje chyby a nečekaná varování.
- [ ] Profil odpovídá tomu, komu archiv předáváš.
- [ ] Prošel jsem `context.md` a nenašel nic, co nechci sdílet.
- [ ] Agent nemá žádný jiný přístup k HA.
