"""
Schedule logic: day-type detection and next-train calculations.

Day type:
  - Thursday, Friday and dates in holidays.json -> holiday
  - fixed Solar-Hijri public holidays           -> holiday
  - otherwise                                   -> normal
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import jdatetime

_HOLIDAYS_FILE = Path(__file__).resolve().parent.parent / "holidays.json"

# Tehran is permanently UTC+3:30 (Iran abolished DST in 2023).
# A fixed offset keeps Workers/CI/dev machines consistent without tzdata.
TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))


def tehran_now() -> datetime:
    """Current date-time in Tehran (aware, UTC+3:30)."""
    return datetime.now(TEHRAN_TZ)


def tehran_today() -> date:
    """Today's calendar date in Tehran."""
    return tehran_now().date()

# Fixed Solar-Hijri (Jalali) public holidays: (month, day)
# Nowruz (1–4 Farvardin), 12 Farvardin, 13 Farvardin,
# 22 Ordibehesht, 14+15 Khordad, 22 Bahman, 29 Esfand.
_FIXED_JALALI_HOLIDAYS: set[tuple[int, int]] = {
    (1, 1), (1, 2), (1, 3), (1, 4),
    (1, 12), (1, 13),
    (2, 22),
    (3, 14), (3, 15),
    (11, 22),
    (12, 29),
}


@lru_cache(maxsize=1)
def _load_extra_holidays() -> frozenset[date]:
    """Extra holidays from holidays.json — cached: read once per process."""
    try:
        raw = json.loads(_HOLIDAYS_FILE.read_text(encoding="utf-8"))
        return frozenset(
            date.fromisoformat(d)
            for d in raw.get("dates", [])
            if isinstance(d, str)
        )
    except (OSError, ValueError, KeyError):
        return frozenset()


def is_holiday(day: date) -> bool:
    """True if the given date is a holiday (Thursday, Friday, fixed, or extra list)."""
    if day.weekday() in (3, 4):  # Thursday, Friday
        return True
    if day in _load_extra_holidays():
        return True
    sh = jdatetime.date.fromgregorian(date=day)
    return (sh.month, sh.day) in _FIXED_JALALI_HOLIDAYS


def day_type_for(day: date) -> str:
    return "holiday" if is_holiday(day) else "normal"


def now_hhmmss() -> str:
    return tehran_now().strftime("%H:%M:%S")


def minutes_remaining(train_time: str, now: datetime | None = None) -> int:
    """Minutes until train_time (HH:MM:SS) today. Same rule as the web app."""
    now = now or tehran_now()
    h, m, _ = (int(x) for x in train_time.split(":"))
    train_dt = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return max(0, math_ceil((train_dt - now).total_seconds() / 60))


def math_ceil(x: float) -> int:
    import math

    return math.ceil(x)


def next_train_index(times: list[str], current: str | None = None) -> int:
    """Index of the next train >= current time (HH:MM:SS string compare)."""
    current = current or now_hhmmss()
    for i, t in enumerate(times):
        if t >= current:
            return i
    return -1


def upcoming(times: list[str], current: str | None = None, count: int = 2) -> list[tuple[str, int, bool]]:
    """
    Return up to `count` upcoming trains as (time, minutes_remaining, is_next).
    Empty list if service has ended for the day.

    Both the next-train lookup and the countdown use the same `current`
    reference (default: now), so results stay internally consistent.
    """
    current = current or now_hhmmss()
    idx = next_train_index(times, current)
    if idx == -1:
        return []
    # anchor the countdown to the same clock reading as `current` (Tehran)
    h, m, s = (int(x) for x in current.split(":"))
    anchor = tehran_now().replace(hour=h, minute=m, second=s, microsecond=0)
    result = []
    for offset in range(count):
        j = idx + offset
        if j >= len(times):
            break
        result.append((times[j], minutes_remaining(times[j], now=anchor), offset == 0))
    return result


def jalali_today(today: date | None = None) -> str:
    """Persian date string like «۶ آذر ۱۴۰۴ — چهارشنبه» (Tehran calendar)."""
    sh = jdatetime.date.fromgregorian(date=today or tehran_today())
    weekday = weekday_fa(today)  # always Persian, independent of locale
    return f"{_fa(sh.day)} {_fa_month(sh.month)} {_fa(sh.year)} — {weekday}"


_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

_FA_MONTHS = [
    "", "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]


def _fa(n: int | str) -> str:
    return str(n).translate(_FA_DIGITS)


def _fa_month(m: int) -> str:
    return _FA_MONTHS[m]


def fa_time(hhmmss: str) -> str:
    """'05:55:00' -> '۰۵:۵۵'"""
    return _fa(hhmmss[:5])


def fa_number(n: int) -> str:
    return _fa(n)


def service_status(times: list[str], current: str | None = None) -> str:
    """Human-readable status: not started / running / ended."""
    current = current or now_hhmmss()
    if not times:
        return "no-service"
    if current < times[0]:
        return "not-started"
    if current > times[-1]:
        return "ended"
    return "running"


def next_day_first_train(times: list[str], today: date | None = None) -> str | None:
    """First train tomorrow — requires tomorrow's schedule; web app has none.
    Returns None; kept for future use."""
    return None


def day_label(day_type: str) -> str:
    return "روز تعطیل" if day_type == "holiday" else "روز عادی"


def weekday_fa(day: date | None = None) -> str:
    day = day or tehran_today()
    names = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]
    return names[day.weekday()]


# re-export helpers used elsewhere
__all__ = [
    "TEHRAN_TZ",
    "tehran_now",
    "tehran_today",
    "day_type_for",
    "is_holiday",
    "now_hhmmss",
    "minutes_remaining",
    "next_train_index",
    "upcoming",
    "jalali_today",
    "fa_time",
    "fa_number",
    "service_status",
    "day_label",
    "weekday_fa",
]
