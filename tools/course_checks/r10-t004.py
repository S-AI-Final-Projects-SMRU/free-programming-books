"""Category-placement and heading-consistency checker and self-test for R10-T004."""

from collections import defaultdict
from datetime import date
import html as html_lib
import json
import re
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TARGET_FILE = REPO_ROOT / "books" / "free-programming-books-ur.md"
TARGET_SECTIONS = frozenset({"C++", "HTML"})
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
EVIDENCE_PATH = FIXTURES_DIR / "r10-t004-subject-evidence.json"

ENTRY_RE = re.compile(r"^\*\s+\[([^\]]+)\]\((https?://[^)\s]+)\)(?:\s+(?:-\s+)?(.+))?$")
INDEX_LINK_RE = re.compile(r"^\*\s+\[([^\]]+)\]\(#([^)\s]+)\)\s*$")
ANCHOR_TAG_RE = re.compile(r'<a\s+(?:id|name)=["\']([^"\']+)["\']\s*>\s*</a>', re.IGNORECASE)
HTML_TAG_RE = re.compile(r"<[^>]+>")
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
META_DESC_RE = re.compile(
    r'<meta[^>]+(?:name|property)=["\'](?:description|og:description|og:title)["\'][^>]+content=["\']([^"\']*)["\']',
    re.IGNORECASE,
)

DEFAULT_TIMEOUT_SECONDS = 8.0
MAX_LIVE_READ_BYTES = 65536

SELECTED_ENTRIES = [
    {
        "line": 10,
        "heading_line": 8,
        "category": "C++",
        "subsection": "",
        "name": "C++ Sikhiyei (Urdu)",
        "url": "https://archive.org/details/CSikhiyeiUrduByAjnabiii",
        "metadata": "Ajnabiii (PDF, HTML)&rlm;",
    },
    {
        "line": 15,
        "heading_line": 13,
        "category": "HTML",
        "subsection": "",
        "name": "HTML In Urdu Complete Tutorial Learning Book",
        "url": "https://www.eislamicbook.com/html-in-urdu-complete-tutorial-learning-book/",
        "metadata": "Abid Bashir (Translated)&rlm;",
    },
]


def _github_slug(text: str) -> str:
    """Compute a minimal GitHub-style heading anchor slug for matching Index links."""
    slug = text.strip().lower().replace(" ", "-")
    return re.sub(r"[^\w\-]", "", slug)


def clean_heading_text(raw_heading: str) -> tuple[str, str]:
    """Strip inline anchor tags from a heading and return (clean_name, anchor_id)."""
    anchor_match = ANCHOR_TAG_RE.search(raw_heading)
    stripped = ANCHOR_TAG_RE.sub("", raw_heading)
    stripped = HTML_TAG_RE.sub("", stripped).strip()
    anchor_id = anchor_match.group(1).strip() if anchor_match else _github_slug(stripped)
    return stripped, anchor_id


