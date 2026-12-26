"""The Home Assistant app: options, entry point and manifest."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest
import yaml

from hai import __version__
from hai.app import main, parse_options
from hai.errors import HaiError
from hai.export import Options

ROOT = Path(__file__).parent.parent
MANIFEST = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def run(home, options):
    home.write()
    home.state.mkdir(exist_ok=True)
    (home.state / "options.json").write_text(
        options if isinstance(options, str) else json.dumps(
            {**options, "panel": False} if isinstance(options, dict) else options), encoding="utf-8")
    return main(home.config, home.out, home.state)


def test_default_options_of_the_manifest_run_an_export(home, capsys):
    assert run(home, MANIFEST["options"]) == 0
    assert home.archive.exists() and "hai-context.zip" in capsys.readouterr().out


def test_options_reach_the_export(home):
    assert run(home, {**MANIFEST["options"], "ui_helpers": False,
                      "exclude_entities": ["light.lampa"]}) == 0
    files = home.files()
    assert "light.lampa" not in "".join(files.values())
    assert "ui_helpers_disabled" in files["export-report.json"]
    assert parse_options({"exclude_domains": ["person"], "include_disabled_entities": True}) == (
        Options(include_disabled=True, exclude_domains=frozenset({"person"})))


@pytest.mark.parametrize("options", [
    "[HAI_CANARY_1", "[]", {"exclude_entites": ["HAI_CANARY_1"]}, {"ui_helpers": "false"},
    {"exclude_domains": "person"}, {"exclude_domains": ["Person"]}, {"exclude_entities": ["lock"]},
    {"exclude_entities": [1]}])
def test_wrong_options_stop_before_reading_anything(home, capsys, options, opened):
    assert run(home, options) == 1
    captured = capsys.readouterr()
    assert "options_invalid" in captured.err and "CANARY" not in captured.out + captured.err
    assert not home.archive.exists()


def test_missing_options_fail(home, capsys):
    home.write()
    assert main(home.config, home.out, home.state) == 1
    assert "options_unavailable" in capsys.readouterr().err


def test_manifest_has_no_access_and_never_starts_by_itself():
    assert MANIFEST["startup"] == "application" and MANIFEST["boot"] == "manual_only"
    assert not any(MANIFEST[k] for k in (
        "homeassistant_api", "hassio_api", "supervisor_api_tcp", "host_network"))
    assert {m["type"]: m["read_only"] for m in MANIFEST["map"]} == {
        "homeassistant_config": True, "share": False}
    assert not {"privileged", "full_access", "docker_api", "ports", "devices",
                "host_pid", "host_dbus", "auth_api", "services", "image"} & set(MANIFEST)


def test_panel_is_reachable_only_through_home_assistant():
    from hai import panel
    assert MANIFEST["ingress"] is True and MANIFEST["panel_admin"] is True
    assert MANIFEST["ingress_port"] == panel.PORT and panel.SUPERVISOR == "172.30.32.2"


def test_versions_and_translations_match():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert MANIFEST["version"] == project["version"] == __version__
    assert project["dependencies"][0] in (ROOT / "requirements.txt").read_text(encoding="utf-8")
    for path in (ROOT / "translations").glob("*.yaml"):
        texts = yaml.safe_load(path.read_text(encoding="utf-8"))["configuration"]
        assert set(texts) == set(MANIFEST["options"]) == set(MANIFEST["schema"])
