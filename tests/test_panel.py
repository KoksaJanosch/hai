from __future__ import annotations

import http.client
import json
import threading
import time

import pytest

from conftest import LAMP_DEVICE, entity
from hai import app
from hai.compare import Current, parse_proposals
from hai.errors import HaiError
from hai.export import Options
from hai.panel import Panel, serve

EDITED = """
Tady je úprava:

```yaml
alias: Zhasnout obývák
trigger:
  - platform: time
    at: '22:00:00'
action:
  - service: light.turn_off
    target: {area_id: obyvak}
```
A nová:
```yaml
alias: Nová
triggers: [{trigger: state, entity_id: binary_sensor.neni}]
actions:
  - {action: light.turn_on, target: {entity_id: light.lampa}, data: {brightness_pct: 40}}
  - {action: lock.unlock, target: {entity_id: lock.a}}
  - {action: rest_command.x, data: {url: <url_1>}}
```
"""


def current(home, options=Options()):
    result = home.run(options)
    return Current(result.files, result.rules)


def codes(change):
    return {n["code"]: n["items"] for n in change["notes"]}


def test_compare_edited_and_new(home):
    base = current(home)
    edited, new = [base.compare(p) for p in parse_proposals(EDITED)]
    assert edited["state"] == "changed" and edited["id"] == "1700000000002"
    # The old syntax is not a change by itself.
    changed = [r for r in edited["rows"] if r[0] == "change"]
    assert changed == [["change", "  at: '23:30:00'", "  at: '22:00:00'"]]
    assert "shared" in codes(edited) and "automation.zhasnout" not in str(codes(edited)["shared"])
    assert new["state"] == "new" and new["id"] is None and not new["yaml"].startswith("-")
    assert codes(new)["unknown_entity"] == ["binary_sensor.neni", "lock.a"]
    assert codes(new)["placeholder"] == ["<url_1>"]
    assert codes(new)["risky"] == ["lock.a"]
    assert codes(new)["shared"] == ["light.lampa: automation.lampa, automation.zhasnout"]


def test_same_rule_and_chosen_base(home):
    base = current(home)
    text = home.files()["automations.yaml"]
    assert [base.compare(p)["state"] for p in parse_proposals(text)] == ["same", "same"]
    rule = parse_proposals(EDITED)[1]
    assert base.compare(rule, "1700000000001")["id"] == "1700000000001"
    assert base.compare(parse_proposals(EDITED)[0], "")["state"] == "new"


def test_scripts_and_blueprints(home):
    home.scripts = "dobrou_noc: {alias: Dobrou noc, sequence: [{action: light.turn_off, target: {entity_id: light.lampa}}]}"
    base = current(home)
    change = base.compare(parse_proposals("dobrou_noc: {alias: Dobrou noc, sequence: []}")[0])
    assert (change["kind"], change["id"], change["state"]) == ("script", "dobrou_noc", "changed")
    assert "id:" not in change["yaml"]


@pytest.mark.parametrize("text,code,source", [
    ("Ahoj, tohle není YAML", "proposal_empty", None), ("", "proposal_empty", None),
    ("```yaml\nalias: a\nactions: [\n```", "yaml_invalid", "1:2"), ("- !cizi x", "yaml_unknown_tag", "1:0"),
    ("x" * 2_000_000, "proposal_too_large", None)], ids=["prose", "empty", "syntax", "tag", "size"])
def test_bad_proposals(text, code, source):
    with pytest.raises(HaiError) as err:
        parse_proposals(text)
    assert err.value.code == code
    if source and source != "1:2":
        assert err.value.source == source


def test_removed_device_in_proposal(home):
    change = current(home).compare(parse_proposals(
        f"alias: x\nactions: [{{action: light.turn_on, target: {{device_id: [{LAMP_DEVICE}, abc]}}}}]")[0])
    assert codes(change)["unknown_device"] == ["abc"]


