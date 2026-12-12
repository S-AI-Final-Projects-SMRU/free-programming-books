# R10-T001 Checker (`r10-t001.py`)

Minimal Python 3 standard-library parser and self-test checker for `casts/free-podcasts-screencasts-es.md`.

## Selected Entries

| Line | Category | Display Name | URL | Metadata |
| --- | --- | --- | --- | --- |
| 15 | Bases de Datos | Conceptos fundamentales: Bases de datos relacionales | https://www.youtube.com/playlist?list=PLzSFZWTjelbJ01UciHPAWTqUFWesoGr9A | Programación y más (screencast) |
| 20 | Ciencia de Datos | BigDateame | https://open.spotify.com/show/0aikWOJmQMglEmbmbHqv4q | Iker Gómez García (podcast) |
| 21 | Ciencia de Datos | DataFuturologyEspanol | https://podcasts.apple.com/es/podcast/data-futurology-espa%C3%B1ol/id1523527265 | Felipe Flores (podcast) |

## Usage

Run the self-test (exits non-zero on assertion failure):

```bash
python3 tools/course_checks/r10-t001.py --self-test
```

Print the extracted selected entries as JSON:

```bash
python3 tools/course_checks/r10-t001.py
```

## Fixtures

- `fixtures/r10-t001-success.md`: Verifies that `### Index` links and fenced-code fake links are ignored, URL `#fragment` parts are preserved, and source line numbers are retained.
- `fixtures/r10-t001-failure.md`: Verifies that malformed/non-URL entries are rejected and failing assertions produce a non-zero exit.

---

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
