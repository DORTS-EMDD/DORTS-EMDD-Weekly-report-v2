"""Mechanical Google News RSS discovery adapter for Phase 2B.

The adapter consumes only a frozen :class:`SearchPlanItem`.  It owns no
market, capability, query, evidence, or domain decisions.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from datetime import timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree
import re

from .contracts import (
    DiscoveryResult,
    SearchAttemptResult,
    SearchPlanItem,
    SearchProvider,
    SearchProviderId,
    SearchTechnicalFailureClass,
    SearchTerminalStatus,
)


GOOGLE_NEWS_RSS_ENDPOINT = "https://news.google.com/rss/search"
GOOGLE_NEWS_RSS_USER_AGENT = "Weekly-report-v2-Search/1.0"


@dataclass(frozen=True, slots=True)
class RssTransportResponse:
    """The explicit response contract for the injectable RSS transport."""

    body: bytes | str
    status_code: int = 200
    final_url: str = ""
    headers: Mapping[str, str] | None = None


RssTransport = Callable[[str, float], RssTransportResponse]


_HOST_PATTERN = re.compile(r"[a-z0-9]([a-z0-9.-]{0,98}[a-z0-9])?")
_PATH_PATTERN = re.compile(r"/[A-Za-z0-9_.~%-]*(/[A-Za-z0-9_.~%-]*){0,2}")
_MEDIA_TYPE_PATTERN = re.compile(r"[a-z0-9][a-z0-9.+-]{0,40}/[a-z0-9][a-z0-9.+-]{0,40}")


def _is_google_host(host: str) -> bool:
    return host == "google.com" or host.endswith(".google.com")


def _safe_host(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    host = value.strip().casefold()
    return host if _HOST_PATTERN.fullmatch(host) else None


def _safe_path(value: object) -> str | None:
    """A path of at most three segments, with no query string or fragment."""

    if not isinstance(value, str):
        return None
    path = value.split("?", 1)[0].split("#", 1)[0]
    return path if _PATH_PATTERN.fullmatch(path) and len(path) <= 64 else None


def _safe_media_type(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    media_type = value.split(";", 1)[0].strip().casefold()
    return media_type if _MEDIA_TYPE_PATTERN.fullmatch(media_type) else None


def _header_value(headers: object, name: str) -> str | None:
    if headers is None or not hasattr(headers, "items"):
        return None
    try:
        for key, value in headers.items():
            if str(key).casefold() == name and isinstance(value, str):
                return value
    except Exception:
        return None
    return None


def _url_host_and_path(url: object) -> tuple[str | None, str | None]:
    if not isinstance(url, str):
        return None, None
    try:
        parts = urlsplit(url)
        return _safe_host(parts.hostname), _safe_path(parts.path)
    except ValueError:
        return None, None


def _response_observation(url: object, headers: object) -> dict[str, str | None]:
    """Safe facts about a response that was received (observation only).

    Passive: whatever goes wrong here yields no facts, never a different Search result.
    """

    try:
        return _response_observation_facts(url, headers)
    except Exception:
        return {}


def _response_observation_facts(url: object, headers: object) -> dict[str, str | None]:

    response_host, response_path = _url_host_and_path(url)
    location = _header_value(headers, "location")
    location_host, location_path = (None, None)
    if location is not None:
        try:
            location_host, location_path = _url_host_and_path(urlsplit(location).geturl())
            if location_host is None and location.startswith("/"):
                location_path = _safe_path(location)
                location_host = response_host
        except ValueError:
            pass
    return {
        "response_host": response_host,
        "response_path": response_path,
        "location_host": location_host,
        "location_path": location_path,
        "content_type": _header_value(headers, "content-type"),
    }


class GoogleNewsRssDiagnosticReason(StrEnum):
    """Finite, mechanical reasons retained for provider failure forensics."""

    HTTP_OTHER_NON_200 = "HTTP_OTHER_NON_200"
    REDIRECT_OR_FINAL_URL_MISMATCH = "REDIRECT_OR_FINAL_URL_MISMATCH"
    RSS_PARSE_OR_SCHEMA_FAILURE = "RSS_PARSE_OR_SCHEMA_FAILURE"
    NETWORK = "NETWORK"
    TIMEOUT = "TIMEOUT"
    RATE_LIMIT = "RATE_LIMIT"
    AUTHENTICATION = "AUTHENTICATION"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class GoogleNewsRssDiagnostic:
    """Secret-free provider observation; it has no Search authority."""

    plan_item_id: str
    reason_code: GoogleNewsRssDiagnosticReason | str
    http_status: int | None = None
    # Observation only: what the response itself looked like. Host and path
    # only (never a query string), the media type only (never a body).
    response_host: str | None = None
    response_path: str | None = None
    location_host: str | None = None
    location_path: str | None = None
    content_type: str | None = None

    @property
    def sorry_redirect(self) -> bool:
        """Whether the response, or where it points, is Google's /sorry page."""

        for host, path in (
            (self.response_host, self.response_path),
            (self.location_host, self.location_path),
        ):
            if host is not None and path is not None and _is_google_host(host) and (
                path == "/sorry" or path.startswith("/sorry/")
            ):
                return True
        return False

    @property
    def response_shape(self) -> str:
        """One safe token set, for run summaries and the health check log."""

        def shown(value: str | None) -> str:
            return "-" if value is None else value

        return (
            f"status={self.http_status if self.http_status is not None else 'NONE'};"
            f"host={shown(self.response_host)};path={shown(self.response_path)};"
            f"location_host={shown(self.location_host)};location_path={shown(self.location_path)};"
            f"sorry={'YES' if self.sorry_redirect else 'NO'};"
            f"content_type={shown(self.content_type)}"
        )

    def __post_init__(self) -> None:
        for field_name, safe in (
            ("response_host", _safe_host),
            ("response_path", _safe_path),
            ("location_host", _safe_host),
            ("location_path", _safe_path),
            ("content_type", _safe_media_type),
        ):
            object.__setattr__(self, field_name, safe(getattr(self, field_name)))
        if not isinstance(self.plan_item_id, str) or not self.plan_item_id.strip():
            raise ValueError("GoogleNewsRssDiagnostic requires plan_item_id")
        try:
            reason = GoogleNewsRssDiagnosticReason(self.reason_code)
        except (TypeError, ValueError) as exc:
            raise ValueError("GoogleNewsRssDiagnostic requires a finite reason code") from exc
        object.__setattr__(self, "reason_code", reason)
        if self.http_status is not None and (
            isinstance(self.http_status, bool)
            or not isinstance(self.http_status, int)
            or not 100 <= self.http_status <= 599
        ):
            raise ValueError("GoogleNewsRssDiagnostic http_status must be a valid HTTP status")


