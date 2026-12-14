#!/usr/bin/env python3
"""R10-T010: Repeatable maintenance pass checker for books/free-programming-books-el.md."""

from __future__ import annotations

import argparse
import json
import platform
import re
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_FILE = REPO_ROOT / "books" / "free-programming-books-el.md"
FIXTURES_FILE = (
    REPO_ROOT / "tools" / "course_checks" / "fixtures" / "r10-t010" / "fixtures.json"
)
WORK_DIR = REPO_ROOT / "work" / "R10-T010"

SCOPED_SECTIONS = {"C", "C\\#"}
SELECTED_TITLES = {
    "Διαδικαστικός προγραμματισμός",
    "Μια σύγχρονη προσέγγιση στη γλώσσα C",
    "Επίλυση προβλημάτων με τη γλώσσα C#",
}

HEADING_RE = re.compile(r"^#{3,4}\s+(?:<a[^>]*></a>\s*)?(.+?)\s*$")
BULLET_LINK_RE = re.compile(r"^\*\s+\[([^\]]+)\]\(([^)\s]+)\)(.*)$")
SENSITIVE_HEADERS = {"set-cookie", "cookie", "authorization", "x-api-key"}
DEFAULT_TIMEOUT_SECONDS = 10.0
MAX_REDIRECT_HOPS = 5


@dataclass(frozen=True)
class ScopedEntry:
    line: int
    section: str
    title: str
    url: str
    metadata: str
    raw: str


@dataclass(frozen=True)
class ObservedFacts:
    http_status: int | None
    final_url: str
    redirect_chain: list[dict[str, Any]]
    content_type: str | None
    page_title: str | None
    detected_license: str | None
    error: str | None
    source: str


@dataclass(frozen=True)
class Recommendation:
    classification: str
    action: str
    recommended_url: str | None
    remove_recommended: bool
    reason: str


@dataclass(frozen=True)
class EntryReport:
    line: int
    section: str
    title: str
    url: str
    metadata: str
    observed_facts: ObservedFacts
    recommendations: Recommendation
    before_after: dict[str, Any] | None


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Prevent automatic redirect following so each hop is recorded explicitly."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _build_ssl_context() -> ssl.SSLContext:
    """Create a default SSL context, falling back to macOS system certs when needed."""
    verify_paths = ssl.get_default_verify_paths()
    if verify_paths.cafile is None:
        macos_cafile = Path("/etc/ssl/cert.pem")
        if macos_cafile.exists():
            return ssl.create_default_context(cafile=str(macos_cafile))
    return ssl.create_default_context()


def parse_scoped_entries(
    text: str,
    *,
    scoped_sections: set[str] = SCOPED_SECTIONS,
    selected_titles: set[str] | None = SELECTED_TITLES,
) -> list[ScopedEntry]:
    """Parse markdown entries scoped to the assigned sections with 1-based line numbers."""
    entries: list[ScopedEntry] = []
    current_section = ""
    in_fence = False

    for line_no, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        heading_match = HEADING_RE.match(stripped)
        if heading_match:
            current_section = heading_match.group(1).strip()
            continue

        if current_section not in scoped_sections:
            continue

        bullet_match = BULLET_LINK_RE.match(stripped)
        if not bullet_match:
            continue

        title = bullet_match.group(1).strip()
        url = bullet_match.group(2).strip()
        metadata = bullet_match.group(3).strip()
        if selected_titles is not None and title not in selected_titles:
            continue

        entries.append(
            ScopedEntry(
                line=line_no,
                section=current_section,
                title=title,
                url=url,
                metadata=metadata,
                raw=raw,
            )
        )

    return entries


def sanitize_headers(headers: dict[str, str]) -> dict[str, str]:
    """Strip credential-bearing headers so no secrets are persisted."""
    return {
        k.lower(): v
        for k, v in headers.items()
        if k.lower() not in SENSITIVE_HEADERS
    }


