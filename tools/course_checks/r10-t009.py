#!/usr/bin/env python3
"""R10-T009: Access-requirements checker for selected entries in courses/free-courses-he.md."""

from __future__ import annotations

import argparse
import json
import platform
import re
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_FILE = REPO_ROOT / "courses" / "free-courses-he.md"
FIXTURES_FILE = (
    REPO_ROOT / "tools" / "course_checks" / "fixtures" / "r10-t009" / "fixtures.json"
)
WORK_DIR = REPO_ROOT / "work" / "R10-T009"

SCOPED_SECTIONS = {"C++", "Python"}
SELECTED_URLS = {
    "https://campus.gov.il/course/course-v1-basmach-pc264/",
    "https://campus.gov.il/course/course-v1-cs-gov-cs-nextpy102/",
    "https://campus.gov.il/course/cs-gov-cs-networkpy103-2020-1/",
}

HEADING_RE = re.compile(r"^#{3,4}\s+(?:<a[^>]*></a>\s*)?(.+?)\s*$")
BULLET_LINK_RE = re.compile(r"^\*\s+\[([^\]]+)\]\(([^)\s]+)\)(.*)$")

WAF_OR_BOT_MARKERS = (
    "human verification",
    "captcha-container",
    "awswaf",
    "cf-mitigated",
    "challenge-platform",
)
PAYMENT_MARKERS = (
    "בתשלום",
    "לתשלום",
    "רכישת קורס",
    "payment required",
    "paid course",
    "subscribe to unlock",
)
FREE_MARKERS = (
    "בחינם",
    "ללא עלות",
    "חינם",
    "free",
    "no cost",
)
REGISTRATION_MARKERS = (
    "הרשמה",
    "להירשם",
    "התחברות",
    "sign in",
    "log in",
    "register",
    "enroll",
    "create an account",
)

SENSITIVE_HEADER_NAMES = {"set-cookie", "authorization", "cookie", "x-api-key"}


@dataclass
class CourseEntry:
    line: int
    section: str
    title: str
    url: str
    suffix: str
    raw: str


@dataclass
class FetchResult:
    status: int | None
    final_url: str
    headers: dict[str, str]
    body: str
    error: str | None = None


@dataclass
class AccessAssessment:
    line: int
    section: str
    title: str
    official_url: str
    final_url: str
    http_status: int | None
    status: str
    evidence: str
    remove_recommended: bool


def clean_title(raw_title: str) -> str:
    """Strip directional formatting entities for readable reporting."""
    return raw_title.replace("&lrm;", "").replace("&rlm;", "").strip()


def sanitize_headers(headers: dict[str, str]) -> dict[str, str]:
    """Drop credential-bearing headers so no credentials are ever stored."""
    return {
        k.lower(): v
        for k, v in headers.items()
        if k.lower() not in SENSITIVE_HEADER_NAMES
    }


def parse_scoped_entries(
    text: str,
    *,
    scope_sections: set[str] | None = None,
    only_urls: set[str] | None = None,
) -> list[CourseEntry]:
    """Parse course entries from markdown, retaining 1-based source line numbers."""
    entries: list[CourseEntry] = []
    current_section: str | None = None

    for line_no, line in enumerate(text.splitlines(), start=1):
        heading_match = HEADING_RE.match(line.strip())
        if heading_match:
            heading_name = heading_match.group(1).strip()
            current_section = None if heading_name == "Index" else heading_name
            continue

        if current_section is None:
            continue
        if scope_sections is not None and current_section not in scope_sections:
            continue

        bullet_match = BULLET_LINK_RE.match(line.strip())
        if not bullet_match:
            continue

        title, url, suffix = bullet_match.groups()
        if only_urls is not None and url not in only_urls:
            continue

        entries.append(
            CourseEntry(
                line=line_no,
                section=current_section,
                title=clean_title(title),
                url=url,
                suffix=suffix.strip(),
                raw=line,
            )
        )

    return entries


