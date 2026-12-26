# HAI · Home Assistant + AI

**HA** a **AI** sdílejí písmeno A. HAI se čte jako „hi“ 👋

HAI umožní používat AI při nastavování chytré domácnosti, aniž by AI získala přístup k Home Assistantu. Na tvůj pokyn vytvoří jednorázový balíček s popisem konfigurace: místnosti, zařízení a jejich schopnosti, entity, automatizace, skripty, scény a pomocníky. Balíček předáš modelu, který podle něj navrhne konkrétní YAML. Ten pak sám zkontroluješ a vložíš do HA.

**Stav projektu** — experimentální verze. Vyzkoušené s HA Core 2026.12.2 na HA OS, viz [kompatibilita](docs/compatibility.md).

## Instalace

Potřebuješ Home Assistant OS na Intel/AMD nebo 64bitovém ARM (Raspberry Pi 4 a 5, Home Assistant Green).

[![Přidat repozitář do Home Assistantu](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FKoksaJanosch%2Fhai)

1. Klikni na tlačítko výše a přidání repozitáře potvrď.
2. V obchodu najdi **HAI**, klikni na **Instalovat** a potom na **Spustit**.

Bez tlačítka: otevři **Nastavení → Aplikace** a dole klikni na tlačítko pro instalaci aplikace. Teprve v obchodu, který se otevře, je vpravo nahoře nabídka **⋮**. Zvol **Repozitáře** a přidej `https://github.com/KoksaJanosch/hai`.

Použití, volby a chybové kódy popisuje [návod](DOCS.md).

## Vývoj a testy

Potřebuješ Python 3.12 nebo novější.

```
python -m pip install -e ".[dev]"
python -m pytest -q
python -m hai --config <složka s konfigurací> --out <výstup> --state <složka pro zámek>
```

Při vývoji používej jen syntetická data. Obraz aplikace sestaví `docker build .` a manifest je v `config.yaml`.

## K čemu to je

| Požadavek na AI | Co k němu AI z balíčku dostane |
|---|---|
| „Udělej automatizaci pro obývák: po setmění při pohybu rozsviť lampu na 40 % a po 5 minutách bez pohybu zhasni.“ | Oblast obývák, její entity, typ senzoru, podporované režimy světla, existující automatizace na stejná světla. |
| „Doporuč automatizace, které nám chybí.“ | Inventář zařízení podle místností a schopností a přehled toho, co je už automatizované. |
| „Proč se v koupelně předčasně ukončí ruční boost topení?“ | Graf vazeb: kdo čte pomocníka režimu, kdo zapisuje do které hlavice, režimy automatizací. |
| „Přepiš tyhle tři automatizace do jedné se `choose`.“ | Plný YAML pravidel s původními ID entit, připravený k úpravě. |

## Co AI uvidí a co ne

| AI uvidí (konfigurace) | AI neuvidí (život v domě a přístupy) |
|---|---|
| Názvy a ID entit, zařízení, oblastí, pater a štítků | Aktuální stavy, historii, logbook, statistiky, záznamy běhů (traces) |
| Schopnosti entit: třída zařízení, jednotky, podporované režimy, rozsahy | Polohu osob, GPS, souřadnice zón a domova, přítomnost |
| Automatizace (i z blueprintů), skripty, scény, volitelně dashboardy a pomocníky včetně šablon a skupin vytvořených v UI | Hesla, tokeny, `secrets.yaml`, webhook ID, URL, IP a MAC adresy, sériová čísla |
| Statický graf vazeb a možné konflikty | Obrázky, kamery, média, zálohy, databázi, logy, nastavení ostatních integrací |
| Verzi HA Core pro správnou syntaxi návrhů | Žádný kanál zpět: účet, token, API, SSH ani síťový přístup |

Podrobné třídy dat a model hrozeb popisuje [bezpečnostní model](docs/security.md).

## Jak bude export fungovat

1. V HA OS ručně spustíš aplikaci HAI, případně tlačítkem v Lovelace.
2. HAI offline přečte jen vyjmenované soubory konfigurace, sestaví nový model z povolených polí, odstraní tajemství a ověří výsledný ZIP. Pak skončí.
3. Archiv `hai-context.zip` si ze složky `/share/ha-ai/` zkopíruješ přes soukromé sdílení a zkontroluješ hlášení.
4. Model dostane buď jen souhrn `context.md`, nebo rozbalený archiv v izolovaném pracovním adresáři agenta. Pokyny pro AI jsou v archivu v souboru `AGENTS.md`.
5. Návrh posoudíš a vložíš do HA sám, typicky přes editor automatizace v režimu YAML. Po změně konfigurace si vyžádáš nový export.

## Důležitá upozornění

- **Hranici tvoří soubor, ne nastavení agenta.** AI nemá k HA přístup, protože dostane jen statický archiv. Pokud agentovi zároveň dáš token, MCP server pro HA nebo SSH, tato ochrana neplatí.
- **Konfigurace pořád něco prozrazuje.** Názvy místností, jména členů domácnosti v názvech entit, časy v pravidlech nebo modely zabezpečovacích zařízení. První verze tyto údaje neskrývá, profil `strict` s pseudonymy je odložený. Pro čistě lokální práci použij lokální model.
- **Zástupce před vložením nahraď.** Hodnoty jako `<url_1>` jsou platný YAML, takže je HA může uložit a automatizace přestane fungovat. Doplň je z původní automatizace.
- **Návrhy AI jsou jen návrhy.** Před vložením zkontroluj hlavně zámky, alarm, garážová vrata, topení a vše, co ovlivňuje bezpečnost. Výsledek ověř v záznamu běhu automatizace.
- Export zachycuje uložená pravidla v okamžiku čtení. Neprokazuje, co se skutečně spustilo, a neslouží k obnově HA.

## Dokumentace

- [Návod k aplikaci](DOCS.md) a [změny](CHANGELOG.md)
- [Rozhodnutí, architektura a plán](docs/design.md)
- [Bezpečnostní model a třídy dat](docs/security.md)
- [Datový kontrakt a formát exportu](docs/export.md)
- [Kompatibilita s Home Assistantem](docs/compatibility.md)
- [Krok 0: ověření přínosu na syntetické domácnosti](examples/krok-0/ukoly.md)
- [Pokyny pro vývojové agenty a akceptační scénáře](AGENTS.md)

Do tohoto repozitáře patří zdrojový kód, dokumentace a syntetické testy. Skutečné konfigurace ani exporty sem neukládej.

## Licence

[MIT](LICENSE). Program můžeš volně používat, upravovat i šířit, bez záruky.