def parse_document(text: str, target_sections: set[str] | frozenset[str] | None = None) -> dict:
    """Parse headings, index entries, and resource bullets while keeping 1-based lines."""
    headings: list[dict] = []
    index_entries: list[dict] = []
    entries: list[dict] = []

    in_fence = False
    current_section = ""
    current_section_line = 0
    current_subsection = ""
    current_heading_line = 0

    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if line.startswith("```") or line.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        if line.startswith("### "):
            raw_heading = line[4:].strip()
            clean_name, anchor_id = clean_heading_text(raw_heading)
            headings.append({
                "line": line_no,
                "level": 3,
                "raw_heading": raw_heading,
                "category": clean_name,
                "normalized_category": clean_name.casefold(),
                "anchor_id": anchor_id,
                "parent_section": None,
            })
            current_section = clean_name
            current_section_line = line_no
            current_subsection = ""
            current_heading_line = line_no
            continue

        if line.startswith("#### "):
            raw_heading = line[5:].strip()
            clean_name, anchor_id = clean_heading_text(raw_heading)
            headings.append({
                "line": line_no,
                "level": 4,
                "raw_heading": raw_heading,
                "category": clean_name,
                "normalized_category": clean_name.casefold(),
                "anchor_id": anchor_id,
                "parent_section": current_section or None,
            })
            current_subsection = clean_name
            current_heading_line = line_no
            continue

        if current_section.casefold() == "index":
            idx_match = INDEX_LINK_RE.match(line)
            if idx_match:
                index_entries.append({
                    "line": line_no,
                    "title": idx_match.group(1).strip(),
                    "normalized_title": idx_match.group(1).strip().casefold(),
                    "anchor_id": idx_match.group(2).strip(),
                })
            continue

        if target_sections is not None and current_section not in target_sections:
            continue

        entry_match = ENTRY_RE.match(line)
        if entry_match:
            entries.append({
                "line": line_no,
                "heading_line": current_heading_line or current_section_line,
                "category": current_section,
                "subsection": current_subsection,
                "name": entry_match.group(1),
                "url": entry_match.group(2),
                "metadata": (entry_match.group(3) or "").strip(),
            })

    return {
        "headings": headings,
        "index_entries": index_entries,
        "entries": entries,
    }


