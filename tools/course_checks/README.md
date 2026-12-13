# Course Checkers
# Course Checks

## R10-T001 Checker (`r10-t001.py`)

Minimal Python 3 standard-library parser and self-test checker for `casts/free-podcasts-screencasts-es.md`.

### Selected Entries

| Line | Category | Display Name | URL | Metadata |
| --- | --- | --- | --- | --- |
| 15 | Bases de Datos | Conceptos fundamentales: Bases de datos relacionales | https://www.youtube.com/playlist?list=PLzSFZWTjelbJ01UciHPAWTqUFWesoGr9A | Programación y más (screencast) |
| 20 | Ciencia de Datos | BigDateame | https://open.spotify.com/show/0aikWOJmQMglEmbmbHqv4q | Iker Gómez García (podcast) |
| 21 | Ciencia de Datos | DataFuturologyEspanol | https://podcasts.apple.com/es/podcast/data-futurology-espa%C3%B1ol/id1523527265 | Felipe Flores (podcast) |

### Usage

Run the self-test (exits non-zero on assertion failure):

```bash
python3 tools/course_checks/r10-t001.py --self-test
```

Print the extracted selected entries as JSON:

```bash
python3 tools/course_checks/r10-t001.py
```

### Fixtures

- `fixtures/r10-t001-success.md`: Verifies that `### Index` links and fenced-code fake links are ignored, URL `#fragment` parts are preserved, and source line numbers are retained.
- `fixtures/r10-t001-failure.md`: Verifies that malformed/non-URL entries are rejected and failing assertions produce a non-zero exit.

---

## R10-T003 Checker (`r10-t003.py`)

Minimal Python 3 standard-library duplicate-detection parser and self-test checker for `books/free-programming-books-sk.md`.

### Selected Entries

| Line | Section | Subsection | Title | URL | Metadata |
| --- | --- | --- | --- | --- | --- |
| 15 | Language Agnostic | Právo | Zodpovednosť na internete | `https://knihy.nic.cz` | Zodpovednosť na internete (PDF) |
| 20 | Language Agnostic | Všeobecné programovanie | Malá kniha programovania | `https://greenie.elist.sk/knihy/html/mala-kniha-programovania.html` | Stanislav Hoferek (HTML) |
| 25 | Operačné systémy | — | Linux ako niečo navyše | `https://greenie.elist.sk/knihy/linux-ako-nieco-navyse.pdf` | Stanislav Hoferek (PDF) |

### Behavior

- Scopes parsing to `books/free-programming-books-sk.md` (ignoring `### Index` and fenced code blocks) while retaining 1-based source line numbers.
- Groups exact duplicate URLs and conservative URL-normalization matches (scheme case / `http` vs `https`, lowercase host, default ports `:80`/`:443`, trailing slash).
- Keeps query parameters and non-empty `#fragment` anchors distinct so query-dependent resources and distinct anchors are never merged.
- Emits `manual_review_required: true` pairs for any duplicate candidates; makes no catalogue edits unless evidence requires one (`books/free-programming-books-sk.md` has 0 duplicates).

### Usage

Run the self-test (exits non-zero on assertion failure):

```bash
python3 tools/course_checks/r10-t003.py --self-test
```

Print the duplicate-detection JSON report:

```bash
python3 tools/course_checks/r10-t003.py
# R10-T005 Metadata Verification Checker

Checker: `tools/course_checks/r10-t005.py`  
Target file: `courses/free-courses-ta.md` (sections `AI` and `Android`)

## Selected Entries

1. **AI Tutorials in Tamil** — `https://www.youtube.com/playlist?list=PLLHRrAfRqTbPbodOKyV6QeEOMx8KaBiSm`
2. **Artificial Intelligence Course for Beginners in Tamil** — `https://www.youtube.com/playlist?list=PLMn73l82HB5B9oMtKeAexWVdXLRL_BChV`
3. **Android In Tamil 2019** — `https://youtube.com/playlist?list=PL4unWLKFsZfcGBja19mrwodNm6AyzZk2B`

## Usage

```bash
python3 tools/course_checks/r10-t005.py --self-test
python3 tools/course_checks/r10-t005.py --json
## R10-T004 Checker (`r10-t004.py`)

Category-placement and heading-consistency checker and self-test for `books/free-programming-books-ur.md` (scoped to `### <a id="cplusplus"></a>C++` and `### HTML`).

### Selected Entries

