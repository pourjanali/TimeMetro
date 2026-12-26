"""
Generate bot/timetables.py from timetable.js.

The Cloudflare Worker cannot read timetable.js at runtime (it is not bundled),
so we embed the CSV strings in a Python module. Run this after updating
the normal / holiday timetable strings in timetable.js (the shared single
source used by index.html and trip-calculator.html):

    python tools/generate_timetables.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "timetable.js"
OUT = ROOT / "telegram-bot" / "bot" / "timetables.py"

PATTERNS = {
    "CSV_NORMAL": re.compile(r"normal:\s*`(.*?)`", re.DOTALL),
    "CSV_HOLIDAY": re.compile(r"holiday:\s*`(.*?)`", re.DOTALL),
}


def main() -> int:
    html = INDEX.read_text(encoding="utf-8")
    blocks: dict[str, str] = {}
    for name, pattern in PATTERNS.items():
        m = pattern.search(html)
        if not m:
            print(f"ERROR: {name} pattern not found in {INDEX}", file=sys.stderr)
            return 1
        blocks[name] = m.group(1)

    # triple-quote safely: CSV has no backticks; escape any just in case
    def fence(s: str) -> str:
        if '"""' in s:
            raise ValueError("CSV contains triple quotes; cannot embed")
        return f'"""\n{s}"""'

    content = (
        '"""AUTO-GENERATED from timetable.js — do not edit by hand.\n'
        "Regenerate with: python tools/generate_timetables.py\n"
        '"""\n\n'
        f"CSV_NORMAL = {fence(blocks['CSV_NORMAL'])}\n\n"
        f"CSV_HOLIDAY = {fence(blocks['CSV_HOLIDAY'])}\n"
    )
    OUT.write_text(content, encoding="utf-8")
    print(f"Wrote {OUT} ({len(content)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
