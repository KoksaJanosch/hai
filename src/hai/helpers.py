"""Projection of helpers from .storage and from core.config_entries."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .config_entries import HELPERS, HelperEntry
from .errors import HaiError
from .registries import SAFE_ID, Registries
from .rules import RuleProjector, Table, _t
from .sanitizer import Sanitizer
from .yaml_templates import SOURCE as YAML_SOURCE
from .yaml_templates import TABLES

_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

# "drop" marks fields left out on purpose. A text "initial" may be a real value.
STORAGE: dict[str, Table] = {
    "input_boolean": _t("initial"),
    "input_button": _t(),
    "input_datetime": _t("has_date", "has_time", initial="drop"),
    "input_number": _t("min", "max", "step", "initial", "mode", "unit_of_measurement",
                       "device_class"),
    "input_select": _t("options", initial="drop"),
    "input_text": _t("min", "max", "pattern", "mode", "unit_of_measurement", initial="drop"),
    "counter": _t("initial", "step", "minimum", "maximum", "restore"),
    "timer": _t("restore", duration="duration"),
    "schedule": dict.fromkeys(_DAYS, "blocks"),
}
# People and places. Coordinates, accounts and pictures are never exported.
PLACES: dict[str, Table] = {
    "person": _t("id", "name", "device_trackers", user_id="drop", picture="drop"),
    "zone": _t("id", "name", "passive", latitude="drop", longitude="drop", radius="drop",
               icon="drop"),
}
STORAGE_VERSIONS = {name: {(1, 1)} for name in STORAGE} | {
    "input_select": {(1, 1), (1, 2)}, "person": {(2, 1)}, "zone": {(1, 1)}}
_BASE = _t("id", "name", icon="drop")

# Helper integrations whose definition may be missing from the export.
HELPER_PLATFORMS = (
    *STORAGE, *HELPERS, "template", "otp",
)


def storage_items(document: Any, kind: str) -> list[dict[str, Any]]:
    """Validate one helper storage file."""
    source = f".storage/{kind}"
    if not isinstance(document, dict) or document.get("key") != kind:
        raise HaiError("registry_structure", source)
    if (document.get("version"), document.get("minor_version", 1)) not in STORAGE_VERSIONS[kind]:
        raise HaiError("registry_version_unsupported", source)
    data = document.get("data")
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or not all(
        isinstance(i, dict) and isinstance(i.get("id"), str) for i in items
    ):
        raise HaiError("registry_structure", source)
    return items


def _allow_id(cleaner: Sanitizer, value: str) -> None:
    if SAFE_ID.fullmatch(value):
        cleaner.known_ids.add(value)
        cleaner.identifiers.discard(value.lower())


def project_places(
    items: list[dict[str, Any]], kind: str, registries: Registries, cleaner: Sanitizer,
    projector: RuleProjector, counts: Counter[str],
) -> list[dict[str, Any]]:
    """Build persons or zones without anything that tells where they are."""
    result = []
    for raw in items:
        cleaner.drop_identifier(raw.get("user_id"))
        for key in ("latitude", "longitude"):
            if isinstance(raw.get(key), (int, float)):
                cleaner.drop_identifier(str(abs(raw[key])))
        entity = registries.by_unique_id.get((kind, raw["id"]))
        if entity in registries.skipped:
            counts[f"{kind}s_skipped"] += 1
            continue
        _allow_id(cleaner, raw["id"])
        head = {"entity_id": entity} if entity else {}
        result.append({**head, **projector.fields(raw, PLACES[kind], f".storage/{kind}")})
    return sorted(result, key=lambda i: (i.get("entity_id", ""), str(i.get("name"))))


def project_helpers(
    stored: dict[str, list[dict[str, Any]]],
    entries: list[HelperEntry],
    templates: list[dict[str, Any]],
    registries: Registries,
    cleaner: Sanitizer,
    projector: RuleProjector,
    counts: Counter[str],
) -> list[dict[str, Any]]:
    """Build new helper objects and pair them with their entities."""
    result = []
    for kind, items in stored.items():
        for raw in items:
            entity = registries.by_unique_id.get((kind, raw["id"]))
            if entity in registries.skipped:
                counts["helpers_skipped"] += 1
                continue
            _allow_id(cleaner, raw["id"])
            head = {"kind": kind, "entity_ids": [entity] if entity else []}
            result.append({**head, **projector.fields(raw, {**_BASE, **STORAGE[kind]},
                                                      f".storage/{kind}")})
    for entry in entries:
        entities = registries.by_config_entry.get(entry.entry_id, [])
        visible = [e for e in entities if e not in registries.skipped]
        if entities and not visible:
            counts["helpers_skipped"] += 1
            continue
        source = ".storage/core.config_entries"
        fields = projector.fields(entry.fields, entry.table, source)
        if "entity_ids" in fields:
            fields["source_entities"] = fields.pop("entity_ids")
        item = {"kind": entry.kind, "entity_ids": visible, **fields}
        if entry.additional:
            item["additional_options"] = projector.fields(
                entry.additional, entry.additional_table, source)
        if entry.incomplete:
            item["hai_omitted"] = "incomplete_definition"
        result.append(item)
    for raw in templates:
        entity = registries.by_template_id.get((raw["kind"], str(raw["unique_id"])))
        if entity is None:
            wanted = raw["fields"].get("default_entity_id")
            entity = wanted if wanted in cleaner.known_ids else None
        if entity in registries.skipped:
            counts["helpers_skipped"] += 1
            continue
        result.append({
            "kind": "template", "entity_ids": [entity] if entity else [],
            "template_type": raw["kind"], "defined_in": YAML_SOURCE,
            **projector.fields(raw["fields"], TABLES[raw["kind"]], YAML_SOURCE)})
    result.sort(key=lambda h: (h["kind"], h["entity_ids"], str(h.get("name"))))
    defined = {e for helper in result for e in helper["entity_ids"]}
    for entity in registries.entities:
        platform = entity.get("platform")
        if platform in HELPER_PLATFORMS and entity["entity_id"] not in defined:
            counts[f"helper_definition_missing_{platform}"] += 1
    return result
