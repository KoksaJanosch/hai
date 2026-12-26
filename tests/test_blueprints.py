from __future__ import annotations

import json

import pytest
import yaml

from hai.safe_fs import SourceReader
from hai.errors import HaiError

BLUEPRINT = """
blueprint:
  name: Ovladač
  domain: automation
  source_url: https://HAI_CANARY_1x.example/x.yaml
  input:
    cidlo: {name: Čidlo, selector: {entity: {}}}
    klic: {selector: {text: {type: password}}}
    api_token: {selector: {text: {}}}
    sekce:
      name: Další
      input:
        prodleva: {default: 90, selector: {number: {min: 0, max: 100}}}
        akce: {default: [], selector: {action: {}}}
    bez_popisu:
mode: restart
variables: {k: !input klic, zprava: !input api_token}
triggers:
  - {trigger: state, entity_id: !input cidlo, to: 'on'}
conditions: []
actions:
  - {delay: {seconds: !input prodleva}}
  - !input akce
"""
RULE = """
- id: '1700000000001'
  alias: Ovladač v obýváku
  use_blueprint:
    path: autor/ovladac.yaml
    input:
      cidlo: binary_sensor.pohyb
      klic: HAI_CANARY_2x
      api_token: HAI_CANARY_3x
      bez_popisu: {x: HAI_CANARY_4x}
      akce:
        - {action: light.turn_on, target: {entity_id: light.strop}, data: {brightness_pct: 40}}
        - {action: notify.x, data: {message: "https://HAI_CANARY_5x.example"}}
"""


def put(home, text=BLUEPRINT, path="autor/ovladac.yaml"):
    home.write()
    target = home.config / "blueprints/automation" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def test_blueprint_is_filled_in(home):
    home.rules = RULE
    put(home)
    result = home.run()
    files = home.files()
    assert "CANARY" not in "".join(files.values())
    rule = yaml.safe_load(files["automations.yaml"])[0]
    assert rule["use_blueprint"]["path"] == "autor/ovladac.yaml"
    assert rule["use_blueprint"]["input"]["cidlo"] == "binary_sensor.pohyb"
    assert rule["use_blueprint"]["input"]["klic"].startswith("<secret_")
    done = yaml.safe_load(files["blueprint-rules.yaml"])["automation.lampa"]
    assert done["mode"] == "restart" and done["alias"] == "Ovladač v obýváku"
    assert done["triggers"][0]["entity_id"] == "binary_sensor.pohyb"
    assert done["actions"][0] == {"delay": {"seconds": 90}}
    assert done["actions"][1]["target"] == {"entity_id": "light.strop"}
    edges = {(e["relation"], e["target"]) for e in json.loads(files["dependencies.json"])["edges"]}
    assert {("triggered_by", "binary_sensor.pohyb"), ("writes", "light.strop")} <= edges
    assert "(blueprint)" in files["context.md"]
    assert "blueprints_not_expanded" not in result.counts


@pytest.mark.parametrize("text", [None, "a: [", "blueprint: 1", "- 1", "blueprint: {input: {}}\ntriggers: !cizi x"])
def test_missing_or_broken_blueprint_keeps_inputs(home, text):
    home.rules = RULE
    if text is None:
        home.write()
    else:
        put(home, text)
    result = home.run()
    files = home.files()
    assert "blueprints_incomplete" in result.warnings
    assert "CANARY" not in "".join(files.values())
    assert "binary_sensor.pohyb" in files["automations.yaml"]
    assert yaml.safe_load(files["blueprint-rules.yaml"]) == {}


@pytest.mark.parametrize("path", ["../../secrets.yaml", "a/../../../secrets.yaml", "/etc/x.yaml", "C:/x.yaml",
                                  ".skryty/x.yaml", "x.txt", "a\\\\b.yaml", "a/b/c/d/e/f.yaml"])
def test_blueprint_path_cannot_escape(home, opened, path):
    home.rules = RULE.replace("autor/ovladac.yaml", f'"{path}"')
    home.write()
    opened.clear()
    result = home.run()
    assert "blueprints_incomplete" in result.warnings
    assert not [p for p in opened if "secrets" in p or "blueprints" in p]


def test_unused_blueprint_is_not_opened(home, opened):
    put(home)
    opened.clear()
    home.run()
    assert not [p for p in opened if p.endswith("ovladac.yaml")]
    with pytest.raises(HaiError, match="source_not_allowed"):
        SourceReader(home.config).read("blueprints/automation/../../secrets.yaml")


def test_huge_expansion_falls_back(home):
    many = "\n".join("  - !input akce" for _ in range(400))
    steps = "\n".join("        - {action: light.turn_on, target: {entity_id: light.strop}}" for _ in range(150))
    home.rules = RULE.split("      akce:")[0] + "      akce:\n" + steps + "\n"
    put(home, BLUEPRINT.replace("  - !input akce", many))
    result = home.run()
    assert result.counts["blueprints_not_expanded"] == 1
