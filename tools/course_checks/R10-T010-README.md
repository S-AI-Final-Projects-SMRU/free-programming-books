# R10-T010: Repeatable Maintenance Pass (`books/free-programming-books-el.md`)

Scoped maintenance checker for `books/free-programming-books-el.md` (`tools/course_checks/r10-t010.py`).

## Selected Entries

- Line 19 (`### C`): `Διαδικαστικός προγραμματισμός` — `https://repository.kallipos.gr/handle/11419/1346` (updated from redirecting `https://repository.kallipos.gr/bitstream/11419/1346/3/00_master%20document_KOY.pdf`)
- Line 20 (`### C`): `Μια σύγχρονη προσέγγιση στη γλώσσα C` — `https://repository.kallipos.gr/handle/11419/11683`
- Line 25 (`### <a id="csharp"></a>C\#`): `Επίλυση προβλημάτων με τη γλώσσα C#` — `https://repository.kallipos.gr/handle/11419/9349`

## Usage

Run the deterministic offline self-test:

```bash
python3 tools/course_checks/r10-t010.py --self-test
```

Generate the scoped offline report:

```bash
python3 tools/course_checks/r10-t010.py
```

Optional sequential live check (`timeout=10s`, scoped to the 3 selected entries):

```bash
python3 tools/course_checks/r10-t010.py --live --timeout 10
```

Verify non-zero exit on failing assertion:

```bash
python3 tools/course_checks/r10-t010.py --simulate-failing-assertion
```

## What It Checks

- Scopes parsing to `books/free-programming-books-el.md` sections `C` and `C\#` and retains 1-based source line numbers (`19`, `20`, `25`).
- Separates `observed_facts` (HTTP status, redirect chain, final URL, content type, page title, detected CC license, errors) from `recommendations` (`classification`, `action`, `recommended_url`, `remove_recommended`, `reason`) and includes `before_after` metadata with `manual_decision`.
- Produces deterministic JSON output from identical offline fixtures.
- Never recommends link removal solely because a single automated request failed (404, 429, 5xx, or timeout are classified as `unverified` with `remove_recommended: false`).
- Strips sensitive headers (`Set-Cookie`, `Cookie`, `Authorization`, `X-Api-Key`) and exits non-zero when any assertion fails.
