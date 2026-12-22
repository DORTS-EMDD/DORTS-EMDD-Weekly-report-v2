"""RC-93 (contract section A.74): the pre-delivery link safety check.

``LinkSafetyService`` is the sole owner of one mechanical fact: whether a
source URL of this run's report was matched by the Google Safe Browsing Lookup
API v4 (``threatMatches:find``) in this run's own query. It decides nothing
about events: ReportService applies the verdict at assembly (it already owns the
displayed source), and the service never reads, selects or rewrites an event.

* One query per run, every URL of the report deduplicated, at most 500 URLs per
  request (the Lookup API limit); threat types MALWARE, SOCIAL_ENGINEERING,
  UNWANTED_SOFTWARE and POTENTIALLY_HARMFUL_APPLICATION, platform ANY_PLATFORM,
  entry type URL.
* The API key is read from ``SAFE_BROWSING_API_KEY`` and sent only in the
  ``X-Goog-Api-Key`` header; it never appears in a URL, a result, an exception,
  a log line or the audit.
* Fail open (user decision 2026-12-15): a missing key, an HTTP error, a timeout,
  a connection error or an unparseable response makes the whole result
  ``UNCHECKED`` with a reason; no event is removed and the run is
  SUCCESS_WITH_TECHNICAL_GAPS. One failed batch makes the whole result
  UNCHECKED, so a partial check never removes anything.
* Safe Browsing terms: no cache. A result is used only within 30 minutes of
  its query (``fresh``); nothing is kept between runs.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from enum import StrEnum
import json
import os
import socket
import time
from types import MappingProxyType
from typing import Any, Callable, Mapping, Protocol, Sequence
import urllib.error
import urllib.request

SAFE_BROWSING_KEY_VARIABLE = "SAFE_BROWSING_API_KEY"
SAFE_BROWSING_ENDPOINT = "https://safebrowsing.googleapis.com/v4/threatMatches:find"
THREAT_TYPES = (
    "MALWARE",
    "SOCIAL_ENGINEERING",
    "UNWANTED_SOFTWARE",
    "POTENTIALLY_HARMFUL_APPLICATION",
)
PLATFORM_TYPES = ("ANY_PLATFORM",)
THREAT_ENTRY_TYPES = ("URL",)
MAX_URLS_PER_REQUEST = 500
REQUEST_TIMEOUT_SECONDS = 15.0
# Safe Browsing terms: a verdict is used only within 30 minutes of its query.
MAX_RESULT_AGE_SECONDS = 30 * 60
# A generic client identity (no project or person name).
CLIENT_ID = "weekly-report-link-check"
CLIENT_VERSION = "1"

LINK_SAFETY_FOOTER = "本期連結已經 Google Safe Browsing 檢查；檢查並非萬無一失，可能有誤判或漏判。"


class LinkSafetyStatus(StrEnum):
    CHECKED = "CHECKED"
    UNCHECKED = "UNCHECKED"


class LinkSafetyUncheckedReason(StrEnum):
    MISSING_KEY = "MISSING_KEY"
    HTTP_ERROR = "HTTP_ERROR"
    TIMEOUT = "TIMEOUT"
    CONNECTION_ERROR = "CONNECTION_ERROR"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    STALE = "STALE"


class LinkSafetyTransportTimeout(Exception):
    """The request did not complete within the timeout."""


class LinkSafetyTransportError(Exception):
    """The request could not be sent or no HTTP response was received."""


class LinkSafetyTransport(Protocol):
    def __call__(self, url: str, body: bytes, headers: Mapping[str, str], timeout: float) -> tuple[int, bytes]:
        """POST ``body``; return (HTTP status, response bytes) for any HTTP response.

        Raises LinkSafetyTransportTimeout or LinkSafetyTransportError only.
        """


def urllib_transport(url: str, body: bytes, headers: Mapping[str, str], timeout: float) -> tuple[int, bytes]:
    """The production transport (standard library, process proxy settings)."""

    request = urllib.request.Request(url, data=body, headers=dict(headers), method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https endpoint
            return int(response.status), response.read(4 * 1024 * 1024)
    except urllib.error.HTTPError as error:
        # An HTTP response: its status decides; its body and message are never kept.
        return int(error.code), b""
    except (socket.timeout, TimeoutError):
        raise LinkSafetyTransportTimeout() from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, (socket.timeout, TimeoutError)):
            raise LinkSafetyTransportTimeout() from None
        raise LinkSafetyTransportError() from None
    except OSError:
        raise LinkSafetyTransportError() from None


@dataclass(frozen=True, slots=True)
class LinkSafetyResult:
    """The verdict of one query: flagged URLs and their threat types, or UNCHECKED."""

    status: LinkSafetyStatus
    checked_urls: tuple[str, ...] = ()
    # URL -> sorted unique threat types; only for CHECKED.
    flagged: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    # UTC time of the query, ISO 8601 (seconds); recorded in the audit.
    queried_at: str | None = None
    reason: LinkSafetyUncheckedReason | None = None
    http_status: int | None = None
    # time.monotonic() at the query, for the 30-minute rule only.
    queried_monotonic: float | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        status = LinkSafetyStatus(self.status)
        object.__setattr__(self, "status", status)
        urls = tuple(self.checked_urls)
        if any(not isinstance(url, str) or not url for url in urls) or len(set(urls)) != len(urls):
            raise ValueError("LinkSafetyResult checked_urls must be unique non-empty strings")
        object.__setattr__(self, "checked_urls", urls)
        flagged = {url: tuple(sorted(set(types))) for url, types in dict(self.flagged).items()}
        if any(url not in urls or not types for url, types in flagged.items()):
            raise ValueError("LinkSafetyResult flagged URLs must be checked URLs with threat types")
        reason = None if self.reason is None else LinkSafetyUncheckedReason(self.reason)
        object.__setattr__(self, "reason", reason)
        if status is LinkSafetyStatus.CHECKED and reason is not None:
            raise ValueError("a CHECKED result has no reason")
        if status is LinkSafetyStatus.UNCHECKED and (reason is None or flagged):
            raise ValueError("an UNCHECKED result has a reason and flags nothing")
        if self.http_status is not None and reason is not LinkSafetyUncheckedReason.HTTP_ERROR:
            raise ValueError("http_status belongs to an HTTP_ERROR result")
        object.__setattr__(self, "flagged", MappingProxyType(flagged))

    @property
    def checked(self) -> bool:
        return self.status is LinkSafetyStatus.CHECKED

    def is_flagged(self, url: str) -> bool:
        return self.checked and url in self.flagged

    @property
    def reason_text(self) -> str | None:
        if self.reason is None:
            return None
        if self.reason is LinkSafetyUncheckedReason.HTTP_ERROR and self.http_status is not None:
            return f"HTTP_{self.http_status}"
        return self.reason.value

    def projection(self) -> dict[str, Any]:
        """Secret-free run-summary values: CHECKED with counts, or UNCHECKED with a reason."""

        if self.checked:
            return {"status": self.status.value, "checked": len(self.checked_urls), "flagged": len(self.flagged)}
        return {"status": self.status.value, "reason": self.reason_text}

    def summary(self) -> str:
        projection = self.projection()
        if self.checked:
            return f"link_safety=CHECKED checked={projection['checked']} flagged={projection['flagged']}"
        return f"link_safety=UNCHECKED reason={projection['reason']}"


def _unchecked(reason: LinkSafetyUncheckedReason, urls: tuple[str, ...], *, http_status: int | None = None,
               queried_at: str | None = None, monotonic: float | None = None) -> LinkSafetyResult:
    return LinkSafetyResult(
        LinkSafetyStatus.UNCHECKED,
        checked_urls=urls,
        reason=reason,
        http_status=http_status,
        queried_at=queried_at,
        queried_monotonic=monotonic,
    )


class LinkSafetyService:
    """The sole owner of the Safe Browsing verdict of this run's report URLs."""

    def __init__(
        self,
        api_key: str | None,
        *,
        transport: LinkSafetyTransport | None = None,
        clock: Callable[[], datetime] | None = None,
        monotonic: Callable[[], float] | None = None,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        key = api_key.strip() if isinstance(api_key, str) else ""
        self.__key = key or None
        self._transport = transport or urllib_transport
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._monotonic = monotonic or time.monotonic
        self._timeout = timeout

    def __repr__(self) -> str:  # never show the key
        return f"LinkSafetyService(configured={self.__key is not None})"

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None, **kwargs: Any) -> "LinkSafetyService":
        values = os.environ if environ is None else environ
        return cls(values.get(SAFE_BROWSING_KEY_VARIABLE), **kwargs)

    @property
    def configured(self) -> bool:
        return self.__key is not None

    def check(self, urls: Sequence[str]) -> LinkSafetyResult:
        """Query every URL once (deduplicated, in order); never raises for a lookup failure."""

        unique = tuple(dict.fromkeys(url for url in urls if isinstance(url, str) and url))
        queried_at = self._clock().astimezone(timezone.utc).replace(microsecond=0).isoformat()
        started = self._monotonic()
        if self.__key is None:
            return _unchecked(LinkSafetyUncheckedReason.MISSING_KEY, unique, queried_at=queried_at, monotonic=started)
        flagged: dict[str, set[str]] = {}
        for offset in range(0, len(unique), MAX_URLS_PER_REQUEST):
            batch = unique[offset:offset + MAX_URLS_PER_REQUEST]
            outcome = self._query(batch)
            if isinstance(outcome, LinkSafetyResult):
                return replace(outcome, checked_urls=unique, queried_at=queried_at, queried_monotonic=started)
            for url, threat_type in outcome:
                flagged.setdefault(url, set()).add(threat_type)
        return LinkSafetyResult(
            LinkSafetyStatus.CHECKED,
            checked_urls=unique,
            flagged={url: tuple(types) for url, types in flagged.items()},
            queried_at=queried_at,
            queried_monotonic=started,
        )

    def fresh(self, result: LinkSafetyResult) -> LinkSafetyResult:
        """The result itself within 30 minutes of its query; otherwise UNCHECKED (STALE)."""

        if not isinstance(result, LinkSafetyResult):
            raise TypeError("fresh requires a LinkSafetyResult")
        if not result.checked:
            return result
        if result.queried_monotonic is None or self._monotonic() - result.queried_monotonic > MAX_RESULT_AGE_SECONDS:
            return _unchecked(LinkSafetyUncheckedReason.STALE, result.checked_urls,
                              queried_at=result.queried_at, monotonic=result.queried_monotonic)
        return result

    def _query(self, batch: tuple[str, ...]) -> list[tuple[str, str]] | LinkSafetyResult:
        body = json.dumps(
            {
                "client": {"clientId": CLIENT_ID, "clientVersion": CLIENT_VERSION},
                "threatInfo": {
                    "threatTypes": list(THREAT_TYPES),
                    "platformTypes": list(PLATFORM_TYPES),
                    "threatEntryTypes": list(THREAT_ENTRY_TYPES),
                    "threatEntries": [{"url": url} for url in batch],
                },
            },
            ensure_ascii=False,
        ).encode("utf-8")
        headers = {"Content-Type": "application/json", "X-Goog-Api-Key": self.__key or ""}
        try:
            status, payload = self._transport(SAFE_BROWSING_ENDPOINT, body, headers, self._timeout)
        except LinkSafetyTransportTimeout:
            return _unchecked(LinkSafetyUncheckedReason.TIMEOUT, ())
        except LinkSafetyTransportError:
            return _unchecked(LinkSafetyUncheckedReason.CONNECTION_ERROR, ())
        except Exception:  # noqa: BLE001 - fail open on any transport defect, without its message
            return _unchecked(LinkSafetyUncheckedReason.CONNECTION_ERROR, ())
        if isinstance(status, bool) or not isinstance(status, int):
            return _unchecked(LinkSafetyUncheckedReason.INVALID_RESPONSE, ())
        if status != 200:
            return _unchecked(LinkSafetyUncheckedReason.HTTP_ERROR, (), http_status=status)
        matches = _parse_matches(payload, frozenset(batch))
        if matches is None:
            return _unchecked(LinkSafetyUncheckedReason.INVALID_RESPONSE, ())
        return matches


