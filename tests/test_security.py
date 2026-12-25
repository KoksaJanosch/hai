from __future__ import annotations

import json
import re
import zipfile

import pytest
import yaml
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from conftest import FORBIDDEN, LAMP_DEVICE, entity
from hai.cli import main
from hai.errors import HaiError
from hai.export import Options, run_export
from hai.safe_fs import SOURCES, SourceReader
from hai.sanitizer import Sanitizer


def cli(home, capsys, *extra):
    home.write()
    code = main(["--config", str(home.config), "--out", str(home.out), "--state", str(home.state), *extra])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_only_allowlisted_sources_are_opened(home, opened):
    home.write()
    opened.clear()
    run_export(home.config, home.out, home.state)
    names = {re.split(r"[\\/]", path)[-1] for path in opened}
    assert names.isdisjoint(FORBIDDEN)
    assert {"core.entity_registry", "core.config_entries", "automations.yaml"} <= names
    inside = {n for p, n in ((p, re.split(r"[\\/]", p)[-1]) for p in opened) if str(home.config) in p}
    assert inside <= {s.split("/")[-1] for s in SOURCES} | {home.config.name}
    with pytest.raises(HaiError, match="source_not_allowed"):
        SourceReader(home.config).read("secrets.yaml")


def test_config_entries_stay_closed_when_disabled(home, opened):
    home.write()
    opened.clear()
    result = run_export(home.config, home.out, home.state, Options(ui_helpers=False))
    assert opened and not [p for p in opened if p.endswith("core.config_entries")]
    assert "ui_helpers_disabled" in result.warnings


def test_canaries_never_leave(home, capsys):
    canary = "HAI_CANARY_{}x".format
    home.entities[0] |= {"unique_id": canary(1), "options": {"a": canary(2)}, "icon": canary(3),
                         "previous_unique_id": canary(4), "original_icon": canary(5)}
    home.entities[0]["capabilities"]["neznama"] = canary(6)
    home.devices[0] |= {"identifiers": [["demo", canary(7)]], "connections": [["mac", canary(8)]],
                        "serial_number": canary(9), "configuration_url": canary(10),
                        "sw_version": canary(11), "hw_version": canary(12)}
    home.areas[0] |= {"picture": canary(13)}
    home.rules = f"""
- id: '1700000000001'
  alias: Tajné
  trace: {{stored_traces: {canary(14)}}}
  variables: {{api_key: {canary(15)}, vnoreno: {{password: {canary(16)}}}}}
  triggers:
    - {{trigger: webhook, webhook_id: {canary(17)}, local_only: true}}
    - {{trigger: tag, tag_id: {canary(18)}}}
  actions:
    - {{action: notify.telefon, data: {{message: "https://x.cz/{canary(19)}", target: {canary(20)}, data: {{a: {canary(21)}}}}}}}
    - {{action: lock.unlock, target: {{entity_id: lock.a}}, data: {{code: {canary(22)}}}}}
    - {{action: light.turn_on, data: {{effect: !secret {canary(23)}}}}}
    - {{action: light.turn_on, data: {{effect: !env_var {canary(24)}}}}}
    - {{action: rest_command.x, data: {{a: {canary(25)}}}}}
    - {{action: light.turn_on, target: {{entity_id: light.lampa}}, data: {{effect: "token={canary(26)}"}}}}
"""
    code, output = cli(home, capsys)
    assert code == 0, output
    assert "CANARY" not in output
    assert b"CANARY" not in home.archive.read_bytes()
    text = "".join(home.files().values())
    assert "CANARY" not in text
    rule = yaml.safe_load(home.files()["automations.yaml"])[0]
    assert rule["triggers"][0]["webhook_id"] == "<webhook_id_1>"


def test_configuration_text_survives(home):
    home.rules = """
- id: '1700000000001'
  alias: HAI_CANARY_KEEP_1
  description: HAI_CANARY_KEEP_2
  triggers: [{trigger: template, value_template: "{{ states('sensor.HAI_CANARY_KEEP_3') }}"}]
  actions: [{action: notify.x, data: {message: HAI_CANARY_KEEP_4}}]
"""
    text = home.export()["automations.yaml"]
    assert all(f"HAI_CANARY_KEEP_{n}" in text for n in range(1, 5))


def test_device_identifier_in_name_is_replaced_but_entity_id_stays(home):
    home.devices[0] |= {"name": "shellyplus1-a8032abcdef0",
                        "connections": [["mac", "a8:03:2a:bc:de:f0"]]}
    home.entities.append(entity("switch.shellyplus1_a8032abcdef0_switch_0", "ffff2222",
                                unique_id="a8032abcdef0-switch:0", device_id=LAMP_DEVICE))
    files = home.export()
    assert "switch.shellyplus1_a8032abcdef0_switch_0" in files["entities.json"]
    assert "a8032abcdef0" not in files["devices.json"]
    assert "<identifier_1>" in files["devices.json"]


