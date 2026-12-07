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
    next_train_index,
    now_hhmmss,
    service_status,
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
    """Just the day type — users don't care how it was detected."""
    return day_label(resolve_mode(mode, today))


def short_dir(title: str) -> str:
    """«حرکت از ایستگاه به سمت ایستگاه نور» → «به سمت نور»."""
    parts = title.split("ایستگاه")
    if len(parts) >= 2 and parts[-1].strip():
        return f"به سمت {parts[-1].strip()}"
    return title


# Labels for the next / next-next / next-next-next trains
_UPCOMING_LABELS = ("بعدی", "بعدی‌تر", "بعدی‌تر‌تر")


def _dir_block(title: str, times: list[str], now: str, accent: str) -> str:
    """One direction section: divider bar + the three next trains."""
    short = short_dir(title)
    lines = [f"<code>━━ {accent} {short} ━━</code>"]

    status = service_status(times, now)
    if status == "no-service":
        lines.append("<i>برای این مسیر زمانی ثبت نشده است.</i>")
        return "\n".join(lines)

    if status == "ended":
        lines.append("🔴 سرویس امروز به پایان رسیده است.")
        return "\n".join(lines)

    ups = upcoming(times, now, count=len(_UPCOMING_LABELS))
    if not ups:
        # safety net — service_status already covered ended/no-service
        lines.append(f"🕓 اولین قطار <b>{fa_time(times[0])}</b>")
        return "\n".join(lines)

    for i, (t, mins, _is_next) in enumerate(ups):
        label = _UPCOMING_LABELS[i] if i < len(_UPCOMING_LABELS) else f"{i + 1}"
        when = "همین حالا" if mins <= 0 else f"{fa_number(mins)} دقیقه دیگر"
        if i == 0:
            lines.append(f"🟢 <b>{label}</b> — {fa_time(t)} · {when}")
        else:
            lines.append(f"⚪ <b>{label}</b> — {fa_time(t)} · {when}")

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
        "<code>━━ 🚇 انتخاب ایستگاه ━━</code>",
        "ایستگاه را از فهرست زیر بزنید تا زمان",
        "<b>سه قطار بعدی</b> هر مسیر را ببینید.",
    ]
)

HELP_TEXT = "\n".join(
    [
        "📖 <b>راهنما</b>",
        "",
        "• ایستگاه را از فهرست انتخاب کنید",
        "• <b>سه قطار بعدی</b> هر مسیر با شمارش معکوس",
        "  (بعدی · بعدی‌تر · بعدی‌تر‌تر)",
        "• <b>جدول کامل</b> همه زمان‌ها (قطار بعدی ➡️)",
        "• نوع روز (عادی/تعطیل) خودکار تشخیص داده",
        "  می‌شود — جمعه و تعطیلات رسمی",
        "• دکمه‌ها برای تغییر روز و تازه‌سازی",
        "",
        "داده‌ها از جدول رسمی TimeMetro.",
    ]
)

MENU_TEXT = "\n".join(
    [
        "🚇 <b>لیست ایستگاه‌ها</b>",
        "<code>━━ خط ۱ مترو تبریز ━━</code>",
        "ایستگاه موردنظر را انتخاب کنید:",
    ]
)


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
