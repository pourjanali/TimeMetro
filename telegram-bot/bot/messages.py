"""Pure message builders — no Telegram framework dependencies.

Used by both the local PTB bot (bot/handlers.py) and the Cloudflare
Worker webhook (worker.py), so both render identical text.
"""

from __future__ import annotations

from datetime import datetime

from .data import MetroData
from .schedule import (
    day_label,
    fa_number,
    fa_time,
    jalali_today,
    minutes_remaining,
    next_train_index,
    now_hhmmss,
    service_status,
    tehran_now,
    upcoming,
)

# callback-data mode codes (keep short: Telegram limit is 64 bytes)
MODE_AUTO = "a"
MODE_NORMAL = "n"
MODE_HOLIDAY = "h"
MODES = (MODE_AUTO, MODE_NORMAL, MODE_HOLIDAY)


def resolve_mode(mode: str, today: str) -> str:
    """Map UI mode code to concrete day type ('normal'|'holiday')."""
    if mode == MODE_NORMAL:
        return "normal"
    if mode == MODE_HOLIDAY:
        return "holiday"
    return today


def next_mode(mode: str, today: str) -> str:
    """Toggle: auto → opposite of today → auto."""
    if mode == MODE_AUTO:
        return MODE_HOLIDAY if today == "normal" else MODE_NORMAL
    return MODE_AUTO


def mode_label(mode: str, today: str) -> str:
    concrete = resolve_mode(mode, today)
    suffix = {"a": "خودکار", "n": "دستی", "h": "دستی"}[mode]
    return f"{day_label(concrete)} ({suffix})"


def anchor(hhmmss: str) -> datetime:
    """Build a Tehran datetime today at HH:MM:SS so countdowns share one clock."""
    h, m, s = (int(x) for x in hhmmss.split(":"))
    return tehran_now().replace(hour=h, minute=m, second=s, microsecond=0)


def _dir_summary(title: str, times: list[str], now: str, accent: str) -> str:
    lines = [f"<b>{accent} {title}</b>"]

    status = service_status(times, now)
    if status == "no-service":
        lines.append("<i>برای این مسیر زمانی ثبت نشده است.</i>")
        return "\n".join(lines)

    ups = upcoming(times, now, count=2)
    if not ups:
        mins_to_first = minutes_remaining(times[0], now=anchor(now))
        lines.append(
            f"🕓 سرویس هنوز شروع نشده — اولین قطار "
            f"<b>{fa_time(times[0])}</b> ({fa_number(mins_to_first)} دقیقه دیگر)"
        )
        return "\n".join(lines)

    for t, mins, is_next in ups:
        if is_next:
            lines.append(
                f"➡️ <b>بعدی: {fa_time(t)}</b> — {fa_number(mins)} دقیقه دیگر"
            )
        else:
            lines.append(
                f"• پس از آن: {fa_time(t)} — {fa_number(mins)} دقیقه دیگر"
            )

    if status == "ended":
        lines.append("🔴 سرویس امروز به پایان رسیده است.")
    return "\n".join(lines)


def build_summary_for(
    metro: MetroData,
    station_idx: int,
    mode: str,
    today: str,
    now: str | None = None,
) -> str:
    """Full summary message for a station.

    mode: 'a'|'n'|'h' (auto / forced normal / forced holiday)
    today: auto-detected day type for today
    """
    now = now or now_hhmmss()
    day = resolve_mode(mode, today)
    station = metro.stations[station_idx]
    tt = metro.day(day)
    dir1, dir2 = tt.times_for_station(station_idx)

    header = (
        f"🚇 <b>ایستگاه {station}</b>\n"
        f"📅 {jalali_today()} — <b>{mode_label(mode, today)}</b>\n"
        f"🕐 ساعت فعلی: <b>{fa_time(now)}</b>"
    )
    body = _dir_summary(tt.direction1_title, dir1, now, "🔵")
    body2 = _dir_summary(tt.direction2_title, dir2, now, "🟢")
    return f"{header}\n\n{body}\n\n{body2}"


def build_full_for(
    metro: MetroData,
    station_idx: int,
    mode: str,
    today: str,
    now: str | None = None,
) -> str:
    now = now or now_hhmmss()
    day = resolve_mode(mode, today)
    station = metro.stations[station_idx]
    tt = metro.day(day)
    dir1, dir2 = tt.times_for_station(station_idx)

    parts = [
        f"📋 <b>جدول کامل — ایستگاه {station}</b>",
        f"📅 {jalali_today()} — <b>{mode_label(mode, today)}</b>",
        "",
    ]

    for accent, title, times in (
        ("🔵", tt.direction1_title, dir1),
        ("🟢", tt.direction2_title, dir2),
    ):
        parts.append(f"<b>{accent} {title}</b>")
        if not times:
            parts.append("<i>بدون زمان ثبت‌شده.</i>")
            parts.append("")
            continue

        nxt = next_train_index(times, now)
        row: list[str] = []
        for i, t in enumerate(times):
            label = fa_time(t)
            if i == nxt:
                label = f"<b>➡️{label}</b>"
            elif i < nxt:
                label = f"<s>{label}</s>"
            row.append(label)
            if len(row) == 6:
                parts.append("  ".join(row))
                row = []
        if row:
            parts.append("  ".join(row))
        parts.append("")

    parts.append("➡️ = قطار بعدی · خاکستری/خط‌خورده = گذشته")
    return "\n".join(parts)


WELCOME_TEXT = (
    "👋 <b>سلام!</b>\n"
    "به ربات برنامه مترو تبریز خوش آمدید.\n\n"
    "ایستگاه موردنظر خود را از فهرست زیر انتخاب کنید تا "
    "زمان حرکت قطارهای بعدی را ببینید."
)

HELP_TEXT = (
    "📖 <b>راهنما</b>\n\n"
    "• از فهرست، ایستگاه خود را انتخاب کنید.\n"
    "• زمان حرکت دو قطار بعدی در هر مسیر نمایش داده می‌شود.\n"
    "• «جدول کامل» تمام زمان‌ها را نشان می‌دهد.\n"
    "• دکمه «روز عادی/تعطیل» نوع روز را دستی عوض می‌کند "
    "(به‌صورت پیش‌فرض خودکار تشخیص داده می‌شود).\n"
    "• داده‌ها از جدول زمان‌بندی رسمی برنامه وب TimeMetro می‌آیند."
)

MENU_TEXT = "🚇 <b>لیست ایستگاه‌ها</b>\n\nایستگاه موردنظر را انتخاب کنید:"


def split_message(text: str, limit: int = 4000) -> list[str]:
    """Split on double-newline boundaries so HTML tags stay intact per chunk."""
    chunks: list[str] = []
    current = ""
    for para in text.split("\n\n"):
        candidate = (current + "\n\n" + para) if current else para
        if len(candidate) <= limit:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = para
    if current:
        chunks.append(current)
    return chunks
