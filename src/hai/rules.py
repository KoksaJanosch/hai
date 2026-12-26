"""Declarative projection of automations into a new, pasteable structure.

A field missing from the tables is never copied. It leaves a ``hai_omitted``
marker behind, so that an incomplete rule cannot be mistaken for a full one.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import TYPE_CHECKING, Any, Mapping

from .errors import HaiError
from .sanitizer import PLAIN_STATES, Sanitizer
from .yaml_loader import SecretRef, Unsupported

if TYPE_CHECKING:
    from .blueprints import Blueprint

MAX_DEPTH = 60
MAX_NODES = 300_000

# Field kinds:
#   text     scalar or list of scalars, cleaned
#   secret   always replaced by <secret_n>;  webhook: by <webhook_id_n>
#   duration scalar or a mapping of time units
#   vars     user-defined names with nested values, cleaned recursively
#   drop     known frontend metadata, silently omitted
#   triggers, conditions, actions, target, data, options, threshold, repeat,
#   choose, blocks, script_fields, scene_entities, history_settings, polynomial, points:
#   nested structures with their own tables
Table = dict[str, str]


def _t(*names: str, **kinds: str) -> Table:
    return {**dict.fromkeys(names, "text"), **kinds}


AUTOMATION = _t("id", "alias", "description", "mode", "max", "max_exceeded", "initial_state",
                variables="vars", trigger_variables="vars", triggers="triggers",
                conditions="conditions", actions="actions", trace="drop")

SCRIPT = _t("alias", "description", "mode", "max", "max_exceeded", "icon", variables="vars",
            fields="script_fields", sequence="actions", trace="drop")
SCRIPT_FIELD = _t("name", "description", "required", "advanced", "example",
                  default="vars", selector="vars")
SCENE = _t("id", "name", icon="drop", metadata="drop", entities="scene_entities")
# Target attributes only. The scene editor also stores a snapshot of live attributes.
SCENE_ATTRIBUTES: dict[str, tuple[str, ...]] = {
    "climate": ("state", "hvac_mode", "temperature", "target_temp_low", "target_temp_high",
                "preset_mode", "fan_mode"),
    "cover": ("state", "position", "current_position", "tilt_position", "current_tilt_position"),
    "fan": ("state", "percentage", "preset_mode"),
    "light": ("state", "brightness", "color_temp_kelvin", "hs_color", "rgb_color", "effect"),
    "media_player": ("state", "source", "volume_level"),
}
# A scene cannot set these, so their stored state is only a live snapshot.
SCENE_READ_ONLY = ("binary_sensor", "calendar", "camera", "device_tracker", "event", "image",
                   "person", "sensor", "sun", "weather", "zone")

TRIGGER_BASE = _t("trigger", "id", "alias", "enabled", variables="vars",
                  metadata="drop", note="drop")
_DEVICE = _t("device_id", "domain", "entity_id", "type", "subtype", "above", "below",
             "to", "from", "zone", "event", "option", "value", "position", "hvac_mode",
             "preset_mode", "percentage", "brightness_pct", "flash", "message", "title",
             **{"for": "duration", "metadata": "drop", "code": "secret"})
TRIGGERS: dict[str, Table] = {
    "calendar": _t("entity_id", "event", offset="duration"),
    "conversation": _t("command"),
    "device": _DEVICE,
    "event": _t("event_type", event_data="vars"),
    "homeassistant": _t("event"),
    "mqtt": _t("topic", "payload", "value_template", "encoding", "qos"),
    "numeric_state": _t("entity_id", "above", "below", "attribute", "value_template",
                        **{"for": "duration"}),
    "persistent_notification": _t("notification_id", "update_type"),
    "state": _t("entity_id", "from", "to", "not_from", "not_to", "attribute",
                **{"for": "duration"}),
    "sun": _t("event", offset="duration"),
    "tag": _t("device_id", tag_id="secret"),
    "template": _t("value_template", **{"for": "duration"}),
    "time": _t("weekday", at="at"),
    "time_pattern": _t("hours", "minutes", "seconds"),
    "webhook": _t("allowed_methods", "local_only", webhook_id="webhook"),
    "zone": _t("entity_id", "zone", "event"),
}

CONDITION_BASE = _t("condition", "alias", "enabled", metadata="drop", note="drop")
CONDITIONS: dict[str, Table] = {
    "and": _t(conditions="conditions"),
    "or": _t(conditions="conditions"),
    "not": _t(conditions="conditions"),
    "device": _DEVICE,
    "numeric_state": _t("entity_id", "above", "below", "attribute", "value_template"),
    "state": _t("entity_id", "state", "attribute", "match", **{"for": "duration"}),
    "sun": _t("before", "after", before_offset="duration", after_offset="duration"),
    "template": _t("value_template"),
    "time": _t("before", "after", "weekday"),
    "trigger": _t("id"),
    "zone": _t("entity_id", "zone"),
}
# Triggers and conditions of the form <domain>.<name>, e.g. light.turned_on.
DOTTED = _t(target="target", options="options")
OPTIONS = _t("behavior", "hvac_mode", "offset_type", "type", "period", "zone", "state",
             "option", "event_type", "value", "before", "after", "weekday",
             **{"for": "duration", "offset": "duration", "threshold": "threshold"})
THRESHOLD = _t("type", value="bound", value_min="bound", value_max="bound")
BOUND = _t("number", "entity", "unit_of_measurement", "active_choice")

ACTION_BASE = _t("alias", "enabled", "continue_on_error", metadata="drop", note="drop")
# The first key present decides the type of the action.
ACTIONS: dict[str, Table] = {
    "action": _t("action", "response_variable", target="target", data="data"),
    "choose": _t(choose="choose", default="actions"),
    "if": {"if": "conditions", "then": "actions", "else": "actions"},
    "repeat": _t(repeat="repeat"),
    "parallel": _t(parallel="actions"),
    "sequence": _t(sequence="actions"),
    "delay": _t(delay="duration"),
    "wait_template": _t("wait_template", "continue_on_timeout", timeout="duration"),
    "wait_for_trigger": _t("continue_on_timeout", wait_for_trigger="triggers",
                           timeout="duration"),
    "event": _t("event", event_data="vars"),
    "variables": _t(variables="vars"),
    "scene": _t("scene"),
    "stop": _t("stop", "error", "response_variable"),
    "set_conversation_response": _t("set_conversation_response"),
}
# Tap actions of dashboards. Data follow the table of the called action.
UI_ACTION = _t("action", "perform_action", "entity", "navigation_path", "navigation_replace",
               "start_listening", target="target", url_path="address", pipeline_id="drop",
               confirmation="@confirmation")
CONFIRMATION = _t("text", "title", "confirm_text", "dismiss_text", exemptions="drop")
REPEAT = _t("count", "for_each", sequence="actions", **{"while": "conditions",
                                                       "until": "conditions"})
CHOICE = _t("alias", conditions="conditions", sequence="actions")
TARGET = _t("entity_id", "device_id", "area_id", "floor_id", "label_id", exclude="target")
# Collapsed sections of helper forms.
HISTORY_SETTINGS = _t(min_state_duration="duration")
POLYNOMIAL = _t("degree", data_points="points")
POINT = _t("uncompensated_value", "compensated_value")
BLOCK = _t("from", "to", data="vars")
AT = _t("entity_id", offset="duration")
DURATION = _t("days", "hours", "minutes", "seconds", "milliseconds")

# Action data. Keys are shared by all domains; "code" is an access code.
_COMMON = _t("entity_id", "device_id", "area_id", "option", "value", "options", "cycle",
             "temperature", "duration", code="secret")
DATA: dict[str, Table] = {
    "automation": _t("skip_condition", "stop_actions"),
    "climate": _t("hvac_mode", "target_temp_low", "target_temp_high", "preset_mode",
                  "fan_mode", "swing_mode", "swing_horizontal_mode", "humidity"),
    "cover": _t("position", "tilt_position", "speed"),
    "fan": _t("percentage", "percentage_step", "preset_mode", "oscillating", "direction"),
    "humidifier": _t("humidity", "mode"),
    "input_datetime": _t("date", "time", "datetime", "timestamp"),
    "light": _t("transition", "brightness", "brightness_pct", "brightness_step",
                "brightness_step_pct", "color_name", "color_temp", "color_temp_kelvin",
                "hs_color", "rgb_color", "rgbw_color", "rgbww_color", "xy_color", "white",
                "effect", "flash", "profile"),
    "logbook": _t("name", "message", "domain"),
    "media_player": _t("volume_level", "is_volume_muted", "source", "sound_mode",
                       "shuffle", "repeat", "group_members"),
    "notify": _t("title", "message", target="contact"),
    "persistent_notification": _t("title", "message", "notification_id"),
    "scene": _t("transition"),
    "siren": _t("tone", "volume_level"),
    "system_log": _t("message", "level"),
    "tts": _t("message", "language", "cache", "media_player_entity_id"),
    "vacuum": _t("fan_speed"),
    "valve": _t("position"),
    "water_heater": _t("operation_mode", "away_mode"),
}

_SENSITIVE_KEY = re.compile(r"(?i)pass|token|secret|api_?key|heslo|webhook|credential|^(pin|code|key)$")
# Entities whose state is likely an access code, and the fields that hold it.
_SENSITIVE_ENTITY = re.compile(
    r"(?:input_text|text|input_number|number|sensor)\.(?:\w*_)?"
    r"(?:pass|password|passcode|heslo|token|secret|api_?key|pin|code|kod)(?:_\w*)?")
_STATE_FIELDS = ("state", "to", "from", "not_to", "not_from", "value")
_HASH = re.compile(r"[0-9a-f]{32}")
_ACTION_NAME = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
_RENAMED = {"trigger": "triggers", "condition": "conditions", "action": "actions"}


def _steps(value: Any) -> list[Any]:
    """Blueprint inputs may put a list of steps inside a list."""
    result = []
    for item in _as_list(value):
        result += item if isinstance(item, list) else [item]
    return result


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


class _Ambiguous(Exception):
    pass


def _rename(raw: dict[Any, Any], names: dict[str, str]) -> dict[Any, Any]:
    result: dict[Any, Any] = {}
    for key, value in raw.items():
        key = names.get(key, key) if isinstance(key, str) else key
        if key in result:
            raise _Ambiguous
        result[key] = value
    return result


class RuleProjector:
    """Projects parsed automations using the tables above."""

    def __init__(
        self, cleaner: Sanitizer, counts: Counter[str],
        blueprints: Mapping[tuple[str, str], Blueprint] | None = None,
        nested: Mapping[str, Table] | None = None,
    ) -> None:
        self._blueprints = blueprints or {}
        self._nested = {**(nested or {}), "confirmation": CONFIRMATION}
        # What a rule made from a blueprint really does, by the ID of its object.
        self.effective: dict[int, dict[str, Any]] = {}
        self._cleaner = cleaner
        self._counts = counts
        self._depth = self._nodes = 0
        self._source = "automations.yaml"

    def _guard(self, source: str, project: Any, *args: Any) -> Any:
        self._source = source
        self._depth = 0
        try:
            return project(*args)
        except _Ambiguous:
            raise HaiError("rule_ambiguous", source) from None

    def fields(self, raw: dict[str, Any], table: Table, source: str) -> Any:
        """Project one object from another source."""
        return self._guard(source, self._fields, raw, table)

    def automations(self, document: Any) -> list[dict[str, Any]]:
        """Return new automations. The document must be a list or empty."""
        return self._guard("automations.yaml", self._listed, document, self._automation)

    def scenes(self, document: Any) -> list[dict[str, Any]]:
        """Return new scenes. The document must be a list or empty."""
        return self._guard("scenes.yaml", self._listed, document,
                           lambda raw: self._fields(raw, SCENE))

    def scripts(self, document: Any) -> dict[str, dict[str, Any]]:
        """Return new scripts by their object ID."""
        return self._guard("scripts.yaml", self._scripts, document)

    def _scripts(self, document: Any) -> dict[str, dict[str, Any]]:
        document = {} if document is None else document
        if not isinstance(document, dict) or not all(
            isinstance(k, str) and re.fullmatch(r"[a-z0-9_]+", k) and isinstance(v, dict)
            for k, v in document.items()
        ):
            raise HaiError("rule_structure", self._source)
        self._know(set(document) | {f"script.{key}" for key in document})
        return {key: self._rule(raw, SCRIPT) for key, raw in document.items()}

    def _know(self, ids: set[str]) -> None:
        self._cleaner.known_ids |= ids
        self._cleaner.identifiers -= {i.lower() for i in ids}

    def _listed(self, document: Any, project: Any) -> list[dict[str, Any]]:
        items = _as_list(document) if document is None or isinstance(document, list) else None
        if items is None or not all(isinstance(i, dict) for i in items):
            raise HaiError("rule_structure", self._source)
        ids = {str(i["id"]) for i in items if isinstance(i.get("id"), (str, int))}
        # The ID of a rule is class C, but one shaped like a URL or e-mail is not kept.
        self._know({i for i in ids if re.fullmatch(r"[\w\-]{1,64}", i)})
        return [project(i) for i in items]

    def _automation(self, raw: dict[Any, Any]) -> dict[str, Any]:
        return self._rule(_rename(raw, _RENAMED), AUTOMATION)

    def _rule(self, raw: dict[Any, Any], table: Table) -> dict[str, Any]:
        if "use_blueprint" in raw:
            return self._from_blueprint(raw, table)
        return self._fields(raw, table)

    def _from_blueprint(self, raw: dict[Any, Any], table: Table) -> dict[str, Any]:
        """Keep the rule pasteable and remember what it does with its inputs filled in."""
        own = {k: v for k, v in raw.items() if k != "use_blueprint"}
        result = self._fields(own, table)
        use = raw["use_blueprint"]
        path = use.get("path") if isinstance(use, dict) else None
        inputs = (use.get("input") or {}) if isinstance(use, dict) else None
        if not isinstance(path, str) or not isinstance(inputs, dict):
            return {**result, **self._omit("blueprint")}
        blueprint = self._blueprints.get(("script" if table is SCRIPT else "automation", path))
        kinds = blueprint.kinds if blueprint else {}
        shown, hidden = {}, {k for k, v in kinds.items() if v == "secret"}
        for key, value in inputs.items():
            name = self._cleaner.clean(str(key))
            kind = kinds.get(str(key), "unknown")
            if _SENSITIVE_KEY.search(str(key)):
                kind = "secret"
                hidden.add(str(key))
            if kind == "unknown":
                # It could be a password field, so only numbers and known IDs are kept.
                safe = all(v is None or isinstance(v, (bool, int, float)) or (
                    isinstance(v, str) and v in self._cleaner.known_ids) for v in _as_list(value))
                kind = "text" if safe else "omit"
            shown[name] = self._omit("unknown_input") if kind == "omit" else self._value(value, kind, name)
        result["use_blueprint"] = {"path": self._cleaner.name(path), "input": shown}
        if blueprint is not None:
            nodes = self._nodes
            try:
                filled = blueprint.fill(inputs, hidden)
                body = _rename(filled, _RENAMED) if table is AUTOMATION else filled
                self.effective[id(result)] = self._fields({**body, **own}, table)
            except (HaiError, _Ambiguous):
                self._nodes, blueprint = nodes, None
            self._depth = 0
        if blueprint is None:
            self._counts["blueprints_not_expanded"] += 1
        return result

    def _scene_entities(self, raw: Any) -> Any:
        if not isinstance(raw, dict):
            return self._omit("unexpected_type")
        result: dict[str, Any] = {}
        for entity_id, value in raw.items():
            if not isinstance(entity_id, str) or not _ACTION_NAME.fullmatch(entity_id):
                return self._omit("unexpected_type")
            domain = entity_id.split(".")[0]
            if entity_id in self._cleaner.excluded or domain in SCENE_READ_ONLY:
                self._counts["scene_entities_omitted"] += 1
                continue
            self._know({entity_id})
            if isinstance(value, dict):
                allowed = SCENE_ATTRIBUTES.get(domain, ("state",))
                self._counts["scene_attributes_omitted"] += sum(k not in allowed for k in value)
                value = {k: value[k] for k in allowed if k in value}
                result[entity_id] = {k: self._value(v, "text", k) for k, v in value.items()}
            else:
                result[entity_id] = self._value(value, "text", "state")
        return result

    def _omit(self, code: str) -> dict[str, Any]:
        self._counts[f"rule_{code}"] += 1
        return {"hai_omitted": code}

    def _fields(self, raw: Any, table: Table) -> Any:
        if not isinstance(raw, dict):
            return self._omit("unexpected_type")
        self._depth += 1
        if self._depth > MAX_DEPTH:
            raise HaiError("rule_too_deep", self._source)
        result: dict[str, Any] = {}
        guarded = any(isinstance(e, str) and _SENSITIVE_ENTITY.fullmatch(e)
                      for e in self._entities_of(raw))
        for key in table:
            if key in raw and table[key] != "drop":
                hide = guarded and key in _STATE_FIELDS and table[key] == "text"
                result[key] = self._value(raw[key], "state_code" if hide else table[key], key)
        if any(key not in table for key in raw):
            result.update(self._omit("unknown_field"))
        self._depth -= 1
        return result

    @staticmethod
    def _entities_of(raw: dict[Any, Any]) -> list[Any]:
        target = raw.get("target")
        return [*_as_list(raw.get("entity_id")), raw.get("entity"),
                *_as_list(target.get("entity_id") if isinstance(target, dict) else None)]

    def _value(self, value: Any, kind: str, key: str) -> Any:
        self._nodes += 1
        if self._nodes > MAX_NODES:
            raise HaiError("rule_too_large", self._source)
        if isinstance(value, SecretRef):
            return self._cleaner.placeholder("secret", value.key, reference=True)
        if isinstance(value, Unsupported):
            return self._omit("unsupported_tag")
        if kind in ("secret", "webhook", "contact"):
            return self._sensitive(value, kind)
        if kind == "state_code":
            if isinstance(value, list):
                return [self._value(v, kind, "") for v in value]
            plain = value is None or isinstance(value, bool) or str(value).lower() in PLAIN_STATES
            return self._text(value) if plain or "{" in str(value) else self._sensitive(value, "secret")
        if kind == "text" and key in ("device_id", "entity_id"):
            if isinstance(value, list):
                return [self._value(v, "text", key) for v in value]
            if isinstance(value, str) and _HASH.fullmatch(value) and value not in (
                    self._cleaner.known_ids | self._cleaner.excluded):
                # The device or entity was removed, so the rule no longer works.
                return self._cleaner.placeholder("unknown_id", value)
        if kind == "text":
            return self._text(value)
        if kind.startswith("@"):
            if isinstance(value, list):
                return [self._value(v, kind, key) for v in value]
            if isinstance(value, dict):
                return self._fields(value, self._nested[kind[1:]])
            return self._text(value)
        if kind in ("picture", "address", "account"):
            return self._private(value, kind)
        if kind == "ui_action":
            return self._ui_action(value)
        if kind == "duration":
            return self._fields(value, DURATION) if isinstance(value, dict) else self._text(value)
        if kind == "at":
            items = [self._fields(v, AT) if isinstance(v, dict) else self._text(v)
                     for v in _as_list(value)]
            return items if isinstance(value, list) else items[0] if items else None
        if kind == "bound":
            return self._fields(value, BOUND) if isinstance(value, dict) else self._text(value)
        if kind == "vars":
            return self._vars(value)
        if kind == "triggers":
            return [self._trigger(v) for v in _steps(value)]
        if kind == "conditions":
            return [self._condition(v) for v in _steps(value)]
        if kind == "actions":
            return [self._action(v) for v in _steps(value)]
        if kind == "choose":
            return [self._fields(v, CHOICE) for v in _as_list(value)]
        if kind == "blocks":
            return [self._fields(v, BLOCK) for v in _as_list(value)]
        if kind == "script_fields":
            if not isinstance(value, dict):
                return self._omit("unexpected_type")
            return {self._cleaner.clean(str(k)): self._fields(v or {}, SCRIPT_FIELD)
                    for k, v in value.items()}
        if kind == "scene_entities":
            return self._scene_entities(value)
        if kind == "repeat":
            return self._fields(value, REPEAT)
        if kind == "target":
            return self._text(value) if isinstance(value, str) else self._fields(value, TARGET)
        if kind == "options":
            return self._fields(value or {}, OPTIONS)
        if kind == "threshold":
            return self._fields(value, THRESHOLD)
        if kind == "history_settings":
            return self._fields(value or {}, HISTORY_SETTINGS)
        if kind == "polynomial":
            return self._fields(value or {}, POLYNOMIAL)
        if kind == "points":
            return [self._fields(v, POINT) for v in _as_list(value)]
        raise HaiError("internal_error")

    def _text(self, value: Any) -> Any:
        if isinstance(value, list):
            return [self._omit("unexpected_type") if isinstance(v, (list, dict))
                    else self._value(v, "text", "") for v in value]
        if value is None or isinstance(value, (bool, float)):
            return value
        if isinstance(value, int):
            text = str(value)
            clean = self._cleaner.clean(text)
            return value if clean == text else clean
        if isinstance(value, str):
            return self._cleaner.clean(value)
        return self._omit("unexpected_type")

    def _sensitive(self, value: Any, kind: str) -> Any:
        if value is None:
            return None
        if isinstance(value, list):
            return [self._value(v, kind, "") for v in value]
        if not isinstance(value, (str, int, float)):
            return self._omit("unexpected_type")
        if kind == "contact":
            # Entity IDs stay; everything else may be a phone, e-mail or chat ID.
            if str(value) in self._cleaner.known_ids:
                return value
            kind = "secret"
        return self._cleaner.placeholder(
            "webhook_id" if kind == "webhook" else "secret", str(value)
        )

    def _private(self, value: Any, kind: str) -> Any:
        """Hide a whole value whatever it looks like."""
        if value is None or isinstance(value, bool):
            return value
        if isinstance(value, list):
            return [self._private(v, kind) for v in value]
        text = json.dumps(value, sort_keys=True, default=str) if isinstance(value, dict) else str(value)
        return self._cleaner.placeholder(
            {"picture": "image", "address": "url", "account": "user"}[kind], text)

    def _ui_action(self, raw: Any) -> Any:
        if not isinstance(raw, dict):
            return self._omit("unexpected_type")
        raw = _rename(raw, {"service": "perform_action", "service_data": "data"})
        data = raw.pop("data", None)
        result = self._fields(raw, UI_ACTION)
        if data:
            name = raw.get("perform_action")
            domain = name.split(".")[0] if isinstance(name, str) else ""
            result["data"] = self._vars(data) if domain == "script" else self._fields(
                data, {**_COMMON, **DATA.get(domain, {})})
        return result

    def _vars(self, value: Any) -> Any:
        if not isinstance(value, dict):
            if isinstance(value, list):
                return [self._value(v, "vars", "") for v in value]
            return self._text(value)
        self._depth += 1
        if self._depth > MAX_DEPTH:
            raise HaiError("rule_too_deep", self._source)
        result = {}
        for key, item in value.items():
            name = self._cleaner.clean(str(key))
            kind = "secret" if _SENSITIVE_KEY.search(str(key)) else "vars"
            result[name] = self._value(item, kind, name)
        self._depth -= 1
        return result

    def _typed(self, raw: dict[Any, Any], key: str, base: Table,
               tables: dict[str, Table]) -> dict[str, Any]:
        kind = raw.get(key)
        table = tables.get(kind) if isinstance(kind, str) else None
        if table is None and isinstance(kind, str) and _ACTION_NAME.fullmatch(kind):
            table = DOTTED
        if table is None:
            return self._omit(f"unknown_{key}")
        return self._fields(raw, {**base, **table})

    def _trigger(self, raw: Any) -> Any:
        if not isinstance(raw, dict):
            return self._omit("unexpected_type")
        if set(raw) == {"triggers"}:
            return {"triggers": self._value(raw["triggers"], "triggers", "")}
        return self._typed(_rename(raw, {"platform": "trigger"}), "trigger",
                           TRIGGER_BASE, TRIGGERS)

    def _condition(self, raw: Any) -> Any:
        if isinstance(raw, (str, bool)):
            return self._text(raw)
        if not isinstance(raw, dict):
            return self._omit("unexpected_type")
        for key in ("and", "or", "not"):
            if key in raw and "condition" not in raw:
                return self._fields(raw, {**CONDITION_BASE, key: "conditions"})
        if isinstance(raw.get("condition"), list):
            return self._fields(raw, {**CONDITION_BASE, "condition": "conditions"})
        kind = raw.get("condition")
        if isinstance(kind, str) and "{" in kind:
            return self._fields(raw, CONDITION_BASE)
        return self._typed(raw, "condition", CONDITION_BASE, CONDITIONS)

    def _action(self, raw: Any) -> Any:
        if isinstance(raw, str):
            return self._text(raw)
        if not isinstance(raw, dict):
            return self._omit("unexpected_type")
        raw = _rename(raw, {"service": "action", "service_template": "action",
                            "data_template": "data", "event_data_template": "event_data"})
        if "condition" in raw or any(k in raw for k in ("and", "or", "not")):
            return self._condition(raw)
        for key, table in ACTIONS.items():
            if key in raw:
                if key == "action":
                    return self._call(raw, table)
                return self._fields(raw, {**ACTION_BASE, **table})
        if "device_id" in raw and "domain" in raw:
            return self._fields(raw, {**ACTION_BASE, **_DEVICE})
        return self._omit("unknown_action")

    def _call(self, raw: dict[Any, Any], table: Table) -> dict[str, Any]:
        raw = dict(raw)
        if "entity_id" in raw:
            if raw.get("target"):
                raise _Ambiguous
            raw["target"] = {"entity_id": raw.pop("entity_id")}
        data = raw.pop("data", None)
        result = self._fields(raw, {**ACTION_BASE, **table})
        name = raw.get("action")
        if data is None or data == {}:
            return result
        if isinstance(data, (str, SecretRef, Unsupported)):
            result["data"] = self._value(data, "text", "data")
            return result
        domain = name.split(".")[0] if isinstance(name, str) else ""
        if domain == "script":
            result["data"] = self._vars(data)
        else:
            if isinstance(data, dict) and any(
                    isinstance(e, str) and _SENSITIVE_ENTITY.fullmatch(e)
                    for e in self._entities_of(raw)):
                table = {**_COMMON, **DATA.get(domain, {}), "value": "state_code"}
            else:
                table = {**_COMMON, **DATA.get(domain, {})}
            result["data"] = self._fields(data, table)
        return result