def check_headings(headings: list[dict], index_entries: list[dict]) -> dict:
    """Flag repeated headings, out-of-order headings, and Index/section mismatches."""
    repeated_headings: list[dict] = []
    misplaced_headings: list[dict] = []

    section_headings = [h for h in headings if h["level"] == 3]
    content_sections = [h for h in section_headings if h["normalized_category"] != "index"]

    # 1. Repeated ### headings across the document.
    by_norm_section: dict[str, list[dict]] = defaultdict(list)
    for heading in section_headings:
        by_norm_section[heading["normalized_category"]].append(heading)

    for norm_name, group in by_norm_section.items():
        if len(group) > 1:
            repeated_headings.append({
                "level": 3,
                "category": group[0]["category"],
                "normalized_category": norm_name,
                "lines": [h["line"] for h in group],
                "reason": f"Heading '{group[0]['category']}' is repeated at lines {[h['line'] for h in group]}.",
            })

    # 2. Repeated #### headings within the same ### section.
    by_parent_sub: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for heading in headings:
        if heading["level"] != 4:
            continue
        if not heading["parent_section"]:
            misplaced_headings.append({
                "line": heading["line"],
                "level": 4,
                "category": heading["category"],
                "issue": "orphan_subsection",
                "reason": f"Subsection '#### {heading['category']}' appears before any ### section.",
            })
            continue
        key = (heading["parent_section"].casefold(), heading["normalized_category"])
        by_parent_sub[key].append(heading)

    for (_, norm_sub), group in by_parent_sub.items():
        if len(group) > 1:
            repeated_headings.append({
                "level": 4,
                "parent_section": group[0]["parent_section"],
                "category": group[0]["category"],
                "normalized_category": norm_sub,
                "lines": [h["line"] for h in group],
                "reason": (
                    f"Subsection '{group[0]['category']}' under '{group[0]['parent_section']}' "
                    f"is repeated at lines {[h['line'] for h in group]}."
                ),
            })

    # 3. Index placement check (### Index must precede content sections).
    index_headings = [h for h in section_headings if h["normalized_category"] == "index"]
    if index_headings and content_sections and index_headings[0]["line"] > content_sections[0]["line"]:
        misplaced_headings.append({
            "line": index_headings[0]["line"],
            "level": 3,
            "category": index_headings[0]["category"],
            "issue": "index_after_content",
            "reason": "### Index must appear before category sections.",
        })

    # 4. Alphabetical ordering check across ### content headings.
    prev_heading: dict | None = None
    for heading in content_sections:
        if prev_heading is not None and prev_heading["normalized_category"] > heading["normalized_category"]:
            misplaced_headings.append({
                "line": heading["line"],
                "level": 3,
                "category": heading["category"],
                "issue": "out_of_alphabetical_order",
                "previous_line": prev_heading["line"],
                "previous_category": prev_heading["category"],
                "reason": (
                    f"Heading '{heading['category']}' at line {heading['line']} appears after "
                    f"'{prev_heading['category']}' (line {prev_heading['line']}), violating alphabetical order."
                ),
            })
        prev_heading = heading

    # 5. Alphabetical ordering check across #### subsections within each ### section.
    last_sub_by_parent: dict[str, dict] = {}
    for heading in headings:
        if heading["level"] != 4 or not heading["parent_section"]:
            continue
        parent_key = heading["parent_section"].casefold()
        prev_sub = last_sub_by_parent.get(parent_key)
        if prev_sub is not None and prev_sub["normalized_category"] > heading["normalized_category"]:
            misplaced_headings.append({
                "line": heading["line"],
                "level": 4,
                "category": heading["category"],
                "parent_section": heading["parent_section"],
                "issue": "subsection_out_of_order",
                "previous_line": prev_sub["line"],
                "previous_category": prev_sub["category"],
                "reason": (
                    f"Subsection '{heading['category']}' at line {heading['line']} appears after "
                    f"'{prev_sub['category']}' (line {prev_sub['line']}) under '{heading['parent_section']}'."
                ),
            })
        last_sub_by_parent[parent_key] = heading

    # 6. Index vs. body section alignment check (unique first occurrences).
    if index_entries:
        index_order = [item["normalized_title"] for item in index_entries]
        seen_body: list[str] = []
        body_by_norm: dict[str, dict] = {}
        for heading in content_sections:
            norm = heading["normalized_category"]
            if norm not in body_by_norm:
                body_by_norm[norm] = heading
                seen_body.append(norm)

        for idx_item in index_entries:
            if idx_item["normalized_title"] not in body_by_norm:
                misplaced_headings.append({
                    "line": idx_item["line"],
                    "level": 0,
                    "category": idx_item["title"],
                    "issue": "index_missing_heading",
                    "reason": f"Index entry '{idx_item['title']}' at line {idx_item['line']} has no matching ### heading.",
                })

        for norm, heading in body_by_norm.items():
            if norm not in index_order:
                misplaced_headings.append({
                    "line": heading["line"],
                    "level": 3,
                    "category": heading["category"],
                    "issue": "heading_missing_from_index",
                    "reason": f"Heading '{heading['category']}' at line {heading['line']} is missing from ### Index.",
                })

        common_index = [t for t in index_order if t in body_by_norm]
        common_body = [t for t in seen_body if t in index_order]
        if common_index != common_body:
            for pos, body_norm in enumerate(common_body):
                if pos < len(common_index) and body_norm != common_index[pos]:
                    heading = body_by_norm[body_norm]
                    misplaced_headings.append({
                        "line": heading["line"],
                        "level": 3,
                        "category": heading["category"],
                        "issue": "index_order_mismatch",
                        "expected_category_at_position": common_index[pos],
                        "reason": (
                            f"Heading '{heading['category']}' at line {heading['line']} does not match "
                            f"### Index sequence ({common_index})."
                        ),
                    })
                    break

    return {
        "repeated_headings": repeated_headings,
        "misplaced_headings": misplaced_headings,
    }