def _parse_matches(payload: Any, requested: frozenset[str]) -> list[tuple[str, str]] | None:
    """(URL, threat type) per match; None when the response breaks the API shape."""

    if not isinstance(payload, (bytes, bytearray)):
        return None
    try:
        document = json.loads(bytes(payload).decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(document, dict):
        return None
    matches = document.get("matches", [])
    if not isinstance(matches, list):
        return None
    found: list[tuple[str, str]] = []
    for match in matches:
        if not isinstance(match, dict):
            return None
        threat = match.get("threat")
        threat_type = match.get("threatType")
        url = threat.get("url") if isinstance(threat, dict) else None
        if not isinstance(url, str) or url not in requested:
            return None
        if threat_type not in THREAT_TYPES:
            return None
        found.append((url, threat_type))
    return found


__all__ = [
    "LINK_SAFETY_FOOTER",
    "LinkSafetyResult",
    "LinkSafetyService",
    "LinkSafetyStatus",
    "LinkSafetyTransportError",
    "LinkSafetyTransportTimeout",
    "LinkSafetyUncheckedReason",
    "MAX_RESULT_AGE_SECONDS",
    "MAX_URLS_PER_REQUEST",
    "SAFE_BROWSING_ENDPOINT",
    "SAFE_BROWSING_KEY_VARIABLE",
    "THREAT_TYPES",
    "urllib_transport",
]
