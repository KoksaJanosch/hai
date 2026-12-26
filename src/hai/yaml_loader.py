"""Strict JSON and YAML parsing. Errors never include the input."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import yaml

from .errors import HaiError

MAX_DEPTH = 60
MAX_ALIASES = 100
MAX_NODES = 500_000


@dataclass(frozen=True)
class SecretRef:
    """A !secret or !env_var reference. The name must never be exported."""

    key: str


@dataclass(frozen=True)
class Unsupported:
    """A Home Assistant tag that HAI does not expand. The value must never be exported."""

    tag: str = ""
    value: str = ""


class _Loader(yaml.SafeLoader):
    def __init__(self, stream: str) -> None:
        super().__init__(stream)
        self._depth = self._aliases = self._nodes = 0

    def compose_node(self, parent: Any, index: Any) -> Any:
        self._nodes += 1
        if self._nodes > MAX_NODES:
            raise HaiError("yaml_too_large")
        if self.check_event(yaml.AliasEvent):
            self._aliases += 1
            if self._aliases > MAX_ALIASES:
                raise HaiError("yaml_too_many_aliases")
        self._depth += 1
        if self._depth > MAX_DEPTH:
            raise HaiError("yaml_too_deep")
        try:
            return super().compose_node(parent, index)
        finally:
            self._depth -= 1

    def construct_mapping(self, node: Any, deep: bool = False) -> dict[Any, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                continue
            key = self.construct_object(key_node, deep=True)
            if not isinstance(key, (str, int, float, bool, type(None))):
                raise HaiError("yaml_bad_key")
            if key in seen:
                raise HaiError("yaml_duplicate_key")
            seen.add(key)
        return super().construct_mapping(node, deep)


def _reference(loader: _Loader, node: yaml.Node) -> SecretRef:
    if not isinstance(node, yaml.ScalarNode):
        raise HaiError("yaml_bad_tag")
    return SecretRef(f"{node.tag} {node.value}")


def _unsupported(loader: _Loader, node: yaml.Node) -> Unsupported:
    return Unsupported(node.tag, node.value if isinstance(node, yaml.ScalarNode) else "")


def _timestamp(loader: _Loader, node: yaml.ScalarNode) -> str:
    return str(node.value)


def _unknown(loader: _Loader, node: yaml.Node) -> None:
    raise HaiError("yaml_unknown_tag")


_Loader.add_constructor("!secret", _reference)
_Loader.add_constructor("!env_var", _reference)
for _tag in (
    "!include",
    "!include_dir_list",
    "!include_dir_named",
    "!include_dir_merge_list",
    "!include_dir_merge_named",
    "!input",
):
    _Loader.add_constructor(_tag, _unsupported)
_Loader.add_constructor("tag:yaml.org,2002:timestamp", _timestamp)
_Loader.add_constructor(None, _unknown)


def _decode(data: bytes, code: str) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HaiError(code) from None


def load_yaml(data: bytes, source: str) -> Any:
    """Parse one YAML document."""
    try:
        return yaml.load(_decode(data, "yaml_invalid"), Loader=_Loader)  # noqa: S506
    except HaiError as err:
        raise HaiError(err.code, source) from None
    except (yaml.YAMLError, ValueError, TypeError, RecursionError):
        raise HaiError("yaml_invalid", source) from None


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise HaiError("json_duplicate_key")
    return result


def _constant(name: str) -> None:
    raise HaiError("json_invalid")


def load_json(data: bytes, source: str) -> Any:
    """Parse JSON, rejecting duplicate keys and non-standard numbers."""
    try:
        return json.loads(
            _decode(data, "json_invalid"),
            object_pairs_hook=_pairs,
            parse_constant=_constant,
        )
    except HaiError as err:
        raise HaiError(err.code, source) from None
    except (ValueError, RecursionError):
        raise HaiError("json_invalid", source) from None


__all__ = ["SecretRef", "Unsupported", "load_json", "load_yaml"]
