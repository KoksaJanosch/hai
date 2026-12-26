"""Static dependency graph derived only from filtered data."""

from __future__ import annotations

import re
from typing import Any, Iterator

from .registries import Registries

_REFERENCE = re.compile(r"(?<![\w.])[a-z][a-z0-9_]*\.[a-z0-9_]+(?![\w.(])")
# Helper fields that hold an entity: sources, and entities the helper controls itself.
_SOURCES = ("entities", "entity_id", "source_entities", "target_sensor", "indoor_temp_sensor",
            "indoor_humidity_sensor", "outdoor_temp_sensor")
_CONTROLS = {"generic_thermostat": "heater", "generic_hygrostat": "humidifier",
             "switch_as_x": "entity_id"}
_CALLABLE = {"script", "scene", "automation"}


def slim(edge: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(edge.get(k) or "") for k in
                 ("source", "relation", "target", "via", "action", "unresolved"))


def is_disabled(step: Any) -> bool:
    """A step switched off in the editor is kept in the rule but never runs."""
    return isinstance(step, dict) and step.get("enabled") is False


class Graph:
    """Collects edges from automations to entities."""

    def __init__(self, registries: Registries) -> None:
        self._entities = {e["entity_id"]: e for e in registries.entities}
        self._devices = {d["id"]: d for d in registries.devices}
        self._areas = {a["id"]: a for a in registries.areas}
        self._known = {"floor_id": {f["id"] for f in registries.floors},
                       "label_id": {i["id"] for i in registries.labels}}
        self._registry = registries.by_registry_id
        self._ids = set(registries.by_registry_id.values())
        self._unique = registries.by_unique_id
        self._groups: dict[str, list[str]] = {}
        self.edges: list[dict[str, Any]] = []

    def add(self, source: str, rule: dict[str, Any]) -> None:
        for trigger in self._flat(rule.get("triggers")):
            self._reads(source, trigger, "triggered_by")
        for key in ("conditions", "variables", "trigger_variables"):
            self._reads(source, rule.get(key), "reads")
        for action in rule.get("actions") or []:
            self._action(source, action)

    def know_groups(self, helpers: list[dict[str, Any]]) -> None:
        """Remember group members, so that a write to a group reaches them."""
        for helper in helpers:
            if helper["kind"] == "group" and isinstance(helper.get("entities"), list):
                members = [self._registry.get(m, m) for m in helper["entities"] if isinstance(m, str)]
                for entity in helper["entity_ids"]:
                    self._groups[entity] = [m for m in members if "." in m]

    def add_script(self, source: str, script: dict[str, Any]) -> None:
        self._reads(source, script.get("variables"), "reads")
        for action in script.get("sequence") or []:
            self._action(source, action)

    def add_scene(self, source: str, scene: dict[str, Any]) -> None:
        entities = scene.get("entities")
        for entity in entities if isinstance(entities, dict) else ():
            if entity != "hai_omitted":
                self._edge(source, "writes", entity, action="scene.turn_on")

    def add_person(self, person: dict[str, Any]) -> None:
        for tracker in person.get("device_trackers") or []:
            self._reference(person.get("entity_id", "person"), tracker, "reads")

    def add_helper(self, helper: dict[str, Any]) -> None:
        for source in helper["entity_ids"]:
            for key, value in (*helper.items(), *helper.get("additional_options", {}).items()):
                if key in ("kind", "entity_ids", "additional_options", "id", "name", "defined_in",
                           "default_entity_id"):
                    continue
                if key == "triggers":
                    for trigger in self._flat(value):
                        self._reads(source, trigger, "triggered_by")
                    continue
                if key == "conditions":
                    self._reads(source, value, "reads")
                    continue
                if key == _CONTROLS.get(helper["kind"]):
                    self._reference(source, value, "writes")
                elif key in _SOURCES or (
                    key == "source" and helper["kind"] != "template"
                ):
                    for ref in value if isinstance(value, list) else [value]:
                        self._reference(source, ref, "reads")
                elif isinstance(value, list) and any(isinstance(v, dict) for v in value):
                    for action in value:
                        self._action(source, action)
                else:
                    self._reads(source, value, "reads")

    def _spread(self) -> None:
        """Add writes to members of written groups, including nested groups."""
        for edge in list(self.edges):
            if edge["relation"] != "writes" or edge["target"] not in self._groups:
                continue
            queue, seen = [edge["target"]], {edge["target"]}
            while queue:
                group = queue.pop()
                for member in self._groups.get(group, ()):
                    if member not in seen:
                        seen.add(member)
                        queue.append(member)
                        extra = {"action": edge["action"]} if "action" in edge else {}
                        self._edge(edge["source"], "writes", member, via=f"group:{group}", **extra)

    def result(self) -> dict[str, Any]:
        self._spread()
        unique = {slim(e): e for e in self.edges}
        edges = [unique[k] for k in sorted(unique)]
        writers: dict[str, set[str]] = {}
        for edge in edges:
            if edge["relation"] == "writes" and edge["target"]:
                writers.setdefault(edge["target"], set()).add(edge["source"])
        return {"edges": edges, "writers": {k: sorted(v) for k, v in sorted(writers.items())}}

    def _flat(self, triggers: Any) -> Iterator[Any]:
        for item in triggers or []:
            if is_disabled(item):
                continue
            if isinstance(item, dict) and "triggers" in item:
                yield from self._flat(item["triggers"])
            else:
                yield item

    def _edge(self, source: str, relation: str, target: str | None, **extra: str) -> None:
        self.edges.append({"source": source, "relation": relation, "target": target, **extra})

    def _reads(self, source: str, value: Any, relation: str) -> None:
        if is_disabled(value):
            return
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ("entity_id", "zone", "entity"):
                    for ref in item if isinstance(item, list) else [item]:
                        self._reference(source, ref, relation)
                elif key == "target" and isinstance(item, dict):
                    for entity, extra in self._expand(item, None):
                        self._edge(source, relation, entity, **extra)
                else:
                    self._reads(source, item, relation)
        elif isinstance(value, list):
            for item in value:
                self._reads(source, item, relation)
        elif isinstance(value, str):
            for ref in _REFERENCE.findall(value):
                if ref in self._ids:
                    self._edge(source, relation, ref)

    def _reference(self, source: str, ref: Any, relation: str) -> None:
        if not isinstance(ref, str):
            return
        if "{" in ref:
            self._reads(source, [ref], relation)
        elif ref in self._registry:
            self._edge(source, relation, self._registry[ref])
        elif re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", ref):
            self._edge(source, relation, ref)

    def _expand(
        self, target: dict[str, Any], domain: str | None, everything: bool = False
    ) -> Iterator[tuple[str | None, dict[str, str]]]:
        exclude = target.get("exclude")
        if isinstance(exclude, dict):
            left_out = {e for e, _ in self._expand(exclude, None, True)}
            left_out |= {m for g in left_out for m in self._groups.get(g or "", ())}
            for found in self._expand({k: v for k, v in target.items() if k != "exclude"}, domain):
                if found[0] is None or found[0] not in left_out:
                    yield found
            return
        for key in ("entity_id", "device_id", "area_id", "floor_id", "label_id"):
            values = target.get(key)
            for value in values if isinstance(values, list) else [values]:
                if not isinstance(value, str):
                    continue
                if "{" in value:
                    yield None, {"unresolved": "template"}
                elif key == "entity_id":
                    if value in self._registry:
                        yield self._registry[value], {}
                    elif re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", value):
                        yield value, {}
                    else:
                        yield None, {"unresolved": "placeholder_or_keyword"}
                elif value not in self._known.get(key, {value}):
                    yield None, {"unresolved": key}
                else:
                    via = {"via": f"{key.removesuffix('_id')}:{value}"}
                    for entity in self._entities.values():
                        if domain in (None, entity["domain"]) and self._targeted(
                                entity, key, value, everything):
                            yield entity["entity_id"], via

    def _targeted(self, entity: dict[str, Any], key: str, value: str, everything: bool) -> bool:
        """Follow the target expansion of Home Assistant (helpers/target.py)."""
        labels = "labels" if key == "label_id" else None
        if entity.get("hidden") and not everything:
            return False
        if labels and value in entity.get(labels, ()):
            return True
        # Diagnostic entities are reached by their own label only.
        if entity.get("entity_category") and not everything:
            return False
        area = self._areas.get(entity.get("area_id", ""), {})
        if key == "area_id":
            return entity.get("area_id") == value
        if key == "floor_id":
            return area.get("floor_id") == value
        device = self._devices.get(entity.get("device_id", ""), {})
        parent = self._devices.get(device.get("parent_device_id", ""), {})
        if key == "device_id":
            return value in (device.get("id"), parent.get("id"))
        return any(value in item.get("labels", ()) for item in (device, parent, area))

    def _action(self, source: str, action: Any) -> None:
        if isinstance(action, str):
            return self._reads(source, action, "reads")
        if not isinstance(action, dict) or is_disabled(action):
            return None
        for key in ("then", "else", "default", "parallel", "sequence"):
            for item in action.get(key) or []:
                self._action(source, item)
        for choice in action.get("choose") or []:
            if isinstance(choice, dict):
                self._reads(source, choice.get("conditions"), "reads")
                for item in choice.get("sequence") or []:
                    self._action(source, item)
        repeat = action.get("repeat")
        if isinstance(repeat, dict):
            for key in ("while", "until", "count", "for_each"):
                self._reads(source, repeat.get(key), "reads")
            for item in repeat.get("sequence") or []:
                self._action(source, item)
        if "action" in action:
            return self._call(source, action)
        if "scene" in action and isinstance(action["scene"], str):
            return self._edge(source, "calls", action["scene"])
        if "device_id" in action and "domain" in action and "condition" not in action:
            entity = action.get("entity_id")
            target = {"entity_id": entity} if entity else {"device_id": action["device_id"]}
            for found, extra in self._expand(target, str(action["domain"])):
                self._edge(source, "writes", found,
                           action=f"{action['domain']}.{action.get('type')}", **extra)
            return None
        for key in ("if", "wait_template", "wait_for_trigger", "variables", "event_data",
                    "delay", "timeout", "stop", "set_conversation_response"):
            self._reads(source, action.get(key), "reads")
        if "condition" in action or any(k in action for k in ("and", "or", "not")):
            self._reads(source, action, "reads")
        return None

    def _call(self, source: str, action: dict[str, Any]) -> None:
        name = action["action"]
        data = action.get("data")
        if not isinstance(name, str) or "{" in name:
            self._edge(source, "writes", None, unresolved="template")
            return
        domain, _, verb = name.partition(".")
        relation = "calls" if domain in _CALLABLE else "writes"
        if verb.startswith("get_"):
            relation = "reads"
        if domain == "script" and verb not in ("turn_on", "turn_off", "toggle", "reload"):
            self._edge(source, "calls", self._unique.get(("script", verb), name))
        target = action.get("target")
        targets = dict(target) if isinstance(target, dict) else {}
        if isinstance(target, str):
            self._edge(source, relation, None, action=name, unresolved="template")
        if isinstance(data, dict):
            for key in ("entity_id", "device_id", "area_id", "floor_id", "label_id"):
                if key in data:
                    targets.setdefault(key, data[key])
            self._reads(source, {k: v for k, v in data.items()
                                 if k not in targets}, "reads")
        elif isinstance(data, str):
            self._reads(source, data, "reads")
        self._reads(source, [v for v in targets.values() if isinstance(v, str) and "{" in v],
                    "reads")
        for entity, extra in self._expand(targets, None if domain == "homeassistant" else domain):
            self._edge(source, relation, entity, action=name, **extra)
