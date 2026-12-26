"""Regression tests for problems found in the first real export. Values are made up."""

from __future__ import annotations

import json

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from conftest import LAMP_DEVICE, MOTION_DEVICE, entity
from hai.export import Options
from hai.sanitizer import Sanitizer

GONE = "9999888877776666aaaa444433332222"


@pytest.mark.parametrize("text", [
    "{{ trigger.json.token == 'Zq3dE5gH7j' }}", "{{ trigger.json.token=='Zq3dE5gH7j' }}",
    '{{ trigger.json["token"] != "Zq3dE5gH7j" }}', "{{ trigger.json.get('token') == 'Zq3dE5gH7j' }}",
    "{{ 'Zq3dE5gH7j' == trigger.json.token }}", "{{ trigger.json.token in ['abcd', 'Zq3dE5gH7j'] }}",
    "{{ trigger.json['auth_token'] | string == 'Zq3dE5gH7j' }}", "auth_token: Zq3dE5gH7j",
    "{% if trigger.json.neco == 'Zq3dE5gH7j' %}a{% endif %}", "{{ 'Zq3dE5gH7j' == data['heslo'] }}",
    "{{ states('input_text.pin') == 'Zq3dE5gH7j' }}",
])
def test_compared_secret_is_hidden(text):
    clean = Sanitizer().clean(text)
    assert "Zq3dE5gH7j" not in clean and "<secret_" in clean


@pytest.mark.parametrize("text", [
    "{{ trigger.event.data.code == '4921' }}", "{{ trigger.event.data.code == 4921 }}",
    "{{ states('input_text.pin') == '4921' }}"])
def test_compared_code_is_hidden(text):
    assert "4921" not in Sanitizer().clean(text)


@pytest.mark.parametrize("text", [
    "{{ trigger.json.event == 'long_press' }}", "{{ states('binary_sensor.token') == 'on' }}",
    "{{ trigger.id == 'quarter' }}", "{{ value_json.status_code == 200 }}",
    "{{ is_state('sensor.a', 'heating') and now().hour == 12 }}", "{{ 'zone.home' == x }}",
])
def test_ordinary_comparison_stays(text):
    assert Sanitizer().clean(text) == text


@given(st.text("abcdefghijkABCDEFGHJK23456789", min_size=6, max_size=24).map(lambda s: "Qz" + s),
       st.sampled_from(["token", "password", "api_key", "heslo", "auth_token", "secret"]),
       st.sampled_from(["{{ a.%s == '%s' }}", "{{ a['%s']  !=  '%s' }}", "{%% if a.%s in ('x', '%s') %%}"]))
def test_no_compared_secret_survives(value, name, shape):
    assert value not in Sanitizer().clean(shape % (name, value))


def test_technical_name_is_readable_but_token_in_name_is_not():
    cleaner = Sanitizer()
    assert cleaner.name("DisplayedHc1RoomTempDesired") == "DisplayedHc1RoomTempDesired"
    assert cleaner.name("aB3xK9mQ2pL7vR4tY8wZ") == "<secret_1>"
    assert cleaner.clean("DisplayedHc1RoomTempDesired") != "DisplayedHc1RoomTempDesired"


def test_code_in_state_condition_is_hidden(home):
    home.rules = """
- id: '1700000000001'
  triggers: [{trigger: state, entity_id: input_text.pin_vchod, to: '4921'}]
  conditions:
    - {condition: state, entity_id: input_text.pin_vchod, state: ['4921', unknown]}
  actions:
    - {action: input_text.set_value, target: {entity_id: input_text.pin_vchod}, data: {value: '7313'}}
"""
    text = "".join(home.export().values())
    assert "4921" not in text and "7313" not in text
    assert "unknown" in home.files()["automations.yaml"]


def test_removed_device_is_reported(home):
    home.rules = f"""
- id: '1700000000001'
  triggers: []
  actions:
    - {{action: light.turn_on, target: {{device_id: {GONE}}}}}
    - {{action: light.turn_off, target: {{device_id: [{LAMP_DEVICE}, {GONE}]}}}}
"""
    result = home.run()
    rule = yaml.safe_load(home.files()["automations.yaml"])[0]
    assert rule["actions"][0]["target"]["device_id"] == "<unknown_id_1>"
    assert rule["actions"][1]["target"]["device_id"] == [LAMP_DEVICE, "<unknown_id_1>"]
    assert "rules_with_missing_targets" in result.warnings
    assert "no longer exists" in home.files()["context.md"]


def test_disabled_steps_do_not_write(home):
    home.rules = """
- id: '1700000000001'
  triggers:
    - {trigger: state, entity_id: binary_sensor.pohyb, enabled: false}
  conditions: []
  actions:
    - {action: light.turn_on, target: {entity_id: light.lampa}, enabled: false}
    - {action: light.turn_on, target: {entity_id: light.strop}, enabled: true}
"""
    files = home.export()
    edges = json.loads(files["dependencies.json"])["edges"]
    assert [e["target"] for e in edges] == ["light.strop"]
    assert "enabled: false" in files["automations.yaml"]