def check_category_placement(entries: list[dict], subject_evidence: dict[str, dict]) -> dict:
    """Verify entry category placement using subject evidence without keyword-only reclassification."""
    mappings: list[dict] = []
    misplaced_entries: list[dict] = []
    proposed_moves: list[dict] = []

    for entry in entries:
        evidence = subject_evidence.get(entry["url"])
        if evidence is None:
            # Never reclassify entries solely from title/metadata keywords.
            mappings.append({
                **entry,
                "status": "valid",
                "verification": "preserved_no_keyword_reclassification",
                "reason": (
                    f"Preserved in named category '{entry['category']}' (heading line {entry['heading_line']}); "
                    "no contradicting subject evidence and no keyword-only reclassification."
                ),
            })
            continue

        actual_category = evidence["actual_category"]
        if actual_category.casefold() == entry["category"].casefold():
            mappings.append({
                **entry,
                "status": "valid",
                "verification": "confirmed_by_subject_evidence",
                "actual_subject": evidence["actual_subject"],
                "evidence_source": evidence["source"],
                "reason": (
                    f"Placed under '{entry['category']}' (heading line {entry['heading_line']}); "
                    f"confirmed by subject: {evidence['actual_subject']}."
                ),
            })
        else:
            record = {
                **entry,
                "status": "misplaced_entry",
                "verification": "contradicted_by_subject_evidence",
                "actual_subject": evidence["actual_subject"],
                "proposed_category": actual_category,
                "evidence_source": evidence["source"],
                "reason": (
                    f"Entry at line {entry['line']} is listed under '{entry['category']}' "
                    f"(heading line {entry['heading_line']}), but its actual subject is "
                    f"'{evidence['actual_subject']}' ({evidence['source']})."
                ),
            }
            mappings.append(record)
            misplaced_entries.append(record)
            proposed_moves.append({
                "line": entry["line"],
                "name": entry["name"],
                "url": entry["url"],
                "current_category": entry["category"],
                "proposed_category": actual_category,
                "actual_subject": evidence["actual_subject"],
                "evidence_source": evidence["source"],
                "reason": (
                    f"Move from '{entry['category']}' to '{actual_category}' based on actual subject: "
                    f"{evidence['actual_subject']}."
                ),
            })

    return {
        "mappings": mappings,
        "misplaced_entries": misplaced_entries,
        "proposed_moves": proposed_moves,
    }


def analyze_markdown(
    text: str,
    subject_evidence: dict[str, dict],
    target_sections: set[str] | frozenset[str] | None = TARGET_SECTIONS,
) -> dict:
    """Run scoped category-mapping, heading-consistency, and placement checks."""
    parsed = parse_document(text, target_sections=target_sections)
    heading_report = check_headings(parsed["headings"], parsed["index_entries"])
    placement_report = check_category_placement(parsed["entries"], subject_evidence)

    has_issues = bool(
        heading_report["repeated_headings"]
        or heading_report["misplaced_headings"]
        or placement_report["misplaced_entries"]
    )

    return {
        "headings": parsed["headings"],
        "index_entries": parsed["index_entries"],
        "checked_entries_count": len(parsed["entries"]),
        "category_mappings": placement_report["mappings"],
        "repeated_headings": heading_report["repeated_headings"],
        "misplaced_headings": heading_report["misplaced_headings"],
        "misplaced_entries": placement_report["misplaced_entries"],
        "proposed_moves": placement_report["proposed_moves"],
        "catalogue_correction_needed": has_issues,
    }


def check_selected_entries(entries: list[dict], expected_list: list[dict]) -> None:
    """Assert that every selected entry exists at its exact line and category metadata."""
    by_line = {item["line"]: item for item in entries}
    for expected in expected_list:
        line = expected["line"]
        assert line in by_line, f"Missing expected entry at line {line}: {expected['url']}"
        actual = by_line[line]
        for key, value in expected.items():
            assert actual[key] == value, f"Mismatch at line {line} ({key}): {actual[key]!r} != {value!r}"


def _build_ssl_context() -> ssl.SSLContext:
    """Create a default SSL context, falling back to macOS system certs when needed."""
    verify_paths = ssl.get_default_verify_paths()
    if verify_paths.cafile is None:
        macos_cafile = Path("/etc/ssl/cert.pem")
        if macos_cafile.exists():
            return ssl.create_default_context(cafile=str(macos_cafile))
    return ssl.create_default_context()


