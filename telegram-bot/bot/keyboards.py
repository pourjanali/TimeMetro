"""Pure keyboard layouts — no Telegram framework dependencies.

Each keyboard is a list of rows; each row is a list of
{"text": ..., "callback_data": ...} dicts. Adapters convert these to
python-telegram-bot InlineKeyboardMarkup (local mode) or raw
reply_markup JSON (serverless webhook mode).
"""

from __future__ import annotations

from .messages import MODE_AUTO, mode_label

# callback_data grammar (all stateless — no server memory needed):
#   menu                  → station list
#   st:<idx>:<mode>       → summary for station (mode = a|n|h)
#   full:<idx>:<mode>     → full timetable
#   day:<idx>:<mode>      → switch mode (payload = current mode; server computes next)


def _rows(keyboard: list[list[dict]]) -> list[list[dict]]:
    return keyboard


def stations_keyboard(stations: list[str]) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for i in range(0, len(stations), 2):
        row = [{"text": stations[i], "callback_data": f"st:{i}:{MODE_AUTO}"}]
        if i + 1 < len(stations):
            row.append(
                {"text": stations[i + 1], "callback_data": f"st:{i + 1}:{MODE_AUTO}"}
            )
        rows.append(row)
    rows.append([{"text": "🔄 به‌روزرسانی فهرست", "callback_data": "menu"}])
    return _rows(rows)


def summary_keyboard(station_idx: int, mode: str, today: str) -> list[list[dict]]:
    # Toggle button shows what pressing it will switch TO
    from .messages import next_mode

    nxt = next_mode(mode, today)
    if mode == MODE_AUTO:
        # pressing switches to explicit opposite of today
        toggle_label = (
            "روز تعطیل" if today == "normal" else "روز عادی"
        )
    else:
        toggle_label = "🔄 تشخیص خودکار"

    return _rows(
        [
            [
                {
                    "text": "📅 جدول کامل",
                    "callback_data": f"full:{station_idx}:{mode}",
                },
                {"text": toggle_label, "callback_data": f"day:{station_idx}:{mode}"},
            ],
            [
                {
                    "text": "🔄 به‌روزرسانی",
                    "callback_data": f"st:{station_idx}:{mode}",
                },
                {"text": "🔙 لیست ایستگاه‌ها", "callback_data": "menu"},
            ],
        ]
    )


def full_keyboard(station_idx: int, mode: str) -> list[list[dict]]:
    return _rows(
        [
            [
                {
                    "text": "🔙 خلاصه",
                    "callback_data": f"st:{station_idx}:{mode}",
                },
                {"text": "لیست ایستگاه‌ها", "callback_data": "menu"},
            ]
        ]
    )
