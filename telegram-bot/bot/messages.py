"""Pure message builders — no Telegram framework dependencies.

Used by both the local PTB bot (bot/handlers.py) and the Cloudflare
Worker webhook (worker.py), so both render identical text.
"""

from __future__ import annotations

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

# Right-to-left mark — forces RTL rendering of button labels / mixed text
RLM = "\u200f"


def rtl(text: str) -> str:
    """Wrap label so Telegram renders it right-to-left."""
    return RLM + text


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


def short_dir(title: str) -> str:
    """«حرکت از ایستگاه به سمت ایستگاه نور» → «به سمت نور»."""
    parts = title.split("ایستگاه")
    if len(parts) >= 2 and parts[-1].strip():
        return f"به سمت {parts[-1].strip()}"
    return title


def anchor(hhmmss: str):
    """Build a Tehran datetime today at HH:MM:SS so countdowns share one clock."""
    h, m, s = (int(x) for x in hhmmss.split(":"))
    return tehran_now().replace(hour=h, minute=m, second=s, microsecond=0)


def _dir_block(title: str, times: list[str], now: str, accent: str) -> str:
    """One direction section with a divider bar and up to two next trains."""
    short = short_dir(title)
    lines = [f"<code>━━ {accent} {short} ━━</code>"]

    status = service_status(times, now)
    if status == "no-service":
        lines.append("<i>برای این مسیر زمانی ثبت نشده است.</i>")
        return "\n".join(lines)

    ups = upcoming(times, now, count=2)
    if not ups:
        mins_to_first = minutes_remaining(times[0], now=anchor(now))
        lines.append(
            f"🕓 اولین قطار <b>{fa_time(times[0])}</b> "
            f"({fa_number(mins_to_first)} دقیقه دیگر)"
        )
        return "\n".join(lines)

    for t, mins, is_next in ups:
        when = "همین حالا" if mins <= 0 else f"{fa_number(mins)} دقیقه دیگر"
        if is_next:
            lines.append(f"🟢 <b>{fa_time(t)}</b> — {when}")
        else:
            lines.append(f"⚪ {fa_time(t)} — {when}")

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
    """Station card: header + both directions with countdowns."""
    now = now or now_hhmmss()
    day = resolve_mode(mode, today)
    station = metro.stations[station_idx]
    tt = metro.day(day)
    dir1, dir2 = tt.times_for_station(station_idx)

    parts = [
        f"🚇 <b>ایستگاه {station}</b>",
        f"<code>{jalali_today()} · {fa_time(now)} · {mode_label(mode, today)}</code>",
        "",
        _dir_block(tt.direction1_title, dir1, now, "🔵"),
        "",
        _dir_block(tt.direction2_title, dir2, now, "🟢"),
        "",
        "<i>🔄 به‌روزرسانی با دکمه زیر · جدول کامل هم همین‌جا</i>",
    ]
    return "\n".join(parts)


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
        f"<code>{jalali_today()} · {mode_label(mode, today)}</code>",
        "",
    ]

    for accent, title, times in (
        ("🔵", tt.direction1_title, dir1),
        ("🟢", tt.direction2_title, dir2),
    ):
        parts.append(f"<code>━━ {accent} {short_dir(title)} ━━</code>")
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

    parts.append("<code>➡️ بعدی ·خط‌خورده گذشته</code>")
    return "\n".join(parts)


WELCOME_TEXT = "\n".join(
    [
        "👋 <b>سلام!</b>",
        "به ربات زمان‌بندی مترو تبریز خوش آمدید.",
        "",
        "<code>━━ 🚇 ایستگاه مورد نظر ━━</code>",
        "از فهرست زیر ایستگاه را بزنید تا",
        "زمان دو قطار بعدی را ببینید.",
    ]
)

HELP_TEXT = "\n".join(
    [
        "📖 <b>راهنما</b>",
        "",
        "• ایستگاه را از فهرست انتخاب کنید",
        "• <b>دو قطار بعدی</b> هر مسیر با شمارش معکوس",
        "• <b>جدول کامل</b> همه زمان‌ها (قطار بعدی ➡️)",
        "• نوع روز <b>خودکار</b> تشخیص داده می‌شود",
        "  (جمعه + تعطیلات رسمی)",
        "• دکمه‌ها برای عوض دستی روز و تازه‌سازی",
        "",
        "داده‌ها از جدول رسمی TimeMetro می‌آیند.",
    ]
)

MENU_TEXT = "\n".join(
    [
        "🚇 <b>لیست ایستگاه‌ها</b>",
        "<code>━━ خط۱ مترو تبریز ━━</code>",
        "ایستگاه موردنظر را انتخاب کنید:",
    ]
)

MENU_DONE_TEXT = "✅ ایستگاه انتخاب شد — کارت زیر همین پیام است."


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