@pytest.mark.parametrize("text,expected", [
    ("https://a.cz/x a https://b.cz a https://a.cz/x", "<url_1> a <url_2> a <url_1>"),
    ("jdi na 192.168.1.20 nebo fe80::1", "jdi na <ip_1> nebo <ip_2>"),
    ("aa:bb:cc:dd:ee:ff", "<mac_1>"), ("a.b@c.cz", "<email_1>"),
    ("+420 777 123 456", "<phone_1>"), ("777123456", "<phone_1>"),
    ("eyJhbGciOiJI.eyJzdWIiOiIx.abc-DEF", "<secret_1>"),
    ("ab12cd34ef56ab78cd90", "<secret_1>"), ("Heslo: tajne123", "Heslo: <secret_1>"),
    ("550e8400-e29b-41d4-a716-446655440000", "<secret_1>"),
    ("23:30:00", "23:30:00"), ("2026-12-25 10:00:00", "2026-12-25 10:00:00"),
    ("{{ states('sensor.a') | float(0) > 65 }}", "{{ states('sensor.a') | float(0) > 65 }}"),
    ("sensor.obyvak_teplota_prumer_24_hodin", "sensor.obyvak_teplota_prumer_24_hodin"),
    ("Teplota 21.5 °C v pokoji č. 12", "Teplota 21.5 °C v pokoji č. 12"),
])
def test_cleaner(text, expected):
    assert Sanitizer().clean(text) == expected


def test_detector_blocks_publication(home, monkeypatch):
    home.run()
    before = home.archive.read_bytes()
    home.devices[0]["serial_number"] = "SN12345678"
    monkeypatch.setattr("hai.export.render_context", lambda *a: "unikl sn12345678")
    with pytest.raises(HaiError, match="leak_detected"):
        home.run()
    assert home.archive.read_bytes() == before


secret = st.text("abcdefghijkmnpqrstuvwxyzABCDEFGH23456789", min_size=8, max_size=30).map(lambda s: "ZQ" + s)


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(value=secret, place=st.sampled_from(["trigger", "action", "data", "target", "choice", "rule"]))
def test_unknown_fields_never_leak(home, value, place):
    fields = {p: "" for p in ("trigger", "action", "data", "target", "choice", "rule")}
    fields[place] = json.dumps({"x": {"y": [value]}})[1:-1] + ", "
    home.rules = """[{%(rule)s "id": "1", "triggers": [{%(trigger)s "trigger": "sun", "event": "sunset"}],
      "actions": [{"choose": [{%(choice)s "conditions": [], "sequence": [{%(action)s "action": "light.turn_on",
      "target": {%(target)s "entity_id": "light.lampa"}, "data": {%(data)s "brightness": 1}}]}]}]}]""" % fields
    assert value not in "".join(home.export().values())


@pytest.mark.parametrize("rules,code", [
    ("- {id: 1, id: 2}", "yaml_duplicate_key"), ("- !cizi HAI_CANARY_1", "yaml_unknown_tag"),
    ("- [HAI_CANARY_1", "yaml_invalid"), ("HAI_CANARY_1: 1", "rule_structure"),
    ("[" * 80 + "]" * 80, "yaml_too_deep"), ("a: &a 1\nb: [" + "*a, " * 101 + "]", "yaml_too_many_aliases"),
    ("- {trigger: [], triggers: [], alias: HAI_CANARY_1}", "rule_ambiguous"),
    ("- !!python/object/apply:os.system [echo HAI_CANARY_1]", "yaml_unknown_tag"),
])
def test_bad_rules_fail_safely(home, capsys, rules, code):
    home.run()
    before = home.archive.read_bytes()
    home.rules = rules
    status, output = cli(home, capsys)
    assert status == 1 and code in output and "CANARY" not in output
    assert home.archive.read_bytes() == before


def test_registry_problems_fail(home, capsys):
    home.versions["entity"] = (1, 999)
    status, output = cli(home, capsys)
    assert status == 1 and "registry_version_unsupported" in output
    assert not home.archive.exists()
    (home.config / ".storage/core.entity_registry").write_text('{"key": 1, "key": 2}')
    with pytest.raises(HaiError, match="json_duplicate_key"):
        run_export(home.config, home.out, home.state)
    (home.config / ".storage/core.entity_registry").unlink()
    with pytest.raises(HaiError, match="source_missing"):
        run_export(home.config, home.out, home.state)


def test_unexpected_error_hides_text(home, capsys, monkeypatch):
    def fail(*args):
        raise RuntimeError("HAI_CANARY_1")
    monkeypatch.setattr("hai.export.render_context", fail)
    status, output = cli(home, capsys)
    assert status == 2 and "internal_error" in output and "CANARY" not in output


def test_archive_metadata(home):
    home.run()
    with zipfile.ZipFile(home.archive) as archive:
        assert not archive.comment
        assert {i.date_time for i in archive.infolist()} == {(1980, 1, 1, 0, 0, 0)}
        assert not any(i.extra or i.comment for i in archive.infolist())
    assert "obyvak" in home.files()["areas.json"]
    assert home.export(Options(exclude_domains=frozenset({"light"})))["entities.json"].count("light.") == 0


def test_hidden_value_repeated_elsewhere_is_replaced_everywhere(home):
    home.areas[0]["name"] = "Pokoj zvonek_u_vchodu"
    home.rules = """
- id: '1700000000001'
  alias: Reaguje na zvonek_u_vchodu
  triggers: [{trigger: webhook, webhook_id: zvonek_u_vchodu}]
  actions: []
"""
    files = home.export()
    assert "zvonek_u_vchodu" not in "".join(files.values())
    assert "Reaguje na <webhook_id_1>" in files["automations.yaml"]


def test_existing_placeholder_does_not_block_export(home):
    home.rules = """
- id: '1700000000001'
  alias: Nedoplněný <url_1>
  triggers: [{trigger: webhook, webhook_id: <webhook_id_1>}]
  actions: []
"""
    assert "<webhook_id_1>" in home.export()["automations.yaml"]