GoogleNewsRssDiagnosticSink = Callable[[GoogleNewsRssDiagnostic], object]


class _TransportResponseValidationError(ValueError):
    """A local transport-shape failure, distinct from malformed RSS content."""


class _NoRedirectHandler(HTTPRedirectHandler):
    """Make redirect responses terminal instead of following them."""

    def redirect_request(self, request, fp, code, msg, headers, newurl):  # noqa: D401
        return None


def _default_transport(url: str, timeout_seconds: float) -> RssTransportResponse:
    request = Request(
        url,
        headers={
            "Accept": "application/rss+xml, application/xml, text/xml",
            "User-Agent": GOOGLE_NEWS_RSS_USER_AGENT,
        },
        method="GET",
    )
    opener = build_opener(_NoRedirectHandler())
    with opener.open(request, timeout=timeout_seconds) as response:
        body = response.read()
        return RssTransportResponse(
            body=body,
            status_code=response.status,
            final_url=response.geturl(),
            headers=dict(response.headers.items()),
        )


def _emit_diagnostic(
    sink: GoogleNewsRssDiagnosticSink | None,
    diagnostic: GoogleNewsRssDiagnostic,
) -> None:
    if sink is None:
        return
    try:
        sink(diagnostic)
    except Exception:
        # Observability is passive and must never alter Search behavior.
        return


def _failure(
    item: SearchPlanItem,
    failure_class: SearchTechnicalFailureClass,
    *,
    diagnostic_sink: GoogleNewsRssDiagnosticSink | None,
    reason_code: GoogleNewsRssDiagnosticReason,
    http_status: int | None = None,
    observation: dict[str, str | None] | None = None,
) -> SearchAttemptResult:
    result = SearchAttemptResult(
        item.plan_item_id,
        SearchTerminalStatus.TECHNICAL_FAILURE,
        technical_failure_class=failure_class,
    )
    _emit_diagnostic(
        diagnostic_sink,
        GoogleNewsRssDiagnostic(
            item.plan_item_id,
            reason_code,
            _safe_http_status(http_status),
            **(observation or {}),
        ),
    )
    return result


def _safe_http_status(value: object) -> int | None:
    if (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 100 <= value <= 599
    ):
        return value
    return None


def _failure_class_for_status(status_code: int) -> SearchTechnicalFailureClass:
    if status_code in {401, 403}:
        return SearchTechnicalFailureClass.AUTHENTICATION
    if status_code == 429:
        return SearchTechnicalFailureClass.RATE_LIMIT
    return SearchTechnicalFailureClass.INVALID_RESPONSE