| Line | Heading Line | Category | Title | URL | Metadata | Verification Outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 10 | 8 | C++ | C++ Sikhiyei (Urdu) | `https://archive.org/details/CSikhiyeiUrduByAjnabiii` | `Ajnabiii (PDF, HTML)&rlm;` | Valid placement: Internet Archive metadata confirms `"C++ full in Urdu. Very best informative book"`. |
| 15 | 13 | HTML | HTML In Urdu Complete Tutorial Learning Book | `https://www.eislamicbook.com/html-in-urdu-complete-tutorial-learning-book/` | `Abid Bashir (Translated)&rlm;` | Valid category (`HTML`) for an Urdu HTML tutorial book by Abid Bashir. Note: live request on `2026-12-12` redirected (`301` -> `https://eislamicbook.com/...`) to a missing page (`404`); kept unchanged per "no removal on single automated failure" and category-consistency scope. |

### Behavior

- Scopes entry mapping to `books/free-programming-books-ur.md` and target sections `C++` and `HTML` (ignoring `### Index` bullets, fenced code blocks, and out-of-scope sections) while retaining 1-based source line numbers.
- Strips inline `<a id="..."></a>` heading anchors to normalize category names (`### <a id="cplusplus"></a>C++` -> `C++`) while keeping raw headings and anchor IDs.
- Flags repeated headings (`###` across the file and `####` within a section) and misplaced headings (alphabetical order violations, orphan `####` subsections, `### Index` appearing after content sections, or `### Index` vs. body order mismatches).
- Checks entry placement using explicit `subject_evidence` records (`r10-t004-subject-evidence.json`) rather than reclassifying entries solely from title keywords; proposed moves cite the resource's actual subject.
- Optional `--live` mode checks only the 2 fixed selected entries sequentially (`concurrency = 1`, `timeout = 8.0s`) without modifying or removing any entry on a single failure.

### Usage

Run the offline self-test (exits non-zero on assertion failure):

```bash
python3 tools/course_checks/r10-t004.py --self-test
```

Print the offline target and fixture report JSON:

```bash
python3 tools/course_checks/r10-t004.py
```

Run the bounded live metadata inspection on the 2 selected entries:

```bash
python3 tools/course_checks/r10-t004.py --live
```

### Fixtures

- `fixtures/r10-t003-success.md`: Verifies `### Index` and fenced-code links are ignored, source line numbers are retained, and distinct `#fragment` anchors and `?query` parameters are not merged.
- `fixtures/r10-t003-failure.md`: Verifies both exact duplicate URLs and conservative URL-normalization matches are detected with source line numbers and manual-review pairs.
- `fixtures/r10-t004-success.md`: Verifies scoped parsing (ignores `### Index`, fenced code blocks, and `### Python`), 1-based line retention, valid anchor-stripped headings, and preservation of keyword-containing titles (`C++ for Python Developers`, `HTML5 and JavaScript Primer`) without keyword-only reclassification.
- `fixtures/r10-t004-failure.md`: Verifies detection of repeated headings (`HTML` at lines 18 and 23), misplaced headings (`C++` after `Python`, plus `### Index` order mismatch), and a deliberately misplaced entry (`Learn Python Step by Step` at line 20 under `HTML`) with a proposed move citing its actual subject.
- `fixtures/r10-t004-subject-evidence.json`: Deterministic offline subject evidence for the selected target entries and fixture test cases.
# R10-T006 Course Checker (`courses/free-courses-si.md`)

Offline-first parser and validator for the selected Sinhala course entries in `courses/free-courses-si.md`.

## Selected Entries

- **Data Structures and Algorithms | Sinhala** — `https://www.youtube.com/playlist?list=PL495mke12zYDIwsabzb61OLdBpg3QDcXg`
- **Deep Learning Tutorial | Sinhala** — `https://www.youtube.com/playlist?list=PL495mke12zYBLz2j_RoYbIltaYxvaTd9k`
- **Machine Learning Tutorial | Sinhala** — `https://www.youtube.com/playlist?list=PL495mke12zYDHN9ONfcal1eQfo8VqmOgu`

## Usage

Run offline self-tests (exits non-zero on any assertion failure):

```bash
python3 tools/course_checks/r10-t006.py --self-test
```

Optionally save the JSON report:

```bash
python3 tools/course_checks/r10-t006.py --self-test --output work/R10-T006/self_test_report.json
```
