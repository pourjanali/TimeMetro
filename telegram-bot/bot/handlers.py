"""
Telegram bot handlers: menus, station picker, summary, full timetable.
"""

from __future__ import annotations

from datetime import datetime

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from .data import MetroData
from .schedule import (
    day_label,
    day_type_for,
    fa_number,
    fa_time,
    jalali_today,
    minutes_remaining,
    next_train_index,
    now_hhmmss,
    service_status,
    upcoming,
    weekday_fa,
)

# ---------------------------------------------------------------------------
# State helpers
# ---------------------------------------------------------------------------

def _anchor(hhmmss: str) -> datetime:
    """Build a datetime today at HH:MM:SS so countdowns share one clock."""
    h, m, s = (int(x) for x in hhmmss.split(":"))
    return datetime.now().replace(hour=h, minute=m, second=s, microsecond=0)


def _data(context: ContextTypes.DEFAULT_TYPE) -> MetroData:
    return context.application.bot_data["metro"]


def _day_type(context: ContextTypes.DEFAULT_TYPE, today_type: str) -> str:
    """User override in user_data['day_type'], else auto-detected."""
    return context.user_data.get("day_type") or today_type


# ---------------------------------------------------------------------------
# Keyboards
# ---------------------------------------------------------------------------

def stations_keyboard() -> InlineKeyboardMarkup:
    """Two-column grid of the 18 stations."""
    stations = _data_static_stations()
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(stations), 2):
        row = [
            InlineKeyboardButton(stations[i], callback_data=f"st:{i}"),
        ]
        if i + 1 < len(stations):
            row.append(
                InlineKeyboardButton(stations[i + 1], callback_data=f"st:{i + 1}")
            )
        rows.append(row)
    rows.append([InlineKeyboardButton("🔄 به‌روزرسانی فهرست", callback_data="menu")])
    return InlineKeyboardMarkup(rows)


# stations list is set at startup into module global via set_stations()
_STATIONS: list[str] = []


def set_stations(stations: list[str]) -> None:
    global _STATIONS
    _STATIONS = stations


def _data_static_stations() -> list[str]:
    return _STATIONS


def summary_keyboard(station_idx: int, day_type: str) -> InlineKeyboardMarkup:
    other = "normal" if day_type == "holiday" else "holiday"
    other_label = "روز عادی" if other == "normal" else "روز تعطیل"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("📅 جدول کامل", callback_data=f"full:{station_idx}"),
                InlineKeyboardButton(
                    f"↔️ {other_label}", callback_data=f"day:{station_idx}"
                ),
            ],
            [
                InlineKeyboardButton("🔄 به‌روزرسانی", callback_data=f"st:{station_idx}"),
                InlineKeyboardButton("🔙 لیست ایستگاه‌ها", callback_data="menu"),
            ],
        ]
    )


def full_keyboard(station_idx: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🔙 خلاصه", callback_data=f"st:{station_idx}"),
                InlineKeyboardButton("لیست ایستگاه‌ها", callback_data="menu"),
            ]
        ]
    )


# ---------------------------------------------------------------------------
# Message builders
# ---------------------------------------------------------------------------

def _dir_summary(title: str, times: list[str], now: str, accent: str) -> str:
    """Summary block for one direction."""
    lines = [f"<b>{accent} {title}</b>"]

    status = service_status(times, now)
    if status == "no-service":
        lines.append("<i>برای این مسیر زمانی ثبت نشده است.</i>")
        return "\n".join(lines)

    ups = upcoming(times, now, count=2)
    if not ups:
        mins_to_first = minutes_remaining(times[0], now=_anchor(now))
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


def build_summary(
    metro: MetroData,
    station_idx: int,
    day_type: str,
    now: str | None = None,
) -> str:
    now = now or now_hhmmss()
    station = metro.stations[station_idx]
    tt = metro.day(day_type)
    dir1, dir2 = tt.times_for_station(station_idx)

    header = (
        f"🚇 <b>ایستگاه {station}</b>\n"
        f"📅 {jalali_today()} — <b>{day_label(day_type)}</b>\n"
        f"🕐 ساعت فعلی: <b>{fa_time(now)}</b>"
    )
    body = _dir_summary(tt.direction1_title, dir1, now, "🔵")
    body2 = _dir_summary(tt.direction2_title, dir2, now, "🟢")
    return f"{header}\n\n{body}\n\n{body2}"