def live_inspect_entry(url: str, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> dict:
    """Fetch bounded page metadata for a single URL without auto-removing on failure."""
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=_build_ssl_context()))
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": "fpb-r10-t004-check/1.0"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw_bytes = resp.read(MAX_LIVE_READ_BYTES)
            text = raw_bytes.decode("utf-8", errors="replace")
            title_match = TITLE_RE.search(text)
            meta_matches = META_DESC_RE.findall(text)
            return {
                "http_status": resp.status,
                "final_url": resp.geturl(),
                "page_title": html_lib.unescape(title_match.group(1)).strip() if title_match else None,
                "meta_snippets": [html_lib.unescape(m).strip() for m in meta_matches[:3]],
                "action": "keep",
            }
    except urllib.error.HTTPError as err:
        return {
            "http_status": err.code,
            "final_url": err.geturl(),
            "error": str(err),
            "action": "keep_pending_manual_review",
        }
    except (TimeoutError, urllib.error.URLError, ssl.SSLError, OSError) as exc:
        return {
            "http_status": None,
            "final_url": url,
            "error": str(exc),
            "action": "keep_pending_manual_review",
        }


def run_live_checks(observation_date: str | None = None) -> dict:
    """Sequentially inspect ONLY the 2 fixed selected entries with bounded timeout."""
    obs_date = observation_date or date.today().isoformat()
    parsed = parse_document(TARGET_FILE.read_text(encoding="utf-8"), target_sections=TARGET_SECTIONS)
    selected_lines = {item["line"] for item in SELECTED_ENTRIES}
    selected = [entry for entry in parsed["entries"] if entry["line"] in selected_lines]
    check_selected_entries(selected, SELECTED_ENTRIES)

    results = []
    for entry in selected:
        live_info = live_inspect_entry(entry["url"], timeout=DEFAULT_TIMEOUT_SECONDS)
        results.append({
            "line": entry["line"],
            "category": entry["category"],
            "name": entry["name"],
            "url": entry["url"],
            "observed_on": obs_date,
            **live_info,
        })

    return {
        "target_file": str(TARGET_FILE.relative_to(REPO_ROOT)),
        "target_sections": sorted(TARGET_SECTIONS),
        "concurrency": 1,
        "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
        "observed_on": obs_date,
        "results": results,
    }


def build_report(target_path: Path = TARGET_FILE) -> dict:
    """Build the offline report for target file and both offline fixtures."""
    subject_evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    target_report = analyze_markdown(
        target_path.read_text(encoding="utf-8"),
        subject_evidence,
        target_sections=TARGET_SECTIONS,
    )
    selected_lines = {item["line"] for item in SELECTED_ENTRIES}
    selected = [item for item in target_report["category_mappings"] if item["line"] in selected_lines]

    success_report = analyze_markdown(
        (FIXTURES_DIR / "r10-t004-success.md").read_text(encoding="utf-8"),
        subject_evidence,
        target_sections=TARGET_SECTIONS,
    )
    failure_report = analyze_markdown(
        (FIXTURES_DIR / "r10-t004-failure.md").read_text(encoding="utf-8"),
        subject_evidence,
        target_sections=TARGET_SECTIONS,
    )

    return {
        "target_file": str(target_path.relative_to(REPO_ROOT)),
        "target_sections": sorted(TARGET_SECTIONS),
        "selected_entries": selected,
        "target_analysis": target_report,
        "fixture_analyses": {
            "success": success_report,
            "failure": failure_report,
        },
    }


