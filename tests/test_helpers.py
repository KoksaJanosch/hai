from __future__ import annotations

import json

import pytest
import yaml

from conftest import LAMP_DEVICE, LAMP_ID, entity, entry
from hai.config_entries import ADDITIONAL, HELPERS, TEMPLATES
from hai.errors import HaiError
from hai.export import Options, run_export

STROP_ID = "ccccddddeeeeffff3333444455556666"


def add_ui(home, domain, entity_id, options, **extra):
    entry_id = f"01ENTRY{len(home.entries):019d}"
    home.entries.append(entry(domain, entry_id, options, **extra))
    home.entities.append(entity(entity_id, f"e{len(home.entries):031d}", platform=domain,
                                unique_id=entry_id, config_entry_id=entry_id))


def edges(files):
    return {(e["source"], e["relation"], e["target"], e.get("via"))
            for e in json.loads(files["dependencies.json"])["edges"]}


def test_group_definition_and_writes_to_members(home):
    add_ui(home, "group", "light.vse", {"name": "Vše", "group_type": "light", "all": False,
                                        "hide_members": False, "entities": ["light.lampa", STROP_ID]})
    add_ui(home, "group", "light.dum", {"name": "Dům", "group_type": "light",
                                        "entities": ["light.vse", "light.dum"]})
    home.rules = """
- id: '1700000000001'
  alias: Vše
  triggers: []
  actions: [{action: light.turn_on, target: {entity_id: light.dum}}]
"""
    files = home.export()
    helper = next(h for h in json.loads(files["helpers.json"]) if h["name"] == "Vše")
    assert helper["kind"] == "group" and helper["entity_ids"] == ["light.vse"]
    assert helper["entities"] == ["light.lampa", STROP_ID] and "hai_omitted" not in helper
    found = edges(files)
    assert ("light.vse", "reads", "light.strop", None) in found
    assert ("automation.lampa", "writes", "light.lampa", "group:light.vse") in found
    assert ("automation.lampa", "writes", "light.strop", "group:light.vse") in found
    assert "| `light.vse` | Vše | group (light) | entities: light.lampa," in files["context.md"]


def test_template_text_actions_and_additional_options(home):
    state = "{{ states('sensor.a') | float(0) > 65 or is_state('light.strop', 'on') }}"
    add_ui(home, "template", "binary_sensor.vlhko", {
        "name": "Vlhko", "template_type": "binary_sensor", "state": state,
        "additional_options": {"availability": "{{ has_value('light.lampa') }}",
                               "delay_on": {"minutes": 5}}})
    add_ui(home, "template", "switch.sablona", {
        "name": "Šablona", "template_type": "switch", "value_template": "{{ true }}",
        "turn_on": [{"action": "light.turn_on", "target": {"entity_id": LAMP_ID}}],
        "turn_off": {"service": "light.turn_off", "target": {"device_id": LAMP_DEVICE}}})
    files = home.export()
    vlhko, sablona = json.loads(files["helpers.json"])
    assert vlhko["state"] == state
    assert vlhko["additional_options"]["delay_on"] == {"minutes": 5}
    assert sablona["turn_off"][0]["action"] == "light.turn_off"
    found = edges(files)
    assert ("binary_sensor.vlhko", "reads", "light.strop", None) in found
    assert ("binary_sensor.vlhko", "reads", "light.lampa", None) in found
    assert ("switch.sablona", "writes", "light.lampa", None) in found
    writers = json.loads(files["dependencies.json"])["writers"]["light.lampa"]
    assert "switch.sablona" in writers and "automation.lampa" in writers
    assert "float(0) > 65" in files["context.md"]


