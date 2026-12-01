"""Observation only: the health check script prints each failed probe's safe response shape."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import google_news_health_check as script  # noqa: E402
from src.weekly_report.google_news_rss_provider import GoogleNewsRssProvider, RssTransportResponse  # noqa: E402
from src.weekly_report.production_runner import GoogleNewsHealthCheck  # noqa: E402
from src.weekly_report.region_registry import RegionRegistry  # noqa: E402


def test_each_failed_probe_line_carries_the_safe_response_shape(capsys):
    def transport(url, timeout):
        return RssTransportResponse(
            b"<html>sorry</html>", status_code=503, headers={"Content-Type": "text/html; charset=utf-8"}
        )

    script._OBSERVED.clear()
    provider = GoogleNewsRssProvider(transport, diagnostic_sink=script._record)
    result = GoogleNewsHealthCheck(RegionRegistry.from_file(), provider).run()
    script._print_attempt(1, result)
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if line.startswith("ordinal=")]
    assert len(lines) == 6
    for line in lines:
        assert "failure_class=INVALID_RESPONSE" in line
        assert "response=status=503;host=news.google.com;path=/rss/search;" in line
        assert "sorry=NO;content_type=text/html" in line
    assert "aggregate_status=FAIL" in out
    assert "sorry</html>" not in out
    assert "?" not in "".join(lines)
    assert script._OBSERVED == {}


def test_a_passing_probe_prints_no_response_shape(capsys):
    body = b"<rss><channel><item><title>t</title><link>https://example.test/a</link></item></channel></rss>"
    script._OBSERVED.clear()
    provider = GoogleNewsRssProvider(lambda url, timeout: RssTransportResponse(body), diagnostic_sink=script._record)
    result = GoogleNewsHealthCheck(RegionRegistry.from_file(), provider).run()
    script._print_attempt(1, result)
    out = capsys.readouterr().out
    assert "response=" not in out
    assert "aggregate_status=PASS" in out
