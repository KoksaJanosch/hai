"""Projection of helpers from .storage and from core.config_entries."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .config_entries import HelperEntry
from .errors import HaiError
from .registries import SAFE_ID, Registries
from .rules import RuleProjector, Table, _t
from .sanitizer import Sanitizer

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
STORAGE_VERSIONS = {name: {(1, 1)} for name in STORAGE} | {"input_select": {(1, 1), (1, 2)}}
_BASE = _t("id", "name", icon="drop")

# Helper integrations whose definition may be missing from the export.
HELPER_PLATFORMS = (
    *STORAGE, "group", "template", "utility_meter", "threshold", "derivative", "min_max",
    "filter", "generic_hygrostat", "generic_thermostat", "history_stats", "integration",
    "mold_indicator", "random", "statistics", "switch_as_x", "tod", "trend",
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


def project_helpers(
    stored: dict[str, list[dict[str, Any]]],
    entries: list[HelperEntry],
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
            if SAFE_ID.fullmatch(raw["id"]):
                cleaner.known_ids.add(raw["id"])
                cleaner.identifiers.discard(raw["id"].lower())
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
    result.sort(key=lambda h: (h["kind"], h["entity_ids"], str(h.get("name"))))
    defined = {e for helper in result for e in helper["entity_ids"]}
    for entity in registries.entities:
        platform = entity.get("platform")
        if platform in HELPER_PLATFORMS and entity["entity_id"] not in defined:
            counts[f"helper_definition_missing_{platform}"] += 1
    return result
