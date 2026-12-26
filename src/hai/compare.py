"""Compares rules proposed by an AI with the exported ones. Never writes anything."""

from __future__ import annotations

import difflib
import json
import re
from typing import Any

import yaml

from .errors import HaiError
from .graph import Graph
from .publish import to_yaml
from .registries import Registries
from .yaml_loader import SecretRef, Unsupported, load_yaml

MAX_TEXT = 1024 * 1024
MAX_PROPOSALS = 50
RISKY = ("lock", "alarm_control_panel", "cover", "climate", "water_heater", "siren", "valve")
_FENCE = re.compile(r"^[ \t]*```[ \t]*(\w*)[ \t]*\n(.*?)^[ \t]*```[ \t]*$", re.S | re.M)
_PLACEHOLDER = re.compile(r"<(?:[a-z_]+_\d+|excluded)>")
_ENTITY = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
_TOP = {"trigger": "triggers", "condition": "conditions", "action": "actions"}
_ORDER = ("id", "alias", "description", "use_blueprint", "mode", "max", "max_exceeded", "icon",
          "fields", "variables", "trigger_variables", "triggers", "conditions", "actions", "sequence")
# Entities that exist without a record in the registry.
_BUILT_IN = {"sun.sun", "zone.home"}


def _plain(value: Any) -> Any:
    """Turn tags into text, so that the proposal can be shown again."""
    if isinstance(value, SecretRef):
        return value.key
    if isinstance(value, Unsupported):
        return f"{value.tag} {value.value}".strip()
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    return [_plain(v) for v in value] if isinstance(value, list) else value


def normalize(rule: dict[str, Any]) -> dict[str, Any]:
    """Use the current syntax and a fixed order, so that only real changes differ."""
    def step(node: Any) -> Any:
        if isinstance(node, list):
            return [step(v) for v in node]
        if not isinstance(node, dict):
            return node
        renamed = {}
        for key, value in node.items():
            if key == "platform" and "trigger" not in node:
                key = "trigger"
            elif key == "service" and "action" not in node:
                key = "action"
            renamed[key] = value if key in ("data", "variables") else step(value)
        return renamed

    result = {}
    for key, value in rule.items():
        new = _TOP.get(key, key)
        if new in ("triggers", "conditions", "actions", "sequence"):
            value = step(value if isinstance(value, list) else [] if value is None else [value])
        result[new] = value
    return {k: result[k] for k in (*(k for k in _ORDER if k in result),
                                   *(k for k in result if k not in _ORDER))}


def parse_proposals(text: str) -> list[dict[str, Any]]:
    """Find rules in a pasted answer, with or without code fences."""
    if len(text) > MAX_TEXT:
        raise HaiError("proposal_too_large")
    blocks = [m[2] for m in _FENCE.finditer(text) if m[1].lower() in ("", "yaml", "yml")] or [text]
    found: list[dict[str, Any]] = []
    for number, block in enumerate(blocks, 1):
        try:
            document = _plain(load_yaml(block.encode(), "proposal"))
        except HaiError as err:
            raise HaiError(err.code, f"{number}:{_error_line(block)}") from None
        if isinstance(document, dict) and "automation" in document and "actions" not in document:
            document = document["automation"]
        items = document if isinstance(document, list) else [document]
        if isinstance(document, dict) and document and all(
                isinstance(v, dict) and "sequence" in v for v in document.values()):
            items = [{"id": key, **value} for key, value in document.items()]
        found += [normalize(i) for i in items if isinstance(i, dict) and (
            {"triggers", "trigger", "actions", "action", "sequence", "use_blueprint"} & set(i))]
    if not found:
        raise HaiError("proposal_empty")
    if len(found) > MAX_PROPOSALS:
        raise HaiError("proposal_too_large")
    return found


def _error_line(text: str) -> int:
    try:
        yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.MarkedYAMLError as err:
        mark = err.problem_mark or err.context_mark
        return mark.line + 1 if mark else 0
    except (yaml.YAMLError, ValueError, RecursionError):
        pass
    return 0


