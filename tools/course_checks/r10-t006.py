#!/usr/bin/env python3
"""Offline-first parser and validator for selected entries in courses/free-courses-si.md (R10-T006)."""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = REPO_ROOT / "courses" / "free-courses-si.md"
DEFAULT_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "r10_t006_fixtures.json"

SELECTED_ENTRIES = {
    "Data Structures and Algorithms | Sinhala": (
        "https://www.youtube.com/playlist?list=PL495mke12zYDIwsabzb61OLdBpg3QDcXg"
    ),
    "Deep Learning Tutorial | Sinhala": (
        "https://www.youtube.com/playlist?list=PL495mke12zYBLz2j_RoYbIltaYxvaTd9k"
    ),
    "Machine Learning Tutorial | Sinhala": (
        "https://www.youtube.com/playlist?list=PL495mke12zYDHN9ONfcal1eQfo8VqmOgu"
    ),
}

ENTRY_RE = re.compile(r"^\*\s+\[(?P<title>[^\]]+)\]\((?P<url>[^)]+)\)(?:\s+-\s+(?P<author>.+))?$")
HEADING_RE = re.compile(r"^#{2,4}\s+(?P<section>.+?)\s*$")


@dataclass
class ParseResult:
    line_number: int
    section: str
    raw_line: str
    valid: bool
    title: str | None = None
    url: str | None = None
    author: str | None = None
    error: str | None = None


def normalize_title(title: str) -> str:
    return title.replace("\\|", "|").strip()


def validate_url(url: str) -> str | None:
    if not url or any(ch.isspace() for ch in url):
        return "URL is empty or contains whitespace"
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return f"Unsupported URL scheme: {parsed.scheme!r}"
    if not parsed.netloc:
        return "URL missing network location"
    return None


def parse_lines(lines: Iterable[str]) -> list[ParseResult]:
    results: list[ParseResult] = []
    current_section = ""
    for idx, raw in enumerate(lines, start=1):
        line = raw.rstrip("\r\n")
        stripped = line.strip()
        if not stripped:
            continue
        heading_match = HEADING_RE.match(stripped)
        if heading_match:
            current_section = heading_match.group("section")
            continue
        if stripped.startswith("* [") or stripped.startswith("* ") or stripped.startswith("- "):
            match = ENTRY_RE.match(stripped)
            if not match:
                results.append(
                    ParseResult(
                        line_number=idx,
                        section=current_section,
                        raw_line=line,
                        valid=False,
                        error="Malformed markdown list entry",
                    )
                )
                continue
            title = normalize_title(match.group("title"))
            url = match.group("url").strip()
            author = match.group("author").strip() if match.group("author") else None
            if not title:
                results.append(
                    ParseResult(
                        line_number=idx,
                        section=current_section,
                        raw_line=line,
                        valid=False,
                        error="Empty entry title",
                    )
                )
                continue
            url_err = validate_url(url)
            if url_err:
                results.append(
                    ParseResult(
                        line_number=idx,
                        section=current_section,
                        raw_line=line,
                        valid=False,
                        title=title,
                        url=url,
                        author=author,
                        error=url_err,
                    )
                )
                continue
            results.append(
                ParseResult(
                    line_number=idx,
                    section=current_section,
                    raw_line=line,
                    valid=True,
                    title=title,
                    url=url,
                    author=author,
                )
            )
    return results


def check_source_file(source_path: Path) -> dict:
    lines = source_path.read_text(encoding="utf-8").splitlines()
    parsed = parse_lines(lines)
    by_title = {r.title: r for r in parsed if r.valid and r.title}

    selected_results = []
    missing_or_mismatched = []
    for title, expected_url in SELECTED_ENTRIES.items():
        entry = by_title.get(title)
        if entry is None:
            missing_or_mismatched.append({"title": title, "reason": "Missing from source file"})
        elif entry.url != expected_url:
            missing_or_mismatched.append(
                {
                    "title": title,
                    "line_number": entry.line_number,
                    "expected_url": expected_url,
                    "actual_url": entry.url,
                    "reason": "URL mismatch",
                }
            )
        else:
            selected_results.append(asdict(entry))

    return {
        "source": str(source_path),
        "total_parsed": len(parsed),
        "selected_found": len(selected_results),
        "selected_entries": selected_results,
        "errors": missing_or_mismatched,
    }


def run_self_test(source_path: Path, fixtures_path: Path) -> tuple[bool, dict]:
    fixtures = json.loads(fixtures_path.read_text(encoding="utf-8"))
    fixture_reports = []
    all_passed = True

    for case in fixtures["cases"]:
        parsed = parse_lines(case["lines"])
        actual_valid = sum(1 for r in parsed if r.valid)
        actual_invalid = sum(1 for r in parsed if not r.valid)
        passed = (
            actual_valid == case["expected_valid"]
            and actual_invalid == case["expected_invalid"]
        )
        if not passed:
            all_passed = False
        fixture_reports.append(
            {
                "name": case["name"],
                "expected_valid": case["expected_valid"],
                "actual_valid": actual_valid,
                "expected_invalid": case["expected_invalid"],
                "actual_invalid": actual_invalid,
                "passed": passed,
                "results": [asdict(r) for r in parsed],
            }
        )

    source_report = check_source_file(source_path)
    if source_report["errors"] or source_report["selected_found"] != len(SELECTED_ENTRIES):
        all_passed = False

    return all_passed, {
        "passed": all_passed,
        "fixtures": fixture_reports,
        "source_check": source_report,
    }


def check_live_urls(timeout: float = 5.0, max_workers: int = 2) -> list[dict]:
    def _head_or_get(title: str, url: str) -> dict:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "r10-t006-checker/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return {"title": title, "url": url, "status": resp.status, "ok": 200 <= resp.status < 400}
        except urllib.error.HTTPError as exc:
            return {"title": title, "url": url, "status": exc.code, "ok": False, "error": str(exc)}
        except Exception as exc:  # noqa: BLE001
            return {"title": title, "url": url, "status": None, "ok": False, "error": str(exc)}

    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_head_or_get, t, u): t for t, u in SELECTED_ENTRIES.items()}
        for fut in as_completed(futures):
            results.append(fut.result())
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline checker for courses/free-courses-si.md (R10-T006)")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="Path to courses/free-courses-si.md")
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES, help="Path to offline fixtures JSON")
    parser.add_argument("--self-test", action="store_true", help="Run offline fixture and source self-tests")
    parser.add_argument("--live", action="store_true", help="Optionally check live URLs with low concurrency")
    parser.add_argument("--output", type=Path, default=None, help="Optional path to write JSON report")
    args = parser.parse_args()

    if args.self_test:
        passed, report = run_self_test(args.source, args.fixtures)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0 if passed else 1

    report = check_source_file(args.source)
    if args.live:
        report["live_checks"] = check_live_urls()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if not report["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
