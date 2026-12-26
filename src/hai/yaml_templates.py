"""The only module that reads configuration.yaml.

The file may hold addresses and credentials of integrations. This module returns
template entities only and forgets everything else.
"""

from __future__ import annotations

import re
from typing import Any

from .config_entries import TEMPLATES
from .rules import Table, _t
from .safe_fs import SourceReader
from .yaml_loader import SecretRef, Unsupported, load_yaml

SOURCE = "configuration.yaml"
INCLUDES = ("templates.yaml", "template.yaml")
_KEY = re.compile(r"template(?: .+)?")

# Fields shared by all types. Icons and pictures are left out on purpose.
_BASE = _t("name", "default_entity_id", "device_class", "availability", "optimistic", variables="vars",
           unique_id="drop", icon="drop", picture="drop", attributes="vars",
           delay_on="duration", delay_off="duration", auto_off="duration")
HEAD: Table = {"triggers": "triggers", "conditions": "conditions", "actions": "actions",
               "variables": "vars"}
_RENAMED = {"trigger": "triggers", "condition": "conditions", "action": "actions"}


def _table(kind: str) -> Table:
    table = {**HEAD, **_BASE, **TEMPLATES[kind], "state": "text"}
    if kind == "sensor":
        table["last_reset"] = "text"
    return table


TABLES: dict[str, Table] = {kind: _table(kind) for kind in TEMPLATES}


def _items(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [] if value is None else [value]


def read_yaml_templates(reader: SourceReader) -> tuple[list[dict[str, Any]], bool]:
    """Return raw template entities and whether some part could not be read."""
    data = reader.read(SOURCE)
    if data is None:
        return [], False
    document = load_yaml(data, SOURCE)
    if not isinstance(document, dict):
        return [], document is not None
    blocks: list[Any] = []
    incomplete = isinstance(document.get("homeassistant"), dict) and "packages" in document["homeassistant"]
    for key, value in document.items():
        if not isinstance(key, str) or not _KEY.fullmatch(key):
            continue
        if isinstance(value, Unsupported) and value.tag == "!include" and value.value in INCLUDES:
            included = reader.read(value.value)
            value = None if included is None else load_yaml(included, value.value)
        if isinstance(value, (Unsupported, SecretRef)):
            incomplete = True
            continue
        blocks += _items(value)
    result = []
    for block in blocks:
        if not isinstance(block, dict):
            incomplete = True
            continue
        block = {_RENAMED.get(k, k) if isinstance(k, str) else k: v for k, v in block.items()}
        head = {k: block[k] for k in HEAD if k in block}
        incomplete = incomplete or "use_blueprint" in block
        for kind in TABLES:
            for item in _items(block.get(kind)):
                if isinstance(item, dict):
                    ids = [str(i) for i in (block.get("unique_id"), item.get("unique_id")) if i is not None]
                    unique = "-".join(ids) if item.get("unique_id") is not None else None
                    result.append({"kind": kind, "unique_id": unique, "fields": {**head, **item}})
                else:
                    incomplete = True
    return result, incomplete


__all__ = ["HEAD", "SOURCE", "TABLES", "read_yaml_templates"]
