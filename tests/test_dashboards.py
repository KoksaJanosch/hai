from __future__ import annotations

import json

import pytest
import yaml

from hai.dashboards import CARD, NESTED, VIEW
from hai.export import Options

ON = Options(dashboards=True)
C = "HAI_CANARY_{}x".format


def store(home, key, data, version=1):
    home.write()
    (home.config / ".storage" / key).write_text(json.dumps(
        {"version": version, "minor_version": 1, "key": key, "data": data}), encoding="utf-8")


def board(**view):
    return {"config": {"title": "Domov", "views": [{"title": "Přízemí", "path": "prizemi", **view}]}}


CARDS = [
    {"type": "tile", "entity": "light.lampa", "name": "Lampa", "features": [{"type": "light-brightness"}],
     "tap_action": {"action": "perform-action", "perform_action": "light.turn_on",
                    "target": {"entity_id": "light.strop"}, "data": {"brightness_pct": 30, "x": C(1)}}},
    {"type": "vertical-stack", "cards": [{"type": "entities", "entities": [
        "binary_sensor.pohyb", {"entity": "light.strop", "name": "Strop"}]}]},
    {"type": "picture-entity", "entity": "light.lampa", "image": f"/local/{C(2)}.jpg", "camera_image": C(3)},
    {"type": "iframe", "url": f"/local/{C(4)}"},
    {"type": "markdown", "content": f"Ahoj https://{C(5)}.example {{{{ states('light.lampa') }}}}"},
    {"type": "custom:cizi-karta", "entity": "light.lampa", "api_key": C(6), "card_mod": {"style": C(7)}},
    {"type": "button", "tap_action": {"action": "url", "url_path": f"/{C(8)}"},
     "visibility": [{"condition": "user", "users": [C(9)]},
                    {"condition": "state", "entity": "input_text.pin", "state": "4921"}]},
    {"type": "button", "hold_action": {"action": "perform-action", "perform_action": "lock.unlock",
                                       "data": {"code": "7313"}}},
]


def test_off_by_default_and_not_opened(home, opened):
    store(home, "lovelace", board(cards=CARDS))
    opened.clear()
    home.run()
    assert not [p for p in opened if "lovelace" in p]
    files = home.files()
    assert json.loads(files["export-report.json"])["sections"]["dashboards"] == "disabled"
    assert "## Dashboards" not in files["context.md"]


def test_dashboard_is_exported_without_private_parts(home):
    store(home, "lovelace", board(cards=CARDS, background=C(10), theme="x", visible=[{"user": C(11)}]))
    files = home.export(ON)
    text = "".join(files.values())
    assert "CANARY" not in text and "4921" not in text and "7313" not in text
    result = yaml.safe_load(files["dashboards.yaml"])
    cards = result[0]["views"][0]["cards"]
    assert cards[0]["tap_action"]["target"] == {"entity_id": "light.strop"}
    assert cards[0]["tap_action"]["data"]["brightness_pct"] == 30
    assert cards[1]["cards"][0]["entities"] == ["binary_sensor.pohyb", {"entity": "light.strop", "name": "Strop"}]
    assert cards[2]["image"].startswith("<image_")
    assert cards[5] == {"type": "custom:cizi-karta", "entity": "light.lampa", "hai_omitted": "unknown_field"}
    assert "Přízemí (masonry): " in files["context.md"] and "3 entities" in files["context.md"]


def test_more_dashboards_sections_and_automatic(home):
    store(home, "lovelace_dashboards", {"items": [
        {"id": "tablet", "url_path": "tablet-chodba", "title": "Tablet", "require_admin": False}]})
    path = home.config / ".storage/lovelace.tablet"
    path.write_text(json.dumps({"version": 1, "minor_version": 1, "key": "lovelace.tablet", "data": board(
        type="sections", sections=[{"type": "grid", "cards": [{"type": "heading", "heading": "Světla"},
                                                               {"type": "tile", "entity": "light.lampa"}]}])}),
        encoding="utf-8")
    result = yaml.safe_load(home.export(ON)["dashboards.yaml"])
    assert result[0] == {"url_path": "lovelace", "automatic": True}
    assert result[1]["title"] == "Tablet"
    assert result[1]["views"][0]["sections"][0]["cards"][1]["entity"] == "light.lampa"


def test_excluded_entity_is_hidden(home):
    store(home, "lovelace", board(cards=CARDS))
    files = home.export(Options(dashboards=True, exclude_entities=frozenset({"light.strop"})))
    assert "light.strop" not in "".join(files.values())


def test_unknown_version_only_leaves_dashboards_out(home):
    store(home, "lovelace", board(), version=9)
    result = home.run(ON)
    assert "unsupported_lovelace" in result.warnings


@pytest.mark.parametrize("table", [CARD, VIEW, *NESTED.values()])
def test_nested_kinds_exist(table):
    assert {k[1:] for k in table.values() if k.startswith("@")} <= set(NESTED) | {"confirmation"}
    assert not {"card_mod", "style", "styles", "allow", "users", "password", "token"} & {
        k for k, v in table.items() if v == "text"}
