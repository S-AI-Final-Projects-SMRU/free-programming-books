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

## R10-T002 Checker (`r10-t002.py`)

Bounded redirect verification parser and self-test checker for `casts/free-podcasts-screencasts-ru.md` (`### Информационные технологии и безопасность`).

### Selected Entries

| Line | Section | Title | Current URL | Original URL & Verification Outcome |
| --- | --- | --- | --- | --- |
| 24 | Информационные технологии и безопасность | Квант безопасности | `https://soundcloud.com/nikita-remezov` | Unchanged (`https://soundcloud.com/nikita-remezov`): automated curl and browser checks timed out on the local network; kept per "no removal on single automated failure". |
| 25 | Информационные технологии и безопасность | LinkMeUp | `https://linkmeup.ru` | Updated from `http://linkmeup.ru`: plain HTTP hit a local network 403 filter, while `https://linkmeup.ru` serves HTTP 200 (`Домашняя - linkmeup`, HSTS `max-age=63072000`, canonical `https://linkmeup.ru/`), verified in browser and curl (`CONTRIBUTING.md` prefers `https`). |
| 26 | Информационные технологии и безопасность | Noise Security Bit | `https://podster.fm/podcasts/noisebit` | Updated from `https://noisebit.podster.fm`: `301` permanent redirect to `https://podster.fm/podcasts/noisebit` (`200 OK`, active podcast page), verified in browser and curl. |

### Behavior

- Scopes markdown parsing to `casts/free-podcasts-screencasts-ru.md` and section `### Информационные технологии и безопасность` (ignoring `### Index`, fenced code blocks, and other sections) while retaining 1-based source line numbers.
- Resolves redirects with a bounded request budget (`max_requests = 5`) and distinguishes `ok` (`200`), `moved` (`301`/`308` -> `200`), `temporary_redirect` (`302`/`303`/`307` -> `200`), `redirect_loop`, `timeout`, `transient_failure` (`429`/`5xx`/network errors), `login_wall` (`401`/`403`/login endpoints), and `budget_exceeded`.
- Never recommends deleting a resource on a single automated failure (`keep_pending_manual_review`).
- Live mode (`--live`) checks only the fixed 3 selected entries sequentially (`concurrency = 1`, `timeout = 8.0s`) and records `final_url` and `observed_on`.

### Usage

Run the offline self-test (exits non-zero on assertion failure):

```bash
python3 tools/course_checks/r10-t002.py --self-test
```

Print the offline fixture and target-entry report JSON:

```bash
python3 tools/course_checks/r10-t002.py
```

Run the bounded live check on the 3 selected entries:

```bash
python3 tools/course_checks/r10-t002.py --live
```

### Fixtures

- `fixtures/r10-t002-success.md`: Verifies scoped parsing (ignores `### Index`, fenced code blocks, and out-of-scope sections), 1-based line retention, `200` (`ok`), and `301 -> 200` (`moved`).
- `fixtures/r10-t002-failure.md`: Verifies classification of `redirect_loop`, `timeout`, `transient_failure`, `login_wall`, and `budget_exceeded` without recommending removal.
- `fixtures/r10-t002-responses.json`: Deterministic offline hop responses for the success and failure fixtures.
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
