#!/usr/bin/env python3
"""R10-T007: Failure classification checker for books/free-programming-books-te.md."""

from __future__ import annotations

import argparse
import json
import platform
import re
import socket
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_FILE = REPO_ROOT / "books" / "free-programming-books-te.md"
FIXTURES_FILE = (
    REPO_ROOT / "tools" / "course_checks" / "fixtures" / "r10-t007" / "fixtures.json"
)
WORK_DIR = REPO_ROOT / "work" / "R10-T007"

SELECTED_TITLES = {
    "Books - Telugu",
    "Introduction to C | Telugu",
    "Core Java in Telugu | Java Programming",
}

LINK_RE = re.compile(r"^\*\s+\[([^\]]+)\]\((https?://[^)\s]+)\)")


@dataclass
class Entry:
    line: int
    title: str
    url: str


@dataclass
class ClassificationResult:
    id: str
    line: int
    url: str
    label: str
    recommend_removal: bool
    detail: str


def normalize_title(raw_title: str) -> str:
    return raw_title.replace(r"\|", "|").strip()


def parse_selected_entries(path: Path) -> list[Entry]:
    """Parse selected entries from books/free-programming-books-te.md, retaining line numbers."""
    entries: list[Entry] = []
    for idx, line_text in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        match = LINK_RE.match(line_text.strip())
        if not match:
            continue
        title = normalize_title(match.group(1))
        url = match.group(2).strip()
        if title in SELECTED_TITLES:
            entries.append(Entry(line=idx, title=title, url=url))
    return entries


def classify_probe(
    *,
    head_status: int | None,
    get_status: int | None,
    error: str | None,
    manually_confirmed_missing: bool = False,
) -> tuple[str, bool, str]:
    """Classify a link probe result into a distinct failure/success label."""
    if error == "timeout":
        return "timeout", False, "Request timed out; do not remove on single timeout"
    if error == "dns_failure":
        return "dns_failure", False, "DNS resolution failed; verify manually"
    if error is not None:
        return "network_error", False, f"Network error: {error}"

    if head_status in (405, 501):
        if get_status is not None and 200 <= get_status < 400:
            return (
                "success_get_fallback",
                False,
                f"HEAD returned {head_status}; GET fallback succeeded with {get_status}",
            )
        if get_status in (404, 410):
            return (
                "missing_resource",
                manually_confirmed_missing,
                f"HEAD {head_status}, GET fallback returned {get_status}",
            )

    if head_status is not None and 200 <= head_status < 400:
        return "success", False, f"HEAD succeeded with {head_status}"
    if head_status == 429:
        return "rate_limited", False, "HTTP 429 rate limited; not a dead link"
    if head_status == 403:
        return "forbidden", False, "HTTP 403 forbidden; may block automated requests"
    if head_status in (404, 410):
        return (
            "missing_resource",
            manually_confirmed_missing,
            f"HTTP {head_status}; recommend removal only if manually confirmed",
        )

    return "unknown_status", False, f"Unhandled status HEAD={head_status} GET={get_status}"


def probe_live_url(url: str, timeout: float = 10.0) -> tuple[int | None, int | None, str | None]:
    """Perform a single-threaded live check with timeout and GET fallback for HEAD 405/501."""
    headers = {"User-Agent": "Mozilla/5.0 (R10-T007-CourseCheck/1.0)"}

    def _request(method: str) -> int:
        req = urllib.request.Request(url, method=method, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status)

    try:
        head_status = _request("HEAD")
        return head_status, None, None
    except urllib.error.HTTPError as exc:
        if exc.code in (405, 501):
            try:
                get_status = _request("GET")
                return exc.code, get_status, None
            except urllib.error.HTTPError as get_exc:
                return exc.code, get_exc.code, None
            except (TimeoutError, socket.timeout):
                return exc.code, None, "timeout"
            except urllib.error.URLError as get_url_exc:
                if isinstance(get_url_exc.reason, socket.gaierror):
                    return exc.code, None, "dns_failure"
                return exc.code, None, str(get_url_exc.reason)
        return exc.code, None, None
    except (TimeoutError, socket.timeout):
        return None, None, "timeout"
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, socket.gaierror):
            return None, None, "dns_failure"
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            return None, None, "timeout"
        return None, None, str(exc.reason)


def run_self_test() -> int:
    """Run offline fixture assertions and source parsing checks; exit non-zero on failure."""
    entries = parse_selected_entries(SOURCE_FILE)
    failures: list[str] = []

    if len(entries) != 3:
        failures.append(f"Expected 3 selected entries in {SOURCE_FILE}, found {len(entries)}")

    fixture_data = json.loads(FIXTURES_FILE.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []

    for case in fixture_data["cases"]:
        label, recommend_removal, detail = classify_probe(
            head_status=case["head_status"],
            get_status=case["get_status"],
            error=case["error"],
            manually_confirmed_missing=case["manually_confirmed_missing"],
        )
        passed = (
            label == case["expected_label"]
            and recommend_removal == case["expected_recommend_removal"]
        )
        if not passed:
            failures.append(
                f"Case {case['id']}: expected ({case['expected_label']}, "
                f"{case['expected_recommend_removal']}), got ({label}, {recommend_removal})"
            )
        results.append(
            {
                "id": case["id"],
                "line": case["line"],
                "url": case["url"],
                "expected_label": case["expected_label"],
                "actual_label": label,
                "expected_recommend_removal": case["expected_recommend_removal"],
                "actual_recommend_removal": recommend_removal,
                "passed": passed,
                "detail": detail,
            }
        )

    # Verify distinct labels for 200, 404, 429, HEAD-405/GET-200, and timeout
    key_ids = {"http-200", "http-404-unconfirmed", "http-429", "head-405-get-200", "timeout"}
    key_labels = {r["actual_label"] for r in results if r["id"] in key_ids}
    if len(key_labels) != 5:
        failures.append(f"Expected 5 distinct labels for key cases, got {sorted(key_labels)}")

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "task": "R10-T007",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "tool_versions": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "source_file": str(SOURCE_FILE.relative_to(REPO_ROOT)),
        "parsed_entries": [asdict(e) for e in entries],
        "fixture_results": results,
        "failures": failures,
        "status": "PASS" if not failures else "FAIL",
    }
    (WORK_DIR / "self-test-report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )

    print(f"R10-T007 self-test: {report['status']} ({len(results)} fixture cases, {len(entries)} parsed entries)")
    if failures:
        for err in failures:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1
    return 0


def run_live_check() -> int:
    """Run bounded, sequential live checks on the 3 selected entries."""
    entries = parse_selected_entries(SOURCE_FILE)
    results: list[dict[str, Any]] = []
    for entry in entries:
        head_status, get_status, error = probe_live_url(entry.url, timeout=10.0)
        label, recommend_removal, detail = classify_probe(
            head_status=head_status,
            get_status=get_status,
            error=error,
            manually_confirmed_missing=False,
        )
        results.append(
            asdict(
                ClassificationResult(
                    id=entry.title,
                    line=entry.line,
                    url=entry.url,
                    label=label,
                    recommend_removal=recommend_removal,
                    detail=detail,
                )
            )
        )
    print(json.dumps(results, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="R10-T007 failure classification checker")
    parser.add_argument("--self-test", action="store_true", help="Run offline self-test suite")
    parser.add_argument("--live", action="store_true", help="Run bounded live check on selected entries")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if args.live:
        return run_live_check()
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
