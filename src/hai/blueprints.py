"""Reads the blueprints that rules use and fills in their inputs."""

from __future__ import annotations

from typing import Any

from .errors import HaiError
from .safe_fs import SourceReader
from .yaml_loader import Unsupported, load_yaml

MAX_BLUEPRINTS = 100
MAX_NODES = 100_000
_KINDS = {"action": "actions", "trigger": "triggers", "condition": "conditions", "target": "target"}
_PLAIN = ("area", "attribute", "boolean", "color_rgb", "color_temp", "date", "datetime", "device",
          "duration", "entity", "floor", "icon", "label", "language", "number", "select", "state",
          "time", "text", "template", "theme")


def _size(value: Any) -> int:
    if isinstance(value, dict):
        return 1 + sum(map(_size, value.values()))
    return 1 + sum(map(_size, value)) if isinstance(value, list) else 1


class Blueprint:
    """One parsed blueprint. Its text is untrusted data."""

    def __init__(self, document: dict[Any, Any]) -> None:
        self.kinds: dict[str, str] = {}
        self._defaults: dict[str, Any] = {}
        self._body = {k: v for k, v in document.items() if k != "blueprint"}
        head = document["blueprint"]
        self._inputs(head.get("input"))

    def _inputs(self, inputs: Any, depth: int = 0) -> None:
        for name, item in (inputs if isinstance(inputs, dict) else {}).items():
            item = item if isinstance(item, dict) else {}
            if isinstance(item.get("input"), dict) and depth == 0:
                self._inputs(item["input"], 1)
                continue
            selector = item.get("selector")
            kind = next(iter(selector), None) if isinstance(selector, dict) and selector else None
            setting = selector.get(kind) if isinstance(selector, dict) else None
            if kind == "text" and isinstance(setting, dict) and setting.get("type") == "password":
                self.kinds[str(name)] = "secret"
            else:
                self.kinds[str(name)] = _KINDS.get(str(kind), "vars" if kind in _PLAIN else "unknown")
            if "default" in item:
                self._defaults[str(name)] = item["default"]

    def fill(self, values: dict[Any, Any], hidden: set[str]) -> dict[Any, Any]:
        """Return the rule with inputs put in place, the way Home Assistant does it."""
        known = {**self._defaults, **{str(k): v for k, v in values.items()}}
        budget = [MAX_NODES]
        sizes = {name: _size(value) for name, value in known.items()}

        def walk(node: Any) -> Any:
            budget[0] -= 1
            if budget[0] < 0:
                raise HaiError("rule_too_large")
            if isinstance(node, Unsupported) and node.tag == "!input":
                if node.value not in known or node.value in hidden:
                    return node
                budget[0] -= sizes[node.value]
                return known[node.value]
            if isinstance(node, dict):
                return {k: walk(v) for k, v in node.items()}
            if isinstance(node, list):
                return [walk(v) for v in node]
            return node

        return walk(self._body)


def used_paths(document: Any) -> set[str]:
    """Collect blueprint paths mentioned by automations or scripts."""
    rules = document.values() if isinstance(document, dict) else document
    found = set()
    for rule in rules if isinstance(document, (dict, list)) else ():
        use = rule.get("use_blueprint") if isinstance(rule, dict) else None
        if isinstance(use, dict) and isinstance(use.get("path"), str):
            found.add(use["path"])
    return found


def read_blueprints(
    reader: SourceReader, rules: dict[str, Any],
) -> tuple[dict[tuple[str, str], Blueprint], bool]:
    """Read used blueprints only. A broken one is left out."""
    result: dict[tuple[str, str], Blueprint] = {}
    complete = True
    for section, domain in (("automations", "automation"), ("scripts", "script")):
        for path in sorted(used_paths(rules.get(section)))[:MAX_BLUEPRINTS]:
            name = f"blueprints/{domain}/{path}"
            if not SourceReader.is_blueprint(name):
                complete = False
                continue
            try:
                data = reader.read(name)
                document = None if data is None else load_yaml(data, "blueprint")
            except HaiError as err:
                if not err.code.startswith("yaml_"):
                    raise HaiError(err.code, "blueprint") from None
                document = None
            if isinstance(document, dict) and isinstance(document.get("blueprint"), dict):
                result[domain, path] = Blueprint(document)
            else:
                complete = False
    return result, complete


