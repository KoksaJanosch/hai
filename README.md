# HAI · Home Assistant + AI

**HA** a **AI** sdílejí písmeno A. HAI se čte jako „hi“ 👋

HAI má připravit podklady pro práci s AI nad konfigurací Home Assistantu. Typická otázka zní „Které automatizace nastavují teplotu v koupelně a může některá předčasně ukončit ruční boost?“ K odpovědi stačí pravidla a jejich vazby. Skutečné teploty, pohyb obyvatel a historie zůstávají doma.

**Stav projektu** — návrh před implementací. Repozitář zatím neobsahuje instalovatelnou aplikaci.

## Jak bude export fungovat

1. V HA OS ručně spustíš HAI, případně tlačítkem v Lovelace.
2. Lokální aplikace přečte vybrané části uložené konfigurace, sestaví filtrovaný model a ověří výsledný ZIP. Pak skončí.
3. Ze složky `/share/ha-ai/` si přes soukromé sdílení zkopíruješ jen výsledný archiv. Zkontroluješ hlášení i obsah souborů.
4. Vybrané soubory předáš modelu nebo je rozbalíš do izolovaného pracovního prostředí agenta. AI nepotřebuje účet, token, SSH ani síťový přístup k HA.
5. Změny posoudíš a aplikuješ sám. Po změně konfigurace si můžeš vyžádat nový export.

**Soukromí** — i filtrovaná konfigurace může prozradit dispozice domu nebo plánovaný režim obyvatel. Před sdílením s cloudem zvaž, které části potřebuješ. Pro čistě lokální práci ponech data u lokálního modelu. Samotné otevření složky v editoru neomezuje oprávnění agenta.

Export zachycuje uložená pravidla v okamžiku čtení. Neprokazuje, co se skutečně spustilo. Kvůli vynechaným údajům a zástupným hodnotám není vhodný k obnově HA ani přímému nasazení.

## Dokumentace

- [Rozhodnutí a implementační plán](docs/design.md)
- [Pravidla ochrany dat a formát exportu](docs/export.md)
- [Pokyny pro vývojové agenty a ověřovací scénáře](AGENTS.md)

Do tohoto repozitáře patří zdrojový kód, dokumentace a syntetické testy. Skutečné konfigurace ani exporty sem neukládej.
