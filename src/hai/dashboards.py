"""Projection of dashboards. Pictures, addresses, styles and accounts stay out."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .errors import HaiError
from .rules import RuleProjector, Table, _t

INDEX = "lovelace_dashboards"
DEFAULT = "lovelace"
MAX_DASHBOARDS = 50
SAFE_KEY = re.compile(r"[a-z0-9_\-]{1,100}")

_ACTIONS = dict.fromkeys(
    ("tap_action", "hold_action", "double_tap_action", "icon_tap_action", "icon_hold_action",
     "icon_double_tap_action", "image_tap_action"), "ui_action")
_PICTURES = dict.fromkeys(
    ("image", "camera_image", "state_image", "dark_mode_image", "background"), "picture")

# One table for cards, badges, rows, features and picture elements. Kinds starting
# with "@" are nested objects, lists of them or plain values.
CARD: Table = {
    **_t("type", "entity", "title", "icon", "icon_color", "color", "content", "text", "label",
         "heading", "heading_style", "description", "primary", "secondary", "secondary_info",
         "area", "areas", "area_id", "entity_id", "entity_ids", "exclude_entities", "image_entity",
         "attribute", "unit", "prefix", "suffix", "value", "state", "states", "state_content",
         "state_color", "summary", "hide_state", "hide_empty", "show_empty", "show_state",
         "show_name", "show_names", "show_icon", "show_label", "show_labels", "show_all",
         "show_entity_picture", "show_header_toggle", "show_current", "show_forecast",
         "show_legend", "expand_legend", "hide_legend", "show_camera", "show_zone_radius",
         "show_seconds", "show_mute_button", "show_last_changed", "show_values", "show_add_event",
         "show_current_as_primary", "display_type", "camera_view", "aspect_ratio", "fit_mode",
         "sensor_classes", "alert_classes", "alert_color", "clear_color", "pulse", "vertical",
         "features_position", "layout", "max_width", "badges_position", "badges_wrap", "square",
         "columns", "min", "max", "step", "needle", "detail", "graph", "hours_to_show",
         "days_to_show", "chart_type", "stat_type", "stat_types", "period", "logarithmic_scale",
         "min_y_axis", "max_y_axis", "fit_y_data", "split_device_classes", "name_detail",
         "forecast_type", "forecast_slots", "round_temperature", "secondary_info_attribute",
         "initial_view", "sort", "hide_completed", "hide_create", "hide_section_headers",
         "clock_style", "clock_size", "date_format", "time_format", "format", "text_only",
         "card_size", "group_by_area", "group_by_floor", "default_zoom", "auto_fit", "fit_zones",
         "dark_mode", "theme_mode", "cluster", "style_mode", "modes", "hvac_modes", "preset_modes",
         "fan_modes", "swing_modes", "swing_horizontal_modes", "operation_modes", "options",
         "commands", "fan_speeds", "actions", "controls", "sources", "sound_modes", "effects",
         "backup", "hide_if_unavailable", "action_name", "action", "service", "content_only",
         "navigation_path", "dashboard", "view", "link_dashboard", "collection_key", "disabled",
         "column_span", "row_span", "source", "variant", "appearance",
         # Common add-on cards
         "icon_type", "fill_container", "badge_icon", "badge_color", "multiline_secondary",
         "use_light_color", "show_brightness_control", "show_color_temp_control",
         "collapsible_controls", "alignment", "graph_span", "update_interval", "group_by"),
    **_ACTIONS, **_PICTURES,
    "name": "@name", "card": "@card", "cards": "@card", "sections": "@card", "badges": "@card",
    "entities": "@card", "features": "@card", "elements": "@card", "chips": "@card",
    "series": "@card", "buttons": "@card", "row": "@card", "header": "@card", "footer": "@card",
    "alert_entities": "@card", "conditions": "@condition", "visibility": "@condition",
    "state_filter": "@condition", "severity": "@range", "limits": "@range", "segments": "@range",
    "grid_options": "@grid", "layout_options": "@grid", "view_layout": "@grid", "target": "target",
    "strategy": "@strategy", "url": "address", "theme": "drop", "tap": "drop",
}
VIEW: Table = {
    **_t("title", "path", "icon", "type", "panel", "subview", "back_path", "max_columns",
         "dense_section_placement", "show_icon_and_title", "top_margin"),
    "theme": "drop", "background": "picture", "visible": "@condition", "badges": "@card",
    "cards": "@card", "sections": "@card", "header": "@card", "footer": "@card",
    "sidebar": "@sidebar", "strategy": "@strategy",
}
NESTED: dict[str, Table] = {
    "card": CARD,
    "view": VIEW,
    "sidebar": {**_t("content_label", "sidebar_label"), "sections": "@card",
                "visibility": "@condition"},
    "name": _t("type", "text"),
    "condition": {**_t("condition", "entity", "state", "state_not", "above", "below", "attribute",
                       "value", "operator", "media_query", "after", "before", "weekdays", "min",
                       "max", "max_columns", "match_mode", "away", "zones", "locations"),
                  "user": "account", "users": "account", "conditions": "@condition"},
    "range": _t("min", "max", "from", "color", "label", "green", "yellow", "red"),
    "grid": _t("columns", "rows", "max_columns", "min_columns", "min_rows", "max_rows",
               "grid_columns", "grid_rows", "grid_max_columns", "grid_min_columns",
               "grid_min_rows", "grid_max_rows", "position", "column", "row"),
    "strategy": _t("type"),
}
_HEAD = _t("title", "url_path", "require_admin", "show_in_sidebar", "mode", id="drop", icon="drop")
_TOP: Table = {"views": "@view", "strategy": "@strategy", "background": "picture",
               "title": "text", "resources": "drop"}


def _content(document: Any, key: str) -> dict[str, Any]:
    source = f".storage/{key}"
    if not isinstance(document, dict) or document.get("key") != key:
        raise HaiError("registry_structure", source)
    if (document.get("version"), document.get("minor_version", 1)) != (1, 1):
        raise HaiError("registry_version_unsupported", source)
    if not isinstance(document.get("data"), dict):
        raise HaiError("registry_structure", source)
    return document["data"]


def index_items(document: Any) -> list[dict[str, Any]]:
    """Return the list of dashboards made in the UI."""
    items = _content(document, INDEX).get("items")
    if not isinstance(items, list) or len(items) > MAX_DASHBOARDS or not all(
        isinstance(i, dict) and isinstance(i.get("id"), str) and SAFE_KEY.fullmatch(i["id"])
        for i in items
    ):
        raise HaiError("registry_structure", f".storage/{INDEX}")
    return items


def dashboard_config(document: Any, key: str) -> dict[str, Any] | None:
    """Return the raw configuration, or None for an automatic dashboard."""
    config = _content(document, key).get("config")
    if config is not None and not isinstance(config, dict):
        raise HaiError("registry_structure", f".storage/{key}")
    return config


def project_dashboards(
    raw: list[tuple[dict[str, Any], dict[str, Any] | None]], projector: RuleProjector,
) -> list[dict[str, Any]]:
    result = []
    for head, config in raw:
        source = f".storage/{DEFAULT}"
        item = projector.fields(head, _HEAD, source)
        if config is None:
            item["automatic"] = True
        else:
            item |= {k: v for k, v in projector.fields(config, _TOP, source).items()
                     if k != "title" or "title" not in item}
        result.append(item)
    return result


def summarize(view: Any) -> tuple[Counter[str], list[str]]:
    """Count card types of a view and list the entities it shows."""
    types: Counter[str] = Counter()
    entities: dict[str, None] = {}

    def walk(node: Any, key: str = "") -> None:
        if isinstance(node, list):
            for item in node:
                walk(item, key)
        elif isinstance(node, dict):
            if key in ("cards", "card") and isinstance(node.get("type"), str):
                types[node["type"]] += 1
            for name, value in node.items():
                if name not in ("visibility", "conditions", "state_filter"):
                    walk(value, name)
        elif key in ("entity", "entities", "entity_id", "image_entity") and isinstance(node, str) and (
                re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", node)):
            entities[node] = None

    walk(view)
    return types, list(entities)
