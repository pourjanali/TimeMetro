"""Unit tests for data, schedule, messages, and webhook core (no network)."""

from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.data import load_metro_data
from bot import schedule as S
from bot import messages as M
from bot import keyboards as K
from bot.webhook import handle_update, ApiCall

METRO = load_metro_data()


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------

def test_load():
    assert len(METRO.stations) == 18
    assert METRO.stations[0] == "ائل گؤلی" and METRO.stations[-1] == "نور"
    assert len(METRO.normal.timetable) == 57
    assert len(METRO.holiday.timetable) == 50
    d1, d2 = METRO.normal.times_for_station(0)
    assert len(d1) == 57 and len(d2) == 57
    assert d1 == sorted(d1)
    assert all(len(t) == 8 and t[2] == ":" for t in d1)
    print("✓ load: 18 stations, 57/50 rows, sorted times")


def test_fallback_embedded():
    m = load_metro_data(index_path=Path("/nonexistent/x.html"))
    assert m.stations == METRO.stations
    assert len(m.normal.timetable) == 57
    assert len(m.holiday.timetable) == 50
    print("✓ fallback: embedded timetables.py works without index.html")


# ---------------------------------------------------------------------------
# schedule
# ---------------------------------------------------------------------------

def test_day_type():
    assert S.day_type_for(date(2026, 12, 3)) == "holiday"  # Thursday
    assert S.day_type_for(date(2026, 12, 4)) == "holiday"  # Friday
    assert S.day_type_for(date(2026, 12, 5)) == "normal"  # Saturday
    assert S.day_type_for(date(2026, 3, 21)) == "holiday"  # Nowruz 1 Farvardin
    assert S.day_type_for(date(2026, 2, 11)) == "holiday"  # 22 Bahman
    print("✓ day_type: Thursday, Friday, Nowruz, 22 Bahman")


def test_next_train():
    times = ["05:55:00", "06:15:00", "06:35:00"]
    assert S.next_train_index(times, "06:00:00") == 1
    assert S.next_train_index(times, "05:55:00") == 0
    assert S.next_train_index(times, "07:00:00") == -1
    print("✓ next_train_index: inclusive, past-end")


def test_upcoming_and_status():
    times = ["05:55:00", "06:15:00", "06:35:00"]
    ups = S.upcoming(times, "06:00:00", count=2)
    assert len(ups) == 2
    assert ups[0] == ("06:15:00", 15, True)
    assert ups[1][2] is False
    assert S.upcoming(times, "07:00:00") == []
    assert S.service_status(times, "05:00:00") == "not-started"
    assert S.service_status(times, "06:00:00") == "running"
    assert S.service_status(times, "07:00:00") == "ended"
    print("✓ upcoming/status: countdown, ended, not-started")


def test_minutes_remaining():
    fixed = datetime(2026, 12, 7, 10, 0, 0)
    assert S.minutes_remaining("10:15:00", now=fixed) == 15
    assert S.minutes_remaining("09:59:00", now=fixed) == 0
    assert S.minutes_remaining("10:00:00", now=fixed) == 0
    print("✓ minutes_remaining")


def test_fa():
    assert S.fa_time("05:55:00") == "۰۵:۵۵"
    assert S.fa_number(42) == "۴۲"
    label = S.jalali_today(date(2026, 12, 7))
    assert "۱۴۰۵" in label and "آذر" in label and "دوشنبه" in label, label
    print(f"✓ fa formatting: {label}")


# ---------------------------------------------------------------------------
# messages / keyboards
# ---------------------------------------------------------------------------

def test_modes():
    assert M.resolve_mode("a", "normal") == "normal"
    assert M.resolve_mode("a", "holiday") == "holiday"
    assert M.resolve_mode("n", "holiday") == "normal"
    assert M.resolve_mode("h", "normal") == "holiday"
    # toggle: auto → opposite → auto
    assert M.next_mode("a", "normal") == "h"
    assert M.next_mode("a", "holiday") == "n"
    assert M.next_mode("n", "normal") == "a"
    assert M.next_mode("h", "normal") == "a"
    print("✓ mode resolve/toggle")


