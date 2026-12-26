"""Replaces secrets inside allowed strings and remembers what was dropped."""

from __future__ import annotations

import ipaddress
import math
import re
import unicodedata
from collections import Counter
from typing import Any

MIN_LEAK_LENGTH = 8
MAX_NAME = 200

TOKEN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:\-]*")
_ALNUM = re.compile(r"[A-Za-z0-9]{8,}")
_PLACEHOLDER = re.compile(r"<[a-z_]+_\d+>|<excluded>")
_MARK = re.compile("\ue000(\\d+)\ue001")

_ASSIGNED = re.compile(
    r"""(?ix)(?<![a-z])(pass(?:word|wd|code)?|heslo|token|secret|api[_-]?key|access[_-]?key|bearer|pin)
    (["']?\s*[:=]\s*["']?|\s+(?=\S*\d))([^\s"'<>,;}{&]{4,})"""
)
# A template may compare a secret with a literal: token == 'x', 'x' == token, code in ['x'].
_SECRET_NAME = (r"(?<![a-z])(?:pass(?:word|wd|code)?|pwd|heslo|token|secret|(?:api|access|auth)[_-]?key"
                r"|authorization|signature|pin|code|kod)(?![a-z])")
_LITERAL = r"""'[^'\n]*'|"[^"\n]*"|\d{4,}"""
_COMPARED = re.compile(
    rf"(?i)({_SECRET_NAME}[^{{}}\n]{{0,60}}?(?:[=!]=|\bin\b)\s*[\[(]?\s*)((?:{_LITERAL})(?:\s*,\s*(?:{_LITERAL}))*)"
)
_COMPARED_LEFT = re.compile(
    rf"(?i)({_LITERAL})(?=\s*[=!]=\s*[^{{}}'\"\n]{{0,60}}(?:\[?['\"])?{_SECRET_NAME})"
)
_QUOTED = re.compile(_LITERAL)
_RANDOM_LITERAL = re.compile(r"""(?<=['"])(?=[a-z0-9]*[A-Z])(?=[A-Z0-9]*[a-z])(?=(?:[A-Za-z]*\d){2})[A-Za-z0-9]{8,}(?=['"])""")
# Values that are states, not secrets, even when the entity is called "token".
PLAIN_STATES = frozenset((
    "on", "off", "true", "false", "none", "null", "unknown", "unavailable", "home", "not_home",
    "open", "closed", "locked", "unlocked", "idle", "armed", "disarmed", "pressed", "string",
))
_WORDS = re.compile(r"[A-Z]?[a-z]+|[A-Z]+|\d+")
_URL = re.compile(r"(?i)\b(?:[a-z][a-z0-9+.\-]*://|www\.)[^\s\"'<>]+|/api/webhook/[^\s\"'<>]+")
_EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_MAC = re.compile(r"(?i)(?<![0-9a-z:])(?:[0-9a-f]{2}([:-]))(?:[0-9a-f]{2}\1){4}[0-9a-f]{2}(?![0-9a-z:])")
_IP4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.]*\w)")
_IP6 = re.compile(r"(?i)(?<![\w:])[0-9a-f]{0,4}(?::[0-9a-f]{0,4}){2,7}(?![\w:])")
_PHONE = re.compile(r"(?<![\w.+])(?:(?:\+|00)\d(?:[ ()\-]{0,2}\d){7,14}|\d{3} \d{3} \d{3}|\d{9,15})(?![\w.])")
_JWT = re.compile(r"\beyJ[\w\-]+\.[\w\-]+(?:\.[\w\-]*)?")
_UUID = re.compile(r"(?i)\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b")
_LONG = re.compile(r"[A-Za-z0-9+/=_\-]{16,}")


def _is_ip(text: str) -> bool:
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return False
    return True


def _looks_random(text: str) -> bool:
    core = text.strip("=")
    digits = any(c.isdigit() for c in core)
    letters = any(c.isalpha() for c in core)
    if not (digits and letters):
        return False
    if re.fullmatch(r"(?i)[0-9a-f]+", core):
        return True
    entropy = -sum(
        n / len(core) * math.log2(n / len(core)) for n in Counter(core).values()
    )
    mixed = any(c.isupper() for c in core) and any(c.islower() for c in core)
    joined = "_" in core or "-" in core or "/" in core
    if joined and not mixed:
        return any(
            _looks_random(part) for part in re.split(r"[_\-/]", core) if len(part) >= 16
        )
    return len(core) >= 20 and entropy > 3.5


def _is_wordy(text: str) -> bool:
    """Tell camel-case names such as DisplayedHc1RoomTempDesired from random tokens."""
    pieces = _WORDS.findall(text)
    return sum(c.isdigit() for c in text) <= 2 and len(text) >= 4 * len(pieces)


