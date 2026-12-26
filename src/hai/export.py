"""One offline export: read, project, analyse, verify, publish."""

from __future__ import annotations

import datetime as dt
import re
import uuid
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import FORMAT_VERSION, __version__, config_entries, dashboards
from .blueprints import Blueprint, read_blueprints
from .config_entries import HelperEntry, read_helper_entries
from .errors import HaiError
from .graph import Graph
from .helpers import PLACES, STORAGE, project_helpers, project_places, storage_items
from .publish import build_archive, exclusive_lock, publish, to_json, to_yaml, verify_archive
from .registries import REQUIRED, SUPPORTED, Registries, project_registries, registry_items
from .render import AGENTS_MD, README_MD, render_context
from .rules import RuleProjector
from .safe_fs import SourceReader
from .sanitizer import TOKEN, Sanitizer
from .yaml_loader import Unsupported, load_json, load_yaml
from .yaml_templates import read_yaml_templates

_OPTIONAL = {"floors": "core.floor_registry", "labels": "core.label_registry"}
_LOST = "helper_definition_missing_"


@dataclass(frozen=True)
class Options:
    include_disabled: bool = False
    exclude_domains: frozenset[str] = frozenset()
    exclude_entities: frozenset[str] = frozenset()
    ui_helpers: bool = True
    dashboards: bool = False


@dataclass(frozen=True)
class Result:
    path: Path
    run_id: str
    counts: dict[str, int]
    warnings: list[str]
    # For the panel only: verified archive content and rule IDs with their entities.
    files: dict[str, str] = field(default_factory=dict, repr=False)
    rules: dict[str, str] = field(default_factory=dict, repr=False)


def _version(data: bytes | None) -> str | None:
    text = (data or b"").decode("ascii", "replace").strip()
    return text if re.fullmatch(r"20\d\d\.\d{1,2}\.\d{1,2}(?:(?:b|\.dev)\d{1,12})?", text) else None


Named = tuple[str, dict[str, Any]]


@dataclass
class _Sources:
    """Parsed input of one run."""

    ha_version: str | None
    registries: list[Any]
    # Optional lists: floors, labels, person, zone and the helper files that exist.
    lists: dict[str, list[dict[str, Any]]]
    # Sections that could not be read: source_missing or unsupported.
    unread: dict[str, str]
    rules: dict[str, Any]
    stored: dict[str, list[dict[str, Any]]]
    entries: list[HelperEntry]
    entry_counts: Counter[str]
    templates: list[dict[str, Any]]
    blueprints: dict[tuple[str, str], Blueprint]
    dashboards: list[tuple[dict[str, Any], dict[str, Any] | None]]
    warnings: list[str]


def _read(reader: SourceReader, options: Options) -> _Sources:
    ha_version = _version(reader.read(".HA_VERSION"))
    warnings = [] if ha_version else ["ha_version_unknown"]
    registries = []
    for key in REQUIRED:
        source = f".storage/{key}"
        data = reader.read(source)
        if data is None:
            raise HaiError("source_missing", source)
        registries.append(load_json(data, source))
    rules: dict[str, Any] = {}
    unread: dict[str, str] = {}
    for section in ("automations", "scripts", "scenes"):
        data = reader.read(f"{section}.yaml")
        rules[section] = None if data is None else load_yaml(data, f"{section}.yaml")
        if data is None:
            unread[section] = "source_missing"
        elif isinstance(rules[section], Unsupported):
            unread[section] = "unsupported"

    blueprints, complete = read_blueprints(reader, rules)
    if not complete:
        warnings.append("blueprints_incomplete")

    # An unknown version of an optional source leaves it out and is reported.
    def optional(name: str, parse: Callable[[Any], Any], section: str | None = None) -> Any:
        data = reader.read(f".storage/{name}")
        if data is None:
            return None
        try:
            return parse(load_json(data, f".storage/{name}"))
        except HaiError as err:
            if err.code != "registry_version_unsupported":
                raise
            warnings.append(f"unsupported_{name.removeprefix('core.')}")
            if section:
                unread[section] = "unsupported"
            return None

    lists: dict[str, list[dict[str, Any]]] = {}
    for section, key in _OPTIONAL.items():
        lists[section] = optional(
            key, lambda d, k=key, s=section: registry_items(d, k, s), section) or []
    for kind in PLACES:
        lists[kind] = optional(kind, lambda d, k=kind: storage_items(d, k), f"{kind}s") or []
    stored: dict[str, list[dict[str, Any]]] = {}
    entries: list[HelperEntry] = []
    entry_counts: Counter[str] = Counter()
    templates: list[dict[str, Any]] = []
    for kind in STORAGE:
        items = optional(kind, lambda d, k=kind: storage_items(d, k))
        if items is not None:
            stored[kind] = items
    if options.ui_helpers:
        data = reader.read(config_entries.SOURCE)
        if data is not None:
            try:
                entries = read_helper_entries(data, entry_counts)
            except HaiError as err:
                if err.code != "registry_version_unsupported":
                    raise
                warnings.append("unsupported_config_entries")
        # HA tolerates more than HAI here, so a problem only leaves the templates out.
        try:
            templates, incomplete = read_yaml_templates(reader)
        except HaiError as err:
            if not err.code.startswith("yaml_"):
                raise
            incomplete = True
        if incomplete:
            warnings.append("yaml_templates_incomplete")
    shown: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
    if options.dashboards:
        index = optional(dashboards.INDEX, dashboards.index_items, "dashboards") or []
        heads = [(i, f"{dashboards.DEFAULT}.{i['id']}") for i in index]
        if not any(i.get("url_path") == dashboards.DEFAULT for i in index):
            heads.insert(0, ({"url_path": dashboards.DEFAULT}, dashboards.DEFAULT))
        for head, key in heads:
            shown.append((head, optional(
                key, lambda d, k=key: dashboards.dashboard_config(d, k), "dashboards")))
    return _Sources(
        ha_version, registries, lists, unread, rules, stored, entries, entry_counts,
        templates, blueprints, shown, warnings)


