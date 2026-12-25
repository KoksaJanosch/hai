"""Command line entry point. Prints only counts and fixed codes."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .errors import HaiError
from .export import Options, run_export


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="hai", description="Jednorázový offline export konfigurace Home Assistantu pro AI."
    )
    parser.add_argument("--config", type=Path, required=True, help="složka s konfigurací HA (jen čtení)")
    parser.add_argument("--out", type=Path, required=True, help="kam uložit hai-context.zip")
    parser.add_argument("--state", type=Path, required=True, help="soukromá složka pro zámek")
    parser.add_argument("--include-disabled", action="store_true", help="exportovat i vypnuté entity")
    parser.add_argument("--exclude-domain", action="append", default=[], metavar="DOMÉNA")
    parser.add_argument("--exclude-entity", action="append", default=[], metavar="ENTITA")
    parser.add_argument("--no-ui-helpers", action="store_true",
                        help="nečíst definice skupin, šablon aj. z core.config_entries")
    args = parser.parse_args(argv)
    options = Options(
        args.include_disabled, frozenset(args.exclude_domain), frozenset(args.exclude_entity),
        not args.no_ui_helpers,
    )
    try:
        result = run_export(args.config, args.out, args.state, options)
    except HaiError as err:
        print(f"Export selhal: {err}. Nový archiv nevznikl.", file=sys.stderr)
        return 1
    except Exception:  # noqa: BLE001 - the original text could contain user data
        print("Export selhal: internal_error. Nový archiv nevznikl.", file=sys.stderr)
        return 2
    print(f"Export hotový, běh {result.run_id}.")
    for key, value in result.counts.items():
        print(f"  {key}: {value}")
    for code in result.warnings:
        print(f"  varování: {code}")
    return 0