class Current:
    """The last export, prepared for comparisons."""

    def __init__(self, files: dict[str, str], rules: dict[str, str]) -> None:
        def load(name: str) -> Any:
            return json.loads(files[name])

        self.automations = [normalize(r) for r in yaml.safe_load(files["automations.yaml"]) or []]
        self.scripts = {k: normalize(v) for k, v in (yaml.safe_load(files["scripts.yaml"]) or {}).items()}
        entities = load("entities.json")
        self._registries = Registries(
            load("areas.json"), load("devices.json"), entities, load("floors.json"),
            load("labels.json"), by_registry_id={e["registry_id"]: e["entity_id"] for e in entities})
        dependencies = load("dependencies.json")
        self._writers: dict[str, list[str]] = dependencies["writers"]
        self.known = _BUILT_IN | {e["entity_id"] for e in entities}
        self.known |= {e[k] for e in dependencies["edges"] for k in ("source", "target") if e[k]}
        self.known |= {i["entity_id"] for name in ("persons.json", "zones.json")
                       for i in load(name) if "entity_id" in i}
        self.known |= {f"script.{key}" for key in self.scripts}
        self._names = rules
        self._devices = {d["id"] for d in load("devices.json")}

    def _match(self, rule: dict[str, Any]) -> dict[str, Any] | None:
        if "sequence" in rule:
            for key, script in self.scripts.items():
                if str(rule.get("id")) == key or rule.get("alias") and script.get("alias") == rule["alias"]:
                    return {"id": key, **script}
            return None
        for field in ("id", "alias"):
            value = str(rule[field]).strip() if rule.get(field) else None
            same = [r for r in self.automations if value and str(r.get(field)).strip() == value]
            if len(same) == 1:
                return same[0]
        return None

    def options(self) -> list[dict[str, str]]:
        return [{"id": str(r["id"]), "name": str(r.get("alias") or r["id"])}
                for r in self.automations if r.get("id")]

    def compare(self, rule: dict[str, Any], against: str | None = None) -> dict[str, Any]:
        """Describe one proposal: differences, warnings and the text to paste."""
        kind = "script" if "sequence" in rule else "automation"
        old = self._match(rule)
        if against is not None and kind == "automation":
            old = next((r for r in self.automations if str(r.get("id")) == against), None)
        new = {k: v for k, v in rule.items() if k != "id"}
        before = {k: v for k, v in (old or {}).items() if k != "id"}
        paste = to_yaml(new)
        rows = _rows(to_yaml(before) if old else "", paste)
        return {
            "kind": kind, "id": str(old["id"]) if old and old.get("id") else None,
            "name": str(rule.get("alias") or (old or {}).get("alias") or "Bez názvu"),
            "state": "new" if old is None else "same" if before == new else "changed",
            "rows": rows, "yaml": paste, "notes": self._notes(new, before, old),
        }

    def _notes(self, new: dict[str, Any], before: dict[str, Any],
               old: dict[str, Any] | None) -> list[dict[str, Any]]:
        text = to_yaml(new)
        notes = []

        def note(code: str, items: Any = (), stop: bool = False) -> None:
            notes.append({"code": code, "items": sorted(set(items))[:20], "stop": stop})

        if found := _PLACEHOLDER.findall(text):
            note("placeholder", found, True)
        if "hai_omitted" in text or "hai_omitted" in to_yaml(before):
            note("omitted", (), True)
        used: set[str] = set()
        devices: set[str] = set()
        _collect(new, used, devices)
        if missing := {e for e in used if e not in self.known}:
            note("unknown_entity", missing, True)
        if gone := {d for d in devices if d not in self._devices and not _PLACEHOLDER.fullmatch(d)}:
            note("unknown_device", gone, True)
        graph = Graph(self._registries)
        graph.add("new", {**new, "actions": new.get("actions") or new.get("sequence") or []})
        targets = {e["target"] for e in graph.result()["edges"] if e["relation"] == "writes" and e["target"]}
        if risky := {t for t in targets if t.split(".")[0] in RISKY}:
            note("risky", risky)
        key = str((old or {}).get("id"))
        own = f"script.{key}" if "sequence" in new else self._names.get(key)
        shared = {f"{t}: {', '.join(w)}" for t in targets
                  if (w := [s for s in self._writers.get(t, ()) if s != own])}
        if shared:
            note("shared", shared)
        if old is not None and "use_blueprint" in before and "use_blueprint" not in new:
            note("blueprint_lost")
        return notes


def _collect(node: Any, entities: set[str], devices: set[str], key: str = "") -> None:
    if isinstance(node, dict):
        for name, value in node.items():
            _collect(value, entities, devices, str(name))
    elif isinstance(node, list):
        for value in node:
            _collect(value, entities, devices, key)
    elif isinstance(node, str):
        if key == "device_id" and "{" not in node:
            devices.add(node)
        if key == "entity_id" and _ENTITY.fullmatch(node):
            entities.add(node)
        elif "{{" in node or "{%" in node:
            entities |= {m for m in re.findall(
                r"(?:states|is_state|state_attr|is_state_attr|has_value|expand)\(\s*['\"]([a-z0-9_]+\.[a-z0-9_]+)['\"]",
                node)}


def _rows(old: str, new: str) -> list[list[str | None]]:
    """Return [kind, left, right] rows for a side-by-side view."""
    left, right = old.splitlines(), new.splitlines()
    rows: list[list[str | None]] = []
    matcher = difflib.SequenceMatcher(None, left, right, autojunk=False)
    for tag, a, b, c, d in matcher.get_opcodes():
        if tag == "equal":
            rows += [["same", line, line] for line in left[a:b]]
            continue
        for i in range(max(b - a, d - c)):
            rows.append(["change", left[a + i] if a + i < b else None, right[c + i] if c + i < d else None])
    return rows
