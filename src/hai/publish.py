"""Builds, verifies and atomically publishes the archive."""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Iterator

import yaml

from .errors import HaiError
from .safe_fs import is_link
from .sanitizer import Sanitizer

ARCHIVE_NAME = "hai-context.zip"
MAX_ARCHIVE = 64 * 1024 * 1024
ENTRIES = (
    "AGENTS.md", "README.md", "context.md", "system.json", "export-report.json",
    "floors.json", "areas.json", "labels.json", "devices.json", "entities.json",
    "persons.json", "zones.json", "helpers.json",
    "automations.yaml", "scripts.yaml", "scenes.yaml", "blueprint-rules.yaml",
    "dashboards.yaml", "dependencies.json",
)
STATIC = {"AGENTS.md", "README.md"}


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data: Any) -> bool:
        return True


def _string(dumper: _Dumper, value: str) -> yaml.Node:
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _string)


def to_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=1, allow_nan=False) + "\n"


def to_yaml(value: Any) -> str:
    return yaml.dump(value, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=4096)


def build_archive(files: dict[str, str]) -> bytes:
    """Create a deterministic ZIP in memory."""
    if set(files) - set(ENTRIES) or sum(len(t) for t in files.values()) > MAX_ARCHIVE:
        raise HaiError("archive_invalid")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ENTRIES:
            if name in files:
                info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o600 << 16
                archive.writestr(info, files[name].encode("utf-8"))
    return buffer.getvalue()


def verify_archive(data: bytes, files: dict[str, str], cleaner: Sanitizer) -> None:
    """Reopen the archive and check names, syntax, references and leaks."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if archive.namelist() != [n for n in ENTRIES if n in files] or archive.comment:
            raise HaiError("archive_invalid")
        content = {n: archive.read(n).decode("utf-8") for n in archive.namelist()}
    parsed: dict[str, Any] = {}
    for name, text in content.items():
        if text != files[name]:
            raise HaiError("archive_invalid")
        if name.endswith(".json"):
            parsed[name] = json.loads(text)
        elif name.endswith(".yaml"):
            yaml.safe_load(text)
        if name not in STATIC and cleaner.find_leak(text):
            raise HaiError("leak_detected")
    areas = {a["id"] for a in parsed.get("areas.json", [])}
    floors = {f["id"] for f in parsed.get("floors.json", [])}
    # References to floors stay when their optional registry could not be read.
    if floors and any(a.get("floor_id") not in floors | {None} for a in parsed["areas.json"]):
        raise HaiError("archive_inconsistent")
    devices = {d["id"] for d in parsed.get("devices.json", [])}
    for item in (*parsed.get("devices.json", []), *parsed.get("entities.json", [])):
        if item.get("area_id") not in areas | {None} or item.get("device_id") not in devices | {None}:
            raise HaiError("archive_inconsistent")


def _checked_directory(path: Path) -> Path:
    try:
        path.mkdir(parents=True, exist_ok=True)
        info = os.lstat(path)
    except OSError:
        raise HaiError("output_unavailable") from None
    if is_link(info):
        raise HaiError("output_is_link")
    return path


@contextlib.contextmanager
def exclusive_lock(state: Path) -> Iterator[None]:
    """Hold a lock released by the OS even after a crash."""
    path = _checked_directory(state) / "hai.lock"
    try:
        if is_link(os.lstat(path)):
            raise HaiError("output_is_link")
    except FileNotFoundError:
        pass
    fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        try:
            if os.name == "posix":
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                import msvcrt

                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            raise HaiError("already_running") from None
        yield
    finally:
        os.close(fd)


def publish(data: bytes, output: Path) -> Path:
    """Atomically replace the previous archive."""
    final = _checked_directory(output) / ARCHIVE_NAME
    temporary: str | None = None
    try:
        with contextlib.suppress(FileNotFoundError):
            if is_link(os.lstat(final)):
                raise HaiError("output_is_link")
        fd, temporary = tempfile.mkstemp(prefix=".hai-", suffix=".tmp", dir=output)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, final)
        temporary = None
    except OSError:
        raise HaiError("output_write_failed") from None
    finally:
        if temporary is not None:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
    if os.name == "posix":
        with contextlib.suppress(OSError):
            directory = os.open(output, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    return final