def test_messages():
    now = "10:00:00"
    for mode in ("a", "n", "h"):
        s = M.build_summary_for(METRO, 5, mode, "normal", now=now)
        assert "ایستگاه استاد شهریار" in s and "دقیقه" in s
        assert s.count("<b>") == s.count("</b>")
        # day-type is plain — no auto/manual suffix for the user
        assert "خودکار" not in s and "دستی" not in s
        # three upcoming trains per direction (no extra labels)
        assert "بعدی" not in s and "بعدی‌تر" not in s
        # 2 next-train 🟢 + 1 🟢 divider accent; ≥4 ⚪ runners-up
        assert s.count("🟢") == 3 and s.count("⚪") >= 4
        f = M.build_full_for(METRO, 5, mode, "normal", now=now)
        assert "جدول کامل" in f and "➡️" in f
        assert len(f) < 4000
    # forced holiday on a normal-today shows holiday timetable
    f_h = M.build_full_for(METRO, 0, "h", "normal", now=now)
    # holiday first dir1 time at station 0 is 07:30
    assert "۰۷:۳۰" in f_h
    print("✓ build_summary_for/build_full_for: labels, no auto/manual suffix")


def test_keyboards():
    rows = K.stations_keyboard(METRO.stations)
    assert len(rows) == 10
    assert rows[0][0]["callback_data"] == "sel:0:a"  # menu pick → new message
    assert all("text" in b and "callback_data" in b for r in rows for b in r)
    # callback_data ≤ 64 bytes; labels carry RTL mark
    from bot.messages import RLM
    for r in rows:
        for b in r:
            assert len(b["callback_data"].encode()) <= 64
            if b["callback_data"] != "menu":
                assert b["text"].startswith(RLM)

    sk = K.summary_keyboard(3, "a", "normal")
    assert sk[0][0]["callback_data"] == "full:3:a"
    assert sk[1][0]["callback_data"] == "st:3:a"  # refresh edits in place
    # toggle button points to current mode (server computes next)
    assert sk[0][1]["callback_data"] == "day:3:a"
    fk = K.full_keyboard(3, "h")
    assert fk[0][0]["callback_data"] == "st:3:h"
    print("✓ keyboards: sel/st grammar, RTL labels, 64-byte limit")


# ---------------------------------------------------------------------------
# webhook core
# ---------------------------------------------------------------------------

def _cb(data: str, chat=100, msg=200, cbid="cb1") -> dict:
    return {
        "callback_query": {
            "id": cbid,
            "data": data,
            "message": {"chat": {"id": chat}, "message_id": msg},
        }
    }


def test_webhook_start():
    calls = handle_update({"message": {"chat": {"id": 1}, "text": "/start"}}, METRO)
    assert len(calls) == 1
    assert calls[0].method == "sendMessage"
    assert "لیست" in calls[0].payload["text"] or "ایستگاه" in calls[0].payload["text"]
    kb = calls[0].payload["reply_markup"]["inline_keyboard"]
    assert len(kb) == 10
    print("✓ webhook /start → sendMessage + station keyboard")


def test_webhook_mentioned_command():
    calls = handle_update(
        {"message": {"chat": {"id": 1}, "text": "/start@TimeMetro_ir_Bot"}}, METRO
    )
    assert calls and calls[0].method == "sendMessage"
    print("✓ webhook /start@BotUserName mention stripped")


def test_webhook_start_deep_link():
    """?start=site from the website must still hit the welcome path."""
    for text in ("/start site", "/start@TimeMetro_ir_Bot site", "/start"):
        calls = handle_update({"message": {"chat": {"id": 1}, "text": text}}, METRO)
        assert calls and calls[0].method == "sendMessage", text
        assert "ایستگاه" in calls[0].payload["text"] or "سلام" in calls[0].payload["text"], text
        assert len(calls[0].payload["reply_markup"]["inline_keyboard"]) == 10, text
    print("✓ webhook /start with deep-link arg → welcome + keyboard")


def test_webhook_station_flow():
    # menu selection (sel:) → delete menu + SEND a new station card
    calls = handle_update(_cb("sel:0:a"), METRO)
    assert calls[0].method == "answerCallbackQuery"
    assert calls[1].method == "deleteMessage"  # menu is removed
    assert calls[1].payload["message_id"] == 200
    assert calls[2].method == "sendMessage"  # NEW card arrives as a message
    text = calls[2].payload["text"]
    assert "ائل گؤلی" in text
    assert "به سمت" in text
    assert "خودکار" not in text and "دستی" not in text
    kb = calls[2].payload["reply_markup"]["inline_keyboard"]
    assert kb[0][0]["callback_data"] == "full:0:a"

    # refresh (st:) → edit card in place, mode preserved
    calls2 = handle_update(_cb("st:0:h"), METRO)
    assert calls2[0].method == "answerCallbackQuery"
    assert calls2[1].method == "editMessageText"
    assert "روز تعطیل" in calls2[1].payload["text"]
    assert calls2[1].payload["reply_markup"]["inline_keyboard"][1][0]["callback_data"] == "st:0:h"
    print("✓ webhook sel→delete menu + new card, st→in-place refresh")


