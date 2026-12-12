"""Minimal parser and self-test checker for R10-T001."""

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TARGET_FILE = REPO_ROOT / "casts" / "free-podcasts-screencasts-es.md"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
ENTRY_RE = re.compile(r"^\*\s+\[([^\]]+)\]\((https?://[^)\s]+)\)(?:\s+(?:-\s+)?(.+))?$")

SELECTED_ENTRIES = {
    "https://www.youtube.com/playlist?list=PLzSFZWTjelbJ01UciHPAWTqUFWesoGr9A": {
        "line": 15,
        "category": "Bases de Datos",
        "name": "Conceptos fundamentales: Bases de datos relacionales",
        "metadata": "Programación y más (screencast)",
    },
    "https://open.spotify.com/show/0aikWOJmQMglEmbmbHqv4q": {
        "line": 20,
        "category": "Ciencia de Datos",
        "name": "BigDateame",
        "metadata": "Iker Gómez García (podcast)",
    },
    "https://podcasts.apple.com/es/podcast/data-futurology-espa%C3%B1ol/id1523527265": {
        "line": 21,
        "category": "Ciencia de Datos",
        "name": "DataFuturologyEspanol",
        "metadata": "Felipe Flores (podcast)",
    },
}


def parse_entries(text: str) -> list[dict]:
    """Parse markdown resource bullets while preserving 1-based line numbers."""
    entries = []
    in_fence = False
    category = ""
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if line.startswith("```") or line.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("### "):
            category = line[4:].strip()
            continue
        if category == "Index":
            continue
        match = ENTRY_RE.match(line)
        if match:
            entries.append({
                "line": line_no,
                "category": category,
                "name": match.group(1),
                "url": match.group(2),
                "metadata": (match.group(3) or "").strip(),
            })
    return entries


def check_expected(entries: list[dict], expected_by_url: dict[str, dict]) -> None:
    """Assert that every expected URL exists at its expected line and fields."""
    by_url = {item["url"]: item for item in entries}
    for url, expected in expected_by_url.items():
        assert url in by_url, f"Missing URL: {url}"
        actual = by_url[url]
        for key, value in expected.items():
            assert actual[key] == value, f"Mismatch for {url} ({key}): {actual[key]!r} != {value!r}"


def self_test() -> None:
    """Run offline fixture tests and verify selected entries in the target file."""
    success_text = (FIXTURES_DIR / "r10-t001-success.md").read_text(encoding="utf-8")
    success_entries = parse_entries(success_text)
    assert len(success_entries) == 2, f"Expected 2 entries, got {success_entries}"
    assert success_entries[0] == {
        "line": 12,
        "category": "Example Section",
        "name": "Guide With Fragment",
        "url": "https://example.com/docs#part-2",
        "metadata": "Example Author (screencast)",
    }
    assert success_entries[1] == {
        "line": 13,
        "category": "Example Section",
        "name": "Simple Cast",
        "url": "https://example.com/simple",
        "metadata": "(podcast)",
    }

    failure_text = (FIXTURES_DIR / "r10-t001-failure.md").read_text(encoding="utf-8")
    failure_entries = parse_entries(failure_text)
    assert failure_entries == [], f"Expected 0 valid entries in failure fixture, got {failure_entries}"

    failed_as_expected = False
    try:
        check_expected(failure_entries, {"https://example.com/fake": {"line": 4}})
    except AssertionError:
        failed_as_expected = True
    assert failed_as_expected, "Expected check_expected to raise AssertionError on failure fixture"

    wrong_line_failed = False
    try:
        check_expected(success_entries, {"https://example.com/docs#part-2": {"line": 999}})
    except AssertionError:
        wrong_line_failed = True
    assert wrong_line_failed, "Expected check_expected to raise AssertionError on wrong line number"

    real_entries = parse_entries(TARGET_FILE.read_text(encoding="utf-8"))
    check_expected(real_entries, SELECTED_ENTRIES)
    print("SELF-TEST PASSED")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        try:
            self_test()
        except AssertionError as exc:
            print(f"SELF-TEST FAILED: {exc}", file=sys.stderr)
            sys.exit(1)
    else:
        parsed = parse_entries(TARGET_FILE.read_text(encoding="utf-8"))
        selected = [e for e in parsed if e["url"] in SELECTED_ENTRIES]
        print(json.dumps(selected, indent=2, ensure_ascii=False))
