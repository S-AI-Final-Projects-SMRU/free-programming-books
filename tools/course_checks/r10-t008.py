#!/usr/bin/env python3
"""R10-T008: Formatting, heading hierarchy, and ordering checker for more/free-programming-interactive-tutorials-ru.md."""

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
SOURCE_FILE = REPO_ROOT / "more" / "free-programming-interactive-tutorials-ru.md"
FIXTURES_FILE = (
    REPO_ROOT / "tools" / "course_checks" / "fixtures" / "r10-t008" / "fixtures.json"
)
WORK_DIR = REPO_ROOT / "work" / "R10-T008"

SELECTED_SECTIONS = {"Веб-разработка", "Облачные вычисления"}
SELECTED_ENTRIES = [
    (14, "Веб-разработка", "Учитесь веб-разработке бесплатно!", "http://codenamecrud.ru"),
    (15, "Веб-разработка", "Open source воркшопы", "https://nodeschool.io/ru"),
    (
        20,
        "Облачные вычисления",
        "Microsoft Certified: Azure Fundamentals",
        "https://docs.microsoft.com/ru-ru/learn/certifications/azure-fundamentals/",
    ),
]

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
BULLET_RE = re.compile(r"^(\s*)\*\s+(.*)$")
VALID_LINK_RE = re.compile(r"^\[([^\]]+)\]\(([^)\s]+)\)(.*)$")
SPACE_BEFORE_PAREN_RE = re.compile(r"^\[([^\]]+)\]\s+\(([^)]+)\)")
SHORTENER_HOSTS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "youtu.be", "ow.ly"}

# Russian collation order: Cyrillic letters sort before Latin letters (matching fpb-lint ru locale).
_CYRILLIC_ORDER = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
_CYRILLIC_RANK = {ch: idx for idx, ch in enumerate(_CYRILLIC_ORDER)}


@dataclass
class Entry:
    line: int
    section: str
    title: str
    url: str
    suffix: str
    raw: str


@dataclass
class ValidationErrorItem:
    line: int
    code: str
    message: str


@dataclass
class ValidationReport:
    valid: bool
    entries: list[Entry]
    errors: list[ValidationErrorItem]
    proposed_order_by_section: dict[str, list[str]]


def ru_sort_key(title: str) -> tuple[tuple[int, int, str], ...]:
    """Compute a Russian-locale sort key where spaces sort first, Cyrillic before Latin."""
    key_parts: list[tuple[int, int, str]] = []
    for ch in title.casefold():
        if ch.isspace():
            key_parts.append((0, 0, ch))
        elif ch in _CYRILLIC_RANK:
            key_parts.append((1, _CYRILLIC_RANK[ch], ch))
        elif "a" <= ch <= "z":
            key_parts.append((2, ord(ch), ch))
        else:
            key_parts.append((3, ord(ch), ch))
    return tuple(key_parts)


