#!/usr/bin/env python3
"""Metadata verification checker for R10-T005 (courses/free-courses-ta.md)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse

TARGET_FILE = Path("courses/free-courses-ta.md")
TARGET_SECTIONS = {"AI", "Android"}
SELECTED_URLS = {
    "https://www.youtube.com/playlist?list=PLLHRrAfRqTbPbodOKyV6QeEOMx8KaBiSm",
    "https://www.youtube.com/playlist?list=PLMn73l82HB5B9oMtKeAexWVdXLRL_BChV",
    "https://youtube.com/playlist?list=PL4unWLKFsZfcGBja19mrwodNm6AyzZk2B",
}

ENTRY_RE = re.compile(r"^\*\s+\[(?P<title>[^\]]*)\]\((?P<url>[^)]*)\)(?:\s+-\s+(?P<author>.+))?$")


@dataclass
class EntryResult:
    line: int
    section: str
    title: str
    url: str
    author: Optional[str]
    valid: bool
    errors: List[str]


def parse_and_validate(
    markdown_text: str,
    sections_filter: Optional[set[str]] = None,
    urls_filter: Optional[set[str]] = None,
) -> List[EntryResult]:
    """Parse markdown list entries, retaining source line numbers, and validate required fields."""
    results: List[EntryResult] = []
    current_section = ""

    for lineno, raw_line in enumerate(markdown_text.splitlines(), start=1):
        line = raw_line.strip()
        if line.startswith("### "):
            current_section = line[4:].strip()
            continue

        if sections_filter is not None and current_section not in sections_filter:
            continue

        if not line.startswith("* "):
            continue

        match = ENTRY_RE.match(line)
        if not match:
            results.append(
                EntryResult(
                    line=lineno,
                    section=current_section,
                    title="",
                    url="",
                    author=None,
                    valid=False,
                    errors=["Malformed list entry format"],
                )
            )
            continue

        title = match.group("title").strip()
        url = match.group("url").strip()
        author_raw = match.group("author")
        author = author_raw.strip() if author_raw else None

        if urls_filter is not None and url not in urls_filter:
            continue

        errors: List[str] = []
        if not title:
            errors.append("Missing required field: title")
        if not url:
            errors.append("Missing required field: url")
        else:
            parsed = urlparse(url)
            if parsed.scheme != "https" or not parsed.netloc:
                errors.append(f"Invalid or non-HTTPS URL: {url}")
        if not author:
            errors.append("Missing required field: author")

        results.append(
            EntryResult(
                line=lineno,
                section=current_section,
                title=title,
                url=url,
                author=author,
                valid=len(errors) == 0,
                errors=errors,
            )
        )

    return results


def run_self_test() -> int:
    """Run offline fixture tests. Returns 0 if all assertions pass, nonzero otherwise."""
    fixtures_dir = Path(__file__).resolve().parent / "fixtures" / "r10_t005"
    valid_fixture = fixtures_dir / "valid_entries.md"
    missing_fixture = fixtures_dir / "missing_field.md"

    failures: List[str] = []

    if not valid_fixture.exists() or not missing_fixture.exists():
        print("FAIL: Missing required fixture files", file=sys.stderr)
        return 1

    valid_results = parse_and_validate(valid_fixture.read_text(encoding="utf-8"))
    if not valid_results or not all(r.valid for r in valid_results):
        failures.append(f"Expected valid_entries.md to pass, got: {valid_results}")

    missing_results = parse_and_validate(missing_fixture.read_text(encoding="utf-8"))
    if not missing_results or all(r.valid for r in missing_results):
        failures.append(f"Expected missing_field.md to fail, got: {missing_results}")

    if failures:
        for msg in failures:
            print(f"ASSERTION FAILED: {msg}", file=sys.stderr)
        return 1

    print("SELF-TEST PASSED: all fixture assertions succeeded.")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="R10-T005 metadata verification checker")
    parser.add_argument("--self-test", action="store_true", help="Run offline fixture self-tests")
    parser.add_argument("--file", type=Path, default=TARGET_FILE, help="Target markdown file")
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    if not args.file.exists():
        print(f"ERROR: Target file not found: {args.file}", file=sys.stderr)
        return 1

    text = args.file.read_text(encoding="utf-8")
    results = parse_and_validate(text, sections_filter=TARGET_SECTIONS, urls_filter=SELECTED_URLS)

    if args.json:
        print(json.dumps([asdict(r) for r in results], indent=2))
    else:
        for r in results:
            status = "PASS" if r.valid else f"FAIL ({'; '.join(r.errors)})"
            print(f"Line {r.line} [{r.section}] {r.title} -> {status}")

    if not results or any(not r.valid for r in results):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
