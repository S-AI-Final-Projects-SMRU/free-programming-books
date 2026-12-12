# Course Checkers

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
```

### Fixtures

- `fixtures/r10-t003-success.md`: Verifies `### Index` and fenced-code links are ignored, source line numbers are retained, and distinct `#fragment` anchors and `?query` parameters are not merged.
- `fixtures/r10-t003-failure.md`: Verifies both exact duplicate URLs and conservative URL-normalization matches are detected with source line numbers and manual-review pairs.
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
