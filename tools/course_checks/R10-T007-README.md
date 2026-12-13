# R10-T007: Failure Classification Checker

Checker for `books/free-programming-books-te.md` (`tools/course_checks/r10-t007.py`).

## Selected Entries

- Line 12: `Books - Telugu` — `https://sites.google.com/nptel.iitm.ac.in/translated-ebook/telugu`
- Line 17: `Introduction to C | Telugu` — `https://www.computerintelugu.com/2012/11/cmenu.html`
- Line 22: `Core Java in Telugu | Java Programming` — `https://www.youtube.com/playlist?list=PLz8gl4BEGkEGYXNZrIRHJUSoxS_FPBrDy`

## Usage

```bash
python3 tools/course_checks/r10-t007.py --self-test
```

- Distinguishes `success`, `success_get_fallback` (HEAD 405/501 -> GET 200), `missing_resource` (404/410), `rate_limited` (429), `forbidden` (403), `timeout`, and `dns_failure`.
- Recommends removal only when `missing_resource` is manually confirmed (`manually_confirmed_missing=true`).
- Exits non-zero if any `--self-test` assertion fails.
