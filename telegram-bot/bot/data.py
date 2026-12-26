"""
Timetable data loader.

Reads the embedded timetable CSV strings from the TimeMetro repo — the
shared single source of truth is timetable.js (used by index.html and
trip-calculator.html) — and parses them into structured timetable objects.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# Default locations: repo root / timetable.js (single source), with
# index.html kept as a legacy fallback (this package lives in telegram-bot/bot/)
_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_TIMETABLE = _ROOT / "timetable.js"
_DEFAULT_INDEX = _ROOT / "index.html"

_TIMETABLE_PATTERN = {
    "normal": re.compile(r"normal:\s*`(.*?)`", re.DOTALL),
    "holiday": re.compile(r"holiday:\s*`(.*?)`", re.DOTALL),
}

_CSV_PATTERN = {
    "normal": re.compile(r"const\s+csvDataNormal\s*=\s*`(.*?)`;", re.DOTALL),
    "holiday": re.compile(r"const\s+csvDataHoliday\s*=\s*`(.*?)`;", re.DOTALL),
}


@dataclass
class DayTimetable:
    """One day-type timetable (normal or holiday)."""

    stations: list[str]
    direction1_title: str  # e.g. «حرکت از ایستگاه به سمت ایستگاه نور»
    direction2_title: str
    # timetable[i] = (dir1_times, dir2_times); None = no service at that cell
    timetable: list[tuple[list[str | None], list[str | None]]] = field(default_factory=list)

    def times_for_station(self, station_index: int) -> tuple[list[str], list[str]]:
        """Return sorted HH:MM:SS lists for both directions at a station."""
        dir1: list[str] = []
        dir2: list[str] = []
        for d1, d2 in self.timetable:
            if station_index < len(d1) and d1[station_index]:
                dir1.append(d1[station_index])  # type: ignore[arg-type]
            if station_index < len(d2) and d2[station_index]:
                dir2.append(d2[station_index])  # type: ignore[arg-type]
        return dir1, dir2


@dataclass
class MetroData:
    normal: DayTimetable
    holiday: DayTimetable

    @property
    def stations(self) -> list[str]:
        return self.normal.stations

    def day(self, day_type: str) -> DayTimetable:
        if day_type == "holiday":
            return self.holiday
        return self.normal


def _parse_csv(csv_text: str) -> DayTimetable:
    """Parse the embedded CSV exactly like the web app's parseCsvData()."""
    lines = csv_text.strip().split("\n")
    if len(lines) < 4:
        raise ValueError("CSV too short")

    header_line = [c.strip() for c in lines[2].split(",")]
    if "***" not in header_line:
        raise ValueError("CSV separator '***' not found in header row")
    sep = header_line.index("***")
    stations = header_line[:sep]

    title_line = [c.strip() for c in lines[1].split(",")]
    dir1_title = title_line[0]
    dir2_title = title_line[sep + 1]

    timetable: list[tuple[list[str | None], list[str | None]]] = []
    for line in lines[3:]:
        if not line.strip():
            continue
        columns = line.split(",")
        dir1 = [c.strip() or None for c in columns[:sep]]
        dir2 = [c.strip() or None for c in columns[sep + 1 :]]
        if any(dir1) or any(dir2):
            # pad to equal length for safe indexing
            dir1 += [None] * (len(stations) - len(dir1))
            dir2 += [None] * (len(stations) - len(dir2))
            timetable.append((dir1, dir2))

    return DayTimetable(
        stations=stations,
        direction1_title=dir1_title,
        direction2_title=dir2_title,
        timetable=timetable,
    )


def load_metro_data(index_path: Path | None = None) -> MetroData:
    """
    Load and parse both timetables.

    Priority:
      1. explicit index_path argument (legacy — index.html/csvData consts)
      2. repo-root timetable.js (the shared single source of truth)
      3. repo-root index.html (legacy fallback)
      4. bot/timetables.py (serverless Worker — timetable.js is not bundled)
    """
    html: str | None = None
    patterns = _CSV_PATTERN

    if index_path is not None and index_path.exists():
        html = index_path.read_text(encoding="utf-8")
        source = str(index_path)

    if html is None and _DEFAULT_TIMETABLE.exists():
        html = _DEFAULT_TIMETABLE.read_text(encoding="utf-8")
        source = str(_DEFAULT_TIMETABLE)
        patterns = _TIMETABLE_PATTERN

    if html is None and _DEFAULT_INDEX.exists():
        html = _DEFAULT_INDEX.read_text(encoding="utf-8")
        source = str(_DEFAULT_INDEX)

    if html is None:
        try:
            from . import timetables  # auto-generated module
        except ImportError as exc:
            raise FileNotFoundError(
                f"Neither {_DEFAULT_TIMETABLE}, {_DEFAULT_INDEX} nor "
                "bot/timetables.py found. "
                "Run: python tools/generate_timetables.py"
            ) from exc
        html = (
            f"const csvDataNormal = `{timetables.CSV_NORMAL}`;\n"
            f"const csvDataHoliday = `{timetables.CSV_HOLIDAY}`;"
        )
        source = "bot/timetables.py"

    parsed: dict[str, DayTimetable] = {}
    for key, pattern in patterns.items():
        match = pattern.search(html)
        if not match:
            raise FileNotFoundError(
                f"Could not find timetable {key!r} entry in {source}"
            )
        parsed[key] = _parse_csv(match.group(1))

    if parsed["normal"].stations != parsed["holiday"].stations:
        raise ValueError("Station lists differ between normal and holiday timetables")

    return MetroData(normal=parsed["normal"], holiday=parsed["holiday"])
