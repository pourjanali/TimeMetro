"""
python-telegram-bot handlers for LOCAL development (long polling).

All rendering lives in bot/messages.py + bot/keyboards.py; this module
only adapts them to PTB types. Production uses bot/webhook.py instead.
"""

from __future__ import annotations

from datetime import datetime

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from .data import MetroData
from .keyboards import full_keyboard, stations_keyboard as _stations_rows
from .keyboards import summary_keyboard as _summary_rows
from .messages import (
    HELP_TEXT,
    MENU_TEXT,
    WELCOME_TEXT,
    MODE_AUTO,
    build_full_for,
    build_summary_for,
    mode_label,
    next_mode,
)
from .schedule import day_type_for


def _data(context: ContextTypes.DEFAULT_TYPE) -> MetroData:
    return context.application.bot_data["metro"]


def _mode(context: ContextTypes.DEFAULT_TYPE) -> str:
    """Stateless UI mode stored only for the local session convenience."""
    return context.user_data.get("mode", MODE_AUTO)


def _to_markup(rows: list[list[dict]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(b["text"], callback_data=b["callback_data"]) for b in row]
            for row in rows
        ]
    )


def _today() -> str:
    return day_type_for(datetime.now().date())


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            WELCOME_TEXT,
            reply_markup=_to_markup(_stations_rows(_data(context).stations)),
            parse_mode=ParseMode.HTML,
        )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(HELP_TEXT, parse_mode=ParseMode.HTML)


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    metro = _data(context)
    text = MENU_TEXT
    markup = _to_markup(_stations_rows(metro.stations))
    if update.callback_query:
        q = update.callback_query
        await q.answer()
        await q.edit_message_text(text, reply_markup=markup, parse_mode=ParseMode.HTML)
    elif update.message:
        await update.message.reply_text(text, reply_markup=markup, parse_mode=ParseMode.HTML)


# ---------------------------------------------------------------------------
# Callbacks — grammar: st:<idx>:<mode> / full:<idx>:<mode> / day:<idx>:<mode>
# ---------------------------------------------------------------------------

async def _on_station(update, context, render_full: bool) -> None:
    q = update.callback_query
    assert q and q.data
    parts = q.data.split(":")
    station_idx = int(parts[1])
    mode = parts[2] if len(parts) > 2 else MODE_AUTO

    metro = _data(context)
    today = _today()

    if parts[0] == "day":
        mode = next_mode(mode, today)

    if render_full or parts[0] == "full":
        text = build_full_for(metro, station_idx, mode, today)
        await q.answer()
        await q.edit_message_text(
            text,
            reply_markup=_to_markup(full_keyboard(station_idx, mode)),
            parse_mode=ParseMode.HTML,
        )
        return

    text = build_summary_for(metro, station_idx, mode, today)
    if mode != MODE_AUTO:
        text += f"\n\n<i>نوع روز: {mode_label(mode, today)}</i>"
    await q.answer()
    await q.edit_message_text(
        text,
        reply_markup=_to_markup(_summary_rows(station_idx, mode, today)),
        parse_mode=ParseMode.HTML,
    )


async def on_station(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _on_station(update, context, render_full=False)


async def on_full(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _on_station(update, context, render_full=True)


async def on_day(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _on_station(update, context, render_full=False)


async def on_unknown(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.callback_query:
        await update.callback_query.answer("دستور ناشناخته", show_alert=False)
