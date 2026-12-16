"""RC-94 (section A.75): the local source domain blocklist.

``source_blocklist.json`` beside this module lists domains whose links must
never appear in a report (for example because a recipient's mail system
deletes messages that contain them). A URL is blocked when its host equals a
listed domain or ends with ``"." + domain``; ``liberecka.drbna.cz`` is blocked
by ``drbna.cz``, ``notdrbna.cz`` is not.

Only ReportService reads it, where it chooses the displayed source at
assembly (the same place as the RC-93 Safe Browsing result). It decides
nothing about Evidence, Category or Reportability.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlsplit


SOURCE_BLOCKLIST_PATH = Path(__file__).with_name("source_blocklist.json")
SOURCE_BLOCKLIST_VERSION = "source-blocklist-v1"
_DOMAIN = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)(\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")


@dataclass(frozen=True, slots=True)
class BlockedDomain:
    domain: str
    note: str

    def __post_init__(self) -> None:
        if not isinstance(self.domain, str) or not _DOMAIN.fullmatch(self.domain):
            raise ValueError(f"blocked domain must be a lowercase host name without scheme or path: {self.domain!r}")
        if not isinstance(self.note, str) or not self.note.strip():
            raise ValueError(f"blocked domain {self.domain} needs a note saying why")


@dataclass(frozen=True, slots=True)
class SourceBlocklist:
    domains: tuple[BlockedDomain, ...] = ()

    def __post_init__(self) -> None:
        domains = tuple(self.domains)
        if any(not isinstance(item, BlockedDomain) for item in domains):
            raise TypeError("SourceBlocklist domains must be BlockedDomain values")
        names = [item.domain for item in domains]
        if len(names) != len(set(names)):
            raise ValueError("SourceBlocklist domains must be unique")
        object.__setattr__(self, "domains", domains)

    def blocked_domain(self, url: str) -> str | None:
        """The listed domain that blocks ``url``, or None."""

        try:
            host = urlsplit(url).hostname
        except (TypeError, ValueError):
            return None
        if not host:
            return None
        host = host.lower().rstrip(".")
        for item in self.domains:
            if host == item.domain or host.endswith("." + item.domain):
                return item.domain
        return None

    def is_blocked(self, url: str) -> bool:
        return self.blocked_domain(url) is not None


def parse_source_blocklist(value: Mapping[str, Any]) -> SourceBlocklist:
    """Validate the blocklist file; any malformed entry fails closed."""

    if not isinstance(value, Mapping) or set(value) != {"version", "domains"}:
        raise ValueError("source blocklist must be an object with version and domains")
    if value["version"] != SOURCE_BLOCKLIST_VERSION:
        raise ValueError("source blocklist version is not supported")
    entries = value["domains"]
    if not isinstance(entries, list):
        raise ValueError("source blocklist domains must be a list")
    domains = []
    for entry in entries:
        if not isinstance(entry, Mapping) or set(entry) != {"domain", "note"}:
            raise ValueError("each blocked domain needs exactly domain and note")
        domains.append(BlockedDomain(entry["domain"], entry["note"]))
    return SourceBlocklist(tuple(domains))


def load_source_blocklist(path: str | Path = SOURCE_BLOCKLIST_PATH) -> SourceBlocklist:
    with Path(path).open("r", encoding="utf-8") as handle:
        return parse_source_blocklist(json.load(handle))


@lru_cache(maxsize=1)
def source_blocklist() -> SourceBlocklist:
    """The configured blocklist, read once per process from the one file."""

    return load_source_blocklist()


__all__ = [
    "BlockedDomain",
    "SOURCE_BLOCKLIST_PATH",
    "SourceBlocklist",
    "load_source_blocklist",
    "parse_source_blocklist",
    "source_blocklist",
]
