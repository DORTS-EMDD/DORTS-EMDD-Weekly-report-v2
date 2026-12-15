"""RC-93 live probe: one Safe Browsing Lookup with Google's official test URLs.

Uses the production ``LinkSafetyService`` (the same request, key handling and
parsing as the weekly run) on two URLs: Google's Safe Browsing malware test page,
which must be flagged, and https://www.google.com, which must not. Runs no
report, sends no email and prints no key. Exit 0 only when both are as expected.
"""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from weekly_report.link_safety import LinkSafetyService  # noqa: E402

MALWARE_TEST_URL = "http://testsafebrowsing.appspot.com/s/malware.html"
CLEAN_URL = "https://www.google.com"
EXPECTED = {MALWARE_TEST_URL: True, CLEAN_URL: False}


def run(service: LinkSafetyService) -> int:
    result = service.check(tuple(EXPECTED))
    print(result.summary())
    print(f"queried_at={result.queried_at}")
    if not result.checked:
        print("probe=FAIL reason=the lookup did not complete")
        return 1
    passed = True
    for url, expected in EXPECTED.items():
        hit = result.is_flagged(url)
        types = ",".join(result.flagged.get(url, ())) or "NONE"
        ok = hit is expected
        passed = passed and ok
        print(f"url={url} hit={'YES' if hit else 'NO'} threat_types={types} expected={'YES' if expected else 'NO'} "
              f"{'OK' if ok else 'UNEXPECTED'}")
    print(f"probe={'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


def main() -> int:
    service = LinkSafetyService.from_environment()
    print(f"key_configured={'YES' if service.configured else 'NO'}")
    return run(service)


if __name__ == "__main__":
    raise SystemExit(main())
