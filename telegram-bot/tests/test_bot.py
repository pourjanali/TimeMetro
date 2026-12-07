"""Unit tests for data loading and schedule logic (no network needed)."""

from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.data import load_metro_data
from bot import schedule as S


def test_load():
    metro = load_metro_data()
    assert len(metro.stations) == 18, metro.stations
    assert metro.stations[0] == "ائل گؤلی"
    assert metro.stations[-1] == "نور"
    assert len(metro.normal.timetable) == 57
    assert len(metro.holiday.timetable) == 49
    # both directions must return 57 / 49 times per station (none missing at ends)
    d1, d2 = metro.normal.times_for_station(0)
    assert len(d1) == 57 and len(d2) == 57
    d1h, d2h = metro.holiday.times_for_station(17)
    assert len(d1h) == 49 and len(d2h) == 49
    # times are zero-padded HH:MM:SS and sorted
    assert d1 == sorted(d1)
    assert all(len(t) == 8 and t[2] == ":" for t in d1)
    print("✓ load: 18 stations, 57/49 rows, sorted times")


def test_day_type():
    # Friday is always a holiday
    fri = date(2026, 12, 4)  # a Friday
    assert fri.weekday() == 4
    assert S.day_type_for(fri) == "holiday"
    # Saturday is a normal workday in Iran
    sat = date(2026, 12, 5)
    assert sat.weekday() == 5
    assert S.day_type_for(sat) == "normal"
    # Nowruz 1 Farvardin 1405 = 2026-03-21 → holiday even if not Friday
    nowruz = date(2026, 3, 21)
    sh = __import__("jdatetime").date.fromgregorian(date=nowruz)
    assert (sh.month, sh.day) == (1, 1)
    assert S.day_type_for(nowruz) == "holiday"
    # 22 Bahman 1404 = 2026-02-11
    rev = date(2026, 2, 11)
    assert S.day_type_for(rev) == "holiday"
    print("✓ day_type: Friday, Nowruz, 22 Bahman detected")


def test_next_train():
    times = ["05:55:00", "06:15:00", "06:35:00"]
    assert S.next_train_index(times, "06:00:00") == 1
    assert S.next_train_index(times, "05:55:00") == 0  # inclusive
    assert S.next_train_index(times, "07:00:00") == -1
    assert S.next_train_index(times, "05:00:00") == 0
    print("✓ next_train_index: inclusive, past-end, before-first")


def test_upcoming_and_status():
    times = ["05:55:00", "06:15:00", "06:35:00"]
    ups = S.upcoming(times, "06:00:00", count=2)
    assert len(ups) == 2
    assert ups[0][0] == "06:15:00" and ups[0][2] is True
    assert ups[0][1] == 15  # minutes remaining
    assert ups[1][2] is False
    # only one train left
    ups1 = S.upcoming(times, "06:30:00", count=2)
    assert len(ups1) == 1 and ups1[0][0] == "06:35:00"
    # service ended
    assert S.upcoming(times, "07:00:00") == []
    assert S.service_status(times, "05:00:00") == "not-started"
    assert S.service_status(times, "06:00:00") == "running"
    assert S.service_status(times, "07:00:00") == "ended"
    assert S.service_status([], "06:00:00") == "no-service"
    print("✓ upcoming/status: countdown, last-train, ended, not-started")


def test_minutes_remaining():
    fixed = datetime(2026, 12, 7, 10, 0, 0)
    # matches the web app: train seconds are zeroed (all data is :00)
    # 10:15:00 − 10:00:00 = exactly 15 min → ceil(15) = 15
    assert S.minutes_remaining("10:15:00", now=fixed) == 15
    # 10:15:30 → seconds truncated to :00 → 15
    assert S.minutes_remaining("10:15:30", now=fixed) == 15
    # mid-minute reading still ceils: 10:00:30 → train 10:15:00 → 14.5 → 15
    half = datetime(2026, 12, 7, 10, 0, 30)
    assert S.minutes_remaining("10:15:00", now=half) == 15
    # past train → 0
    assert S.minutes_remaining("09:59:00", now=fixed) == 0
    # exact → 0
    assert S.minutes_remaining("10:00:00", now=fixed) == 0
    print("✓ minutes_remaining: ceil, past→0")


def test_fa_formatting():
    assert S.fa_time("05:55:00") == "۰۵:۵۵"
    assert S.fa_number(42) == "۴۲"
    label = S.jalali_today(date(2026, 12, 7))
    assert "۱۴۰۵" in label and "آذر" in label, label
    assert S.day_label("holiday") == "روز تعطیل"
    assert S.day_label("normal") == "روز عادی"
    print(f"✓ fa formatting: {label}")


def test_build_messages():
    from bot.handlers import build_summary, build_full, set_stations

    metro = load_metro_data()
    set_stations(metro.stations)
    now = "10:00:00"
    for day in ("normal", "holiday"):
        s = build_summary(metro, 5, day, now=now)
        assert "ایستگاه استاد شهریار" in s
        assert "دقیقه" in s
        f = build_full(metro, 5, day, now=now)
        assert "جدول کامل" in f and "➡️" in f
        assert len(f) < 4000, len(f)
    # HTML must be well-formed enough: balanced bold tags
    s = build_summary(metro, 0, "normal", now="10:00:00")
    assert s.count("<b>") == s.count("</b>")
    print("✓ build_summary/build_full: station 5 both day types, <4000 chars")


if __name__ == "__main__":
    test_load()
    test_day_type()
    test_next_train()
    test_upcoming_and_status()
    test_minutes_remaining()
    test_fa_formatting()
    test_build_messages()
    print("\nALL TESTS PASSED ✅")
