"""Money-handling modules must not use float arithmetic. A guard so the rule stays true."""

import re
from pathlib import Path

import bestcart

ROOT = Path(bestcart.__file__).parent
MONEY_FILES = [
    "money.py",
    "models.py",
    "pricing.py",
    "agent/explain.py",
    "agent/rank.py",
    "offers/extract.py",
    "realdata/instamart.py",
    "api/schemas.py",
    "api/app.py",
    "db/records.py",
    "db/tables.py",
    "db/store.py",
    "mcp_server/tools.py",
    "mcp_server/server.py",
    "tracing.py",
]
FLOATY = re.compile(r"float\(|(?<!/)/\s*100\b|:\.\d+f")


def test_the_pattern_can_fail() -> None:
    assert FLOATY.search("return round(float(token) * 100)")
    assert FLOATY.search('return f"Rs {paise / 100:.2f}"')
    assert not FLOATY.search("whole = total // 100")


def test_money_modules_use_no_float_arithmetic() -> None:
    offenders = []
    for name in MONEY_FILES:
        text = (ROOT / name).read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), start=1):
            if FLOATY.search(line):
                offenders.append(f"{name}:{number}: {line.strip()}")
    assert offenders == []