def test_webhook_day_toggle():
    # start auto on a normal day → toggle should force holiday
    today_is = S.day_type_for(S.tehran_today())
    calls = handle_update(_cb("day:0:a"), METRO)
    text = calls[1].payload["text"]
    if today_is == "normal":
        assert "روز تعطیل" in text
    else:
        assert "روز عادی" in text
    # header never leaks auto/manual detection
    assert "خودکار" not in text and "دستی" not in text
    # from forced mode → back to auto (shows the real day type again)
    calls2 = handle_update(_cb("day:0:h"), METRO)
    real = S.day_label(S.day_type_for(S.tehran_today()))
    assert real in calls2[1].payload["text"]
    assert "خودکار" not in calls2[1].payload["text"]
    print("✓ webhook day toggle: plain day label both directions")


def test_webhook_full_and_menu():
    calls = handle_update(_cb("full:0:a"), METRO)
    assert calls[1].method == "editMessageText"
    assert "جدول کامل" in calls[1].payload["text"]
    calls2 = handle_update(_cb("menu"), METRO)
    assert "لیست ایستگاه‌ها" in calls2[1].payload["text"]
    print("✓ webhook full timetable + menu")


def test_webhook_bad_data():
    # invalid index → only the answerCallbackQuery, no edit
    calls = handle_update(_cb("st:99:a"), METRO)
    assert len(calls) == 1 and calls[0].method == "answerCallbackQuery"
    calls = handle_update(_cb("st:x:a"), METRO)
    assert len(calls) == 1
    # unknown update type → no calls
    assert handle_update({"edited_message": {}}, METRO) == []
    # plain text → menu
    calls = handle_update({"message": {"chat": {"id": 5}, "text": "سلام"}}, METRO)
    assert calls[0].method == "sendMessage"
    print("✓ webhook: bad callback data ignored, plain text → menu")


def test_webhook_serializable():
    # every payload must be JSON-serializable (Worker sends via json.dumps)
    updates = [
        {"message": {"chat": {"id": 1}, "text": "/help"}},
        _cb("sel:5:a"),
        _cb("st:5:a"),
        _cb("full:5:n"),
        _cb("day:5:h"),
        _cb("menu"),
    ]
    for u in updates:
        for call in handle_update(u, METRO):
            json.dumps(call.payload, ensure_ascii=False)
            assert isinstance(call, ApiCall)
    print("✓ webhook: all payloads JSON-serializable")


def test_tehran_timezone():
    """Clock and calendar must use UTC+3:30 (Tehran), not the host TZ."""
    from datetime import timedelta, timezone
    from bot.schedule import TEHRAN_TZ, tehran_now, tehran_today, now_hhmmss

    assert TEHRAN_TZ == timezone(timedelta(hours=3, minutes=30))
    now = tehran_now()
    assert now.utcoffset() == timedelta(hours=3, minutes=30)
    # hh:mm:ss string comes from Tehran clock
    assert now_hhmmss() == now.strftime("%H:%M:%S")
    # today's date in Tehran (may differ from UTC date near midnight)
    assert tehran_today() == now.date()
    # jalali date uses Tehran day
    label = S.jalali_today()
    assert "۱۴۰۵" in label
    print(f"✓ Tehran timezone: {now.isoformat()} → {now_hhmmss()}")


def test_rtl_and_short_dir():
    from bot.messages import RLM, rtl, short_dir
    assert rtl("جدول کامل").startswith(RLM)
    assert short_dir("حرکت از ایستگاه به سمت ایستگاه نور") == "به سمت نور"
    assert short_dir("حرکت از ایستگاه به سمت ایستگاه ائل گؤلی") == "به سمت ائل گؤلی"
    # graphics: summary uses code dividers + real station name
    s = M.build_summary_for(METRO, 0, "a", "normal", now="10:00:00")
    assert "<code>━━" in s
    assert f"ایستگاه {METRO.stations[0]}" in s
    print("✓ RTL marks + short direction titles + code dividers")


