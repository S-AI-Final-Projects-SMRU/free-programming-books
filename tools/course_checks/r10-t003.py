"""Duplicate-detection parser and self-test checker for R10-T003."""

from collections import defaultdict
import json
import re
import sys
import urllib.parse
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TARGET_FILE = REPO_ROOT / "books" / "free-programming-books-sk.md"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
ENTRY_RE = re.compile(r"^\*\s+\[([^\]]+)\]\((https?://[^)\s]+)\)(?:\s+(?:-\s+)?(.+))?$")

SELECTED_ENTRIES = [
    {
        "line": 15,
        "section": "Language Agnostic",
        "subsection": "Právo",
        "name": "Zodpovednosť na internete",
        "url": "https://knihy.nic.cz",
        "metadata": "Zodpovednosť na internete (PDF)",
    },
    {
        "line": 20,
        "section": "Language Agnostic",
        "subsection": "Všeobecné programovanie",
        "name": "Malá kniha programovania",
        "url": "https://greenie.elist.sk/knihy/html/mala-kniha-programovania.html",
        "metadata": "Stanislav Hoferek (HTML)",
    },
    {
        "line": 25,
        "section": "Operačné systémy",
        "subsection": "",
        "name": "Linux ako niečo navyše",
        "url": "https://greenie.elist.sk/knihy/linux-ako-nieco-navyse.pdf",
        "metadata": "Stanislav Hoferek (PDF)",
    },
]


def normalize_url_conservative(url: str) -> str:
    """Conservatively normalize a URL while preserving query params and fragments.

    Normalizes scheme case (treating http/https equivalently for candidate
    matching), lowercases hostname, strips default ports (:80/:443), and strips
    trailing slashes from paths. Non-empty fragments and query strings are kept
    verbatim so distinct anchors and query-dependent resources are never merged.
    """
    parts = urllib.parse.urlsplit(url.strip())
    scheme = parts.scheme.lower()
    canonical_scheme = "https" if scheme in ("http", "https") else scheme

    hostname = (parts.hostname or "").lower()
    port = parts.port
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        port = None

    netloc = f"[{hostname}]" if ":" in hostname else hostname
    if port is not None:
        netloc = f"{netloc}:{port}"

    path = parts.path.rstrip("/")
    query = parts.query
    fragment = parts.fragment
    return urllib.parse.urlunsplit((canonical_scheme, netloc, path, query, fragment))


def parse_entries(text: str, target_sections: set[str] | None = None) -> list[dict]:
    """Parse markdown resource bullets while retaining 1-based source line numbers."""
    entries = []
    in_fence = False
    section = ""
    subsection = ""

    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if line.startswith("```") or line.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("### "):
            section = line[4:].strip()
            subsection = ""
            continue
        if line.startswith("#### "):
            subsection = line[5:].strip()
            continue
        if section == "Index":
            continue
        if target_sections is not None and section not in target_sections:
            continue

        match = ENTRY_RE.match(line)
        if match:
            url = match.group(2)
            entries.append({
                "line": line_no,
                "section": section,
                "subsection": subsection,
                "name": match.group(1),
                "url": url,
                "normalized_url": normalize_url_conservative(url),
                "metadata": (match.group(3) or "").strip(),
            })
    return entries


def detect_duplicates(entries: list[dict]) -> dict:
    """Group exact and conservative-normalized duplicate URLs with review pairs."""
    by_norm: dict[str, list[dict]] = defaultdict(list)
    for entry in entries:
        by_norm[entry["normalized_url"]].append(entry)

    duplicate_groups = []
    proposed_pairs = []

    for norm_url, group in by_norm.items():
        if len(group) < 2:
            continue
        raw_urls = {item["url"] for item in group}
        match_type = "exact" if len(raw_urls) == 1 else "normalized"
        duplicate_groups.append({
            "normalized_url": norm_url,
            "match_type": match_type,
            "lines": [item["line"] for item in group],
            "entries": group,
        })
        first = group[0]
        for other in group[1:]:
            proposed_pairs.append({
                "match_type": "exact" if first["url"] == other["url"] else "normalized",
                "normalized_url": norm_url,
                "keep_candidate": {"line": first["line"], "name": first["name"], "url": first["url"]},
                "review_candidate": {"line": other["line"], "name": other["name"], "url": other["url"]},
                "manual_review_required": True,
            })

    return {
        "duplicate_groups": duplicate_groups,
        "proposed_pairs": proposed_pairs,
    }