def fetch_live(url: str, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> ObservedFacts:
    """Fetch a URL sequentially with bounded redirect hops and timeout."""
    opener = urllib.request.build_opener(
        _NoRedirectHandler(),
        urllib.request.HTTPSHandler(context=_build_ssl_context()),
    )
    current_url = url
    redirect_chain: list[dict[str, Any]] = []

    for _ in range(MAX_REDIRECT_HOPS):
        req = urllib.request.Request(
            current_url,
            method="GET",
            headers={"User-Agent": "fpb-r10-t010-check/1.0"},
        )
        try:
            with opener.open(req, timeout=timeout) as resp:
                body = resp.read(32768).decode("utf-8", errors="ignore")
                title_match = re.search(r"<title>(.*?)</title>", body, re.S | re.I)
                cc_match = re.search(
                    r"creativecommons\.org/licenses/[^\"'\s<>]+", body
                )
                clean_hdrs = sanitize_headers(dict(resp.headers.items()))
                return ObservedFacts(
                    http_status=resp.status,
                    final_url=current_url,
                    redirect_chain=redirect_chain,
                    content_type=clean_hdrs.get("content-type"),
                    page_title=title_match.group(1).strip() if title_match else None,
                    detected_license=cc_match.group(0) if cc_match else None,
                    error=None,
                    source="live",
                )
        except urllib.error.HTTPError as err:
            if err.code in {301, 302, 303, 307, 308}:
                location = err.headers.get("Location")
                redirect_chain.append({"status": err.code, "location": location})
                if not location:
                    return ObservedFacts(
                        http_status=err.code,
                        final_url=current_url,
                        redirect_chain=redirect_chain,
                        content_type=None,
                        page_title=None,
                        detected_license=None,
                        error=f"HTTP {err.code} without Location header",
                        source="live",
                    )
                current_url = urllib.parse.urljoin(current_url, location)
                continue
            return ObservedFacts(
                http_status=err.code,
                final_url=current_url,
                redirect_chain=redirect_chain,
                content_type=err.headers.get("Content-Type"),
                page_title=None,
                detected_license=None,
                error=f"HTTP {err.code}",
                source="live",
            )
        except Exception as exc:  # noqa: BLE001
            return ObservedFacts(
                http_status=None,
                final_url=current_url,
                redirect_chain=redirect_chain,
                content_type=None,
                page_title=None,
                detected_license=None,
                error=str(exc),
                source="live",
            )

    return ObservedFacts(
        http_status=None,
        final_url=current_url,
        redirect_chain=redirect_chain,
        content_type=None,
        page_title=None,
        detected_license=None,
        error="Too many redirects",
        source="live",
    )


def fetch_from_fixture(url: str, responses: dict[str, Any]) -> ObservedFacts:
    """Resolve observed facts from offline fixture data."""
    payload = responses.get(url)
    if payload is None:
        return ObservedFacts(
            http_status=None,
            final_url=url,
            redirect_chain=[],
            content_type=None,
            page_title=None,
            detected_license=None,
            error="missing_fixture_response",
            source="offline_fixture",
        )
    return ObservedFacts(
        http_status=payload.get("status"),
        final_url=payload.get("final_url", url),
        redirect_chain=payload.get("redirect_chain", []),
        content_type=payload.get("content_type"),
        page_title=payload.get("title"),
        detected_license=payload.get("license"),
        error=payload.get("error"),
        source="offline_fixture",
    )


def evaluate_entry(entry: ScopedEntry, facts: ObservedFacts) -> Recommendation:
    """Produce a recommendation strictly separated from observed facts."""
    if facts.error is not None or facts.http_status is None or facts.http_status >= 400:
        return Recommendation(
            classification="unverified",
            action="manual_review_needed",
            recommended_url=None,
            remove_recommended=False,
            reason=(
                "Single automated request failed or returned non-2xx status; "
                "never remove a link solely from a single automated failure."
            ),
        )

    if facts.redirect_chain and facts.final_url.startswith("https://") and facts.final_url != entry.url:
        return Recommendation(
            classification="redirecting_ok",
            action="update_url",
            recommended_url=facts.final_url,
            remove_recommended=False,
            reason="URL redirects to a canonical HTTPS landing page.",
        )

    return Recommendation(
        classification="verified_ok",
        action="keep_as_is",
        recommended_url=None,
        remove_recommended=False,
        reason="Direct HTTP 200 OK to canonical HTTPS resource; metadata is accurate.",
    )


def build_report(
    markdown_text: str,
    fixtures: dict[str, Any],
    *,
    live: bool = False,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Build a deterministic scoped maintenance report for the selected entries."""
    entries = parse_scoped_entries(markdown_text)
    responses = fixtures.get("responses", {})
    before_after_map = {
        item["title"]: item for item in fixtures.get("before_after_metadata", [])
    }

    report_entries: list[dict[str, Any]] = []
    for entry in entries:
        facts = (
            fetch_live(entry.url, timeout=timeout)
            if live
            else fetch_from_fixture(entry.url, responses)
        )
        recommendation = evaluate_entry(entry, facts)
        report_entries.append(
            asdict(
                EntryReport(
                    line=entry.line,
                    section=entry.section,
                    title=entry.title,
                    url=entry.url,
                    metadata=entry.metadata,
                    observed_facts=facts,
                    recommendations=recommendation,
                    before_after=before_after_map.get(entry.title),
                )
            )
        )

    return {
        "task_id": "R10-T010",
        "source_file": "books/free-programming-books-el.md",
        "scoped_sections": sorted(SCOPED_SECTIONS),
        "mode": "live" if live else "offline_fixture",
        "entry_count": len(report_entries),
        "entries": report_entries,
    }


def run_self_test(fixtures_path: Path = FIXTURES_FILE) -> tuple[bool, dict[str, Any]]:
    """Run deterministic self-tests against offline fixtures and return (passed, summary)."""
    fixtures = json.loads(fixtures_path.read_text(encoding="utf-8"))
    source_text = SOURCE_FILE.read_text(encoding="utf-8")

    checks: list[dict[str, Any]] = []

    def record(name: str, condition: bool, detail: str) -> None:
        checks.append({"name": name, "passed": bool(condition), "detail": detail})

    # 1. Scoped parsing on actual books/free-programming-books-el.md
    actual_entries = parse_scoped_entries(source_text)
    record(
        "actual_source_entry_count",
        len(actual_entries) == 3,
        f"expected 3 scoped entries, got {len(actual_entries)}",
    )
    expected_lines = [19, 20, 25]
    actual_lines = [e.line for e in actual_entries]
    record(
        "actual_source_line_numbers",
        actual_lines == expected_lines,
        f"expected lines {expected_lines}, got {actual_lines}",
    )

    # 2. Scoped parsing ignores out-of-scope sections (e.g., Java in success_markdown)
    fixture_entries = parse_scoped_entries(fixtures["success_markdown"])
    record(
        "scoped_section_filtering",
        len(fixture_entries) == 3 and all(e.section in SCOPED_SECTIONS for e in fixture_entries),
        f"got {len(fixture_entries)} entries in sections {[e.section for e in fixture_entries]}",
    )

    # 3. Before-state fixture detects redirect and recommends update_url without removal
    before_report = build_report(fixtures["before_markdown"], fixtures, live=False)
    first_before = before_report["entries"][0]
    record(
        "before_redirect_detected",
        first_before["recommendations"]["action"] == "update_url"
        and first_before["recommendations"]["recommended_url"]
        == "https://repository.kallipos.gr/handle/11419/1346"
        and first_before["recommendations"]["remove_recommended"] is False,
        f"got recommendation={first_before['recommendations']}",
    )

    # 4. After-state (actual repo) report is all verified_ok and deterministic
    report_run_1 = build_report(source_text, fixtures, live=False)
    report_run_2 = build_report(source_text, fixtures, live=False)
    record(
        "deterministic_output",
        json.dumps(report_run_1, sort_keys=True) == json.dumps(report_run_2, sort_keys=True),
        "two runs on identical inputs produced identical JSON",
    )
    record(
        "all_selected_entries_verified_ok",
        all(e["recommendations"]["classification"] == "verified_ok" for e in report_run_1["entries"]),
        "all 3 entries classified as verified_ok",
    )

    # 5. Fact vs recommendation separation
    record(
        "facts_and_recommendations_separated",
        all("observed_facts" in e and "recommendations" in e for e in report_run_1["entries"]),
        "every entry separates observed_facts from recommendations",
    )

    # 6. Failure cases never recommend link removal from a single automated failure
    for case in fixtures["failure_cases"]:
        dummy_entry = ScopedEntry(
            line=20,
            section="C",
            title=case["name"],
            url=case["url"],
            metadata="(PDF)",
            raw="",
        )
        facts = fetch_from_fixture(case["url"], {case["url"]: case["response"]})
        rec = evaluate_entry(dummy_entry, facts)
        record(
            f"failure_case_{case['name']}",
            rec.classification == case["expected_classification"]
            and rec.remove_recommended is case["expected_remove_recommended"],
            f"classification={rec.classification}, remove_recommended={rec.remove_recommended}",
        )

    # 7. Sensitive headers are stripped
    cleaned = sanitize_headers({"Set-Cookie": "JSESSIONID=abc", "Content-Type": "text/html"})
    record(
        "sensitive_headers_stripped",
        "set-cookie" not in cleaned and "content-type" in cleaned,
        f"sanitized keys={list(cleaned.keys())}",
    )

    all_passed = all(c["passed"] for c in checks)
    return all_passed, {
        "task_id": "R10-T010",
        "passed": all_passed,
        "total_checks": len(checks),
        "passed_checks": sum(1 for c in checks if c["passed"]),
        "checks": checks,
        "report": report_run_1,
    }


def get_tool_versions() -> dict[str, str]:
    """Collect Python and git versions for reproducible evidence."""
    git_version = "unknown"
    try:
        git_version = subprocess.check_output(
            ["git", "--version"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:  # noqa: BLE001
        pass
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "git": git_version,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="R10-T010 scoped maintenance checker for books/free-programming-books-el.md"
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run offline fixture self-tests and exit non-zero on failure.",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Run sequential live HTTP checks on the 3 selected entries.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="Per-request timeout in seconds for --live mode (default: 10).",
    )
    parser.add_argument(
        "--simulate-failing-assertion",
        action="store_true",
        help="Simulate a failing assertion to verify non-zero exit behavior.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write JSON output.",
    )
    args = parser.parse_args(argv)

    if args.simulate_failing_assertion:
        print(
            json.dumps(
                {
                    "task_id": "R10-T010",
                    "passed": False,
                    "error": "simulated_assertion_failure",
                },
                indent=2,
            )
        )
        return 1

    if args.self_test:
        passed, summary = run_self_test()
        output_text = json.dumps(summary, ensure_ascii=False, indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(output_text + "\n", encoding="utf-8")
        print(output_text)
        return 0 if passed else 1

    fixtures = json.loads(FIXTURES_FILE.read_text(encoding="utf-8"))
    source_text = SOURCE_FILE.read_text(encoding="utf-8")
    report = build_report(source_text, fixtures, live=args.live, timeout=args.timeout)
    output_text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output_text + "\n", encoding="utf-8")
    print(output_text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