class Sanitizer:
    """Holds placeholders and dropped values for one run, in memory only."""

    def __init__(self) -> None:
        self.known_ids: set[str] = set()
        self.excluded: set[str] = set()
        self.identifiers: set[str] = set()
        self.dropped: dict[str, str] = {}
        self.counts: Counter[str] = Counter()
        self._numbers: dict[tuple[str, str], int] = {}
        self._per_kind: Counter[str] = Counter()

    def drop_identifier(self, value: Any) -> None:
        """Remember a class S identifier from a registry field that is not exported."""
        if isinstance(value, (list, tuple)):
            for item in value:
                self.drop_identifier(item)
        elif isinstance(value, (str, int)) and not isinstance(value, bool):
            text = str(value).strip().lower()
            # Words such as "living_room" are names, not device identifiers.
            if len(text) >= MIN_LEAK_LENGTH and any(c.isdigit() for c in text):
                self.identifiers.add(text)
                if _MAC.fullmatch(text):
                    self.identifiers.add(re.sub("[:-]", "", text))

    def placeholder(self, kind: str, value: str, *, reference: bool = False) -> str:
        """Return the numbered placeholder for a value."""
        key = (kind, value)
        if key not in self._numbers:
            self._per_kind[kind] += 1
            self._numbers[key] = self._per_kind[kind]
        # A placeholder pasted into a rule earlier is not a secret by itself.
        if not reference and len(value) >= MIN_LEAK_LENGTH and not _PLACEHOLDER.fullmatch(value):
            self.dropped[value] = kind
        self.counts[f"replaced_{kind}"] += 1
        return f"<{kind}_{self._numbers[key]}>"

    def clean(self, text: str, *, name: bool = False) -> str:
        """Replace everything that looks like a secret, keeping known IDs."""
        text = "".join(
            c for c in text if c in "\n\t" or unicodedata.category(c) not in
            ("Cc", "Cf", "Co", "Cs", "Cn")
        )
        kept: list[str] = []

        def keep(value: str) -> str:
            kept.append(value)
            return f"\ue000{len(kept) - 1}\ue001"

        def restore(value: str) -> str:
            return _MARK.sub(lambda m: kept[int(m[1])], value)

        def swap(kind: str) -> Any:
            return lambda m: keep(self.placeholder(kind, restore(m[0])))

        def protect(match: re.Match[str]) -> str:
            token = match[0].rstrip(".:-")
            tail = match[0][len(token):]
            if token in self.excluded:
                self.counts["replaced_excluded"] += 1
                return keep("<excluded>") + tail
            if token in self.known_ids:
                return keep(token) + tail
            return match[0]

        def literal(match: re.Match[str]) -> str:
            quote = match[0][0] if match[0][0] in "'\"" else ""
            value = match[0].strip(quote) if quote else match[0]
            if (len(value) < 3 or value.lower() in PLAIN_STATES or value in self.known_ids
                    or value in self.excluded or _PLACEHOLDER.fullmatch(value)):
                return match[0]
            return quote + keep(self.placeholder("secret", value)) + quote

        if "{{" in text or "{%" in text:
            text = _COMPARED.sub(lambda m: m[1] + _QUOTED.sub(literal, m[2]), text)
            text = _COMPARED_LEFT.sub(literal, text)
            text = _RANDOM_LITERAL.sub(
                lambda m: m[0] if m[0] in self.known_ids else swap("secret")(m), text)
        # Whole URLs go first, so that an ID inside one does not split it.
        text = _URL.sub(swap("url"), text)
        text = TOKEN.sub(protect, text)
        # A value hidden in one field may be repeated in another one.
        for value, kind in sorted(self.dropped.items(), key=lambda i: (-len(i[0]), i[0])):
            if value in text:
                text = text.replace(value, keep(self.placeholder(kind, value)))
        text = _ASSIGNED.sub(
            lambda m: m[0] if "\ue000" in m[3]
            else m[1] + m[2] + keep(self.placeholder("secret", m[3])), text
        )
        text = _JWT.sub(swap("secret"), text)
        text = _EMAIL.sub(swap("email"), text)
        text = _MAC.sub(swap("mac"), text)
        for pattern in (_IP4, _IP6):
            text = pattern.sub(
                lambda m: swap("ip")(m) if _is_ip(m[0]) else m[0], text
            )
        text = _UUID.sub(swap("secret"), text)
        text = TOKEN.sub(
            lambda m: swap("identifier")(m) if m[0].lower() in self.identifiers else m[0],
            text,
        )
        text = _ALNUM.sub(
            lambda m: swap("identifier")(m) if m[0].lower() in self.identifiers else m[0],
            text,
        )
        text = _PHONE.sub(swap("phone"), text)
        text = _LONG.sub(
            lambda m: swap("secret")(m)
            if _looks_random(m[0]) and not (name and _is_wordy(m[0])) else m[0], text
        )
        return restore(text)

    def name(self, value: Any) -> str | None:
        """Clean a single-line name and limit its length."""
        if not isinstance(value, str):
            return None
        text = " ".join(self.clean(value, name=True).split())
        if len(text) > MAX_NAME:
            self.counts["name_truncated"] += 1
            text = text[: MAX_NAME - 1] + "…"
        return text or None

    def find_leak(self, text: str) -> bool:
        """Tell whether a dropped value is still present outside exported IDs."""
        def mask(match: re.Match[str]) -> str:
            token = match[0].rstrip(".:-")
            return " " if token in self.known_ids else match[0]

        masked = TOKEN.sub(mask, text)
        if any(token.rstrip(".:-") in self.excluded for token in TOKEN.findall(masked)):
            return True
        for value in self.dropped:
            for form in (value, value.replace("\\", "\\\\").replace('"', '\\"'),
                         value.replace("'", "''")):
                if form in masked:
                    return True
        return any(
            token.rstrip(".:-").lower() in self.identifiers
            for pattern in (TOKEN, _ALNUM)
            for token in pattern.findall(masked)
        )
