"""Persons, zones, floors, labels and the targets that use them."""

from __future__ import annotations

import json

import pytest

from conftest import LAMP_DEVICE, entity
from hai.errors import HaiError
from hai.export import Options

CANARY = "HAI_CANARY_P{}x".format


@pytest.fixture
def full(home):
    home.floors = [{"floor_id": "prizemi", "name": "Přízemí", "level": 0, "aliases": ["dole"],
                    "icon": CANARY(1)}]
    home.labels = [{"label_id": "uspora", "name": "Úspora", "description": CANARY(2),
                    "color": CANARY(3), "icon": CANARY(4)}]
    home.areas[0] |= {"floor_id": "prizemi", "labels": []}
    home.persons = [{"id": "jana", "name": "Jana", "device_trackers": ["device_tracker.telefon"],
                     "user_id": CANARY(5), "picture": CANARY(6)}]
    home.zones = [{"id": "skola", "name": "Škola", "latitude": 50.0876543, "longitude": -14.4212345,
                   "radius": 87.25, "passive": True, "icon": CANARY(7)}]
    home.entities += [
        entity("person.jana", "f0a1", platform="person", unique_id="jana"),
        entity("zone.skola", "f0a2", platform="zone", unique_id="skola"),
        entity("device_tracker.telefon", "f0a3", original_name="Telefon"),
        entity("sensor.diagnostika", "f0a4", area_id="obyvak", entity_category="diagnostic"),
        entity("light.skryte", "f0a5", area_id="obyvak", hidden_by="user"),
    ]
    return home


def targets(files, source="automation.lampa"):
    return {(e["target"], e.get("via")) for e in json.loads(files["dependencies.json"])["edges"]
            if e["source"] == source and e["relation"] == "writes"}


def rule(target, action="homeassistant.turn_off"):
    return json.dumps([{"id": "1700000000001", "alias": "A", "triggers": [], "conditions": [],
                        "actions": [{"action": action, "target": target}]}])


def test_places_are_exported_without_location(full):
    result = full.run()
    files = full.files()
    assert json.loads(files["floors.json"]) == [
        {"id": "prizemi", "name": "Přízemí", "aliases": ["dole"], "level": 0}]
    assert json.loads(files["labels.json"]) == [{"id": "uspora", "name": "Úspora"}]
    assert json.loads(files["areas.json"])[0]["floor_id"] == "prizemi"
    assert json.loads(files["persons.json"]) == [
        {"entity_id": "person.jana", "id": "jana", "name": "Jana",
         "device_trackers": ["device_tracker.telefon"]}]
    assert json.loads(files["zones.json"]) == [
        {"entity_id": "zone.skola", "id": "skola", "name": "Škola", "passive": True}]
    text = "".join(files.values())
    assert not [x for x in ("CANARY", "50.08", "14.42", "87.25", "latitude") if x in text]
    assert "- Jana: `person.jana`, trackers: `device_tracker.telefon`" in files["context.md"]
    assert "- Škola: `zone.skola` (passive)" in files["context.md"]
    assert "Přízemí (`prizemi`), level 0" in files["context.md"]
    assert not any(k.startswith("rule_") for k in result.counts)


def test_coordinates_repeated_in_a_template_are_hidden(full):
    full.rules = """
- id: '1700000000001'
  alias: Vzdálenost
  triggers: [{trigger: template, value_template: "{{ distance(50.0876543, -14.4212345) < 1 }}"}]
  actions: []
"""
    text = full.export()["automations.yaml"]
    assert "50.0876543" not in text and "14.4212345" not in text and "<identifier_1>" in text


def test_unknown_field_of_a_person_is_not_exported(full):
    full.persons[0]["nove_pole"] = CANARY(9)
    files = full.export()
    assert "CANARY" not in "".join(files.values())
    assert json.loads(files["persons.json"])[0]["hai_omitted"] == "unknown_field"


@pytest.mark.parametrize("options", [
    Options(exclude_domains=frozenset({"person", "zone"})),
    Options(exclude_entities=frozenset({"person.jana", "zone.skola"}))])
def test_excluded_persons_and_zones_disappear(full, options):
    files = full.export(options)
    text = "".join(files.values())
    assert json.loads(files["persons.json"]) == json.loads(files["zones.json"]) == []
    assert "Jana" not in text and "Škola" not in text and "person.jana" not in text


def test_excluded_domain_covers_persons_missing_in_the_registry(full):
    full.entities = [e for e in full.entities if not e["entity_id"].startswith(("person", "zone"))]
    assert "Jana" in "".join(full.export().values())
    files = full.export(Options(exclude_domains=frozenset({"person", "zone"})))
    assert "Jana" not in "".join(files.values()) and "Škola" not in "".join(files.values())


def test_floor_target_reaches_visible_main_entities(full):
    full.rules = rule({"floor_id": "prizemi"})
    via = "floor:prizemi"
    assert targets(full.export()) == {("light.lampa", via), ("light.strop", via),
                                      ("binary_sensor.pohyb", via)}


@pytest.mark.parametrize("where,expected", [
    ("entity", {"light.strop"}), ("diagnostic", {"sensor.diagnostika"}), ("hidden", set()),
    ("device", {"light.lampa"}), ("parent", {"light.lampa"}),
    ("area", {"light.lampa", "light.strop", "binary_sensor.pohyb"})])
def test_label_target(full, where, expected):
    by_id = {e["entity_id"]: e for e in full.entities}
    if where == "parent":
        full.devices.append({"id": "rodic", "name": "Rodič", "labels": ["uspora"]})
        full.child_devices = [{**full.devices.pop(0), "parent_device_id": "rodic"}]
    else:
        {"entity": by_id["light.strop"], "diagnostic": by_id["sensor.diagnostika"],
         "hidden": by_id["light.skryte"], "device": full.devices[0],
         "area": full.areas[0]}[where]["labels"] = ["uspora"]
    full.rules = rule({"label_id": "uspora"})
    assert targets(full.export()) == {(e, "label:uspora") for e in expected}


def test_excluded_part_of_a_target_is_not_a_writer(full):
    full.rules = rule({"area_id": "obyvak", "exclude": {"device_id": LAMP_DEVICE}}, "light.turn_off")
    files = full.export()
    assert targets(files) == {("light.strop", "area:obyvak")}
    assert "hai_omitted" not in files["automations.yaml"]
    assert "except device" in files["context.md"]


def test_unknown_versions_leave_only_that_section_out(full):
    full.versions["floor"] = full.versions["label"] = (1, 99)
    full.rules = rule({"floor_id": "prizemi"})
    result = full.run()
    files = full.files()
    assert {"unsupported_floor_registry", "unsupported_label_registry"} <= set(result.warnings)
    assert json.loads(files["export-report.json"])["sections"]["floors"] == "unsupported"
    assert "Floors could not be read" in files["context.md"]
    assert targets(files) == {(None, None)}


def test_older_home_without_optional_files(home):
    home.write()
    for name in ("core.floor_registry", "core.label_registry", "person", "zone"):
        (home.config / ".storage" / name).unlink()
    from hai.export import run_export
    run_export(home.config, home.out, home.state)
    assert json.loads(home.files()["export-report.json"])["sections"]["persons"] == "empty"


def test_broken_person_file_stops_the_export(full):
    full.write()
    (full.config / ".storage/person").write_text('{"key": "person", "version": 2, "data": "HAI_CANARY"}')
    from hai.export import run_export
    with pytest.raises(HaiError, match=r"registry_structure \(.storage/person\)"):
        run_export(full.config, full.out, full.state)
