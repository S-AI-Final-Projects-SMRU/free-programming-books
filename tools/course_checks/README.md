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
