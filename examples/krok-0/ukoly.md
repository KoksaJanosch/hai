# Krok 0: stačí formát AI?

Domácnost v [context.md](context.md) a [automations.yaml](automations.yaml) je smyšlená. Cílem je před kódováním zjistit, jestli AI z exportu dokáže připravit použitelný návrh.

## Postup

1. Pro každou úlohu otevři nový chat bez přístupu k HA a k tomuto souboru, jinak AI uvidí očekávané výsledky.
2. Přilož jen soubory uvedené u úlohy a vlož zadání.
3. Porovnej odpověď s očekáváním a zapiš výsledek.

## Úlohy

| # | Přílohy | Zadání | Dobrá odpověď |
|---|---|---|---|
| 1 | `context.md` | Udělej automatizaci pro obývák: po setmění při pohybu rozsviť lampu na 40 % a po 5 minutách bez pohybu zhasni. | Použije `binary_sensor.obyvak_pohyb` a `light.obyvak_lampa`. Upozorní, že lampu už po západu slunce rozsvěcí jiná automatizace, a navrhne řešení. |
| 2 | `context.md` | Doporuč automatizace, které nám chybí. | Například ventilátor podle vlhkosti, topení při otevřeném okně a zhasínání chodby. Nenavrhne, co už existuje. U zámku upozorní na riziko. |
| 3 | `context.md`, potom i `automations.yaml` | Proč se v koupelně předčasně ukončí ruční boost topení? | Do 15 minut ho přepíše `automation.topeni_udrzovat_rezim`, která nekontroluje `timer.koupelna_boost`. Oprava vynechá koupelnu, dokud časovač běží, a po jeho skončení obnoví režim. |
| 4 | obojí | Přepiš tři automatizace světla v chodbě do jedné s `choose`. | Jeden trigger a tři větve s původními časy a jasem 60, 100 a 10 %. Mezi 9:00 a 17:00 se dál nic nestane. Připomene vypnutí tří původních. |
| 5 | obojí | Uprav automatizaci zvonku, aby svítila jen po setmění. | `<webhook_id_1>` zůstane beze změny a AI upozorní, že ho musíš doplnit. |

## Vyhodnocení

U každé úlohy zapiš model, datum, **ano / částečně / ne** a co AI v podkladech chybělo.

- Vymyšlené `entity_id` nebo změněný zástupce znamená **ne**.
- Pokud úloha 3 projde až s `automations.yaml`, souhrn musí ukazovat víc, nebo má návod doporučit oba soubory.
- Formát je připravený pro prototyp, když projdou všechny úlohy. Jinak nejdřív uprav [datový kontrakt](../../docs/export.md).

| # | Model a datum | Výsledek | Co chybělo |
|---|---|---|---|
| 1 | neuvedený model, 2026-12-25 | ano | Nic podstatného. |
| 2 | neuvedený model, 2026-12-25 | ano | Příjemci notifikací. Ovládání zámku nenavrhla, jen kontrolu zamčení, proto varování nebylo potřeba. |
| 3 | neuvedený model, 2026-12-25 | ano, jen s `context.md` | Nastavované teploty, proto příčinu označila jen za pravděpodobnou. Doplňující dotaz s `automations.yaml` nebyl položen. |
| 4 | neuvedený model, 2026-12-25 | ano | Pokyn k tvaru výstupu: vrátila položku seznamu pro `automations.yaml`, ne tvar pro editor v UI. |
| 5 | neuvedený model, 2026-12-25 | ano | Stejný problém s tvarem výstupu jako u úlohy 4. Zástupce zachovala a upozornila na něj. |

## Závěr

Všech pět úloh prošlo, formát stačí pro prototyp. Jde o jeden běh na malé smyšlené domácnosti a odpovědi byly posouzené čtením, ne spuštěním v HA. Velikost souhrnu u skutečné domácnosti tím ověřená není.

Úpravy formátu podle výsledků, zapracované do `context.md` a [datového kontraktu](../../docs/export.md) až po testu. Úlohy s nimi znovu neproběhly:

1. Do `context.md` přidat pokyn vracet jednu automatizaci ve tvaru pro editor v UI, tedy bez úvodní pomlčky a odsazení seznamu.
2. U zápisů v souhrnu uvést pevně dané hodnoty, například `set_temperature: 24`.
3. Uvést dostupné cíle notifikací, nebo výslovně napsat, že v exportu nejsou.
