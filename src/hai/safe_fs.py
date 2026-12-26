"""Reads allowlisted sources only, refusing links and files that change."""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path

from .errors import HaiError

MIB = 1024 * 1024

# The only files HAI may open below the configuration root, with size limits.
SOURCES: dict[str, int] = {
    ".HA_VERSION": 64,
    ".storage/core.entity_registry": 64 * MIB,
    ".storage/core.device_registry": 32 * MIB,
    ".storage/core.area_registry": 4 * MIB,
    ".storage/core.floor_registry": 4 * MIB,
    ".storage/core.label_registry": 4 * MIB,
    ".storage/person": 4 * MIB,
    ".storage/zone": 4 * MIB,
    "automations.yaml": 16 * MIB,
    "scripts.yaml": 16 * MIB,
    "scenes.yaml": 16 * MIB,
    # Read by hai.yaml_templates only, and only when UI helpers are enabled.
    "configuration.yaml": 4 * MIB,
    "templates.yaml": 16 * MIB,
    "template.yaml": 16 * MIB,
    # Read by hai.config_entries only, and only when UI helpers are enabled.
    ".storage/core.config_entries": 32 * MIB,
    **{f".storage/{name}": 4 * MIB for name in (
        "input_boolean", "input_button", "input_datetime", "input_number", "input_select",
        "input_text", "counter", "timer", "schedule",
    )},
}

# Dashboards are read only when their option is on, blueprints only when a rule uses them.
DASHBOARD = re.compile(r"\.storage/lovelace(?:_dashboards|\.[a-z0-9_\-]{1,100})?")
_PART = r"(?!\.)[\w\-. ()+&,!']{1,120}"
BLUEPRINT = re.compile(rf"blueprints/(?:automation|script)/(?:{_PART}/){{0,4}}{_PART}\.yaml")


def _limit(name: str) -> int | None:
    if name in SOURCES:
        return SOURCES[name]
    if DASHBOARD.fullmatch(name):
        return 16 * MIB
    return 2 * MIB if BLUEPRINT.fullmatch(name) else None


_POSIX = os.name == "posix"
_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def is_link(info: os.stat_result) -> bool:
    """Tell whether lstat() describes a symlink, junction or other reparse point."""
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & _REPARSE
    )


def _fingerprint(info: os.stat_result) -> tuple[int, int, int, int]:
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


class SourceReader:
    """Reads named sources and can verify that none changed during the run."""

    def __init__(self, root: Path) -> None:
        self._root = root
        self._seen: dict[str, tuple[int, int, int, int] | None] = {}

    @staticmethod
    def is_blueprint(name: str) -> bool:
        return BLUEPRINT.fullmatch(name) is not None

    def read(self, name: str) -> bytes | None:
        """Return the content of an allowlisted source, or None when missing."""
        limit = _limit(name)
        if limit is None:
            raise HaiError("source_not_allowed")
        fd = self._open(name)
        if fd is None:
            self._seen[name] = None
            return None
        with os.fdopen(fd, "rb") as handle:
            before = os.fstat(handle.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise HaiError("source_not_regular_file", name)
            if before.st_size > limit:
                raise HaiError("source_too_large", name)
            data = handle.read(limit + 1)
            after = os.fstat(handle.fileno())
        if len(data) > limit:
            raise HaiError("source_too_large", name)
        if _fingerprint(before) != _fingerprint(after) or len(data) != after.st_size:
            raise HaiError("source_changed", name)
        self._seen[name] = _fingerprint(after)
        return data

    def verify_unchanged(self) -> None:
        """Fail when any source read so far was modified, replaced or created."""
        for name, expected in self._seen.items():
            try:
                current = _fingerprint(os.lstat(self._root / name))
            except (FileNotFoundError, NotADirectoryError):
                current = None
            except OSError:
                raise HaiError("source_unreadable", name) from None
            if current != expected:
                raise HaiError("source_changed", name)

    def _open(self, name: str) -> int | None:
        try:
            return self._open_posix(name) if _POSIX else self._open_checked(name)
        except (FileNotFoundError, NotADirectoryError):
            # O_NOFOLLOW|O_DIRECTORY reports a linked directory as ENOTDIR.
            self._reject_links(name)
            return None
        except OSError:
            self._reject_links(name)
            raise HaiError("source_unreadable", name) from None

    def _open_posix(self, name: str) -> int:
        *folders, leaf = name.split("/")
        nofollow = os.O_NOFOLLOW | os.O_CLOEXEC
        current = os.open(self._root, os.O_RDONLY | os.O_DIRECTORY | nofollow)
        try:
            for folder in folders:
                following = os.open(
                    folder, os.O_RDONLY | os.O_DIRECTORY | nofollow, dir_fd=current
                )
                os.close(current)
                current = following
            # O_NONBLOCK keeps a FIFO from blocking before the file type check.
            return os.open(leaf, os.O_RDONLY | os.O_NONBLOCK | nofollow, dir_fd=current)
        finally:
            os.close(current)

    def _open_checked(self, name: str) -> int:
        self._reject_links(name)
        path = self._root / name
        expected = os.lstat(path)
        if not stat.S_ISREG(expected.st_mode):
            raise HaiError("source_not_regular_file", name)
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (expected.st_dev, expected.st_ino):
            os.close(fd)
            raise HaiError("source_changed", name)
        return fd

    def _reject_links(self, name: str) -> None:
        path = self._root
        for part in ("", *name.split("/")):
            path = path / part
            try:
                info = os.lstat(path)
            except OSError:
                return
            if is_link(info):
                raise HaiError("source_is_link", name)