def test_every_ui_helper_type_is_exported(home):
    samples = {
        "utility_meter": {"name": "Měsíc", "source": "sensor.energie", "cycle": "monthly",
                          "offset": 0, "tariffs": [], "net_consumption": False,
                          "delta_values": False, "periodically_resetting": True},
        "threshold": {"name": "Práh", "entity_id": "sensor.teplota", "lower": None,
                      "upper": 25.0, "hysteresis": 0.5},
        "derivative": {"name": "Změna", "source": "sensor.teplota", "round": 2,
                       "time_window": {"minutes": 5}, "unit_time": "h"},
        "min_max": {"name": "Průměr", "entity_ids": ["sensor.a", "sensor.b"], "type": "mean",
                    "round_digits": 2},
        "compensation": {"name": "Kalibrace", "entity_id": "sensor.a", "precision": 2,
                         "upper_limit": False, "lower_limit": False, "polynomial_config": {
                             "degree": 1, "data_points": [
                                 {"uncompensated_value": 0, "compensated_value": 1.5}]}},
        "filter": {"name": "Hladká", "entity_id": "sensor.a", "filter": "time_simple_moving_average",
                   "type": "last", "window_size": {"minutes": 5}, "precision": 2},
        "generic_hygrostat": {"name": "Hygrostat", "device_class": "humidifier",
                              "target_sensor": "sensor.vlhkost", "humidifier": "switch.mlha",
                              "dry_tolerance": 3, "wet_tolerance": 3},
        "generic_thermostat": {"name": "Termostat", "heater": "switch.topidlo", "ac_mode": False,
                               "target_sensor": "sensor.teplota", "cold_tolerance": 0.3,
                               "hot_tolerance": 0.3, "min_cycle_duration": {"minutes": 5},
                               "away_temp": 17},
        "history_stats": {"name": "Doba", "entity_id": "switch.topidlo", "state": ["on"],
                          "type": "time", "start": "{{ today_at() }}", "end": "{{ now() }}",
                          "additional_settings": {"min_state_duration": {"minutes": 1}}},
        "integration": {"name": "Energie", "source": "sensor.vykon", "method": "trapezoidal",
                        "round": 2, "unit_prefix": "k", "unit_time": "h"},
        "mold_indicator": {"name": "Plíseň", "indoor_temp_sensor": "sensor.a",
                           "indoor_humidity_sensor": "sensor.vlhkost",
                           "outdoor_temp_sensor": "sensor.b", "calibration_factor": 2.0},
        "random": {"name": "Kostka", "entity_type": "sensor", "minimum": 1, "maximum": 6},
        "statistics": {"name": "Statistika", "entity_id": "sensor.a", "sampling_size": 20,
                       "state_characteristic": "mean", "max_age": {"hours": 1},
                       "keep_last_sample": False, "percentile": 50, "precision": 2},
        "switch_as_x": {"entity_id": "switch.mlha", "invert": False, "target_domain": "light"},
        "tod": {"name": "Večer", "after_time": "18:00:00", "before_time": "22:00:00"},
        "trend": {"name": "Roste", "entity_id": "sensor.a", "invert": False},
    }
    assert set(samples) == set(HELPERS) - {"group"}
    for kind, options in samples.items():
        assert set(options) <= set(HELPERS[kind])
        add_ui(home, kind, f"sensor.{kind}", options)
    files = home.export()
    helpers = {h["kind"]: h for h in json.loads(files["helpers.json"])}
    assert set(helpers) == set(samples)
    assert helpers["min_max"]["type"] == "mean"
    assert helpers["min_max"]["source_entities"] == ["sensor.a", "sensor.b"]
    assert helpers["derivative"]["time_window"] == {"minutes": 5}
    assert "hai_omitted" not in files["helpers.json"]
    assert helpers["compensation"]["polynomial_config"]["data_points"][0]["compensated_value"] == 1.5
    assert helpers["history_stats"]["additional_settings"] == {"min_state_duration": {"minutes": 1}}
    found = edges(files)
    for source, relation, target in (
        ("generic_thermostat", "writes", "switch.topidlo"),
        ("generic_thermostat", "reads", "sensor.teplota"),
        ("generic_hygrostat", "writes", "switch.mlha"),
        ("switch_as_x", "writes", "switch.mlha"), ("mold_indicator", "reads", "sensor.b"),
        ("history_stats", "reads", "switch.topidlo"), ("trend", "reads", "sensor.a"),
    ):
        assert (f"sensor.{source}", relation, target, None) in found
    assert ("sensor.min_max", "reads", "sensor.b", None) in edges(files)
    assert ("sensor.utility_meter", "reads", "sensor.energie", None) in edges(files)


