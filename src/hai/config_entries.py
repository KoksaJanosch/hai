"""The only module that reads core.config_entries.

The file also holds credentials of integrations. This module returns selected
option fields of allowlisted helper types and forgets everything else.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from .errors import HaiError
from .rules import Table, _t
from .yaml_loader import load_json

SOURCE = ".storage/core.config_entries"
SUPPORTED = {(1, 5)}

HELPERS: dict[str, Table] = {
    "group": _t("name", "group_type", "entities", "hide_members", "all", "type",
                "ignore_non_numeric", "unit_of_measurement", "device_class", "state_class"),
    "utility_meter": _t("name", "source", "cycle", "offset", "tariffs", "net_consumption",
                        "delta_values", "periodically_resetting", "always_available"),
    "threshold": _t("name", "entity_id", "lower", "upper", "hysteresis"),
    "derivative": _t("name", "source", "round", "unit_prefix", "unit_time",
                     time_window="duration", max_sub_interval="duration"),
    "min_max": _t("name", "entity_ids", "type", "round_digits"),
    "compensation": _t("name", "entity_id", "attribute", "lower_limit", "upper_limit", "precision",
                       "device_class", "state_class", "unit_of_measurement",
                       polynomial_config="polynomial"),
    "filter": _t("name", "entity_id", "filter", "precision", "radius", "time_constant",
                 "lower_bound", "upper_bound", "type", window_size="duration"),
    "generic_hygrostat": _t("name", "device_class", "target_sensor", "humidifier",
                            "dry_tolerance", "wet_tolerance", min_cycle_duration="duration"),
    "generic_thermostat": _t("name", "heater", "target_sensor", "ac_mode", "cold_tolerance",
                             "hot_tolerance", "min_temp", "max_temp", "precision",
                             "target_temp_step", "away_temp", "comfort_temp", "eco_temp",
                             "home_temp", "sleep_temp", "activity_temp",
                             min_cycle_duration="duration", max_cycle_duration="duration",
                             cycle_cooldown="duration", keep_alive="duration"),
    "history_stats": _t("name", "entity_id", "state", "type", "start", "end", "state_class",
                        duration="duration", additional_settings="history_settings"),
    "integration": _t("name", "source", "method", "round", "unit_prefix", "unit_time",
                      "device_class", max_sub_interval="duration"),
    "mold_indicator": _t("name", "indoor_temp_sensor", "indoor_humidity_sensor",
                         "outdoor_temp_sensor", "calibration_factor"),
    "random": _t("name", "entity_type", "minimum", "maximum", "device_class",
                 "unit_of_measurement"),
    "statistics": _t("name", "entity_id", "state_characteristic", "sampling_size",
                     "keep_last_sample", "percentile", "precision", max_age="duration"),
    "switch_as_x": _t("name", "entity_id", "target_domain", "invert"),
    "tod": _t("name", "after_time", "before_time"),
    "trend": _t("name", "entity_id", "attribute", "invert", "max_samples", "min_samples",
                "min_gradient", "sample_duration"),
}
# "otp" is missing on purpose. Its entry holds the secret of the generated codes.


def _actions(*names: str) -> Table:
    return dict.fromkeys(names, "actions")


_TEMPLATE = _t("name", "template_type", "device_id", "device_class")
_ONLY_NAME = _t("name", "template_type")
TEMPLATES: dict[str, Table] = {
    "alarm_control_panel": {**_t("value_template", "code_arm_required", "code_format"), **_actions(
        "disarm", "arm_away", "arm_custom_bypass", "arm_home", "arm_night", "arm_vacation",
        "trigger")},
    "binary_sensor": _t("state"),
    "button": _actions("press"),
    "climate": {**_t("hvac_modes", "hvac_mode", "hvac_action", "current_temperature",
                     "target_temperature", "temperature_unit"),
                **_actions("set_hvac_mode", "set_temperature")},
    "cover": {**_t("state", "position"),
              **_actions("open_cover", "close_cover", "stop_cover", "set_cover_position")},
    "event": _t("event_type", "event_types"),
    "fan": {**_t("state", "percentage", "speed_count"),
            **_actions("turn_on", "turn_off", "set_percentage")},
    "light": {**_t("state", "level", "hs", "temperature", "temperature_kelvin"),
              **_actions("turn_on", "turn_off", "set_level", "set_hs", "set_temperature")},
    "lock": {**_t("state", "code_format"), **_actions("lock", "unlock", "open")},
    "media_player": {**_t("state", "volume_level", "is_volume_muted", "source", "source_list"),
                     **_actions("turn_on", "turn_off", "volume_set", "volume_up", "volume_down",
                                "volume_mute", "media_play", "media_pause", "media_stop",
                                "media_next_track", "media_previous_track", "select_source")},
    "number": {**_t("state", "min", "max", "step", "unit_of_measurement"),
               **_actions("set_value")},
    "select": {**_t("state", "options"), **_actions("select_option")},
    "sensor": _t("state", "state_class", "unit_of_measurement"),
    "switch": {**_t("value_template"), **_actions("turn_on", "turn_off")},
    "vacuum": {**_t("state", "fan_speed", "fan_speeds"),
               **_actions("start", "set_fan_speed", "stop", "pause", "return_to_base",
                          "clean_spot", "locate")},
    "water_heater": {**_t("operation_list", "operation_mode", "current_temperature",
                          "target_temperature", "temperature_unit"),
                     **_actions("set_operation_mode", "set_temperature", "turn_on", "turn_off")},
    "weather": _t("condition", "humidity", "temperature", "temperature_unit",
                  "forecast_daily", "forecast_hourly"),
}
ADDITIONAL: dict[str, Table] = {
    "binary_sensor": _t(delay_on="duration", delay_off="duration"),
    "climate": _t("min_temperature", "max_temperature"),
    "water_heater": {**_t("away_mode", "min_temperature", "max_temperature"),
                     **_actions("turn_away_mode_on", "turn_away_mode_off")},
}
# Their definitions hold URLs or a location, so only the type and name are used.
NAME_ONLY = ("image", "device_tracker", "update")


@dataclass(frozen=True)
class HelperEntry:
    """Selected raw fields of one helper, still to be cleaned."""

    kind: str
    entry_id: str
    fields: dict[str, Any]
    table: Table
    additional: dict[str, Any]
    additional_table: Table
    incomplete: bool


def _select(raw: dict[str, Any], table: Table, counts: Counter[str]) -> dict[str, Any]:
    unknown = sum(key not in table for key in raw)
    if unknown:
        counts["helper_fields_omitted"] += unknown
    return {key: raw[key] for key in table if key in raw}


def read_helper_entries(data: bytes, counts: Counter[str]) -> list[HelperEntry]:
    """Return allowlisted helpers. Raises registry_version_unsupported for new formats."""
    document = load_json(data, SOURCE)
    if not isinstance(document, dict) or document.get("key") != "core.config_entries":
        raise HaiError("registry_structure", SOURCE)
    if (document.get("version"), document.get("minor_version")) not in SUPPORTED:
        raise HaiError("registry_version_unsupported", SOURCE)
    content = document.get("data")
    entries = content.get("entries") if isinstance(content, dict) else None
    if not isinstance(entries, list):
        raise HaiError("registry_structure", SOURCE)
    result = []
    for entry in entries:
        kind = entry.get("domain") if isinstance(entry, dict) else None
        if kind != "template" and kind not in HELPERS:
            continue
        options, entry_id = entry.get("options"), entry.get("entry_id")
        if not isinstance(options, dict) or not isinstance(entry_id, str):
            raise HaiError("registry_structure", SOURCE)
        raw_additional: Any = {}
        additional_table: Table = {}
        complete = True
        if kind == "template":
            subtype = options.get("template_type")
            if subtype in TEMPLATES:
                table = {**_TEMPLATE, **TEMPLATES[subtype]}
                additional_table = {**_t("availability"), **ADDITIONAL.get(subtype, {})}
                raw_additional = options.get("additional_options") or {}
                options = {k: v for k, v in options.items() if k != "additional_options"}
                if not isinstance(raw_additional, dict):
                    raise HaiError("registry_structure", SOURCE)
            else:
                known = subtype in NAME_ONLY
                table = _ONLY_NAME
                options = {"name": options.get("name"),
                           "template_type": subtype if known else "unknown"}
                counts["helper_definitions_withheld"] += 1
                complete = False
        else:
            table = HELPERS[kind]
        complete = complete and set(options) <= set(table) and set(raw_additional) <= set(additional_table)
        fields = _select(options, table, counts)
        if fields.get("name") is None:
            fields["name"] = entry.get("title")
        result.append(HelperEntry(kind, entry_id, fields, table,
                                  _select(raw_additional, additional_table, counts),
                                  additional_table, not complete))
    return result