def self_test() -> None:
    """Run offline fixture tests, negative assertions, and target file checks."""
    subject_evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))

    # 1. Success fixture: Index/fences/out-of-scope sections ignored, line numbers retained,
    #    valid categories preserved without keyword-only reclassification.
    success_text = (FIXTURES_DIR / "r10-t004-success.md").read_text(encoding="utf-8")
    success_res = analyze_markdown(success_text, subject_evidence, target_sections=TARGET_SECTIONS)
    assert [item["line"] for item in success_res["category_mappings"]] == [15, 16, 21, 22], (
        f"Unexpected line numbers in success fixture: {success_res['category_mappings']}"
    )
    assert success_res["repeated_headings"] == [], f"Unexpected repeated headings: {success_res['repeated_headings']}"
    assert success_res["misplaced_headings"] == [], f"Unexpected misplaced headings: {success_res['misplaced_headings']}"
    assert success_res["misplaced_entries"] == [], f"Unexpected misplaced entries: {success_res['misplaced_entries']}"
    assert success_res["proposed_moves"] == []
    assert not success_res["catalogue_correction_needed"]

    # Keyword-containing titles must stay in their assigned categories.
    by_line = {item["line"]: item for item in success_res["category_mappings"]}
    assert by_line[16]["category"] == "C++" and by_line[16]["status"] == "valid"
    assert by_line[22]["category"] == "HTML"
    assert by_line[22]["verification"] == "preserved_no_keyword_reclassification"

    # 2. Failure fixture: repeated heading, misplaced headings, and deliberately misplaced entry.
    failure_text = (FIXTURES_DIR / "r10-t004-failure.md").read_text(encoding="utf-8")
    failure_res = analyze_markdown(failure_text, subject_evidence, target_sections=TARGET_SECTIONS)
    assert [item["line"] for item in failure_res["category_mappings"]] == [15, 20, 25], (
        f"Unexpected line numbers in failure fixture: {failure_res['category_mappings']}"
    )
    assert len(failure_res["repeated_headings"]) == 1
    assert failure_res["repeated_headings"][0]["category"] == "HTML"
    assert failure_res["repeated_headings"][0]["lines"] == [18, 23]

    misplaced_heading_issues = {item["issue"]: item for item in failure_res["misplaced_headings"]}
    assert "out_of_alphabetical_order" in misplaced_heading_issues
    assert misplaced_heading_issues["out_of_alphabetical_order"]["line"] == 13
    assert "index_order_mismatch" in misplaced_heading_issues

    assert len(failure_res["misplaced_entries"]) == 1
    misplaced_entry = failure_res["misplaced_entries"][0]
    assert misplaced_entry["line"] == 20
    assert misplaced_entry["category"] == "HTML"
    assert misplaced_entry["proposed_category"] == "Python"
    assert "Python programming fundamentals" in failure_res["proposed_moves"][0]["actual_subject"]
    assert failure_res["catalogue_correction_needed"]

    # Non-misplaced entries in the failure fixture retain their valid categories.
    fail_by_line = {item["line"]: item for item in failure_res["category_mappings"]}
    assert fail_by_line[15]["status"] == "valid"
    assert fail_by_line[25]["status"] == "valid"

    # 3. Failing assertions must raise AssertionError (producing a non-zero exit in __main__).
    failure_triggered = False
    try:
        assert not failure_res["catalogue_correction_needed"]
    except AssertionError:
        failure_triggered = True
    assert failure_triggered, "Expected AssertionError when failure fixture reports issues"

    wrong_line_failed = False
    try:
        check_selected_entries(
            success_res["category_mappings"],
            [{"line": 999, "url": "https://archive.org/details/CSikhiyeiUrduByAjnabiii"}],
        )
    except AssertionError:
        wrong_line_failed = True
    assert wrong_line_failed, "Expected AssertionError on missing/wrong line number"

    # 4. Target file scoped verification.
    target_text = TARGET_FILE.read_text(encoding="utf-8")
    target_res = analyze_markdown(target_text, subject_evidence, target_sections=TARGET_SECTIONS)
    check_selected_entries(target_res["category_mappings"], SELECTED_ENTRIES)
    assert target_res["repeated_headings"] == [], f"Repeated headings in target: {target_res['repeated_headings']}"
    assert target_res["misplaced_headings"] == [], f"Misplaced headings in target: {target_res['misplaced_headings']}"
    assert target_res["misplaced_entries"] == [], f"Misplaced entries in target: {target_res['misplaced_entries']}"
    assert not target_res["catalogue_correction_needed"]
    print("SELF-TEST PASSED")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        try:
            self_test()
        except AssertionError as exc:
            print(f"SELF-TEST FAILED: {exc}", file=sys.stderr)
            sys.exit(1)
    elif "--live" in sys.argv:
        print(json.dumps(run_live_checks(), indent=2, ensure_ascii=False))
    else:
        print(json.dumps(build_report(), indent=2, ensure_ascii=False))
