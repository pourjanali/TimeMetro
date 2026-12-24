"""Pure keyboard layouts — no Telegram framework dependencies.

Each keyboard is a list of rows; each row is a list of
{"text": ..., "callback_data": ...} dicts. Adapters convert these to
python-telegram-bot InlineKeyboardMarkup (local mode) or raw
reply_markup JSON (serverless webhook mode).

callback_data grammar (stateless — no server memory):
  menu                  → station list (edit current message)
  sel:<idx>:<mode>      → pick station from menu → SEND new card
  st:<idx>:<mode>       → refresh/update existing card (edit)
  full:<idx>:<mode>     → full timetable (edit)
  day:<idx>:<mode>      → switch mode (payload = current; server computes next)
"""

from __future__ import annotations

from .messages import MODE_AUTO, next_mode, rtl


def _rows(keyboard: list[list[dict]]) -> list[list[dict]]:
    return keyboard


def stations_keyboard(stations: list[str]) -> list[list[dict]]:
    """Two-column grid in metro line order (El Goli → Nur), RTL labels."""
    rows: list[list[dict]] = []
    for i in range(0, len(stations), 2):
        row = [{"text": rtl(stations[i]), "callback_data": f"sel:{i}:{MODE_AUTO}"}]
        if i + 1 < len(stations):
            row.append(
                {"text": rtl(stations[i + 1]), "callback_data": f"sel:{i + 1}:{MODE_AUTO}"}
            )
        rows.append(row)
    rows.append([{"text": rtl("🔄 به‌روزرسانی فهرست"), "callback_data": "menu"}])
    return _rows(rows)


def summary_keyboard(station_idx: int, mode: str, today: str) -> list[list[dict]]:
    if mode == MODE_AUTO:
        # pressing switches to explicit opposite of today
        toggle_label = "روز تعطیل" if today == "normal" else "روز عادی"
    else:
        toggle_label = "🔄 تشخیص خودکار"

    return _rows(
        [
            [
                {
                    "text": rtl("📅 جدول کامل"),
                    "callback_data": f"full:{station_idx}:{mode}",
                },
                {
                    "text": rtl(toggle_label),
                    "callback_data": f"day:{station_idx}:{mode}",
                },
            ],
            [
                {
                    "text": rtl("🔄 تازه‌سازی"),
                    "callback_data": f"st:{station_idx}:{mode}",
                },
                {
                    "text": rtl("🔙 لیست ایستگاه‌ها"),
                    "callback_data": "menu",
                },
            ],
        ]
    )


def full_keyboard(station_idx: int, mode: str) -> list[list[dict]]:
    return _rows(
        [
            [
                {
                    "text": rtl("🔙 خلاصه"),
                    "callback_data": f"st:{station_idx}:{mode}",
                },
                {
                    "text": rtl("لیست ایستگاه‌ها"),
                    "callback_data": "menu",
                },
            ]
        ]
    )


def no_keyboard() -> list[list[dict]]:
    """Empty keyboard — used to collapse a menu after a selection."""
    return []
