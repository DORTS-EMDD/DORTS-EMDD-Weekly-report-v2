"""Observation only: the safe shape of a failed Google News response.

Status, host and path (never a query string), whether it is Google's /sorry
page, and the media type are recorded; a body is never read into a record, and
none of it changes a Search result.
"""

from __future__ import annotations

from io import BytesIO
from unittest import TestCase
from urllib.error import HTTPError

from src.weekly_report.contracts import (
    DiscoveryIntent,
    GoogleNewsRssEncoding,
    RegionMode,
    SearchPlanItem,
    SearchTechnicalFailureClass,
    SearchTerminalStatus,
)
from src.weekly_report.google_news_rss_provider import (
    GoogleNewsRssDiagnostic,
    GoogleNewsRssProvider,
    RssTransportResponse,
)


def _item() -> SearchPlanItem:
    return SearchPlanItem(
        "item-1", "market", RegionMode.SELECTED, DiscoveryIntent.TECHNOLOGY, "zh", "family",
        "google_news_rss", "exact rail query", GoogleNewsRssEncoding("zh-TW", "TW", "TW:zh-Hant"), "zh-TW",
    )


def _run(transport):
    diagnostics: list[GoogleNewsRssDiagnostic] = []
    result = GoogleNewsRssProvider(transport, diagnostic_sink=diagnostics.append).execute(_item())
    return result, diagnostics


class ResponseObservationTests(TestCase):
    def test_a_503_html_response_records_host_path_and_media_type_only(self) -> None:
        response = RssTransportResponse(
            b"<html>unusual traffic from your network</html>",
            status_code=503,
            headers={"Content-Type": "text/html; charset=UTF-8"},
        )
        result, diagnostics = _run(lambda url, timeout: response)
        self.assertEqual(result.technical_failure_class, SearchTechnicalFailureClass.INVALID_RESPONSE)
        diagnostic = diagnostics[0]
        self.assertEqual(diagnostic.response_host, "news.google.com")
        self.assertEqual(diagnostic.response_path, "/rss/search")
        self.assertEqual(diagnostic.content_type, "text/html")
        self.assertFalse(diagnostic.sorry_redirect)
        shape = diagnostic.response_shape
        self.assertIn("status=503", shape)
        self.assertIn("sorry=NO", shape)
        self.assertNotIn("exact rail query", shape)
        self.assertNotIn("unusual traffic", shape)
        self.assertNotIn("?", shape)

    def test_a_redirect_to_the_google_sorry_page_is_recognised_without_its_query(self) -> None:
        location = "https://www.google.com/sorry/index?continue=https://news.google.com/rss/search%3Fq%3Dsecret&q=EgSecretToken"
        error = HTTPError(
            "https://news.google.com/rss/search?q=secret", 302, "Found",
            {"Location": location, "Content-Type": "text/html"}, BytesIO(b"<html>moved</html>"),
        )

        def transport(url, timeout):
            raise error

        result, diagnostics = _run(transport)
        self.assertEqual(result.status, SearchTerminalStatus.TECHNICAL_FAILURE)
        diagnostic = diagnostics[0]
        self.assertEqual(diagnostic.http_status, 302)
        self.assertEqual(diagnostic.location_host, "www.google.com")
        self.assertEqual(diagnostic.location_path, "/sorry/index")
        self.assertTrue(diagnostic.sorry_redirect)
        shape = diagnostic.response_shape
        self.assertIn("sorry=YES", shape)
        self.assertNotIn("secret", shape.casefold())
        self.assertNotIn("EgSecretToken", shape)
        self.assertNotIn("?", shape)

    def test_a_sorry_page_served_directly_is_recognised(self) -> None:
        response = RssTransportResponse(
            b"", status_code=429, final_url="https://www.google.com/sorry/index?continue=x",
            headers={"content-type": "text/html"},
        )
        _, diagnostics = _run(lambda url, timeout: response)
        self.assertTrue(diagnostics[0].sorry_redirect)
        self.assertEqual(diagnostics[0].response_host, "www.google.com")

    def test_an_unparsable_200_page_records_its_media_type(self) -> None:
        response = RssTransportResponse(b"<html>consent</html>", headers={"Content-Type": "text/html"})
        result, diagnostics = _run(lambda url, timeout: response)
        self.assertEqual(result.technical_failure_class, SearchTechnicalFailureClass.INVALID_RESPONSE)
        self.assertEqual(diagnostics[0].content_type, "text/html")

    def test_failures_without_a_response_record_no_response_facts(self) -> None:
        def transport(url, timeout):
            raise TimeoutError("secret")

        _, diagnostics = _run(transport)
        shape = diagnostics[0].response_shape
        self.assertEqual(
            shape,
            "status=NONE;host=-;path=-;location_host=-;location_path=-;sorry=NO;content_type=-",
        )

    def test_unsafe_values_are_dropped_not_printed(self) -> None:
        diagnostic = GoogleNewsRssDiagnostic(
            "item-1", "HTTP_OTHER_NON_200", 503,
            response_host="bad host\nx", response_path="/a b?q=secret c", content_type="text/html\r\nX: y",
            location_host="ok.example", location_path="/one/two/three/four",
        )
        self.assertIsNone(diagnostic.response_host)
        self.assertIsNone(diagnostic.response_path)
        self.assertIsNone(diagnostic.content_type)
        self.assertEqual(diagnostic.location_host, "ok.example")
        self.assertIsNone(diagnostic.location_path)

    def test_observation_never_changes_the_result(self) -> None:
        def failing_sink(_diagnostic):
            raise RuntimeError("observer must stay passive")

        responses = (
            RssTransportResponse(b"", status_code=503, headers={"Content-Type": "text/html"}),
            RssTransportResponse(b"", status_code=429, final_url="https://www.google.com/sorry/index?x=1"),
            RssTransportResponse(b"<html/>", headers={"Content-Type": "text/html"}),
        )
        for response in responses:
            with self.subTest(status=response.status_code):
                observed = GoogleNewsRssProvider(lambda url, timeout, r=response: r, diagnostic_sink=failing_sink)
                silent = GoogleNewsRssProvider(lambda url, timeout, r=response: r)
                a, b = observed.execute(_item()), silent.execute(_item())
                self.assertEqual((a.status, a.technical_failure_class), (b.status, b.technical_failure_class))
