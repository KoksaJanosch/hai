"""Projection of the entity, device, area, floor and label registries."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .errors import HaiError
from .sanitizer import Sanitizer

# Storage key -> tested (version, minor_version) pairs. See docs/compatibility.md.
SUPPORTED: dict[str, set[tuple[int, int]]] = {
    "core.entity_registry": {(1, 24)},
    "core.device_registry": {(3, 4)},
    "core.area_registry": {(1, 9)},
    "core.floor_registry": {(1, 3)},
    "core.label_registry": {(1, 2)},
}
# A missing or unknown optional registry leaves its section out.
REQUIRED = ("core.entity_registry", "core.device_registry", "core.area_registry")

ENTITY_ID = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
SAFE_ID = re.compile(r"[A-Za-z0-9_\-]{1,128}")

# Class C capabilities by domain. Anything else is omitted and counted.
CAPABILITIES: dict[str, tuple[str, ...]] = {
    "alarm_control_panel": ("code_arm_required", "code_format"),
    "climate": ("hvac_modes", "preset_modes", "fan_modes", "swing_modes",
                "swing_horizontal_modes", "min_temp", "max_temp", "target_temp_step",
                "min_humidity", "max_humidity"),
    "event": ("event_types",),
    "fan": ("preset_modes",),
    "humidifier": ("min_humidity", "max_humidity", "available_modes"),
    "input_select": ("options",),
    "light": ("supported_color_modes", "min_color_temp_kelvin",
              "max_color_temp_kelvin", "effect_list"),
    "number": ("min", "max", "step", "mode"),
    "select": ("options",),
    "sensor": ("state_class", "options"),
    "siren": ("available_tones",),
    "text": ("min", "max", "mode", "pattern"),
    "vacuum": ("fan_speed_list",),
    "water_heater": ("min_temp", "max_temp", "operation_list"),
}

# Registry fields of class S. They are remembered for the leak detector only.
ENTITY_SECRETS = ("unique_id", "previous_unique_id")
# Bluetooth beacons of passers-by: cars, watches, phones. HA stores every one it hears.
BEACON = "ibeacon"
DEVICE_SECRETS = ("identifiers", "connections", "serial_number", "configuration_url")


@dataclass
class Registries:
    areas: list[dict[str, Any]]
    devices: list[dict[str, Any]]
    entities: list[dict[str, Any]]
    floors: list[dict[str, Any]] = field(default_factory=list)
    labels: list[dict[str, Any]] = field(default_factory=list)
    # Internal joins, never exported.
    by_registry_id: dict[str, str] = field(default_factory=dict)
    by_unique_id: dict[tuple[str, str], str] = field(default_factory=dict)
    by_template_id: dict[tuple[str, str], str] = field(default_factory=dict)
    by_config_entry: dict[str, list[str]] = field(default_factory=dict)
    # Excluded and disabled entities, which must not bring their rule along.
    skipped: set[str] = field(default_factory=set)


def _strangers(
    raw_devices: list[dict[str, Any]], raw_entities: list[dict[str, Any]], used: frozenset[str],
) -> set[str]:
    """Return beacons nobody named, placed, labelled or used in a rule."""
    result = set()
    for raw in raw_devices:
        identifiers = raw.get("identifiers") or []
        if identifiers and all(isinstance(i, list) and i and i[0] == BEACON for i in identifiers) and not (
            raw.get("name_by_user") or raw.get("area_id") or raw.get("labels") or raw.get("id") in used
        ):
            result.add(raw.get("id"))
    for raw in raw_entities:
        if raw.get("name") or raw.get("area_id") or raw.get("labels") or (
                raw.get("platform") != BEACON) or {raw.get("entity_id"), raw.get("id")} & used:
            result.discard(raw.get("device_id"))
    return result


def registry_items(document: Any, key: str, name: str) -> list[dict[str, Any]]:
    """Validate the storage envelope and return its items."""
    source = f".storage/{key}"
    if not isinstance(document, dict) or document.get("key") != key:
        raise HaiError("registry_structure", source)
    version = (document.get("version"), document.get("minor_version"))
    if version not in SUPPORTED[key]:
        raise HaiError("registry_version_unsupported", source)
    data = document.get("data")
    items = data.get(name) if isinstance(data, dict) else None
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise HaiError("registry_structure", source)
    return items


def _identifier(item: dict[str, Any], key: str, pattern: re.Pattern[str], source: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise HaiError("registry_structure", source)
    return value


def _optional_id(value: Any) -> str | None:
    return value if isinstance(value, str) and SAFE_ID.fullmatch(value) else None


def _compact(item: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in item.items() if v not in (None, [], {})}


def _names(values: Any, cleaner: Sanitizer) -> list[str]:
    items = values if isinstance(values, list) else []
    return [name for name in map(cleaner.name, items) if name]


def _ids(values: Any) -> list[str]:
    items = values if isinstance(values, list) else []
    return sorted(filter(None, map(_optional_id, items)))


def _capability(value: Any, cleaner: Sanitizer) -> Any:
    if isinstance(value, bool) or isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        return cleaner.name(value)
    if isinstance(value, list) and all(
        isinstance(v, (str, int, float)) for v in value
    ):
        return [_capability(v, cleaner) for v in value]
    return None


def project_registries(
    entity_doc: Any,
    device_doc: Any,
    area_doc: Any,
    raw_floors: list[dict[str, Any]],
    raw_labels: list[dict[str, Any]],
    cleaner: Sanitizer,
    counts: Counter[str],
    *,
    include_disabled: bool = False,
    exclude_domains: frozenset[str] = frozenset(),
    exclude_entities: frozenset[str] = frozenset(),
    used: frozenset[str] = frozenset(),
) -> Registries:
    """Build new objects from allowed registry fields only."""
    e_src, d_src, a_src, f_src, l_src = (f".storage/{key}" for key in SUPPORTED)
    raw_entities = registry_items(entity_doc, "core.entity_registry", "entities")
    raw_devices = registry_items(device_doc, "core.device_registry", "devices")
    raw_children = registry_items(device_doc, "core.device_registry", "child_devices")
    raw_areas = registry_items(area_doc, "core.area_registry", "areas")

    # Pass 1: IDs, so that cleaning any name already knows every allowed ID.
    result = Registries([], [], [])
    exported: list[dict[str, Any]] = []
    strangers = _strangers(raw_devices, raw_entities, used)
    counts["beacons_omitted"] = len(strangers)
    for raw in raw_entities:
        entity_id = _identifier(raw, "entity_id", ENTITY_ID, e_src)
        registry_id = _identifier(raw, "id", SAFE_ID, e_src)
        for key in ENTITY_SECRETS:
            cleaner.drop_identifier(raw.get(key))
        domain = entity_id.split(".")[0]
        if raw.get("platform") == domain or domain == "scene":
            result.by_unique_id[domain, str(raw.get("unique_id"))] = entity_id
        if raw.get("platform") == "template":
            result.by_template_id[domain, str(raw.get("unique_id"))] = entity_id
        if isinstance(raw.get("config_entry_id"), str):
            result.by_config_entry.setdefault(raw["config_entry_id"], []).append(entity_id)
        if domain in exclude_domains or entity_id in exclude_entities:
            cleaner.excluded |= {entity_id, registry_id}
            result.skipped.add(entity_id)
            counts["entities_excluded"] += 1
            continue
        cleaner.known_ids |= {entity_id, registry_id}
        result.by_registry_id[registry_id] = entity_id
        if raw.get("device_id") in strangers:
            result.skipped.add(entity_id)
            continue
        if raw.get("disabled_by") and not include_disabled:
            counts["entities_disabled"] += 1
            result.skipped.add(entity_id)
            continue
        exported.append(raw)
    cleaner.excluded |= exclude_entities
    for raw in (*raw_devices, *raw_children):
        cleaner.known_ids.add(_identifier(raw, "id", SAFE_ID, d_src))
        for key in DEVICE_SECRETS:
            cleaner.drop_identifier(raw.get(key))
    for raw in raw_areas:
        cleaner.known_ids.add(_identifier(raw, "id", SAFE_ID, a_src))
    for raw in raw_floors:
        cleaner.known_ids.add(_identifier(raw, "floor_id", SAFE_ID, f_src))
    for raw in raw_labels:
        cleaner.known_ids.add(_identifier(raw, "label_id", SAFE_ID, l_src))
    cleaner.identifiers -= {i.lower() for i in cleaner.known_ids}

    # Pass 2: projection.
    for raw in raw_floors:
        level = raw.get("level")
        result.floors.append(_compact({
            "id": raw["floor_id"],
            "name": cleaner.name(raw.get("name")),
            "aliases": _names(raw.get("aliases"), cleaner),
            "level": level if isinstance(level, int) else None,
        }))
    for raw in raw_labels:
        result.labels.append(_compact({
            "id": raw["label_id"], "name": cleaner.name(raw.get("name"))}))
    for raw in raw_areas:
        result.areas.append(_compact({
            "id": raw["id"],
            "name": cleaner.name(raw.get("name")),
            "aliases": _names(raw.get("aliases"), cleaner),
            "floor_id": _optional_id(raw.get("floor_id")),
            "labels": _ids(raw.get("labels")),
        }))
    device_areas: dict[str, str | None] = {}
    for raw in (*raw_devices, *raw_children):
        if raw["id"] in strangers:
            continue
        area = _optional_id(raw.get("area_id"))
        device_areas[raw["id"]] = area
        result.devices.append(_compact({
            "id": raw["id"],
            "name": cleaner.name(raw.get("name_by_user") or raw.get("name")),
            "manufacturer": cleaner.name(raw.get("manufacturer")),
            "model": cleaner.name(raw.get("model")),
            "area_id": area,
            "labels": _ids(raw.get("labels")),
            "via_device_id": _optional_id(raw.get("via_device_id")),
            "parent_device_id": _optional_id(raw.get("parent_device_id")),
            "entry_type": cleaner.name(raw.get("entry_type")),
            "disabled": True if raw.get("disabled_by") else None,
        }))
    for raw in exported:
        entity_id = raw["entity_id"]
        domain = entity_id.split(".")[0]
        capabilities: dict[str, Any] = {}
        raw_capabilities = raw.get("capabilities")
        for key, value in (raw_capabilities or {}).items():
            clean = None
            if key in CAPABILITIES.get(domain, ()):
                clean = _capability(value, cleaner)
            if clean is None:
                counts["capabilities_omitted"] += 1
            else:
                capabilities[key] = clean
        device_id = _optional_id(raw.get("device_id"))
        features = raw.get("supported_features")
        result.entities.append(_compact({
            "entity_id": entity_id,
            "registry_id": raw["id"],
            "domain": domain,
            "platform": cleaner.name(raw.get("platform")),
            "name": cleaner.name(raw.get("name") or raw.get("original_name")),
            "aliases": _names(raw.get("aliases"), cleaner),
            "device_id": device_id,
            "area_id": _optional_id(raw.get("area_id")) or device_areas.get(device_id or ""),
            "labels": _ids(raw.get("labels")),
            "device_class": cleaner.name(
                raw.get("device_class") or raw.get("original_device_class")
            ),
            "unit_of_measurement": cleaner.name(raw.get("unit_of_measurement")),
            "entity_category": cleaner.name(raw.get("entity_category")),
            "supported_features": features if isinstance(features, int) and features else None,
            "translation_key": cleaner.name(raw.get("translation_key")),
            "capabilities": dict(sorted(capabilities.items())),
            "disabled": True if raw.get("disabled_by") else None,
            "hidden": True if raw.get("hidden_by") else None,
        }))
    result.areas.sort(key=lambda i: i["id"])
    result.floors.sort(key=lambda i: (i.get("level", 0), i["id"]))
    result.labels.sort(key=lambda i: i["id"])
    result.devices.sort(key=lambda i: i["id"])
    result.entities.sort(key=lambda i: i["entity_id"])
    return result