def beacon(home, device: str, name: str, **extra):
    home.devices.append({"id": device, "name": name, "identifiers": [["ibeacon", f"u_{device}"]]})
    home.entities.append(entity(f"sensor.{name.lower()}_vzdalenost", f"e{device}",
                                platform="ibeacon", device_id=device, **extra))


def test_passing_beacons_are_left_out(home):
    beacon(home, "b1", "CiziAuto")
    beacon(home, "b2", "MojeKlice", area_id="obyvak")
    beacon(home, "b3", "Batoh")
    home.rules = """
- id: '1700000000001'
  triggers: [{trigger: state, entity_id: sensor.batoh_vzdalenost}]
  actions: []
"""
    result = home.run()
    text = "".join(home.files().values())
    assert "CiziAuto" not in text and "ciziauto" not in text
    assert "MojeKlice" in text and "Batoh" in text
    assert result.counts["beacons_omitted"] == 1


def test_many_readings_are_summed_up(home):
    for n in range(40):
        home.entities.append(entity(f"sensor.kotel_{n}", f"k{n}", device_id=MOTION_DEVICE,
                                    original_name=f"Timer_{n}"))
    home.rules = """
- id: '1700000000001'
  triggers: [{trigger: state, entity_id: sensor.kotel_7}]
  actions: []
"""
    files = home.export()
    assert "| `sensor.kotel_7` |" in files["context.md"] and "sensor.kotel_8" not in files["context.md"]
    # 39 unused boiler readings and the motion sensor of the same device
    assert "Čidlo: 40 more readings" in files["context.md"]
    assert "sensor.kotel_8" in files["entities.json"]


CONFIGURATION = """
default_config:
http: {server_port: 1234, key: HAI_CANARY_1x}
influxdb: {password: HAI_CANARY_2x, host: !secret HAI_CANARY_3x}
automation: !include automations.yaml
rest_command:
  ping: {url: "https://HAI_CANARY_4x.example"}
"""


def switch(home):
    home.entities.append(entity("switch.topeni", "t1", platform="template", unique_id="blok-topeni"))


INLINE = """
template:
  - unique_id: blok
    triggers: [{trigger: state, entity_id: binary_sensor.pohyb}]
    switch:
      - name: Topení
        unique_id: topeni
        icon: HAI_CANARY_5x
        state: "{{ is_state('light.lampa', 'on') }}"
        turn_on: [{action: light.turn_on, target: {entity_id: light.strop}}]
        turn_off: {action: light.turn_off, target: {entity_id: light.strop}}
        neznamy: HAI_CANARY_6x
"""


@pytest.mark.parametrize("included", [None, "templates.yaml"])
def test_yaml_templates(home, included):
    switch(home)
    home.write()
    if included:
        body = "\n".join(INLINE.splitlines()[2:])
        (home.config / included).write_text(body, encoding="utf-8")
        text = CONFIGURATION + f"template: !include {included}\n"
    else:
        text = CONFIGURATION + INLINE
    (home.config / "configuration.yaml").write_text(text, encoding="utf-8")
    result = home.run()
    files = home.files()
    assert b"CANARY" not in home.archive.read_bytes() and "CANARY" not in "".join(files.values())
    helper = json.loads(files["helpers.json"])[0]
    assert helper["entity_ids"] == ["switch.topeni"] and helper["defined_in"] == "configuration.yaml"
    assert helper["hai_omitted"] == "unknown_field"
    edges = {(e["relation"], e["target"]) for e in json.loads(files["dependencies.json"])["edges"]
             if e["source"] == "switch.topeni"}
    assert edges == {("triggered_by", "binary_sensor.pohyb"), ("reads", "light.lampa"),
                     ("writes", "light.strop")}
    assert "helper_definition_missing_template" not in result.counts


@pytest.mark.parametrize("text", ["template: !include_dir_merge_list sablony/", "a: 1\na: 2", "a: [",
                                  "template: !include ../HAI_CANARY_1x.yaml", "- HAI_CANARY_1x",
                                  "homeassistant: {packages: !include_dir_named HAI_CANARY_1x}"])
def test_unreadable_yaml_templates_only_warn(home, text):
    home.write()
    (home.config / "configuration.yaml").write_text(text, encoding="utf-8")
    result = home.run()
    assert "yaml_templates_incomplete" in result.warnings
    assert "CANARY" not in "".join(home.files().values())


def test_configuration_stays_closed_when_disabled(home, opened):
    home.write()
    (home.config / "configuration.yaml").write_text(INLINE, encoding="utf-8")
    opened.clear()
    home.run(Options(ui_helpers=False))
    assert not [p for p in opened if p.endswith("configuration.yaml")]