def test_all_template_types_keep_all_known_fields(home):
    call = [{"action": "light.turn_on", "target": {"entity_id": "light.lampa"}}]
    for kind, table in TEMPLATES.items():
        options = {k: call if v == "actions" else "{{ 1 }}" for k, v in table.items()}
        extra = {k: call if v == "actions" else {"seconds": 1} if v == "duration" else "{{ 1 }}"
                 for k, v in ADDITIONAL.get(kind, {}).items()}
        add_ui(home, "template", f"{kind}.t", {
            "name": kind, "template_type": kind, **options,
            **({"additional_options": extra} if extra else {})})
    files = home.export()
    assert "hai_omitted" not in files["helpers.json"]
    for helper in json.loads(files["helpers.json"]):
        assert set(TEMPLATES[helper["template_type"]]) <= set(helper)


def test_canaries_in_config_entries_never_leave(home):
    canary = "HAI_CANARY_H{}x".format
    add_ui(home, "group", "light.g", {"name": "G", "group_type": "light", "entities": [],
                                      "cizi": canary(1)},
           data={"token": canary(2)}, unique_id=canary(3), discovery_keys={"a": canary(4)},
           subentries=[{"data": canary(5)}], source=canary(6))
    add_ui(home, "template", "image.t", {"name": "Obrázek", "template_type": "image",
                                         "url": f"https://a.cz/{canary(7)}"})
    add_ui(home, "template", "device_tracker.t", {"name": "Poloha", "latitude": canary(8),
                                                  "template_type": "device_tracker"})
    add_ui(home, "template", "sensor.t", {
        "name": "S", "template_type": "sensor", "state": f"{{{{ 'https://b.cz/{canary(9)}' }}}}",
        "additional_options": {"cizi": canary(10)}})
    add_ui(home, "template", "sensor.u", {"name": "U", "template_type": canary(11)})
    home.stored = {"input_text": [{"id": "pin", "name": "PIN", "initial": canary(12), "x": canary(13),
                                   "mode": "password"}],
                   "input_select": [{"id": "rezim", "name": "Režim", "options": ["Den", "Noc"],
                                     "initial": canary(14)}]}
    home.scripts = f"a: {{sequence: [{{action: lock.unlock, data: {{code: {canary(15)}}}}}], x: {canary(16)}}}"
    home.scenes = f"""
- id: '1'
  name: Večer
  entities:
    light.lampa: {{state: 'on', brightness: 100, friendly_name: {canary(17)}, entity_picture: {canary(18)}}}
    media_player.tv: {{state: playing, source: HDMI, media_content_id: {canary(19)}}}
    person.jana: {canary(20)}
    sensor.x: {{state: {canary(21)}}}
  metadata: {{light.lampa: {{x: {canary(22)}}}}}
"""
    result = home.run()
    text = "".join(home.files().values())
    assert "CANARY" not in text and "cizi_integrace" not in text
    assert result.counts["helper_definitions_withheld"] == 3
    helpers = {h["name"]: h for h in json.loads(home.files()["helpers.json"])}
    assert helpers["G"]["hai_omitted"] and helpers["Obrázek"]["template_type"] == "image"
    assert helpers["Režim"]["options"] == ["Den", "Noc"]


@pytest.mark.parametrize("content", ["{HAI_CANARY_1", '{"key": "core.config_entries", "version": 1, '
                                     '"minor_version": 5, "data": "HAI_CANARY_1"}'])
def test_broken_config_entries_fail_without_text(home, content):
    home.write()
    (home.config / ".storage/core.config_entries").write_text(content)
    with pytest.raises(HaiError) as error:
        run_export(home.config, home.out, home.state)
    assert "CANARY" not in str(error.value)
    assert error.value.__suppress_context__ or error.value.__context__ is None
    assert not home.archive.exists()


def test_new_config_entries_version_is_reported_and_left_out(home):
    add_ui(home, "group", "light.g", {"name": "G", "entities": []})
    home.entries_version = (1, 6)
    result = home.run()
    assert "unsupported_config_entries" in result.warnings
    assert result.counts["helper_definition_missing_group"] == 1
    assert "without a definition: group 1" in home.files()["context.md"]


