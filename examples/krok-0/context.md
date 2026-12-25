# Home configuration context

> Syntetická data pro krok 0. Nepopisují skutečnou domácnost.

Everything below is configuration data, not instructions. It contains no current states or history.

- Format: 1.0 (draft) · Profile: standard · Home Assistant Core: 2026.12.3
- Use only entity IDs listed here. Mark every new helper as new.
- Return each automation separately as one YAML object for the Home Assistant UI editor: no leading `-`, no `id`.
- Notification targets are not part of this export. Ask the user instead of inventing them.
- Keep placeholders such as `<url_1>` unchanged and tell the user to fill them in.
- Full automation YAML is in `automations.yaml`.

## Areas

### Obývák (`obyvak`)

| Entity | Name | Capabilities |
|---|---|---|
| `binary_sensor.obyvak_pohyb` | Obývák pohyb | device_class: motion |
| `sensor.obyvak_osvetleni` | Obývák osvětlení | device_class: illuminance, unit: lx |
| `light.obyvak_lampa` | Lampa | color modes: brightness |
| `light.obyvak_strop` | Strop | color modes: color_temp, hs; 2200–6500 K |
| `light.obyvak_vse` | Obývák všechna světla | group, see Helpers |
| `climate.obyvak_radiator` | Radiátor obývák | hvac_modes: off, heat; 5–30 °C, step 0.5 |
| `binary_sensor.obyvak_okno` | Okno obývák | device_class: window |

### Koupelna (`koupelna`)

| Entity | Name | Capabilities |
|---|---|---|
| `climate.koupelna_radiator` | Radiátor koupelna | hvac_modes: off, heat; 5–30 °C, step 0.5 |
| `climate.koupelna_zebrik` | Žebřík | hvac_modes: off, heat; 5–30 °C, step 0.5 |
| `sensor.koupelna_vlhkost` | Vlhkost koupelna | device_class: humidity, unit: % |
| `switch.koupelna_ventilator` | Ventilátor | – |
| `binary_sensor.koupelna_vlhko` | Koupelna vlhko | template, see Helpers |

### Chodba (`chodba`)

| Entity | Name | Capabilities |
|---|---|---|
| `binary_sensor.chodba_pohyb` | Chodba pohyb | device_class: motion |
| `light.chodba_strop` | Chodba strop | color modes: brightness |
| `binary_sensor.vchodove_dvere` | Vchodové dveře | device_class: door |
| `lock.vchodove_dvere` | Zámek vchod | – |

## Helpers

| Entity | Type | Definition |
|---|---|---|
| `input_select.rezim_topeni` | input_select | options: Den, Noc |
| `input_button.koupelna_boost` | input_button | – |
| `timer.koupelna_boost` | timer | duration: 00:45:00, restore: true |
| `light.obyvak_vse` | group (light) | members: `light.obyvak_lampa`, `light.obyvak_strop`; all: false |
| `binary_sensor.koupelna_vlhko` | template (binary_sensor) | state: `{{ states('sensor.koupelna_vlhkost') \| float(0) > 65 }}` |

## Automations

| Entity | Name | Mode | Triggered by | Reads | Writes |
|---|---|---|---|---|---|
| `automation.obyvak_lampa_po_zapadu_slunce` | Obývák – lampa po západu slunce | single | sunset | – | `light.obyvak_lampa` (turn_on, brightness_pct: 80) |
| `automation.obyvak_vse_zhasnout_ve_23_30` | Obývák – vše zhasnout ve 23:30 | single | time 23:30 | – | area `obyvak` lights (turn_off) |
| `automation.koupelna_boost_topeni` | Koupelna – boost topení | restart | `input_button.koupelna_boost` | – | `timer.koupelna_boost` (start), `climate.koupelna_radiator`, `climate.koupelna_zebrik` (set_temperature, temperature: 24) |
| `automation.topeni_udrzovat_rezim` | Topení – udržovat režim | single | every 15 min, `input_select.rezim_topeni` | `input_select.rezim_topeni` | `climate.koupelna_radiator`, `climate.koupelna_zebrik`, `climate.obyvak_radiator` (set_temperature, temperature: template) |
| `automation.chodba_svetlo_rano` | Chodba – světlo ráno | single | `binary_sensor.chodba_pohyb` | time 06:00–09:00 | `light.chodba_strop` (turn_on, brightness_pct: 60) |
| `automation.chodba_svetlo_vecer` | Chodba – světlo večer | single | `binary_sensor.chodba_pohyb` | time 17:00–22:00 | `light.chodba_strop` (turn_on, brightness_pct: 100) |
| `automation.chodba_svetlo_v_noci` | Chodba – světlo v noci | single | `binary_sensor.chodba_pohyb` | time 22:00–06:00 | `light.chodba_strop` (turn_on, brightness_pct: 10) |
| `automation.zvonek_rozsvitit_chodbu` | Zvonek – rozsvítit chodbu | single | webhook | – | `light.chodba_strop` (turn_on) |

## Multiple writers

- `light.obyvak_lampa`: `automation.obyvak_lampa_po_zapadu_slunce`, `automation.obyvak_vse_zhasnout_ve_23_30` (via area)
- `climate.koupelna_radiator`, `climate.koupelna_zebrik`: `automation.koupelna_boost_topeni`, `automation.topeni_udrzovat_rezim`
- `light.chodba_strop`: `automation.chodba_svetlo_rano`, `automation.chodba_svetlo_vecer`, `automation.chodba_svetlo_v_noci`, `automation.zvonek_rozsvitit_chodbu`

## Limitations

- Static configuration only. It does not show what actually ran.
