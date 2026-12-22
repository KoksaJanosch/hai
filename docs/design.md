# Rozhodnutí a plán implementace

[Úvod](../README.md) · [Datový kontrakt](export.md) · [Pokyny agentům](../AGENTS.md)

## Požadavky vlastníka

- Export pouze na výslovné vyžádání. Žádný časovač, sledování změn ani automatický start po restartu.
- AI má rozumět konfiguraci a vazbám entit. Historie, aktuální stavy a přihlašovací údaje zůstávají mimo export.
- Uživatel rozhoduje o předání dat i každé aplikované změně. Žádný zpětný kanál do HA.
- Export musí být použitelný bez konkrétního poskytovatele AI. HAI samo model nevolá.

## Výchozí technická rozhodnutí pro první verzi

Následující volby popisují návrh. Případnou změnu zdůvodni v tomto dokumentu a dolož testy.

| Volba | Důvod a důsledek |
|---|---|
| Jednorázová aplikace HA OS v Pythonu | Oddělený proces mimo HA Core, po skončení nezůstává služba. První cílová architektura je amd64. |
| Lokální čtení souborů | Bez tokenů, REST, WebSocket, MCP a dotazů na živé stavy. Registry jsou interní formát, proto ověřovat verze a strukturu. |
| Nový datový model s povolenými poli | Žádné kopírování vstupních souborů. Neznámá data se do výstupu nedostanou. |
| ZIP s JSON a YAML v UTF-8 | Ruční kontrola, přenos mezi počítači a nástroji. Žádná automatická synchronizace ani cloud. |
| Jediný poslední úspěšný výstup | Omezuje hromadění dat. Při chybě zůstává předchozí archiv se starým identifikátorem běhu. |

### Oprávnění a spuštění

Návrh části manifestu aplikace pro současné HA OS. Před vydáním ověř na podporované verzi Supervisoru.

```yaml
startup: once
boot: manual_only
homeassistant_api: false
hassio_api: false
host_network: false
map:
  - type: homeassistant_config
    read_only: true
  - type: share
    read_only: false
```

Konfigurace je v kontejneru pod `/homeassistant`. Aplikace smí zapisovat výsledky jen do `/share/ha-ai/`. Nepovolovat privilegovaný režim, Docker socket, přístup k zařízením ani zveřejněné porty. Žádná telemetrie, aktualizace ani stahování závislostí za běhu.

**Hranice důvěry.** Připojení konfigurace pro čtení chrání před zápisem, ale aplikace technicky vidí i tajné soubory. Připojení share dovoluje zápis do celého sdílení. Vypnutí hostitelské sítě samo nezablokuje odchozí provoz. Kontroluj kód, závislosti a přístupy za běhu. Odděleně ověř možnost síťové izolace na cílovém systému. Přístup do share mohou mít další aplikace a uživatelé Samby. Před použitím ověř jejich oprávnění. Nikdy nepoužívej www, veřejnou URL ani veřejný repozitář.

Start z detailu aplikace postačí pro první test. Pro Lovelace použij tlačítko spouštějící akci Supervisoru `hassio.app_start`. Skutečný identifikátor instalované aplikace a parametry vyber ve vývojářských nástrojích HA. Akci volá HA, samotný exportér nepotřebuje Supervisor API. Přijetí požadavku ještě nepotvrzuje úspěšný export.

### Průběh jednoho běhu

1. Ověřit volby a získat výhradní zámek. Druhý běh odmítnout.
2. Vybrat povolené zdroje, ověřit bezpečné cesty a načíst je s limity. Při změně zdroje během čtení běh ukončit. Soubory HA netvoří transakční snímek.
3. Převést vstupy na povolená pole, aplikovat vyloučení a jednotné pseudonymy. Z filtrovaného modelu odvodit odkazy.
4. Sestavit archiv v paměti s limitem velikosti. Znovu otevřít, ověřit jména, schémata, obsah a konzistenci. Do share nikdy nezapisovat neověřená data.
5. Ověřená data zapsat do nového dočasného souboru s omezenými právy ve stejném adresáři, synchronizovat a atomicky nahradit `hai-context.zip`. Neuklízet cizí soubory.
6. Zalogovat pouze výsledek, ID běhu, počty a bezpečné kódy chyb. Při chybě vrátit nenulový kód, uklidit vlastní dočasná data a uvolnit zámek. Uživatel porovná ID úspěchu s manifestem.

## Pořadí práce

1. **Offline prototyp** — čisté Python moduly pro vstupy, filtr, validaci a ZIP. Syntetický registr entit a jedna automatizace od načtení po bezpečný výstup. Bez nutnosti instalovat HA.
2. **První použitelná verze** — entity, automatizace, skripty, scény, základní pomocníci a přímé vazby. Přidat balení pro HA OS, ruční spuštění, kontrolu oprávnění a návod pro uživatele.
3. **Rozšíření pokrytí** — zařízení, oblasti, šablony, bezpečná podmnožina include, blueprinty, přehled integrací a volitelně dashboardy. Každý nový zdroj vyžaduje samostatný filtr a testy.
4. **Pozdější možnosti** — výběr sekcí v UI, porovnání dvou ručně získaných snímků, autentizované stažení. Přístup k API, živé řízení a síťové služby jsou mimo současné zadání.

Před vydáním doplnit otestované verze HA a registrů, limity podle měření, instalační postup a ověřené chování při chybě. Nevydávat návrh za otestovanou funkci.

## Primární zdroje

- [Manifest, oprávnění a mapování adresářů](https://contributors.home-assistant.io/apps/reference/configuration/)
- [Akce integrace Supervisor](https://www.home-assistant.io/integrations/hassio/)
