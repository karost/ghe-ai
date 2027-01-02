# Job 001: date parser

**Goal:** `parse_date(text)` in `date_parser.py` reads a `YYYY-MM-DD` string and returns a `datetime.date`.

**Not doing:** other formats, times, time zones.

**Errors:** an impossible date or wrong format raises `ValueError`.

**Done when:** `python -m pytest test_date_parser.py` passes, including:

| Input | Expected |
|---|---|
| `2028-02-29` | accepted |
| `2027-02-29` | `ValueError` |
| `2027-13-01` | `ValueError` |
| `01/02/2027` | `ValueError` |

**Needs:** pytest in the project’s virtual environment.
