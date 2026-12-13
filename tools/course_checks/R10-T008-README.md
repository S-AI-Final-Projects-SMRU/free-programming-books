# R10-T008: Formatting, Heading Hierarchy, and Ordering Checker

Checker for `more/free-programming-interactive-tutorials-ru.md` (`tools/course_checks/r10-t008.py`).

## Selected Entries

- Line 14 (`### Веб-разработка`): `Учитесь веб-разработке бесплатно!` — `http://codenamecrud.ru`
- Line 15 (`### Веб-разработка`): `Open source воркшопы` — `https://nodeschool.io/ru`
- Line 20 (`### Облачные вычисления`): `Microsoft Certified: Azure Fundamentals` — `https://docs.microsoft.com/ru-ru/learn/certifications/azure-fundamentals/`

## Usage

```bash
python3 tools/course_checks/r10-t008.py --self-test
```

## What It Checks

- Retains source line numbers for all parsed entries and validation diagnostics.
- Validates Markdown link syntax (`* [Title](url)` with no space between `]` and `(`, optional ` - Creator` suffix, no URL shorteners).
- Validates heading hierarchy (`###` sections, `####` subsections only under `###`) and spacing rules (`1` blank line after heading, `0` between links, `2` between sections, trailing newline).
- Enforces Russian-locale alphabetical ordering (`ru` collation: Cyrillic before Latin) and outputs proposed ordering for out-of-order fixtures.
- Preserves valid non-English (Cyrillic) text and Markdown links; never recommends removing a link solely because a single automated request failed.
- Exits non-zero if any `--self-test` assertion fails.