def build_full(
    metro: MetroData,
    station_idx: int,
    day_type: str,
    now: str | None = None,
) -> str:
    now = now or now_hhmmss()
    station = metro.stations[station_idx]
    tt = metro.day(day_type)
    dir1, dir2 = tt.times_for_station(station_idx)

    parts = [
        f"📋 <b>جدول کامل — ایستگاه {station}</b>",
        f"📅 {jalali_today()} — <b>{day_label(day_type)}</b>",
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


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "👋 <b>سلام!</b>\n"
        "به ربات برنامه مترو تبریز خوش آمدید.\n\n"
        "ایستگاه موردنظر خود را از فهرست زیر انتخاب کنید تا "
        "زمان حرکت قطارهای بعدی را ببینید."
    )
    if update.message:
        await update.message.reply_text(
            text,
            reply_markup=stations_keyboard(),
            parse_mode=ParseMode.HTML,
        )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "📖 <b>راهنما</b>\n\n"
        "• از فهرست، ایستگاه خود را انتخاب کنید.\n"
        "• زمان حرکت دو قطار بعدی در هر مسیر نمایش داده می‌شود.\n"
        "• «جدول کامل» تمام زمان‌ها را نشان می‌دهد.\n"
        "• دکمه «روز عادی/تعطیل» نوع روز را دستی عوض می‌کند "
        "(به‌صورت پیش‌فرض خودکار تشخیص داده می‌شود).\n"
        "• داده‌ها از جدول زمان‌بندی رسمی برنامه وب TimeMetro می‌آیند."
    )
    if update.message:
        await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show station list (works from button callback or /menu)."""
    query = update.callback_query
    text = "🚇 <b>لیست ایستگاه‌ها</b>\n\nایستگاه موردنظر را انتخاب کنید:"
    if query:
        await query.answer()
        await query.edit_message_text(
            text, reply_markup=stations_keyboard(), parse_mode=ParseMode.HTML
        )
    elif update.message:
        await update.message.reply_text(
            text, reply_markup=stations_keyboard(), parse_mode=ParseMode.HTML
        )


async def on_station(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Callback st:<idx> — show summary for a station."""
    query = update.callback_query
    assert query and query.data
    station_idx = int(query.data.split(":")[1])

    # selecting a new station clears any day-type override
    context.user_data.pop("day_type", None)

    metro: MetroData = _data(context)
    today = day_type_for(datetime.now().date())
    day = _day_type(context, today)

    text = build_summary(metro, station_idx, day)
    await query.answer()
    await query.edit_message_text(
        text,
        reply_markup=summary_keyboard(station_idx, day),
        parse_mode=ParseMode.HTML,
    )


async def on_full(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    assert query and query.data
    station_idx = int(query.data.split(":")[1])

    metro: MetroData = _data(context)
    today = day_type_for(datetime.now().date())
    day = _day_type(context, today)

    text = build_full(metro, station_idx, day)
    # Full table can exceed Telegram's 4096-char limit — split if needed
    if len(text) > 4000:
        await query.answer()
        for chunk in _split_message(text, 4000):
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=chunk,
                parse_mode=ParseMode.HTML,
            )
        return
    await query.answer()
    await query.edit_message_text(
        text, reply_markup=full_keyboard(station_idx), parse_mode=ParseMode.HTML
    )


async def on_toggle_day(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    assert query and query.data
    station_idx = int(query.data.split(":")[1])

    metro: MetroData = _data(context)
    today = day_type_for(datetime.now().date())
    current = _day_type(context, today)
    # toggle: if currently showing auto value, flip it; if override, flip back to auto
    if "day_type" in context.user_data:
        context.user_data.pop("day_type", None)  # back to auto
        day = day_type_for(datetime.now().date())
        note = "تشخیص خودکار"
    else:
        flipped = "normal" if current == "holiday" else "holiday"
        context.user_data["day_type"] = flipped
        day = flipped
        note = "دستی"

    text = build_summary(metro, station_idx, day)
    text += f"\n\n<i>نوع روز: {day_label(day)} ({note})</i>"
    await query.answer()
    await query.edit_message_text(
        text,
        reply_markup=summary_keyboard(station_idx, day),
        parse_mode=ParseMode.HTML,
    )


async def on_unknown(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.callback_query:
        await update.callback_query.answer("دستور ناشناخته", show_alert=False)


def _split_message(text: str, limit: int) -> list[str]:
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
