from __future__ import annotations

import json

import pytest
import yaml

from conftest import LAMP_DEVICE, LAMP_ID, MOTION_ID, entity
from hai.export import Options


def test_living_room_scenario(home):
    files = home.export()
    entities = {e["entity_id"]: e for e in json.loads(files["entities.json"])}
    lamp = entities["light.lampa"]
    assert lamp["area_id"] == "obyvak" and lamp["registry_id"] == LAMP_ID
    assert lamp["capabilities"] == {"supported_color_modes": ["brightness"]}
    assert entities["light.strop"]["capabilities"]["max_color_temp_kelvin"] == 6500
    assert entities["binary_sensor.pohyb"]["device_class"] == "motion"
    writers = json.loads(files["dependencies.json"])["writers"]
    assert writers["light.lampa"] == ["automation.lampa", "automation.zhasnout"]
    context = files["context.md"]
    for text in ("Obývák (`obyvak`)", "`light.lampa`", "device_class: motion",
                 "brightness_pct: 80", "no leading `-`"):
        assert text in context


def test_old_syntax_is_normalized(home):
    rule = yaml.safe_load(home.export()["automations.yaml"])[0]
    assert rule["triggers"] == [{"trigger": "sun", "event": "sunset"}]
    assert rule["actions"] == [{"action": "light.turn_on", "target": {"entity_id": "light.lampa"},
                                "data": {"brightness_pct": 80}}]


def test_ids_survive_and_registry_ids_resolve(home):
    home.rules = f"""
- id: '1700000000001'
  alias: UI
  triggers:
    - {{trigger: device, domain: binary_sensor, type: motion, device_id: {LAMP_DEVICE}, entity_id: {MOTION_ID}}}
  actions:
    - {{type: turn_on, domain: light, device_id: {LAMP_DEVICE}, entity_id: {LAMP_ID}}}
"""
    files = home.export()
    rule = yaml.safe_load(files["automations.yaml"])[0]
    assert rule["id"] == "1700000000001"
    assert rule["triggers"][0]["entity_id"] == MOTION_ID
    assert rule["actions"][0]["device_id"] == LAMP_DEVICE
    edges = {(e["relation"], e["target"]) for e in json.loads(files["dependencies.json"])["edges"]}
    assert edges == {("triggered_by", "binary_sensor.pohyb"), ("writes", "light.lampa")}


def test_nested_actions_and_graph(home):
    home.rules = """
- id: '1700000000001'
  alias: Vnořené
  triggers:
    - trigger: state
      entity_id: binary_sensor.pohyb
      to: 'on'
      for: {minutes: 5}
    - trigger: motion.detected
      target: {entity_id: binary_sensor.pohyb}
      options: {behavior: each, for: {seconds: 10}}
  conditions:
    - or:
        - condition: state
          entity_id: input_boolean.rezim
          state: 'on'
        - "{{ is_state('light.strop', 'on') }}"
  actions:
    - choose:
        - conditions: [{condition: trigger, id: a}]
          sequence:
            - parallel:
                - action: light.turn_on
                  target: {entity_id: light.strop}
                - sequence:
                    - action: script.dobrou_noc
      default:
        - if: [{condition: sun, after: sunset}]
          then: [{delay: '00:00:05'}]
          else: [{stop: konec}]
    - repeat:
        count: 2
        sequence: [{action: light.toggle, target: {device_id: %s}}]
    - action: light.turn_off
      target: {entity_id: "{{ cil }}"}
    - action: light.turn_off
      target: {label_id: nocni}
""" % LAMP_DEVICE
    files = home.export()
    assert "hai_omitted" not in files["automations.yaml"]
    edges = json.loads(files["dependencies.json"])["edges"]
    found = {(e["relation"], e["target"], e.get("via"), e.get("unresolved")) for e in edges}
    assert found == {
        ("triggered_by", "binary_sensor.pohyb", None, None),
        ("reads", "input_boolean.rezim", None, None), ("reads", "light.strop", None, None),
        ("writes", "light.strop", None, None), ("calls", "script.dobrou_noc", None, None),
        ("writes", "light.lampa", f"device:{LAMP_DEVICE}", None),
        ("writes", None, None, "template"), ("writes", None, None, "label_id"),
    }