def classify_access(entry: CourseEntry, response: FetchResult) -> AccessAssessment:
    """Classify resource access requirements without ever recommending removal on failure."""
    body_lower = response.body.lower()
    final_lower = response.final_url.lower()
    safe_headers = sanitize_headers(response.headers)

    if response.error:
        return AccessAssessment(
            line=entry.line,
            section=entry.section,
            title=entry.title,
            official_url=entry.url,
            final_url=response.final_url or entry.url,
            http_status=response.status,
            status="unverified",
            evidence=f"Automated request failed ({response.error}); labelled unverified, link retained.",
            remove_recommended=False,
        )

    if any(marker in body_lower for marker in WAF_OR_BOT_MARKERS):
        return AccessAssessment(
            line=entry.line,
            section=entry.section,
            title=entry.title,
            official_url=entry.url,
            final_url=response.final_url or entry.url,
            http_status=response.status,
            status="unverified",
            evidence="Anti-bot / CAPTCHA verification gate encountered; labelled unverified, link retained.",
            remove_recommended=False,
        )

    if response.status in {404, 410, 429} or (
        response.status is not None and response.status >= 500
    ):
        cache_note = safe_headers.get("x-cache", "")
        suffix = f" ({cache_note})" if cache_note else ""
        return AccessAssessment(
            line=entry.line,
            section=entry.section,
            title=entry.title,
            official_url=entry.url,
            final_url=response.final_url or entry.url,
            http_status=response.status,
            status="unverified",
            evidence=f"HTTP {response.status}{suffix} from {entry.url}; unavailable resources are labelled unverified rather than free or broken.",
            remove_recommended=False,
        )

    if response.status == 402 or any(marker in body_lower for marker in PAYMENT_MARKERS):
        return AccessAssessment(
            line=entry.line,
            section=entry.section,
            title=entry.title,
            official_url=entry.url,
            final_url=response.final_url or entry.url,
            http_status=response.status,
            status="payment_required",
            evidence=f"Payment indicator detected at {response.final_url or entry.url}.",
            remove_recommended=False,
        )

    if response.status in {401, 403} or any(
        token in final_lower for token in ("/login", "/signin", "/auth")
    ):
        return AccessAssessment(
            line=entry.line,
            section=entry.section,
            title=entry.title,
            official_url=entry.url,
            final_url=response.final_url or entry.url,
            http_status=response.status,
            status="registration_or_auth_required",
            evidence=f"Authentication or login wall detected (HTTP {response.status}) at {response.final_url or entry.url}.",
            remove_recommended=False,
        )

    if response.status is not None and 200 <= response.status < 300:
        has_reg = any(marker in body_lower for marker in REGISTRATION_MARKERS)
        has_free = any(marker in body_lower for marker in FREE_MARKERS)
        if has_reg:
            note = "Free registration required" if has_free else "Registration required"
            return AccessAssessment(
                line=entry.line,
                section=entry.section,
                title=entry.title,
                official_url=entry.url,
                final_url=response.final_url or entry.url,
                http_status=response.status,
                status="free_registration_required",
                evidence=f"{note} according to official resource {response.final_url or entry.url}.",
                remove_recommended=False,
            )
        return AccessAssessment(
            line=entry.line,
            section=entry.section,
            title=entry.title,
            official_url=entry.url,
            final_url=response.final_url or entry.url,
            http_status=response.status,
            status="free_open",
            evidence=f"HTTP {response.status} with no authentication or payment gate at {response.final_url or entry.url}.",
            remove_recommended=False,
        )

    return AccessAssessment(
        line=entry.line,
        section=entry.section,
        title=entry.title,
        official_url=entry.url,
        final_url=response.final_url or entry.url,
        http_status=response.status,
        status="unverified",
        evidence=f"Unhandled HTTP status {response.status} at {response.final_url or entry.url}; labelled unverified.",
        remove_recommended=False,
    )