def check_selected_entries(entries: list[dict], expected_list: list[dict]) -> None:
    """Assert that every selected entry exists at its exact line and metadata."""
    by_line = {item["line"]: item for item in entries}
    for expected in expected_list:
        line = expected["line"]
        assert line in by_line, f"Missing expected entry at line {line}: {expected['url']}"
        actual = by_line[line]
        for key, value in expected.items():
            assert actual[key] == value, f"Mismatch at line {line} ({key}): {actual[key]!r} != {value!r}"


def build_report(target_path: Path = TARGET_FILE) -> dict:
    """Parse the target file and build the scoped duplicate-detection report."""
    text = target_path.read_text(encoding="utf-8")
    all_entries = parse_entries(text)
    selected_lines = {item["line"] for item in SELECTED_ENTRIES}
    selected = [item for item in all_entries if item["line"] in selected_lines]
    dup_result = detect_duplicates(all_entries)
    return {
        "target_file": str(target_path.relative_to(REPO_ROOT)),
        "selected_entries": selected,
        "checked_entries_count": len(all_entries),
        "entries": all_entries,
        "duplicate_groups": dup_result["duplicate_groups"],
        "proposed_pairs": dup_result["proposed_pairs"],
        "catalogue_correction_needed": len(dup_result["duplicate_groups"]) > 0,
    }


def self_test() -> None:
    """Run offline fixture tests and verify the target file entries."""
    # 1. Success fixture: distinct fragments and query params must NOT merge; Index/fences ignored.
    success_text = (FIXTURES_DIR / "r10-t003-success.md").read_text(encoding="utf-8")
    success_entries = parse_entries(success_text)
    assert [item["line"] for item in success_entries] == [16, 17, 18, 19, 20], (
        f"Unexpected lines in success fixture: {success_entries}"
    )
    success_dups = detect_duplicates(success_entries)
    assert success_dups["duplicate_groups"] == [], (
        f"Distinct queries/fragments must not be merged: {success_dups}"
    )

    # 2. Failure fixture: exact and conservative-normalized duplicates must be flagged.
    failure_text = (FIXTURES_DIR / "r10-t003-failure.md").read_text(encoding="utf-8")
    failure_entries = parse_entries(failure_text)
    assert [item["line"] for item in failure_entries] == [8, 9, 10, 11], (
        f"Unexpected lines in failure fixture: {failure_entries}"
    )
    failure_dups = detect_duplicates(failure_entries)
    assert len(failure_dups["duplicate_groups"]) == 2, (
        f"Expected 2 duplicate groups in failure fixture, got {failure_dups}"
    )
    assert failure_dups["duplicate_groups"][0]["match_type"] == "exact"
    assert failure_dups["duplicate_groups"][0]["lines"] == [8, 9]
    assert failure_dups["duplicate_groups"][1]["match_type"] == "normalized"
    assert failure_dups["duplicate_groups"][1]["lines"] == [10, 11]
    assert all(pair["manual_review_required"] for pair in failure_dups["proposed_pairs"])

    # Verify failing assertion triggers AssertionError (non-zero exit in __main__).
    assertion_triggered = False
    try:
        assert failure_dups["duplicate_groups"] == []
    except AssertionError:
        assertion_triggered = True
    assert assertion_triggered, "Expected AssertionError when duplicates exist"

    # 3. Wrong line assertion must fail.
    wrong_line_failed = False
    try:
        check_selected_entries(success_entries, [{"line": 999, "url": "https://example.com/guide#part-1"}])
    except AssertionError:
        wrong_line_failed = True
    assert wrong_line_failed, "Expected check_selected_entries to raise AssertionError on wrong line"

    # 4. Target file verification.
    report = build_report(TARGET_FILE)
    check_selected_entries(report["entries"], SELECTED_ENTRIES)
    assert report["duplicate_groups"] == [], f"Unexpected duplicates in target file: {report['duplicate_groups']}"
    print("SELF-TEST PASSED")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        try:
            self_test()
        except AssertionError as exc:
            print(f"SELF-TEST FAILED: {exc}", file=sys.stderr)
            sys.exit(1)
    else:
        print(json.dumps(build_report(), indent=2, ensure_ascii=False))