def test_unknown_parts_are_marked_not_copied(home):
    home.rules = """
- id: '1700000000001'
  alias: Neznámé
  triggers: [{trigger: nesmysl, x: HAI_CANARY_1}]
  actions:
    - {action: light.turn_on, target: {entity_id: light.lampa}, data: {brightness: 5, cizi: HAI_CANARY_2}}
    - {cizi_akce: HAI_CANARY_3}
- id: '2'
  alias: Blueprint
  use_blueprint: {path: HAI_KEEP_4, input: {}}
"""
    files = home.export()
    first, second = yaml.safe_load(files["automations.yaml"])
    assert first["triggers"] == [{"hai_omitted": "unknown_trigger"}]
    assert first["actions"][0]["data"] == {"brightness": 5, "hai_omitted": "unknown_field"}
    assert first["actions"][1] == {"hai_omitted": "unknown_action"}
    assert second["use_blueprint"] == {"path": "HAI_KEEP_4", "input": {}}
    assert "CANARY" not in "".join(files.values())
    assert "rules_incomplete" in json.loads(files["export-report.json"])["warnings"]


def test_excluded_entity_disappears(home):
    home.rules += """
- id: '3'
  alias: Čte strop
  triggers: [{trigger: state, entity_id: [light.strop, light.lampa]}]
  conditions: ["{{ is_state('light.strop', 'on') }}"]
  actions: []
"""
    files = home.export(Options(exclude_entities=frozenset({"light.strop"})))
    assert "light.strop" not in "".join(files.values())
    assert files["automations.yaml"].count("<excluded>") == 2


def test_summary_shows_conditions(home):
    home.rules = """
- id: '1700000000001'
  alias: Ráno
  triggers: [{trigger: state, entity_id: binary_sensor.pohyb}]
  conditions:
    - {condition: time, after: '06:00:00', before: '09:00:00'}
    - or: [{condition: state, entity_id: light.strop, state: 'off'}, "{{ true }}"]
  actions: [{action: light.turn_on, target: {entity_id: light.lampa}}]
"""
    context = home.export()["context.md"]
    assert "time before: 09:00:00 after: 06:00:00" in context
    assert "or(state entity_id: light.strop state: off; template)" in context


def test_disabled_entities_need_option(home):
    home.entities.append(entity("switch.stara", "ffff0000", disabled_by="user"))
    assert "switch.stara" not in home.export()["entities.json"]
    assert "switch.stara" in home.export(Options(include_disabled=True))["entities.json"]


def test_output_is_deterministic(home):
    home.run()
    first = home.archive.read_bytes()
    home.run()
    assert home.archive.read_bytes() == first


@pytest.mark.parametrize("version", [None, "", "HAI_CANARY_1", "2026.12.3\nHAI_CANARY_1"])
def test_bad_version_is_null(home, version):
    home.ha_version = version
    files = home.export()
    assert json.loads(files["system.json"])["ha_core_version_hint"] is None
    assert "CANARY" not in "".join(files.values())


@pytest.mark.parametrize("rules,state", [(None, "source_missing"), ("", "empty"),
                                         ("!include x.yaml", "unsupported")])
def test_missing_rules_are_reported(home, rules, state):
    home.rules = rules
    assert json.loads(home.export()["export-report.json"])["sections"]["automations"] == state


def test_child_device_and_names_with_markup(home):
    home.child_devices = [{"id": "child1", "name": "a | b\n# Nadpis", "area_id": None,
                           "parent_device_id": LAMP_DEVICE, "identifiers": []}]
    home.entities.append(entity("switch.a", "ffff1111", device_id="child1", name="a | b\n# Nadpis"))
    files = home.export()
    assert "a \\| b # Nadpis" in files["context.md"]
    assert "\n# Nadpis" not in files["context.md"]