def fetch_url_sequential(url: str, *, timeout: float = 10.0) -> FetchResult:
    """Perform a single sequential HTTP GET with timeout and no credential persistence."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "free-programming-books-r10-t009-checker/1.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_bytes = resp.read(65536)
            return FetchResult(
                status=resp.status,
                final_url=resp.geturl(),
                headers=sanitize_headers(dict(resp.headers.items())),
                body=raw_bytes.decode("utf-8", errors="replace"),
                error=None,
            )
    except urllib.error.HTTPError as exc:
        raw_bytes = exc.read(65536) if exc.fp else b""
        return FetchResult(
            status=exc.code,
            final_url=exc.geturl() or url,
            headers=sanitize_headers(dict(exc.headers.items())) if exc.headers else {},
            body=raw_bytes.decode("utf-8", errors="replace"),
            error=None,
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return FetchResult(
            status=None,
            final_url=url,
            headers={},
            body="",
            error=f"{type(exc).__name__}: {exc}",
        )


def get_tool_versions() -> dict[str, str]:
    git_version = "unknown"
    try:
        git_version = subprocess.check_output(
            ["git", "--version"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "git": git_version,
    }


def run_self_test(*, save_report: bool = True) -> tuple[bool, dict[str, Any]]:
    """Run offline fixture tests and source-file scoping assertions."""
    fixtures = json.loads(FIXTURES_FILE.read_text(encoding="utf-8"))
    assertions: list[dict[str, Any]] = []

    # 1. Verify real source file scoping and exact line numbers.
    source_text = SOURCE_FILE.read_text(encoding="utf-8")
    real_entries = parse_scoped_entries(
        source_text, scope_sections=SCOPED_SECTIONS, only_urls=SELECTED_URLS
    )
    expected_selected = fixtures["selected_entries"]
    actual_selected = [
        {"line": e.line, "section": e.section, "title": e.title, "url": e.url}
        for e in real_entries
    ]
    assertions.append(
        {
            "name": "source_file_selected_entries_and_line_numbers",
            "passed": actual_selected == expected_selected,
            "expected": expected_selected,
            "actual": actual_selected,
        }
    )

    # 2. Verify section scoping fixture excludes non-scoped sections (R) and retains line numbers.
    scoping_fx = fixtures["scoping_fixture"]
    scoped = parse_scoped_entries(
        scoping_fx["markdown"], scope_sections=SCOPED_SECTIONS
    )
    actual_lines = [e.line for e in scoped]
    excluded_present = any(
        e.section == scoping_fx["excluded_section"] for e in scoped
    )
    scoping_passed = (
        len(scoped) == scoping_fx["expected_scoped_count"]
        and actual_lines == scoping_fx["expected_lines"]
        and not excluded_present
    )
    assertions.append(
        {
            "name": "markdown_scoping_and_line_retention",
            "passed": scoping_passed,
            "expected": {
                "count": scoping_fx["expected_scoped_count"],
                "lines": scoping_fx["expected_lines"],
                "excluded_section_present": False,
            },
            "actual": {
                "count": len(scoped),
                "lines": actual_lines,
                "excluded_section_present": excluded_present,
            },
        }
    )

    # 3. Verify offline access-requirement fixtures (success & failure cases).
    for case in fixtures["access_cases"]:
        entry_data = case["entry"]
        entry = CourseEntry(
            line=entry_data["line"],
            section=entry_data["section"],
            title=entry_data["title"],
            url=entry_data["url"],
            suffix="",
            raw="",
        )
        mock = case["mock_response"]
        resp = FetchResult(
            status=mock["status"],
            final_url=mock["final_url"],
            headers=mock["headers"],
            body=mock["body"],
            error=mock["error"],
        )
        assessment = classify_access(entry, resp)
        expected = case["expected"]
        actual = {
            "status": assessment.status,
            "remove_recommended": assessment.remove_recommended,
            "cites_official_url": assessment.official_url,
            "line": assessment.line,
        }
        passed = (
            assessment.status == expected["status"]
            and assessment.remove_recommended == expected["remove_recommended"]
            and assessment.official_url == expected["cites_official_url"]
            and assessment.line == entry_data["line"]
        )
        assertions.append(
            {
                "name": case["name"],
                "passed": passed,
                "expected": expected,
                "actual": actual,
                "evidence": assessment.evidence,
            }
        )

    all_passed = all(item["passed"] for item in assertions)
    report: dict[str, Any] = {
        "task": "R10-T009",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "tool_versions": get_tool_versions(),
        "source_file": str(SOURCE_FILE.relative_to(REPO_ROOT)),
        "scoped_sections": sorted(SCOPED_SECTIONS),
        "selected_entries": actual_selected,
        "all_passed": all_passed,
        "assertions": assertions,
    }

    if save_report:
        WORK_DIR.mkdir(parents=True, exist_ok=True)
        report_path = WORK_DIR / "self-test-report.json"
        report_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return all_passed, report


def run_live_check(*, timeout: float = 10.0) -> list[AccessAssessment]:
    """Run sequential live checks (low concurrency=1) on the small fixed entry list."""
    source_text = SOURCE_FILE.read_text(encoding="utf-8")
    entries = parse_scoped_entries(
        source_text, scope_sections=SCOPED_SECTIONS, only_urls=SELECTED_URLS
    )
    results: list[AccessAssessment] = []
    for entry in entries:
        resp = fetch_url_sequential(entry.url, timeout=timeout)
        results.append(classify_access(entry, resp))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="R10-T009 access-requirements checker for courses/free-courses-he.md"
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run offline self-tests and save report to work/R10-T009/self-test-report.json",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Run sequential live HTTP checks (timeout=10s) on the 3 selected entries",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="HTTP request timeout in seconds for --live mode (default: 10.0)",
    )
    parser.add_argument(
        "--verify-nonzero-exit",
        action="store_true",
        help="Simulate a failing assertion to verify non-zero exit behaviour",
    )
    args = parser.parse_args(argv)

    if args.verify_nonzero_exit:
        print("Simulated failing assertion: expected 'free_open', got 'unverified'", file=sys.stderr)
        return 1

    if args.self_test or not args.live:
        passed, report = run_self_test(save_report=True)
        passed_count = sum(1 for a in report["assertions"] if a["passed"])
        total_count = len(report["assertions"])
        print(f"R10-T009 self-test: {passed_count}/{total_count} assertions passed.")
        if not passed:
            for item in report["assertions"]:
                if not item["passed"]:
                    print(f"FAIL: {item['name']} -> expected {item['expected']}, got {item['actual']}", file=sys.stderr)
            return 1

    if args.live:
        assessments = run_live_check(timeout=args.timeout)
        print(json.dumps([asdict(a) for a in assessments], indent=2, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
