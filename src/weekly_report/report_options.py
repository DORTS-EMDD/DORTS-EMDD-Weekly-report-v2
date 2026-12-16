"""RC-94 (section A.75): the two report switches, kept in one file.

``report_options.json`` beside this module is the only place to change them:

* ``operations_filter`` (營運動態篩選): ``EM_ONLY`` keeps only operations
  events whose Category result names an E&M system (default); ``ALL`` keeps
  every operations event. Read only by Reportability.
* ``email_operations_mode`` (內文營運動態): ``TITLES_ONLY`` lists the
  operations titles without links in the email body (default); ``LINKS``
  lists them with links like the other sections; ``OMIT`` leaves the section
  out of the email body. Read only by the email body renderer; the PDF always
  carries every section with its links.

The switches decide nothing about Category, Taxonomy or any other owner.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping


REPORT_OPTIONS_PATH = Path(__file__).with_name("report_options.json")
REPORT_OPTIONS_VERSION = "report-options-v1"


class OperationsFilter(StrEnum):
    """營運動態篩選：全部／只留機電."""

    ALL = "ALL"
    EM_ONLY = "EM_ONLY"


class EmailOperationsMode(StrEnum):
    """內文營運動態：附連結／只列標題／不列."""

    LINKS = "LINKS"
    TITLES_ONLY = "TITLES_ONLY"
    OMIT = "OMIT"


@dataclass(frozen=True, slots=True)
class ReportOptions:
    operations_filter: OperationsFilter = OperationsFilter.EM_ONLY
    email_operations_mode: EmailOperationsMode = EmailOperationsMode.TITLES_ONLY

    def __post_init__(self) -> None:
        object.__setattr__(self, "operations_filter", OperationsFilter(self.operations_filter))
        object.__setattr__(self, "email_operations_mode", EmailOperationsMode(self.email_operations_mode))


def parse_report_options(value: Mapping[str, Any]) -> ReportOptions:
    """Validate the switch file; any unknown key or value fails closed."""

    if not isinstance(value, Mapping):
        raise ValueError("report options must be a JSON object")
    allowed = {"version", "operations_filter", "email_operations_mode", "notes"}
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"unknown report option keys: {sorted(unknown)}")
    if value.get("version") != REPORT_OPTIONS_VERSION:
        raise ValueError("report options version is not supported")
    try:
        return ReportOptions(
            operations_filter=OperationsFilter(value["operations_filter"]),
            email_operations_mode=EmailOperationsMode(value["email_operations_mode"]),
        )
    except KeyError as exc:
        raise ValueError(f"report option {exc.args[0]} is required") from None
    except ValueError as exc:
        raise ValueError(f"invalid report option value: {exc}") from None


def load_report_options(path: str | Path = REPORT_OPTIONS_PATH) -> ReportOptions:
    with Path(path).open("r", encoding="utf-8") as handle:
        return parse_report_options(json.load(handle))


@lru_cache(maxsize=1)
def report_options() -> ReportOptions:
    """The configured switches, read once per process from the one file."""

    return load_report_options()


__all__ = [
    "EmailOperationsMode",
    "OperationsFilter",
    "REPORT_OPTIONS_PATH",
    "ReportOptions",
    "load_report_options",
    "parse_report_options",
    "report_options",
]
