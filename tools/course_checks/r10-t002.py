"""Bounded redirect verification checker and self-test for R10-T002."""

from datetime import date
import json
import re
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TARGET_FILE = REPO_ROOT / "casts" / "free-podcasts-screencasts-ru.md"
TARGET_SECTION = "Информационные технологии и безопасность"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
ENTRY_RE = re.compile(r"^\*\s+\[([^\]]+)\]\((https?://[^)\s]+)\)(?:\s+(?:-\s+)?(.+))?$")

DEFAULT_MAX_REQUESTS = 5
DEFAULT_TIMEOUT_SECONDS = 8.0
REDIRECT_CODES = {301, 302, 303, 307, 308}
PERMANENT_REDIRECT_CODES = {301, 308}
LOGIN_PATH_MARKERS = ("/login", "/signin", "/sign-in", "/auth")

SELECTED_ENTRIES = [
    {
        "line": 24,
        "section": TARGET_SECTION,
        "name": "Квант безопасности",
        "url": "https://soundcloud.com/nikita-remezov",
        "metadata": "(Podcast)",
    },
    {
        "line": 25,
        "section": TARGET_SECTION,
        "name": "LinkMeUp",
        "url": "https://linkmeup.ru",
        "metadata": "(Podcast)",
    },
    {
        "line": 26,
        "section": TARGET_SECTION,
        "name": "Noise Security Bit",
        "url": "https://podster.fm/podcasts/noisebit",
        "metadata": "(Podcast)",
    },
]


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Prevent urllib from automatically following redirects so each hop is budgeted."""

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


def live_fetch(url: str, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> tuple[int, str | None]:
    """Fetch a single HTTP hop without following redirects."""
    opener = urllib.request.build_opener(
        _NoRedirectHandler(),
        urllib.request.HTTPSHandler(context=_build_ssl_context()),
    )
    req = urllib.request.Request(
        url,
        method="GET",
        headers={"User-Agent": "fpb-r10-t002-check/1.0"},
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, None
    except urllib.error.HTTPError as err:
        return err.code, err.headers.get("Location")


def parse_entries(text: str, target_section: str | None = TARGET_SECTION) -> list[dict]:
    """Parse markdown resource links scoped to target_section while keeping 1-based lines."""
    entries = []
    in_fence = False
    section = ""

    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if line.startswith("```") or line.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("### "):
            section = line[4:].strip()
            continue
        if section == "Index":
            continue
        if target_section is not None and section != target_section:
            continue

        match = ENTRY_RE.match(line)
        if match:
            entries.append({
                "line": line_no,
                "section": section,
                "name": match.group(1),
                "url": match.group(2),
                "metadata": (match.group(3) or "").strip(),
            })
    return entries


def _is_login_url(url: str) -> bool:
    path = urllib.parse.urlsplit(url).path.lower()
    return any(marker in path for marker in LOGIN_PATH_MARKERS)


def _recommendation(status: str, official_url: str | None, observed_on: str, reason: str) -> dict:
    action_map = {
        "ok": "keep",
        "moved": "update_url",
        "temporary_redirect": "keep_pending_manual_review",
    }
    return {
        "action": action_map.get(status, "keep_pending_manual_review"),
        "official_url": official_url,
        "observed_on": observed_on,
        "reason": reason,
    }


def resolve_redirects(
    url: str,
    fetch_fn,
    max_requests: int = DEFAULT_MAX_REQUESTS,
    observation_date: str | None = None,
) -> dict:
    """Resolve redirect chains within max_requests and classify the outcome."""
    obs_date = observation_date or date.today().isoformat()
    current = url
    seen: set[str] = set()
    chain: list[dict] = []
    saw_permanent_redirect = False

    for hop_index in range(1, max_requests + 1):
        if current in seen:
            return {
                "status": "redirect_loop",
                "final_url": current,
                "requests_used": len(chain),
                "chain": chain,
                "observed_on": obs_date,
                "recommendation": _recommendation(
                    "redirect_loop",
                    None,
                    obs_date,
                    "Redirect loop detected; manual browser check required before any change.",
                ),
            }
        seen.add(current)

        try:
            code, location = fetch_fn(current)
        except (TimeoutError, socket.timeout):
            return {
                "status": "timeout",
                "final_url": current,
                "requests_used": len(chain),
                "chain": chain,
                "observed_on": obs_date,
                "recommendation": _recommendation(
                    "timeout",
                    None,
                    obs_date,
                    "Automated request timed out; do not remove based on a single failure.",
                ),
            }
        except (urllib.error.URLError, ssl.SSLError, OSError) as exc:
            return {
                "status": "transient_failure",
                "final_url": current,
                "requests_used": len(chain),
                "chain": chain,
                "observed_on": obs_date,
                "error": str(exc),
                "recommendation": _recommendation(
                    "transient_failure",
                    None,
                    obs_date,
                    "Network/TLS error encountered; keep pending manual review.",
                ),
            }

        chain.append({
            "hop": hop_index,
            "url": current,
            "status_code": code,
            "location": location,
        })

        if code in REDIRECT_CODES and location:
            if code in PERMANENT_REDIRECT_CODES:
                saw_permanent_redirect = True
            next_url = urllib.parse.urljoin(current, location)
            if next_url in seen:
                return {
                    "status": "redirect_loop",
                    "final_url": next_url,
                    "requests_used": len(chain),
                    "chain": chain,
                    "observed_on": obs_date,
                    "recommendation": _recommendation(
                        "redirect_loop",
                        None,
                        obs_date,
                        "Redirect loop detected; manual browser check required before any change.",
                    ),
                }
            current = next_url
            continue

        if code == 200:
            if _is_login_url(current):
                return {
                    "status": "login_wall",
                    "final_url": current,
                    "requests_used": len(chain),
                    "chain": chain,
                    "observed_on": obs_date,
                    "recommendation": _recommendation(
                        "login_wall",
                        None,
                        obs_date,
                        "Redirected to a login/auth endpoint; manual browser review required.",
                    ),
                }
            if len(chain) == 1:
                return {
                    "status": "ok",
                    "final_url": current,
                    "requests_used": len(chain),
                    "chain": chain,
                    "observed_on": obs_date,
                    "recommendation": _recommendation(
                        "ok",
                        current,
                        obs_date,
                        "URL returned HTTP 200 OK directly.",
                    ),
                }
            if saw_permanent_redirect:
                return {
                    "status": "moved",
                    "final_url": current,
                    "requests_used": len(chain),
                    "chain": chain,
                    "observed_on": obs_date,
                    "recommendation": _recommendation(
                        "moved",
                        current,
                        obs_date,
                        "Permanent redirect resolved to canonical official URL.",
                    ),
                }
            return {
                "status": "temporary_redirect",
                "final_url": current,
                "requests_used": len(chain),
                "chain": chain,
                "observed_on": obs_date,
                "recommendation": _recommendation(
                    "temporary_redirect",
                    current,
                    obs_date,
                    "Temporary redirect resolved to HTTP 200; confirm permanence manually.",
                ),
            }

        if code in (401, 403):
            return {
                "status": "login_wall",
                "final_url": current,
                "requests_used": len(chain),
                "chain": chain,
                "observed_on": obs_date,
                "recommendation": _recommendation(
                    "login_wall",
                    None,
                    obs_date,
                    f"HTTP {code} authorization/access wall; never auto-remove.",
                ),
            }

        if code == 429 or code >= 500:
            return {
                "status": "transient_failure",
                "final_url": current,
                "requests_used": len(chain),
                "chain": chain,
                "observed_on": obs_date,
                "recommendation": _recommendation(
                    "transient_failure",
                    None,
                    obs_date,
                    f"Transient HTTP {code} response; never auto-remove.",
                ),
            }

        return {
            "status": "http_error",
            "final_url": current,
            "requests_used": len(chain),
            "chain": chain,
            "observed_on": obs_date,
            "recommendation": _recommendation(
                "http_error",
                None,
                obs_date,
                f"HTTP {code} response; keep pending manual browser check.",
            ),
        }

    return {
        "status": "budget_exceeded",
        "final_url": current,
        "requests_used": len(chain),
        "chain": chain,
        "observed_on": obs_date,
        "recommendation": _recommendation(
            "budget_exceeded",
            None,
            obs_date,
            f"Exceeded bounded request budget ({max_requests}); manual check required.",
        ),
    }


def make_fixture_fetcher(responses: dict[str, dict]):
    """Build a deterministic offline fetch function backed by fixture response data."""
    def _fetch(url: str) -> tuple[int, str | None]:
        spec = responses.get(url)
        if spec is None:
            raise AssertionError(f"Unexpected fixture URL requested: {url}")
        if spec.get("error") == "timeout":
            raise TimeoutError(f"Simulated timeout for {url}")
        if spec.get("error") == "network":
            raise urllib.error.URLError(f"Simulated network error for {url}")
        return int(spec["status_code"]), spec.get("location")
    return _fetch


def check_selected_entries(entries: list[dict], expected_list: list[dict]) -> None:
    """Assert that every selected entry exists at its exact line and metadata."""
    by_line = {item["line"]: item for item in entries}
    for expected in expected_list:
        line = expected["line"]
        assert line in by_line, f"Missing expected entry at line {line}: {expected['url']}"
        actual = by_line[line]
        for key, value in expected.items():
            assert actual[key] == value, f"Mismatch at line {line} ({key}): {actual[key]!r} != {value!r}"


def build_offline_report(observation_date: str = "2026-12-11") -> dict:
    """Run scoped target parsing plus offline fixture redirect classifications."""
    responses = json.loads((FIXTURES_DIR / "r10-t002-responses.json").read_text(encoding="utf-8"))
    fetcher = make_fixture_fetcher(responses)

    success_entries = parse_entries((FIXTURES_DIR / "r10-t002-success.md").read_text(encoding="utf-8"))
    failure_entries = parse_entries((FIXTURES_DIR / "r10-t002-failure.md").read_text(encoding="utf-8"))

    fixture_results = []
    for group_name, items in (("success", success_entries), ("failure", failure_entries)):
        for entry in items:
            result = resolve_redirects(entry["url"], fetcher, observation_date=observation_date)
            fixture_results.append({
                "fixture": group_name,
                "line": entry["line"],
                "name": entry["name"],
                "url": entry["url"],
                **result,
            })

    target_entries = parse_entries(TARGET_FILE.read_text(encoding="utf-8"))
    selected_lines = {item["line"] for item in SELECTED_ENTRIES}
    selected = [entry for entry in target_entries if entry["line"] in selected_lines]

    return {
        "target_file": str(TARGET_FILE.relative_to(REPO_ROOT)),
        "target_section": TARGET_SECTION,
        "max_requests_budget": DEFAULT_MAX_REQUESTS,
        "selected_entries": selected,
        "section_entries_count": len(target_entries),
        "fixture_results": fixture_results,
    }


def run_live_checks(observation_date: str | None = None) -> dict:
    """Run sequential bounded live checks on ONLY the fixed selected entries."""
    obs_date = observation_date or date.today().isoformat()
    target_entries = parse_entries(TARGET_FILE.read_text(encoding="utf-8"))
    selected_lines = {item["line"] for item in SELECTED_ENTRIES}
    selected = [entry for entry in target_entries if entry["line"] in selected_lines]
    check_selected_entries(selected, SELECTED_ENTRIES)

    results = []
    for entry in selected:
        outcome = resolve_redirects(
            entry["url"],
            live_fetch,
            max_requests=DEFAULT_MAX_REQUESTS,
            observation_date=obs_date,
        )
        results.append({
            "line": entry["line"],
            "section": entry["section"],
            "name": entry["name"],
            "url": entry["url"],
            **outcome,
        })

    return {
        "target_file": str(TARGET_FILE.relative_to(REPO_ROOT)),
        "target_section": TARGET_SECTION,
        "concurrency": 1,
        "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
        "max_requests_budget": DEFAULT_MAX_REQUESTS,
        "observed_on": obs_date,
        "results": results,
    }


def self_test() -> None:
    """Run offline fixture tests, negative assertion checks, and target file verification."""
    responses = json.loads((FIXTURES_DIR / "r10-t002-responses.json").read_text(encoding="utf-8"))
    fetcher = make_fixture_fetcher(responses)
    fixed_date = "2026-12-11"

    # 1. Success fixture: scoped section parsing, Index/fences/other sections ignored, 200 and 301->200 classified.
    success_entries = parse_entries((FIXTURES_DIR / "r10-t002-success.md").read_text(encoding="utf-8"))
    assert [item["line"] for item in success_entries] == [14, 15], (
        f"Unexpected line numbers in success fixture: {success_entries}"
    )
    ok_res = resolve_redirects(success_entries[0]["url"], fetcher, observation_date=fixed_date)
    assert ok_res["status"] == "ok", f"Expected ok, got {ok_res}"
    assert ok_res["final_url"] == "https://example.org/direct-ok"
    assert ok_res["recommendation"]["action"] == "keep"
    assert ok_res["observed_on"] == fixed_date

    moved_res = resolve_redirects(success_entries[1]["url"], fetcher, observation_date=fixed_date)
    assert moved_res["status"] == "moved", f"Expected moved, got {moved_res}"
    assert moved_res["final_url"] == "https://official.example.org/show"
    assert moved_res["recommendation"]["action"] == "update_url"
    assert moved_res["recommendation"]["official_url"] == "https://official.example.org/show"
    assert moved_res["recommendation"]["observed_on"] == fixed_date

    # 2. Failure fixture: redirect_loop, timeout, transient_failure, login_wall, budget_exceeded.
    failure_entries = parse_entries((FIXTURES_DIR / "r10-t002-failure.md").read_text(encoding="utf-8"))
    assert [item["line"] for item in failure_entries] == [8, 9, 10, 11, 12], (
        f"Unexpected line numbers in failure fixture: {failure_entries}"
    )

    expected_statuses = [
        ("redirect_loop", "keep_pending_manual_review"),
        ("timeout", "keep_pending_manual_review"),
        ("transient_failure", "keep_pending_manual_review"),
        ("login_wall", "keep_pending_manual_review"),
        ("budget_exceeded", "keep_pending_manual_review"),
    ]
    for entry, (exp_status, exp_action) in zip(failure_entries, expected_statuses):
        res = resolve_redirects(entry["url"], fetcher, max_requests=5, observation_date=fixed_date)
        assert res["status"] == exp_status, f"Expected {exp_status} for {entry['url']}, got {res}"
        assert res["recommendation"]["action"] == exp_action
        assert res["requests_used"] <= 5

    # 3. Failing assertions must raise AssertionError (causing non-zero exit in __main__).
    loop_failed = False
    try:
        loop_res = resolve_redirects(failure_entries[0]["url"], fetcher, observation_date=fixed_date)
        assert loop_res["status"] == "ok"
    except AssertionError:
        loop_failed = True
    assert loop_failed, "Expected AssertionError when asserting redirect_loop is ok"

    wrong_line_failed = False
    try:
        check_selected_entries(success_entries, [{"line": 999, "url": "https://example.org/direct-ok"}])
    except AssertionError:
        wrong_line_failed = True
    assert wrong_line_failed, "Expected AssertionError on wrong line number"

    # 4. Target file scoped parsing and selected entries check.
    target_entries = parse_entries(TARGET_FILE.read_text(encoding="utf-8"))
    assert all(entry["section"] == TARGET_SECTION for entry in target_entries)
    check_selected_entries(target_entries, SELECTED_ENTRIES)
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
        print(json.dumps(build_offline_report(), indent=2, ensure_ascii=False))