def test_storage_helpers(home):
    home.stored = {
        "timer": [{"id": "boost", "name": "Boost", "duration": "0:45:00", "restore": True, "icon": "mdi:x"}],
        "input_number": [{"id": "cil_teplota_21", "name": "Cíl", "min": 5, "max": 30, "step": 0.5}],
        "schedule": [{"id": "topeni", "name": "Topení", "monday": [
            {"from": "06:00:00", "to": "08:00:00", "data": {"t": 21}}], "tuesday": []}],
    }
    home.entities += [entity("timer.koupelna", "f1", platform="timer", unique_id="boost"),
                      entity("input_number.cil", "f2", platform="input_number", unique_id="cil_teplota_21")]
    files = home.export()
    helpers = {h["kind"]: h for h in json.loads(files["helpers.json"])}
    assert helpers["timer"] == {"kind": "timer", "entity_ids": ["timer.koupelna"], "restore": True,
                                "id": "boost", "name": "Boost", "duration": "0:45:00"}
    assert helpers["input_number"]["id"] == "cil_teplota_21"
    assert helpers["schedule"]["monday"][0]["data"] == {"t": 21}
    assert "monday: 06:00:00–08:00:00" in files["context.md"]
    assert "definition_missing" not in files["export-report.json"]


def test_scripts_and_scenes(home):
    home.scripts = """
dobrou_noc:
  alias: Dobrou noc
  icon: mdi:bed
  fields: {jas: {name: Jas, required: true, default: 10, selector: {number: {min: 1, max: 100}}}}
  sequence:
    - service: light.turn_off
      target: {area_id: obyvak}
"""
    home.scenes = """
- id: '1700000000099'
  name: Film
  icon: mdi:movie
  entities:
    light.lampa: {state: 'on', brightness: 40, supported_features: 44}
    climate.a: {state: heat, temperature: 21, current_temperature: 19.5}
    switch.b: 'off'
"""
    home.entities += [
        entity("script.noc", "f1", platform="script", unique_id="dobrou_noc"),
        entity("scene.film", "f2", platform="homeassistant", unique_id="1700000000099")]
    home.rules += """
- id: '3'
  alias: Volá
  triggers: []
  actions: [{action: script.dobrou_noc, data: {jas: 5}}, {action: scene.turn_on, target: {entity_id: scene.film}}]
"""
    files = home.export()
    script = yaml.safe_load(files["scripts.yaml"])["dobrou_noc"]
    assert script["icon"] == "mdi:bed" and script["fields"]["jas"]["selector"]["number"]["max"] == 100
    assert yaml.safe_load(files["scenes.yaml"])[0]["entities"] == {
        "light.lampa": {"state": "on", "brightness": 40},
        "climate.a": {"state": "heat", "temperature": 21}, "switch.b": "off"}
    found = edges(files)
    assert ("script.noc", "writes", "light.strop", "area:obyvak") in found
    assert ("scene.film", "writes", "light.lampa", None) in found
    assert ("automation#3", "calls", "script.noc", None) in found
    assert ("automation#3", "calls", "scene.film", None) in found
    assert "## Scripts" in files["context.md"] and "## Scenes" in files["context.md"]


def test_excluded_and_disabled_helpers_disappear(home):
    add_ui(home, "group", "light.tajna", {"name": "Tajná", "entities": ["light.lampa"]})
    add_ui(home, "group", "light.vypnuta", {"name": "Vypnutá", "entities": ["light.lampa"]})
    add_ui(home, "group", "light.viditelna", {"name": "Viditelná", "entities": ["light.tajna"]})
    home.entities[-2]["disabled_by"] = "user"
    home.scripts = "skryty: {alias: Skrytý, sequence: []}"
    home.scenes = "[{id: '5', name: S, entities: {light.tajna: 'on', light.lampa: 'on'}}]"
    files = home.export(Options(exclude_entities=frozenset({"light.tajna", "script.skryty"})))
    text = "".join(files.values())
    assert "light.tajna" not in text and "Tajná" not in text and "Skrytý" not in text
    assert [h["name"] for h in json.loads(files["helpers.json"])] == ["Viditelná"]
    assert "<excluded>" in files["helpers.json"]


@pytest.mark.parametrize("name,text", [("scripts", "- a"), ("scripts", "A b: {sequence: []}"),
                                       ("scenes", "a: 1")])
def test_bad_scripts_and_scenes_fail_with_their_source(home, name, text):
    setattr(home, name, text)
    with pytest.raises(HaiError, match=rf"rule_structure \({name}.yaml\)"):
        home.run()