def validate_markdown(text: str, *, scope_sections: set[str] | None = None) -> ValidationReport:
    """Validate bullet/link syntax, heading hierarchy, spacing, and ordering, retaining source line numbers."""
    errors: list[ValidationErrorItem] = []
    entries: list[Entry] = []
    section_entries: dict[str, list[Entry]] = {}

    if not text.endswith("\n"):
        line_count = max(1, len(text.splitlines()))
        errors.append(
            ValidationErrorItem(
                line=line_count,
                code="MISSING_TRAILING_NEWLINE",
                message="File must end with a single newline.",
            )
        )

    lines = text.splitlines()
    current_section: str | None = None
    in_index = False
    saw_h3 = False
    blank_run = 0
    seen_entry_in_section = False
    saw_any_content = False

    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if stripped == "":
            blank_run += 1
            continue

        heading_match = HEADING_RE.match(raw)
        if heading_match:
            level = len(heading_match.group(1))
            heading_text = heading_match.group(2).strip()

            if level not in (3, 4):
                errors.append(
                    ValidationErrorItem(
                        line=line_no,
                        code="INVALID_HEADING_LEVEL",
                        message=f"Heading level {level} is not allowed; use ### for sections or #### for subsections.",
                    )
                )
            elif level == 4 and not saw_h3:
                errors.append(
                    ValidationErrorItem(
                        line=line_no,
                        code="INVALID_HEADING_LEVEL",
                        message="Subsection #### appears before any ### section heading.",
                    )
                )

            if level == 3:
                if saw_any_content and blank_run != 2:
                    errors.append(
                        ValidationErrorItem(
                            line=line_no,
                            code="SECTION_SPACING",
                            message=f"Expected 2 empty lines before ### {heading_text}, found {blank_run}.",
                        )
                    )
                saw_h3 = True
                if heading_text.casefold() in ("index", "содержание"):
                    in_index = True
                    current_section = None
                else:
                    in_index = False
                    current_section = heading_text
                    section_entries.setdefault(current_section, [])
                seen_entry_in_section = False

            saw_any_content = True
            blank_run = 0
            continue

        bullet_match = BULLET_RE.match(raw)
        if bullet_match:
            indent, body = bullet_match.groups()
            if saw_any_content and not seen_entry_in_section and blank_run != 1:
                errors.append(
                    ValidationErrorItem(
                        line=line_no,
                        code="HEADING_SPACING",
                        message=f"Expected 1 empty line between heading and first link, found {blank_run}.",
                    )
                )
            elif seen_entry_in_section and blank_run != 0:
                errors.append(
                    ValidationErrorItem(
                        line=line_no,
                        code="LINK_SPACING",
                        message=f"Expected 0 empty lines between consecutive links, found {blank_run}.",
                    )
                )

            if SPACE_BEFORE_PAREN_RE.match(body):
                errors.append(
                    ValidationErrorItem(
                        line=line_no,
                        code="MALFORMED_LINK",
                        message="Do not put spaces between ']' and '(' in Markdown links.",
                    )
                )
            else:
                link_match = VALID_LINK_RE.match(body)
                if not link_match:
                    errors.append(
                        ValidationErrorItem(
                            line=line_no,
                            code="MALFORMED_LINK",
                            message="Expected '* [Title](url)' Markdown link syntax.",
                        )
                    )
                else:
                    title, url, suffix = link_match.groups()
                    if not in_index and current_section is not None:
                        if not (url.startswith("http://") or url.startswith("https://")):
                            errors.append(
                                ValidationErrorItem(
                                    line=line_no,
                                    code="INVALID_URL",
                                    message=f"Entry URL must use http:// or https://: {url}",
                                )
                            )
                        host = url.split("://", 1)[1].split("/", 1)[0].casefold()
                        if host in SHORTENER_HOSTS:
                            errors.append(
                                ValidationErrorItem(
                                    line=line_no,
                                    code="SHORTENED_URL",
                                    message=f"URL shorteners are not permitted: {url}",
                                )
                            )
                        if suffix and not suffix.startswith(" - ") and not suffix.startswith(" ("):
                            errors.append(
                                ValidationErrorItem(
                                    line=line_no,
                                    code="MALFORMED_SUFFIX",
                                    message="Use ' - Creator' or ' (Format)' after the link.",
                                )
                            )

                        if scope_sections is None or current_section in scope_sections:
                            entry = Entry(
                                line=line_no,
                                section=current_section,
                                title=title.strip(),
                                url=url.strip(),
                                suffix=suffix,
                                raw=raw,
                            )
                            entries.append(entry)
                            section_entries.setdefault(current_section, []).append(entry)

            seen_entry_in_section = True
            saw_any_content = True
            blank_run = 0
            continue

        errors.append(
            ValidationErrorItem(
                line=line_no,
                code="UNEXPECTED_SYNTAX",
                message=f"Unexpected line outside heading/bullet syntax: {raw}",
            )
        )
        saw_any_content = True
        blank_run = 0

    proposed_order_by_section: dict[str, list[str]] = {}
    for sec, sec_items in section_entries.items():
        if scope_sections is not None and sec not in scope_sections:
            continue
        if len(sec_items) <= 1:
            proposed_order_by_section[sec] = [item.title for item in sec_items]
            continue

        sorted_items = sorted(sec_items, key=lambda item: ru_sort_key(item.title))
        proposed_order_by_section[sec] = [item.title for item in sorted_items]
        for idx in range(1, len(sec_items)):
            prev_item = sec_items[idx - 1]
            curr_item = sec_items[idx]
            if ru_sort_key(prev_item.title) > ru_sort_key(curr_item.title):
                errors.append(
                    ValidationErrorItem(
                        line=curr_item.line,
                        code="OUT_OF_ORDER",
                        message=(
                            f"Entry '{curr_item.title}' on line {curr_item.line} is out of order "
                            f"after '{prev_item.title}' (line {prev_item.line}) under Russian collation."
                        ),
                    )
                )

    return ValidationReport(
        valid=len(errors) == 0,
        entries=entries,
        errors=errors,
        proposed_order_by_section=proposed_order_by_section,
    )


