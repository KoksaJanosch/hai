"""Entry point of the Home Assistant app. Exports once and then serves the panel."""

from __future__ import annotations

import re
import signal
import sys
import threading
from pathlib import Path
from typing import Any

from .cli import execute, use_utf8
from .errors import HaiError
from .export import Options, Result, run_export
from .panel import Panel, serve
from .registries import ENTITY_ID
from .yaml_loader import load_json

CONFIG = Path("/homeassistant")
OUTPUT = Path("/share/ha-ai")
DATA = Path("/data")
MAX_OPTIONS = 1024 * 1024
_DOMAIN = re.compile(r"[a-z0-9_]+")
_FLAGS = ("ui_helpers", "include_disabled_entities", "dashboards", "panel")
_LISTS = {"exclude_domains": _DOMAIN, "exclude_entities": ENTITY_ID}


def parse_options(document: Any) -> Options:
    """Accept only known options, so that a typo cannot widen the export."""
    if not isinstance(document, dict) or set(document) - {*_FLAGS, *_LISTS}:
        raise HaiError("options_invalid")
    for key in _FLAGS:
        if not isinstance(document.get(key, False), bool):
            raise HaiError("options_invalid")
    for key, pattern in _LISTS.items():
        values = document.get(key, [])
        if not isinstance(values, list) or not all(
            isinstance(v, str) and pattern.fullmatch(v) for v in values
        ):
            raise HaiError("options_invalid")
    return Options(
        include_disabled=document.get("include_disabled_entities", False),
        exclude_domains=frozenset(document.get("exclude_domains", [])),
        exclude_entities=frozenset(document.get("exclude_entities", [])),
        ui_helpers=document.get("ui_helpers", True),
        dashboards=document.get("dashboards", False),
    )


def read_options(path: Path) -> Options:
    """Read the options stored by the Supervisor."""
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_OPTIONS + 1)
    except OSError:
        raise HaiError("options_unavailable") from None
    if len(data) > MAX_OPTIONS:
        raise HaiError("options_invalid")
    try:
        return parse_options(load_json(data, "options.json"))
    except HaiError:
        raise HaiError("options_invalid") from None


def wants_panel(path: Path) -> bool:
    """Read the panel switch. Called after the options were checked."""
    return load_json(path.read_bytes(), "options.json").get("panel", True) is True


def main(config: Path = CONFIG, output: Path = OUTPUT, data: Path = DATA) -> int:
    use_utf8()
    options = data / "options.json"

    def export() -> Result:
        return run_export(config, output, data, read_options(options))

    panel = Panel(export)

    def first() -> Result:
        try:
            panel.result = export()
        except HaiError as err:
            panel.error = str(err)
            raise
        except Exception:
            panel.error = "internal_error"
            raise
        return panel.result

    code = execute(first)
    if code == 0:
        print("Archiv je ve sdílené složce: share/ha-ai/hai-context.zip")
    if (panel.error or "").startswith("options_") or not wants_panel(options):
        return code
    stop = threading.Event()
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: stop.set())
    print("Panel je připravený, otevři ho tlačítkem Otevřít webové rozhraní. "
          "Po 30 minutách bez použití se aplikace sama vypne.")
    serve(panel, stop)
    return code


if __name__ == "__main__":
    sys.exit(main())