# ---------------------------------------------------------------------------
# Bale platform (tapi.bale.ai — Markdown, no parse_mode)
# ---------------------------------------------------------------------------

def test_bale_markdown_conversion():
    from bot.platform import html_to_bale_markdown

    # bold: spaces around * … *
    assert html_to_bale_markdown("<b>ایستگاه X</b>") == " *ایستگاه X* "
    # italic: spaces around _ … _
    assert html_to_bale_markdown("<i>توضیح</i>") == " _توضیح_ "
    # <code>/<s> degrade to plain text
    assert html_to_bale_markdown("<code>━━ 🔵 ━━</code>") == "━━ 🔵 ━━"
    assert html_to_bale_markdown("<s>۰۵:۵۵</s>") == "۰۵:۵۵"
    # mixed line
    out = html_to_bale_markdown('🟢 <b>۱۷:۲۰</b> — ۱۰ دقیقه دیگر')
    assert out == "🟢 *۱۷:۲۰* — ۱۰ دقیقه دیگر"
    # no leftover HTML tags ever
    sample = M.build_summary_for(METRO, 5, "a", "normal", now="10:00:00")
    converted = html_to_bale_markdown(sample)
    assert "<b>" not in converted and "<code>" not in converted
    assert "<i>" not in converted and "</" not in converted
    print("✓ bale markdown: bold/italic/code/s conversions, no tags left")


def test_webhook_bale_flow():
    """Same grammar as Telegram, but Markdown text and no parse_mode."""
    from bot.platform import BALE

    # /start → welcome in Markdown, no parse_mode
    calls = handle_update({"message": {"chat": {"id": 1}, "text": "/start"}}, METRO, platform=BALE)
    assert calls[0].method == "sendMessage"
    assert "parse_mode" not in calls[0].payload
    assert "*سلام!*" in calls[0].payload["text"]  # bold converted (بهمراه !)
    assert "<b>" not in calls[0].payload["text"]

    # sel: → delete + send, formatted for Bale
    calls = handle_update(_cb("sel:0:a"), METRO, platform=BALE)
    assert [c.method for c in calls] == ["answerCallbackQuery", "deleteMessage", "sendMessage"]
    text = calls[2].payload["text"]
    assert "parse_mode" not in calls[2].payload
    assert "<" not in text.replace("<=", "")  # no HTML tags remain
    assert "*ائل گؤلی*" in text or "ائل گؤلی" in text
    # keyboard grammar identical
    kb = calls[2].payload["reply_markup"]["inline_keyboard"]
    assert kb[0][0]["callback_data"] == "full:0:a"

    # legacy Bale client (callback id starting with '1') → no answerCallbackQuery
    legacy = _cb("st:0:a", cbid="112233445")
    calls2 = handle_update(legacy, METRO, platform=BALE)
    assert all(c.method != "answerCallbackQuery" for c in calls2)
    assert calls2[0].method == "editMessageText"

    # Telegram path unchanged: parse_mode present
    tg = handle_update(_cb("st:0:a"), METRO)
    assert tg[1].payload.get("parse_mode") == "HTML"
    print("✓ bale flow: markdown payloads, no parse_mode, legacy callback skip")


def test_bale_webhook_url_no_secret():
    from bot.platform import BALE, TELEGRAM
    from bot.webhook import build_set_webhook_url

    tg = build_set_webhook_url("TOK", "https://x/webhook", "s3cret", TELEGRAM)
    assert "api.telegram.org" in tg and "secret_token=s3cret" in tg
    bale = build_set_webhook_url("TOK", "https://x/webhook/bale", "s3cret", BALE)
    assert "tapi.bale.ai" in bale and "secret_token" not in bale
    print("✓ setWebhook URL: platform base + secret only on Telegram")


if __name__ == "__main__":
    test_load()
    test_fallback_embedded()
    test_day_type()
    test_next_train()
    test_upcoming_and_status()
    test_minutes_remaining()
    test_fa()
    test_modes()
    test_messages()
    test_keyboards()
    test_webhook_start()
    test_webhook_mentioned_command()
    test_webhook_start_deep_link()
    test_webhook_station_flow()
    test_webhook_day_toggle()
    test_webhook_full_and_menu()
    test_webhook_bad_data()
    test_webhook_serializable()
    test_tehran_timezone()
    test_rtl_and_short_dir()
    test_bale_markdown_conversion()
    test_webhook_bale_flow()
    test_bale_webhook_url_no_secret()
    print("\nALL TESTS PASSED ✅")