def _named(
    rules: list[tuple[str, dict[str, Any]]], domain: str, registries: Registries,
    options: Options, counts: Counter[str],
) -> list[Named]:
    """Pair rules with their entities and leave out excluded or disabled ones."""
    result = []
    for index, (key, rule) in enumerate(rules, 1):
        name = registries.by_unique_id.get((domain, key))
        if name is None and domain == "script":
            name = f"script.{key}"
        if domain in options.exclude_domains or name in registries.skipped or (
            name in options.exclude_entities
        ):
            counts[f"{domain}s_skipped"] += 1
            continue
        if name is None:
            counts[f"{domain}s_without_entity"] += 1
            name = f"{domain}#{index}"
        result.append((name, rule))
    return result


def build(
    reader: SourceReader, options: Options, run_id: str, now: dt.datetime
) -> tuple[dict[str, str], Sanitizer, dict[str, int], list[str], dict[str, str]]:
    """Build all archive files from the sources."""
    cleaner = Sanitizer()
    sources = _read(reader, options)
    warnings = list(sources.warnings)
    readable = {k: None if isinstance(v, Unsupported) else v for k, v in sources.rules.items()}

    # Everything any rule, helper or person mentions. Used for selection only, never exported.
    used = frozenset(t.rstrip(".:-") for t in TOKEN.findall(repr((
        sources.rules, sources.stored, sources.entries, sources.templates, sources.lists, sources.dashboards))))

    # The first pass finds the values to hide, the second one hides them everywhere.
    for _ in range(2):
        counts = Counter(sources.entry_counts)
        cleaner.counts.clear()
        registries = project_registries(
            *sources.registries, sources.lists["floors"], sources.lists["labels"],
            cleaner, counts,
            include_disabled=options.include_disabled,
            exclude_domains=options.exclude_domains,
            exclude_entities=options.exclude_entities,
            used=used,
        )
        projector = RuleProjector(cleaner, counts, sources.blueprints, dashboards.NESTED)
        places = {
            kind: [] if kind in options.exclude_domains else project_places(
                sources.lists[kind], kind, registries, cleaner, projector, counts)
            for kind in PLACES
        }
        helpers = project_helpers(
            sources.stored, sources.entries, sources.templates, registries, cleaner, projector, counts)
        raw_scripts = projector.scripts(readable["scripts"])
        raw_scenes = projector.scenes(readable["scenes"])
        raw_automations = projector.automations(readable["automations"])
        boards = dashboards.project_dashboards(sources.dashboards, projector)
        automations = _named([(str(r.get("id")), r) for r in raw_automations],
                             "automation", registries, options, counts)
        scenes = _named([(str(r.get("id")), r) for r in raw_scenes],
                        "scene", registries, options, counts)
        scripts = _named(list(raw_scripts.items()), "script", registries, options, counts)

    kept_scripts = {k: v for k, v in raw_scripts.items() if any(v is r for _, r in scripts)}
    effective = {name: projector.effective[id(rule)] for name, rule in (*automations, *scripts)
                 if id(rule) in projector.effective}
    graph = Graph(registries)
    graph.know_groups(helpers)
    for person in places["person"]:
        graph.add_person(person)
    for helper in helpers:
        graph.add_helper(helper)
    for name, rule in automations:
        graph.add(name, effective.get(name, rule))
    for name, rule in scripts:
        graph.add_script(name, effective.get(name, rule))
    for name, rule in scenes:
        graph.add_scene(name, rule)
    dependencies = graph.result()
    from_blueprint = {name: effective[name] for name, _ in (*automations, *scripts) if name in effective}

    contents = {
        "floors": registries.floors, "areas": registries.areas, "labels": registries.labels,
        "persons": places["person"], "zones": places["zone"],
        "devices": registries.devices, "entities": registries.entities,
        "helpers": helpers, "automations": automations, "scripts": scripts, "scenes": scenes,
        "blueprint_rules": from_blueprint, "dashboards": boards,
        "dependencies": dependencies["edges"],
    }
    sections = {name: "included" if value else "empty" for name, value in contents.items()}
    if not options.dashboards:
        sections["dashboards"] = "disabled"
    limitations = []
    for name, state in sources.unread.items():
        sections[name] = state
        limitations.append(f"{name.capitalize()} could not be read. They may exist elsewhere.")
        if name in sources.rules:
            warnings.append(f"{name}_{state}")

    lost = {k.removeprefix(_LOST): v for k, v in counts.items() if k.startswith(_LOST)}
    if lost:
        limitations.append("Helper entities without a definition: " + ", ".join(
            f"{k} {v}" for k, v in sorted(lost.items())) + ".")
        warnings.append("helper_definitions_missing")
    if not options.ui_helpers:
        warnings.append("ui_helpers_disabled")
    if counts["helper_fields_omitted"] or counts["helper_definitions_withheld"]:
        limitations.append("Helpers marked `hai_omitted` have an incomplete definition.")
        warnings.append("helpers_incomplete")
    if any(k.startswith("rule_") for k in counts):
        limitations.append("Some rule parts are missing and marked `hai_omitted`.")
        warnings.append("rules_incomplete")
    if counts["blueprints_not_expanded"]:
        limitations.append("Some rules made from a blueprint show only their inputs.")
    if cleaner.counts["replaced_unknown_id"]:
        limitations.append("`<unknown_id_n>` in a rule is a device or entity that no longer exists. "
                           "That step does not work and the user should pick the target again.")
        warnings.append("rules_with_missing_targets")
    if counts["beacons_omitted"]:
        limitations.append(f"{counts['beacons_omitted']} unnamed Bluetooth beacons without an area "
                           "(passing cars, phones) are left out.")
    counts.update({k: len(v) for k, v in contents.items() if k != "dependencies"})
    counts.update(cleaner.counts)
    final = {k: v for k, v in sorted(counts.items()) if v}

    files = {
        "AGENTS.md": AGENTS_MD,
        "README.md": README_MD,
        "context.md": render_context(
            registries, [effective.get(n, r) for n, r in automations], [n for n, _ in automations],
            places, helpers, {n: effective.get(n, r) for n, r in scripts}, dict(scenes), dependencies,
            sources.ha_version, limitations, frozenset(effective),
            boards if options.dashboards else None),
        "system.json": to_json({
            "format_version": FORMAT_VERSION, "hai_version": __version__, "run_id": run_id,
            "exported_at": now.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "profile": "standard", "ha_core_version_hint": sources.ha_version,
            "sections": [k for k, v in sections.items() if v == "included"],
        }),
        "floors.json": to_json(registries.floors),
        "areas.json": to_json(registries.areas),
        "labels.json": to_json(registries.labels),
        "persons.json": to_json(places["person"]),
        "zones.json": to_json(places["zone"]),
        "devices.json": to_json(registries.devices),
        "entities.json": to_json(registries.entities),
        "helpers.json": to_json(helpers),
        "automations.yaml": to_yaml([r for _, r in automations]),
        "scripts.yaml": to_yaml(kept_scripts),
        "scenes.yaml": to_yaml([r for _, r in scenes]),
        "blueprint-rules.yaml": to_yaml(from_blueprint),
        "dashboards.yaml": to_yaml(boards),
        "dependencies.json": to_json(dependencies),
    }
    files["export-report.json"] = to_json({
        "sections": sections, "counts": final, "warnings": warnings,
        "estimated_tokens": {k: len(v) // 3 for k, v in sorted(files.items())},
    })
    rules = {str(r["id"]): n for n, r in automations if "id" in r}
    return files, cleaner, final, warnings, rules


def run_export(
    config: Path, output: Path, state: Path, options: Options = Options(),
    *, run_id: str | None = None, now: dt.datetime | None = None,
) -> Result:
    """Run one export and return safe summary data."""
    run_id = run_id or uuid.uuid4().hex
    with exclusive_lock(state):
        reader = SourceReader(config)
        files, cleaner, counts, warnings, rules = build(
            reader, options, run_id, now or dt.datetime.now(dt.UTC)
        )
        data = build_archive(files)
        verify_archive(data, files, cleaner)
        reader.verify_unchanged()
        path = publish(data, output)
    return Result(path, run_id, counts, warnings, files, rules)