def _diagnostic_reason_for_status(status_code: int) -> GoogleNewsRssDiagnosticReason:
    if status_code in {401, 403}:
        return GoogleNewsRssDiagnosticReason.AUTHENTICATION
    if status_code == 429:
        return GoogleNewsRssDiagnosticReason.RATE_LIMIT
    return GoogleNewsRssDiagnosticReason.HTTP_OTHER_NON_200


def _response_parts(value: RssTransportResponse, request_url: str) -> tuple[bytes, int, str, Mapping[str, str]]:
    """Consume only the explicit transport contract; reject other shapes."""

    if not isinstance(value, RssTransportResponse):
        raise _TransportResponseValidationError("RSS transport requires RssTransportResponse")
    body = value.body
    status = value.status_code
    final_url = request_url if value.final_url == "" else value.final_url
    headers = {} if value.headers is None else value.headers

    if not isinstance(body, (bytes, str)) or not isinstance(status, int) or isinstance(status, bool):
        raise _TransportResponseValidationError("invalid RSS transport response")
    if not isinstance(final_url, str) or not final_url:
        raise _TransportResponseValidationError("invalid RSS response URL")
    if not isinstance(headers, Mapping):
        raise _TransportResponseValidationError("invalid RSS response headers")
    return (body.encode("utf-8") if isinstance(body, str) else body), status, final_url, headers


# One day of slack on each side absorbs time-zone differences between the
# provider's UTC timestamps and the report period.
WINDOW_SLACK = timedelta(days=1)


def published_within(published_at: str, window) -> bool:
    """Whether a result's own publication time can fall inside the window.

    RC-12: this only scopes discovery to the requested period, the same way
    the provider's date operators do; a missing or unparseable timestamp is
    kept, and Temporal remains the sole owner of date validity.
    """

    try:
        published = parsedate_to_datetime(published_at).astimezone(timezone.utc).date()
    except (TypeError, ValueError, IndexError):
        return True
    return window.start - WINDOW_SLACK <= published <= window.end + WINDOW_SLACK


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].casefold()


def _single_text(parent: ElementTree.Element, name: str, *, required: bool) -> str:
    values = [child.text for child in list(parent) if _local_name(child.tag) == name]
    if len(values) > 1:
        raise ValueError("duplicate RSS field")
    if not values:
        if required:
            raise ValueError("missing RSS field")
        return ""
    value = values[0]
    if not isinstance(value, str) or not value.strip():
        if required:
            raise ValueError("empty RSS field")
        return ""
    return value


def _parse_rss(body: bytes) -> tuple[DiscoveryResult, ...]:
    root = ElementTree.fromstring(body)
    if _local_name(root.tag) != "rss":
        raise ValueError("unexpected RSS root")
    channels = [child for child in list(root) if _local_name(child.tag) == "channel"]
    if len(channels) != 1:
        raise ValueError("RSS channel is missing or ambiguous")
    results: list[DiscoveryResult] = []
    for item in list(channels[0]):
        if _local_name(item.tag) != "item":
            continue
        title = _single_text(item, "title", required=True)
        url = _single_text(item, "link", required=True)
        publisher = _single_text(item, "source", required=False)
        published_at = _single_text(item, "pubdate", required=False)
        snippet = _single_text(item, "description", required=False)
        sources = [child for child in list(item) if _local_name(child.tag) == "source"]
        publisher_url = str(sources[0].attrib.get("url", "")).strip() if len(sources) == 1 else ""
        results.append(DiscoveryResult(title, url, publisher, published_at, snippet, publisher_url))
    return tuple(results)


