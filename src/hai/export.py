"""One offline export: read, project, analyse, verify, publish."""

from __future__ import annotations

import datetime as dt
import re
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import FORMAT_VERSION, __version__
from .errors import HaiError
from .graph import Graph
from .publish import build_archive, exclusive_lock, publish, to_json, to_yaml, verify_archive
from .registries import SUPPORTED, project_registries
from .render import AGENTS_MD, README_MD, render_context
from .rules import RuleProjector
from .safe_fs import SourceReader
from .sanitizer import Sanitizer
from .yaml_loader import Unsupported, load_json, load_yaml

NOT_IMPLEMENTED = ("persons", "zones", "helpers", "scripts", "scenes")


@dataclass(frozen=True)
class Options:
    include_disabled: bool = False
    exclude_domains: frozenset[str] = frozenset()
    exclude_entities: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Result:
    path: Path
    run_id: str
    counts: dict[str, int]
    warnings: list[str]


def _version(data: bytes | None) -> str | None:
    text = (data or b"").decode("ascii", "replace").strip()
    return text if re.fullmatch(r"20\d\d\.\d{1,2}\.\d{1,2}(?:(?:b|\.dev)\d{1,12})?", text) else None


def build(
    reader: SourceReader, options: Options, run_id: str, now: dt.datetime
) -> tuple[dict[str, str], Sanitizer, dict[str, int], list[str]]:
    """Build all archive files from the sources."""
    cleaner = Sanitizer()
    warnings: list[str] = []

    ha_version = _version(reader.read(".HA_VERSION"))
    if ha_version is None:
        warnings.append("ha_version_unknown")
    documents = []
    for key in SUPPORTED:
        source = f".storage/{key}"
        data = reader.read(source)
        if data is None:
            raise HaiError("source_missing", source)
        documents.append(load_json(data, source))
    raw_rules = reader.read("automations.yaml")
    rules_document = None if raw_rules is None else load_yaml(raw_rules, "automations.yaml")

    # The first pass finds the values to hide, the second one hides them everywhere.
    for _ in range(2):
        counts: Counter[str] = Counter()
        cleaner.counts.clear()
        registries = project_registries(
            *documents, cleaner, counts,
            include_disabled=options.include_disabled,
            exclude_domains=options.exclude_domains,
            exclude_entities=options.exclude_entities,
        )
        automations: list[dict[str, Any]] = []
        if raw_rules is not None and not isinstance(rules_document, Unsupported):
            automations = RuleProjector(cleaner, counts).automations(rules_document)
    sections = {
        name: "included" if getattr(registries, name) else "empty"
        for name in ("areas", "devices", "entities")
    }
    if raw_rules is None:
        sections["automations"] = "source_missing"
    elif isinstance(rules_document, Unsupported):
        sections["automations"] = "unsupported"
    else:
        sections["automations"] = "included" if automations else "empty"

    graph = Graph(registries)
    names: list[str] = []
    kept: list[dict[str, Any]] = []
    for index, rule in enumerate(automations, 1):
        name = registries.automation_entities.get(str(rule.get("id")))
        if name is None and "automation" in options.exclude_domains:
            continue
        if name is None and str(rule.get("id")) in _excluded_rules(documents[0], cleaner):
            counts["automations_excluded"] += 1
            continue
        if name is None:
            counts["automations_without_entity"] += 1
            name = f"automation#{index}"
        names.append(name)
        kept.append(rule)
        graph.add(name, rule)
    dependencies = graph.result()
    sections["dependencies"] = "included" if dependencies["edges"] else "empty"
    sections.update(dict.fromkeys(NOT_IMPLEMENTED, "unsupported"))

    limitations = ["Not exported in this version: " + ", ".join(NOT_IMPLEMENTED)
                   + ". Their entities are listed, their definitions are not."]
    if sections["automations"] in ("source_missing", "unsupported"):
        limitations.append("Automations could not be read. They may exist elsewhere.")
        warnings.append(f"automations_{sections['automations']}")
    if any(k.startswith("rule_") for k in counts):
        limitations.append("Some automation parts are missing and marked `hai_omitted`.")
        warnings.append("rules_incomplete")
    counts.update({name: len(getattr(registries, name)) for name in ("areas", "devices", "entities")})
    counts["automations"] = len(kept)
    counts.update(cleaner.counts)

    files = {
        "AGENTS.md": AGENTS_MD,
        "README.md": README_MD,
        "context.md": render_context(registries, kept, names, dependencies, ha_version, limitations),
        "system.json": to_json({
            "format_version": FORMAT_VERSION, "hai_version": __version__, "run_id": run_id,
            "exported_at": now.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "profile": "standard", "ha_core_version_hint": ha_version,
            "sections": [k for k, v in sections.items() if v == "included"],
        }),
        "areas.json": to_json(registries.areas),
        "devices.json": to_json(registries.devices),
        "entities.json": to_json(registries.entities),
        "automations.yaml": to_yaml(kept),
        "dependencies.json": to_json(dependencies),
    }
    files["export-report.json"] = to_json({
        "sections": sections, "counts": dict(sorted(counts.items())), "warnings": warnings,
        "estimated_tokens": {k: len(v) // 3 for k, v in sorted(files.items())},
    })
    return files, cleaner, dict(sorted(counts.items())), warnings


def _excluded_rules(entity_document: Any, cleaner: Sanitizer) -> set[str]:
    return {
        str(e.get("unique_id")) for e in entity_document["data"]["entities"]
        if e.get("entity_id") in cleaner.excluded and e.get("platform") == "automation"
    }


def run_export(
    config: Path, output: Path, state: Path, options: Options = Options(),
    *, run_id: str | None = None, now: dt.datetime | None = None,
) -> Result:
    """Run one export and return safe summary data."""
    run_id = run_id or uuid.uuid4().hex
    with exclusive_lock(state):
        reader = SourceReader(config)
        files, cleaner, counts, warnings = build(
            reader, options, run_id, now or dt.datetime.now(dt.UTC)
        )
        data = build_archive(files)
        verify_archive(data, files, cleaner)
        reader.verify_unchanged()
        path = publish(data, output)
    return Result(path, run_id, counts, warnings)
