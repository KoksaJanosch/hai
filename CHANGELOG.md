# Změny

## 0.4.0

Nový panel přímo v Home Assistantu. Otevřeš ho tlačítkem **Otevřít webové rozhraní**.

- **Zeptat se AI:** napíšeš, co chceš, a jedním klikem zkopíruješ hotový text i s popisem domácnosti. Samba ani rozbalování archivu nejsou potřeba.
- **Zkontrolovat návrh:** vložíš odpověď od AI a vedle sebe uvidíš, co máš teď a co se mění. HAI upozorní na neexistující entity, citlivá zařízení a konflikty s jinými automatizacemi. Každou změnu přijmeš nebo odmítneš zvlášť.
- Panel do HA nic nezapisuje. Přijatý YAML vložíš v editoru sám.
- Aplikace po exportu běží dál a po 30 minutách bez použití se vypne. Kdo panel nechce, vypne ho ve volbách.

## 0.3.0

- Automatizace a skripty z blueprintů už nejsou prázdné. `automations.yaml` obsahuje jejich nastavení a nový `blueprint-rules.yaml` ukazuje, co skutečně dělají.
- Dashboardy: volba **Zahrnout dashboardy** přidá stránky, sekce, karty a jejich entity (`dashboards.yaml`). Ve výchozím stavu je vypnutá. Obrázky, adresy, účty a styly se skryjí.

## 0.2.1

Opravy podle prvního exportu ze skutečné instalace.

- **Bezpečnost:** skryje se i heslo, token nebo kód porovnávaný v šabloně, například `token == '…'` nebo `code == 1234`, a hodnota pomocníka, který má v názvu PIN nebo heslo. Po aktualizaci vytvoř nový export a starý smaž.
- Cizí majáky Bluetooth (okolní auta, telefony, hodinky) se neexportují. Zůstane jen maják, který máš pojmenovaný, zařazený do oblasti nebo použitý v pravidle.
- `context.md` je kratší. Zařízení s desítkami hodnot shrne na jeden řádek.
- Přibyly šablony zapsané v `configuration.yaml` nebo `templates.yaml`.
- Pravidlo, které míří na odstraněné zařízení, má zástupce `<unknown_id_1>`.
- Vypnutý krok automatizace se v grafu vazeb nebere jako aktivní.
- Opravený návod k instalaci, přibylo tlačítko pro přidání repozitáře.

## 0.2.0

První verze, kterou lze nainstalovat jako aplikaci do Home Assistantu. Experimentální.

- Aplikace pro HA OS (Intel/AMD i ARM). Spouští se jen ručně a po exportu skončí.
- Osoby a zóny bez polohy, patra a štítky.
- Všichni pomocníci z UI kromě jednorázových kódů (OTP), jejichž nastavení obsahuje tajný klíč.
- Cíle přes patro a štítek a blok `exclude` se v grafu rozbalí na konkrétní entity.
- Formát archivu 1.1: přibyly `floors.json`, `labels.json`, `persons.json` a `zones.json`.

## 0.1.0

Offline prototyp bez aplikace: entity, zařízení, oblasti, automatizace, skripty, scény, pomocníci a graf vazeb.