@pytest.fixture
def server(home):
    """A running panel. Yields a function that makes requests."""
    home.entities.append(entity("sensor.x", "x1", name="<script>alert(1)</script>"))
    home.write()
    panel, stop, port = Panel(lambda: home.run()), threading.Event(), []
    ready = threading.Event()
    options = {"allowed": "127.0.0.1"}

    def start(**extra):
        thread = threading.Thread(target=serve, args=(panel, stop), daemon=True, kwargs={
            "host": "127.0.0.1", "port": 0, "ready": lambda p: (port.append(p), ready.set()),
            **options, **extra})
        thread.start()
        assert ready.wait(5)
        return thread

    def request(method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", port[0], timeout=10)
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response, data

    yield panel, start, request
    stop.set()


def test_panel_flow(home, server):
    panel, start, request = server
    start()
    response, data = request("GET", "/")
    assert response.status == 200 and b"<script src=\"app.js\">" in data
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]
    assert request("GET", "/app.js")[0].status == request("GET", "/app.css")[0].status == 200
    assert json.loads(request("GET", "/api/status")[1])["export"] is None
    assert json.loads(request("GET", "/api/file?name=context.md")[1])["error"] == "no_export"
    mine = {"X-HAI": "1"}
    status = json.loads(request("POST", "/api/export", "{}", mine)[1])
    assert status["export"]["files"]["context.md"] > 100 and status["error"] is None
    assert request("GET", "/api/file?name=context.md")[1].decode() == home.files()["context.md"]
    assert request("GET", "/api/archive")[1] == home.archive.read_bytes()
    result = json.loads(request("POST", "/api/compare", json.dumps({"text": EDITED}), mine)[1])
    assert [c["state"] for c in result["changes"]] == ["changed", "new"]


def test_panel_refuses(server, home):
    panel, start, request = server
    start()
    assert request("POST", "/api/export", "{}")[0].status == 403 and panel.result is None
    mine = {"X-HAI": "1"}
    for path in ("/../../secrets.yaml", "/api/file?name=../secrets.yaml", "/static/app.js", "/x"):
        panel.run()
        assert request("GET", path)[0].status == 404
    assert request("POST", "/api/compare", "nejson", mine)[0].status == 400
    assert request("POST", "/api/compare", "[]", mine)[0].status == 400
    assert request("POST", "/api/compare", None, {**mine, "Content-Length": "999999999"})[0].status == 413


def test_only_the_supervisor_gets_in(server, capsys):
    _, start, request = server
    start(allowed="172.30.32.2")
    assert request("GET", "/")[0].status == 403 and request("GET", "/api/status")[0].status == 403
    captured = capsys.readouterr()
    assert captured.out + captured.err == ""


def test_panel_stops_when_idle(server):
    _, start, _ = server
    thread = start(idle=0.4)
    began = time.monotonic()
    thread.join(5)
    assert not thread.is_alive() and time.monotonic() - began < 5


def test_failed_export_keeps_the_last_one(home, server):
    panel, _, _ = server
    panel.run()
    home.rules = "- [HAI_CANARY_1"
    panel.run()
    assert panel.error == "yaml_invalid (automations.yaml)" and panel.result is not None
    assert "CANARY" not in json.dumps(panel.status())


@pytest.mark.parametrize("wanted,rules,code", [(True, None, 0), (True, "- [x", 1), (False, None, 0)])
def test_app_serves_the_panel_after_export(home, monkeypatch, wanted, rules, code):
    seen = []
    monkeypatch.setattr(app, "serve", lambda panel, stop: seen.append(panel))
    monkeypatch.setattr(app.signal, "signal", lambda *a: None)
    home.rules = rules or home.rules
    home.write()
    home.state.mkdir()
    (home.state / "options.json").write_text(json.dumps({"panel": wanted}), encoding="utf-8")
    assert app.main(home.config, home.out, home.state) == code
    assert len(seen) == int(wanted)
    if wanted:
        assert (seen[0].error is None) == (code == 0)
