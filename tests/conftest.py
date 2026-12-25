"""A synthetic home written to a temporary directory. No real data."""

from __future__ import annotations

import datetime as dt
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

from hai.export import Options, Result, run_export

NOW = dt.datetime(2026, 1, 2, 3, 4, 5, tzinfo=dt.UTC)
LAMP_DEVICE = "0123456789abcdef0123456789abcdef"
MOTION_DEVICE = "fedcba9876543210fedcba9876543210"
LAMP_ID = "aaaabbbbccccdddd1111222233334444"
MOTION_ID = "bbbbccccddddeeee2222333344445555"
FORBIDDEN = ("secrets.yaml", "core.config", "core.restore_state",
             "auth", "home-assistant_v2.db", "home-assistant.log", "trace.saved_traces")

RULES = """
- id: '1700000000001'
  alias: Obývák – lampa po západu slunce
  trigger:
    - platform: sun
      event: sunset
  condition: []
  action:
    - service: light.turn_on
      entity_id: light.lampa
      data: {brightness_pct: 80}
- id: '1700000000002'
  alias: Zhasnout obývák
  triggers:
    - trigger: time
      at: '23:30:00'
  actions:
    - action: light.turn_off
      target: {area_id: obyvak}
"""


def entity(entity_id: str, registry_id: str, **extra: Any) -> dict[str, Any]:
    return {"entity_id": entity_id, "id": registry_id, "platform": "demo", "unique_id": None,
            "area_id": None, "device_id": None, "capabilities": None, "disabled_by": None,
            "hidden_by": None, "name": None, "original_name": None, **extra}


def entry(domain: str, entry_id: str, options: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"domain": domain, "entry_id": entry_id, "title": options.get("name", "x"), "data": {},
            "options": options, "unique_id": None, "subentries": [], "version": 1,
            "minor_version": 1, **extra}


FOREIGN = entry("cizi_integrace", "HAI_CANARY_E1x", {"password": "HAI_CANARY_E2x"},
                title="HAI_CANARY_E3x", data={"token": "HAI_CANARY_E4x"},
                unique_id="HAI_CANARY_E5x", subentries=[{"data": {"key": "HAI_CANARY_E6x"}}])


class Home:
    def __init__(self, root: Path) -> None:
        self.config, self.out, self.state = root / "config", root / "out", root / "state"
        (self.config / ".storage").mkdir(parents=True)
        self.entities = [
            entity("light.lampa", LAMP_ID, device_id=LAMP_DEVICE, name="Lampa",
                   supported_features=44,
                   capabilities={"supported_color_modes": ["brightness"]}),
            entity("light.strop", "ccccddddeeeeffff3333444455556666", area_id="obyvak",
                   original_name="Strop", capabilities={
                       "supported_color_modes": ["color_temp", "hs"],
                       "min_color_temp_kelvin": 2200, "max_color_temp_kelvin": 6500}),
            entity("binary_sensor.pohyb", MOTION_ID, device_id=MOTION_DEVICE,
                   original_name="Pohyb", original_device_class="motion"),
            entity("automation.lampa", "ddddeeeeffff00004444555566667777",
                   platform="automation", unique_id="1700000000001"),
            entity("automation.zhasnout", "eeeeffff000011115555666677778888",
                   platform="automation", unique_id="1700000000002"),
        ]
        self.devices = [
            {"id": LAMP_DEVICE, "name": "Lampa", "name_by_user": None, "manufacturer": "Acme",
             "model": "L1", "area_id": "obyvak", "identifiers": [], "connections": []},
            {"id": MOTION_DEVICE, "name": "Čidlo", "area_id": "obyvak"},
        ]
        self.child_devices: list[dict[str, Any]] = []
        self.areas = [{"id": "obyvak", "name": "Obývák", "aliases": ["Living room"]}]
        self.floors: list[dict[str, Any]] = []
        self.labels: list[dict[str, Any]] = []
        self.persons: list[dict[str, Any]] = []
        self.zones: list[dict[str, Any]] = []
        self.versions = {"entity": (1, 24), "device": (3, 4), "area": (1, 9),
                         "floor": (1, 3), "label": (1, 2)}
        self.rules: str | None = RULES
        self.scripts: str | None = ""
        self.scenes: str | None = ""
        self.entries = [FOREIGN]
        self.entries_version = (1, 5)
        self.stored: dict[str, list[dict[str, Any]]] = {}
        self.ha_version: str | None = "2026.12.3"
        for name in FORBIDDEN:
            folder = self.config if "." in name and not name.startswith(("core", "trace")) else self.config / ".storage"
            (folder / name).write_text("HAI_CANARY_FORBIDDEN_1", encoding="utf-8")

    def _registry(self, kind: str, data: dict[str, Any]) -> None:
        key = f"core.{kind}_registry"
        version, minor = self.versions[kind]
        (self.config / ".storage" / key).write_text(json.dumps(
            {"version": version, "minor_version": minor, "key": key, "data": data}
        ), encoding="utf-8")

    def write(self) -> None:
        self._registry("entity", {"entities": self.entities, "deleted_entities": []})
        self._registry("device", {"devices": self.devices, "child_devices": self.child_devices})
        self._registry("area", {"areas": self.areas})
        self._registry("floor", {"floors": self.floors})
        self._registry("label", {"labels": self.labels})
        for name, text in (("automations", self.rules), ("scripts", self.scripts),
                           ("scenes", self.scenes)):
            if text is not None:
                (self.config / f"{name}.yaml").write_text(text, encoding="utf-8")
        version, minor = self.entries_version
        documents = {"core.config_entries": {"version": version, "minor_version": minor,
                                             "data": {"entries": self.entries}}}
        documents |= {kind: {"version": 1, "minor_version": 1, "data": {"items": items}}
                      for kind, items in self.stored.items()}
        documents |= {"person": {"version": 2, "minor_version": 1, "data": {"items": self.persons}},
                      "zone": {"version": 1, "minor_version": 1, "data": {"items": self.zones}}}
        for key, document in documents.items():
            (self.config / ".storage" / key).write_text(
                json.dumps({"key": key, **document}), encoding="utf-8")
        if self.ha_version is not None:
            (self.config / ".HA_VERSION").write_text(self.ha_version, encoding="utf-8")

    def run(self, options: Options = Options(), **extra: Any) -> Result:
        self.write()
        return run_export(self.config, self.out, self.state, options,
                          **{"run_id": "run", "now": NOW, **extra})

    @property
    def archive(self) -> Path:
        return self.out / "hai-context.zip"

    def files(self) -> dict[str, str]:
        with zipfile.ZipFile(self.archive) as archive:
            return {n: archive.read(n).decode("utf-8") for n in archive.namelist()}

    def export(self, options: Options = Options()) -> dict[str, str]:
        self.run(options)
        return self.files()


@pytest.fixture
def home(tmp_path: Path) -> Home:
    return Home(tmp_path)


_opened: list[str] = []
_watching = False


def _audit(event: str, args: tuple[Any, ...]) -> None:
    if _watching and event == "open" and isinstance(args[0], (str, bytes, Path)):
        _opened.append(str(args[0]))


sys.addaudithook(_audit)


@pytest.fixture
def opened():
    """Record every path opened while the test runs."""
    global _watching
    _opened.clear()
    _watching = True
    yield _opened
    _watching = False