class GoogleNewsRssProvider(SearchProvider):
    """One-request Google News RSS provider with no redirect or retry."""

    def __init__(
        self,
        transport: RssTransport | None = None,
        *,
        timeout_seconds: float = 10.0,
        diagnostic_sink: GoogleNewsRssDiagnosticSink | None = None,
    ) -> None:
        if isinstance(timeout_seconds, bool) or float(timeout_seconds) <= 0:
            raise ValueError("timeout_seconds must be positive")
        self._timeout_seconds = float(timeout_seconds)
        self._transport = transport or _default_transport
        if diagnostic_sink is not None and not callable(diagnostic_sink):
            raise TypeError("diagnostic_sink must be callable or None")
        self._diagnostic_sink = diagnostic_sink

    @staticmethod
    def request_url(item: SearchPlanItem) -> str:
        if not isinstance(item, SearchPlanItem):
            raise TypeError("GoogleNewsRssProvider requires a SearchPlanItem")
        if item.provider_target is not SearchProviderId.GOOGLE_NEWS_RSS:
            raise ValueError("GoogleNewsRssProvider requires google_news_rss")
        encoding = item.provider_encoding
        q = item.query
        if item.search_window is not None:
            # Google News date operators; "before" is exclusive. RC-88: they
            # come first, because Google News drops trailing query words past
            # its first 200 characters (RC-88, probe Runs 45748861050, 45760494080).
            q = f"after:{item.search_window.start.isoformat()} before:{(item.search_window.end + timedelta(days=1)).isoformat()} {q}"
        query = urlencode(
            (
                ("q", q),
                ("hl", encoding.hl),
                ("gl", encoding.gl),
                ("ceid", encoding.ceid),
            )
        )
        return f"{GOOGLE_NEWS_RSS_ENDPOINT}?{query}"

    def execute(self, request: SearchPlanItem) -> SearchAttemptResult:
        if not isinstance(request, SearchPlanItem):
            raise TypeError("GoogleNewsRssProvider requires a SearchPlanItem")
        url = self.request_url(request)
        observation: dict[str, str | None] | None = None
        try:
            response = self._transport(url, self._timeout_seconds)
            body, status, final_url, headers = _response_parts(response, url)
            observation = _response_observation(final_url, headers)
            if status != 200:
                return _failure(
                    request,
                    _failure_class_for_status(status),
                    diagnostic_sink=self._diagnostic_sink,
                    reason_code=_diagnostic_reason_for_status(status),
                    http_status=status,
                    observation=observation,
                )
            if final_url != url or any(
                str(key).casefold() == "location" for key in headers
            ):
                return _failure(
                    request,
                    SearchTechnicalFailureClass.INVALID_RESPONSE,
                    diagnostic_sink=self._diagnostic_sink,
                    reason_code=GoogleNewsRssDiagnosticReason.REDIRECT_OR_FINAL_URL_MISMATCH,
                    http_status=status,
                    observation=observation,
                )
            results = _parse_rss(body)
            if request.search_window is not None:
                results = tuple(result for result in results if published_within(result.published_at, request.search_window))
            if not results:
                return SearchAttemptResult(request.plan_item_id, SearchTerminalStatus.SUCCESS_ZERO_RESULTS)
            return SearchAttemptResult(
                request.plan_item_id,
                SearchTerminalStatus.SUCCESS_WITH_RESULTS,
                results,
            )
        except HTTPError as exc:
            return _failure(
                request,
                _failure_class_for_status(exc.code),
                diagnostic_sink=self._diagnostic_sink,
                reason_code=_diagnostic_reason_for_status(exc.code),
                http_status=exc.code,
                observation=_response_observation(getattr(exc, "url", None), getattr(exc, "headers", None)),
            )
        except TimeoutError:
            return _failure(
                request,
                SearchTechnicalFailureClass.TIMEOUT,
                diagnostic_sink=self._diagnostic_sink,
                reason_code=GoogleNewsRssDiagnosticReason.TIMEOUT,
            )
        except URLError as exc:
            reason = getattr(exc, "reason", None)
            if isinstance(reason, TimeoutError):
                failure_class = SearchTechnicalFailureClass.TIMEOUT
                diagnostic_reason = GoogleNewsRssDiagnosticReason.TIMEOUT
            else:
                failure_class = SearchTechnicalFailureClass.NETWORK
                diagnostic_reason = GoogleNewsRssDiagnosticReason.NETWORK
            return _failure(
                request,
                failure_class,
                diagnostic_sink=self._diagnostic_sink,
                reason_code=diagnostic_reason,
            )
        except _TransportResponseValidationError:
            return _failure(
                request,
                SearchTechnicalFailureClass.INVALID_RESPONSE,
                diagnostic_sink=self._diagnostic_sink,
                reason_code=GoogleNewsRssDiagnosticReason.RSS_PARSE_OR_SCHEMA_FAILURE,
            )
        except (ElementTree.ParseError, ValueError, TypeError, UnicodeError):
            return _failure(
                request,
                SearchTechnicalFailureClass.INVALID_RESPONSE,
                diagnostic_sink=self._diagnostic_sink,
                reason_code=GoogleNewsRssDiagnosticReason.RSS_PARSE_OR_SCHEMA_FAILURE,
                observation=observation,
            )
        except OSError:
            return _failure(
                request,
                SearchTechnicalFailureClass.NETWORK,
                diagnostic_sink=self._diagnostic_sink,
                reason_code=GoogleNewsRssDiagnosticReason.NETWORK,
            )
        except Exception:
            return _failure(
                request,
                SearchTechnicalFailureClass.UNKNOWN,
                diagnostic_sink=self._diagnostic_sink,
                reason_code=GoogleNewsRssDiagnosticReason.UNKNOWN,
            )


__all__ = [
    "GOOGLE_NEWS_RSS_ENDPOINT",
    "GoogleNewsRssProvider",
    "GoogleNewsRssDiagnostic",
    "GoogleNewsRssDiagnosticReason",
    "GoogleNewsRssDiagnosticSink",
    "RssTransportResponse",
]