def should_remove_link_on_single_failure(status_code: int | None, error: str | None) -> bool:
    """Policy guard: never remove a link solely because a single automated request failed."""
    return False


def probe_live_selected_entries(timeout: float = 8.0) -> list[dict[str, Any]]:
    """Optional low-concurrency live probe of the 3 fixed selected entries."""
    results: list[dict[str, Any]] = []
    headers = {"User-Agent": "Mozilla/5.0 (R10-T008-CourseCheck/1.0)"}
    for line, section, title, url in SELECTED_ENTRIES:
        status: int | None = None
        err: str | None = None
        try:
            req = urllib.request.Request(url, method="HEAD", headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = resp.status
        except urllib.error.HTTPError as exc:
            status = exc.code
        except Exception as exc:
            err = str(exc)
        results.append(
            {
                "line": line,
                "section": section,
                "title": title,
                "url": url,
                "status": status,
                "error": err,
                "recommend_removal": should_remove_link_on_single_failure(status, err),
            }
        )
    return results


def run_self_test(*, simulate_failing_assertion: bool = False) -> int:
    """Run offline fixtures and source-file checks, writing evidence to work/R10-T008/."""
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    fixtures_data = json.loads(FIXTURES_FILE.read_text(encoding="utf-8"))
    source_text = SOURCE_FILE.read_text(encoding="utf-8")

    assertions: list[dict[str, Any]] = []
    all_passed = True

    def record(name: str, expected: Any, actual: Any, passed: bool) -> None:
        nonlocal all_passed
        if not passed:
            all_passed = False
        assertions.append(
            {
                "name": name,
                "expected": expected,
                "actual": actual,
                "passed": passed,
            }
        )

    # 1. Check real source file scoped to selected sections
    source_report = validate_markdown(source_text, scope_sections=SELECTED_SECTIONS)
    actual_selected = [(e.line, e.section, e.title, e.url) for e in source_report.entries]
    record(
        "source_file_valid",
        True,
        source_report.valid,
        source_report.valid is True,
    )
    record(
        "source_selected_entries_preserved",
        SELECTED_ENTRIES,
        actual_selected,
        actual_selected == SELECTED_ENTRIES,
    )

    # 2. Check offline fixtures
    fixture_results: list[dict[str, Any]] = []
    for case in fixtures_data["cases"]:
        report = validate_markdown(case["markdown"])
        actual_lines = [err.line for err in report.errors]
        actual_codes = [err.code for err in report.errors]

        valid_ok = report.valid == case["expected_valid"]
        lines_ok = all(ln in actual_lines for ln in case["expected_error_lines"])
        codes_ok = all(code in actual_codes for code in case["expected_error_codes"])
        order_ok = True
        if "expected_proposed_order" in case:
            first_section = next(iter(report.proposed_order_by_section.values()), [])
            order_ok = first_section == case["expected_proposed_order"]

        case_passed = valid_ok and lines_ok and codes_ok and order_ok
        record(
            f"fixture:{case['id']}",
            {
                "valid": case["expected_valid"],
                "error_lines": case["expected_error_lines"],
                "error_codes": case["expected_error_codes"],
            },
            {
                "valid": report.valid,
                "error_lines": actual_lines,
                "error_codes": actual_codes,
                "proposed_order_by_section": report.proposed_order_by_section,
            },
            case_passed,
        )
        fixture_results.append(
            {
                "id": case["id"],
                "description": case["description"],
                "passed": case_passed,
                "errors": [asdict(e) for e in report.errors],
                "proposed_order_by_section": report.proposed_order_by_section,
            }
        )

    # 3. Policy check: single automated request failure never removes a link
    record(
        "no_removal_on_single_failure",
        False,
        should_remove_link_on_single_failure(404, None),
        should_remove_link_on_single_failure(404, None) is False
        and should_remove_link_on_single_failure(None, "timeout") is False,
    )

    # 4. Verify failing assertion produces non-zero exit
    if simulate_failing_assertion:
        record("simulated_failing_assertion", True, False, False)
    else:
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--self-test", "--simulate-fail"],
            capture_output=True,
            text=True,
            check=False,
        )
        record(
            "failing_assertion_nonzero_exit",
            "returncode != 0",
            proc.returncode,
            proc.returncode != 0,
        )

    report_payload = {
        "task": "R10-T008",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "tool_versions": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "target_file": str(SOURCE_FILE.relative_to(REPO_ROOT)),
        "selected_entries": [
            {"line": ln, "section": sec, "title": title, "url": url}
            for ln, sec, title, url in SELECTED_ENTRIES
        ],
        "source_validation": {
            "valid": source_report.valid,
            "entries": [asdict(e) for e in source_report.entries],
            "errors": [asdict(e) for e in source_report.errors],
            "proposed_order_by_section": source_report.proposed_order_by_section,
        },
        "fixture_results": fixture_results,
        "assertions": assertions,
        "all_passed": all_passed,
    }

    if not simulate_failing_assertion:
        (WORK_DIR / "self-test-report.json").write_text(
            json.dumps(report_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    print(
        json.dumps(
            {
                "task": "R10-T008",
                "all_passed": all_passed,
                "assertions_total": len(assertions),
                "assertions_passed": sum(1 for a in assertions if a["passed"]),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0 if all_passed else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="R10-T008 formatting and ordering checker for more/free-programming-interactive-tutorials-ru.md"
    )
    parser.add_argument("--self-test", action="store_true", help="Run offline self-test suite")
    parser.add_argument(
        "--simulate-fail",
        action="store_true",
        help="Internal flag used to verify nonzero exit on assertion failure",
    )
    parser.add_argument("--live", action="store_true", help="Probe the 3 selected URLs with timeout")
    parser.add_argument(
        "--check-file",
        type=Path,
        default=None,
        help="Validate a specific Markdown file instead of running self-test",
    )
    args = parser.parse_args()

    if args.self_test:
        return run_self_test(simulate_failing_assertion=args.simulate_fail)

    if args.live:
        print(json.dumps(probe_live_selected_entries(), indent=2, ensure_ascii=False))
        return 0

    target = args.check_file if args.check_file is not None else SOURCE_FILE
    scope = SELECTED_SECTIONS if target.resolve() == SOURCE_FILE.resolve() else None
    report = validate_markdown(target.read_text(encoding="utf-8"), scope_sections=scope)
    print(
        json.dumps(
            {
                "valid": report.valid,
                "entries": [asdict(e) for e in report.entries],
                "errors": [asdict(e) for e in report.errors],
                "proposed_order_by_section": report.proposed_order_by_section,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0 if report.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
