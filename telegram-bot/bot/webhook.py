"""
Framework-agnostic webhook core: parse a Telegram Update, produce API calls.

Both the Cloudflare Worker (worker.py) and tests use this module.
No python-telegram-bot dependency — outbound calls are plain HTTP POSTs
to the Bot API, which any serverless runtime can make.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import urlencode

from .data import MetroData
from .messages import (
    HELP_TEXT,
    MENU_TEXT,
    WELCOME_TEXT,
    MODE_AUTO,
    build_full_for,
    build_summary_for,
    next_mode,
    split_message,
)
from .keyboards import (
    full_keyboard,
    stations_keyboard,
    summary_keyboard,
)
from .schedule import day_type_for, tehran_now, tehran_today

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org"


@dataclass
class ApiCall:
    """A single Telegram Bot API method + payload to be executed."""

    method: str
    payload: dict[str, Any] = field(default_factory=dict)


def _keyboard_json(rows: list[list[dict]]) -> dict:
    return {"inline_keyboard": rows}


# ---------------------------------------------------------------------------
# Outbound call builders
# ---------------------------------------------------------------------------

def _send(chat_id: int, text: str, keyboard: list[list[dict]] | None = None) -> ApiCall:
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if keyboard is not None:
        payload["reply_markup"] = _keyboard_json(keyboard)
    return ApiCall("sendMessage", payload)


def _edit(
    chat_id: int,
    message_id: int,
    text: str,
    keyboard: list[list[dict]] | None = None,
) -> ApiCall:
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if keyboard is not None:
        payload["reply_markup"] = _keyboard_json(keyboard)
    return ApiCall("editMessageText", payload)


def _answer(callback_id: str, text: str | None = None) -> ApiCall:
    payload: dict[str, Any] = {"callback_query_id": callback_id}
    if text:
        payload["text"] = text
    return ApiCall("answerCallbackQuery", payload)


def _delete(chat_id: int, message_id: int) -> ApiCall:
    """Remove a message (used to clear the menu after a selection)."""
    return ApiCall("deleteMessage", {"chat_id": chat_id, "message_id": message_id})


# ---------------------------------------------------------------------------
# Update handling
# ---------------------------------------------------------------------------

def handle_update(
    update: dict[str, Any],
    metro: MetroData,
    now: str | None = None,
) -> list[ApiCall]:
    """
    Process one Telegram update. Returns the ordered list of API calls
    to perform (executed by the caller via HTTP).
    """
    now = now or tehran_now().strftime("%H:%M:%S")
    today = day_type_for(tehran_today())

    if "callback_query" in update:
        return _handle_callback(update["callback_query"], metro, now, today)
    if "message" in update:
        return _handle_message(update["message"], metro, now, today)
    return []  # ignore everything else (edited messages, etc.)


def _handle_message(
    msg: dict[str, Any],
    metro: MetroData,
    now: str,
    today: str,
) -> list[ApiCall]:
    chat_id = msg.get("chat", {}).get("id")
    if chat_id is None:
        return []

    text = (msg.get("text") or "").strip()
    # First token only: strips bot mention ("/start@TimeMetro_ir_Bot")
    # and ignores deep-link args ("/start site" → "/start")
    cmd = text.split()[0].split("@", 1)[0].lower() if text else ""

    if cmd in ("/start", "/menu"):
        return [
            _send(
                chat_id,
                WELCOME_TEXT if cmd == "/start" else MENU_TEXT,
                stations_keyboard(metro.stations),
            )
        ]
    if cmd == "/help":
        return [_send(chat_id, HELP_TEXT)]

    # default: show menu so users who send plain text aren't stuck
    return [_send(chat_id, MENU_TEXT, stations_keyboard(metro.stations))]


def _handle_callback(
    cb: dict[str, Any],
    metro: MetroData,
    now: str,
    today: str,
) -> list[ApiCall]:
    callback_id = cb.get("id", "")
    data = cb.get("data") or ""
    message = cb.get("message") or {}
    chat_id = message.get("chat", {}).get("id")
    message_id = message.get("message_id")

    # Always acknowledge the tap first (prevents the spinner on Telegram UI)
    calls: list[ApiCall] = [_answer(callback_id)]

    if chat_id is None or message_id is None:
        return [c for c in calls if c]

    parts = data.split(":")

    if data == "menu":
        calls.append(
            _edit(chat_id, message_id, MENU_TEXT, stations_keyboard(metro.stations))
        )
        return calls

    if len(parts) >= 2 and parts[0] in ("sel", "st", "full", "day"):
        try:
            station_idx = int(parts[1])
        except ValueError:
            return calls
        if not 0 <= station_idx < len(metro.stations):
            return calls

        mode = parts[2] if len(parts) > 2 else MODE_AUTO
        if mode not in ("a", "n", "h"):
            mode = MODE_AUTO

        if parts[0] == "day":
            # payload carries CURRENT mode; compute the toggle target
            mode = next_mode(mode, today)

        if parts[0] == "sel":
            # Fresh pick from the menu → delete the list, SEND a new station
            # card so the user sees a message arrive (no in-place "loading").
            calls.append(_delete(chat_id, message_id))
            text = build_summary_for(metro, station_idx, mode, today, now=now)
            calls.append(
                _send(
                    chat_id,
                    text,
                    summary_keyboard(station_idx, mode, today),
                )
            )
            return calls

        if parts[0] in ("st", "day"):
            # Refresh / day-toggle → update the card in place (fast, no spam)
            text = build_summary_for(metro, station_idx, mode, today, now=now)
            calls.append(
                _edit(
                    chat_id,
                    message_id,
                    text,
                    summary_keyboard(station_idx, mode, today),
                )
            )
        else:  # full — edit card into full timetable
            text = build_full_for(metro, station_idx, mode, today, now=now)
            if len(text) > 4000:
                for chunk in split_message(text, 4000):
                    calls.append(_send(chat_id, chunk))
                calls.append(
                    _edit(
                        chat_id,
                        message_id,
                        "📋 جدول کامل در پیام‌های بالا ارسال شد.",
                        full_keyboard(station_idx, mode),
                    )
                )
            else:
                calls.append(
                    _edit(
                        chat_id,
                        message_id,
                        text,
                        full_keyboard(station_idx, mode),
                    )
                )
        return calls

    return calls


# ---------------------------------------------------------------------------
# HTTP executor (used by the Worker and tests)
# ---------------------------------------------------------------------------

def execute_calls(
    token: str,
    calls: list[ApiCall],
    http_post: Callable[[str, dict], dict] | None = None,
) -> list[dict]:
    """
    Execute API calls. `http_post(path, payload) -> response json` is
    injectable for tests; defaults to urllib (available in Workers).
    """
    if http_post is None:
        http_post = _urllib_post

    results = []
    for call in calls:
        try:
            resp = http_post(f"/bot{token}/{call.method}", call.payload)
            results.append(resp)
        except Exception as exc:  # noqa: BLE001 — one failed call must not kill the rest
            logger.warning("Telegram API %s failed: %s", call.method, exc)
            results.append({"ok": False, "error": str(exc)})
    return results


def _urllib_post(path: str, payload: dict) -> dict:
    import json
    import urllib.request

    url = f"{API_BASE}{path}"
    # reply_markup is already a dict — json-encode the whole payload
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build_set_webhook_url(token: str, webhook_url: str, secret: str | None = None) -> str:
    """URL to register the webhook (called once at deploy time)."""
    params: dict[str, str] = {"url": webhook_url}
    if secret:
        params["secret_token"] = secret
    return f"{API_BASE}/bot{token}/setWebhook?" + urlencode(params)
