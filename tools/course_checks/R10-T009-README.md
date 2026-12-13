# R10-T009: Access-Requirements Checker (`courses/free-courses-he.md`)

Checker for `courses/free-courses-he.md` (`tools/course_checks/r10-t009.py`).

## Selected Entries

- Line 12 (`### <a id="cpp"></a>C++`): `מבוא לתכנות בשפת C++` — `https://campus.gov.il/course/course-v1-basmach-pc264/`
- Line 17 (`### Python`): `Next.py – הצעד הבא שלך בפייתון` — `https://campus.gov.il/course/course-v1-cs-gov-cs-nextpy102/`
- Line 18 (`### Python`): `network.py לתכנת במרחב הרשת` — `https://campus.gov.il/course/cs-gov-cs-networkpy103-2020-1/`

## Usage

```bash
python3 tools/course_checks/r10-t009.py --self-test
```

Optional live check (sequential, `timeout=10s`, scoped to the 3 selected entries):

```bash
python3 tools/course_checks/r10-t009.py --live --timeout 10
```

## What It Checks

- Scopes parsing to `courses/free-courses-he.md` sections `C++` and `Python` and retains 1-based source line numbers.
- Classifies access requirements (`free_open`, `free_registration_required`, `registration_or_auth_required`, `payment_required`, `unverified`) and cites the official resource URL.
- Never stores credentials (strips `Set-Cookie`, `Authorization`, `Cookie`, and API key headers).
- Labels unavailable, HTTP 404/429/5xx, network-error, or anti-bot/CAPTCHA-gated resources as `unverified` rather than `free` or `broken`, and never recommends link removal from a single automated failure.
- Exits non-zero when any `--self-test` assertion fails.
