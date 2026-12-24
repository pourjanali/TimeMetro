"""Apply Telegram bot profile settings via the Bot API.

Sets name, descriptions, about text and the command menu in one run.
The profile photo (logo) cannot be set via API — upload it with
@BotFather → /setuserpic.

Usage:
    export TELEGRAM_BOT_TOKEN=...   # or pass as argv[1]
    python telegram-bot/tools/configure_bot.py

Idempotent: safe to re-run; every method returns the same result.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from urllib.parse import urlencode

API = "https://api.telegram.org"

# ---------------------------------------------------------------- settings
# Display name (search + chat header)
BOT_NAME = "TimeMetro | مترو تبریز"

# Shown in search results (≤120 chars)
SHORT_DESCRIPTION = "زمان حرکت قطارهای مترو تبریز؛ سه قطار بعدی هر ایستگاه با شمارش معکوس."

# NOTE: the profile «About» text has no Bot API method — set it once via
# @BotFather → /setabouttext (value kept here for reference):
#   «برنامه زمان‌بندی مترو تبریز — زمان قطار، جدول کامل و تشخیص خودکار روز عادی/تعطیل.»

# Shown in the empty chat before /start (≤512 chars)
DESCRIPTION = "\n".join(
    [
        "🚇 زمان‌بندی قطارهای مترو تبریز، همیشه در جیب شما.",
        "",
        "• ایستگاه را انتخاب کنید؛ سه قطار بعدی هر مسیر",
        "  با شمارش معکوس نمایش داده می‌شود",
        "• جدول کامل زمان‌ها با علامت قطار بعدی",
        "• تشخیص خودکار روز عادی / تعطیل",
        "• تاریخ شمسی و اعداد فارسی",
        "",
        "داده‌ها از جدول رسمی TimeMetro (timemetro.ir).",
    ]
)

# BotFather /setcommands payload (≤100 chars per description)
COMMANDS = [
    ("start", "شروع و نمایش فهرست ایستگاه‌ها"),
    ("menu", "بازگشت به فهرست ایستگاه‌ها"),
    ("help", "راهنمای استفاده از ربات"),
]


# ---------------------------------------------------------------- helpers
def call(token: str, method: str, payload: dict) -> dict:
    url = f"{API}/bot{token}/{method}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Telegram puts the real reason in the response body
        body = exc.read().decode("utf-8", errors="replace")[:500]
        try:
            return json.loads(body)
        except ValueError:
            return {"ok": False, "description": f"HTTP {exc.code}: {body}"}


def main() -> int:
    token = (sys.argv[1] if len(sys.argv) > 1 else "").strip()
    if not token:
        import os

        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("ERROR: TELEGRAM_BOT_TOKEN not provided", file=sys.stderr)
        return 1

    steps: list[tuple[str, str, dict]] = [
        ("setMyName", "display name", {"name": BOT_NAME}),
        ("setMyShortDescription", "short description", {"short_description": SHORT_DESCRIPTION}),
        ("setMyDescription", "description", {"description": DESCRIPTION}),
        (
            "setMyCommands",
            "command menu",
            {
                "commands": [
                    {"command": c, "description": d} for c, d in COMMANDS
                ]
            },
        ),
    ]

    failed = False
    for method, label, payload in steps:
        try:
            result = call(token, method, payload)
        except Exception as exc:  # noqa: BLE001
            print(f"✗ {label}: {exc}", file=sys.stderr)
            failed = True
            continue
        if result.get("ok"):
            print(f"✓ {label}")
        else:
            print(f"✗ {label}: {result.get('description')}", file=sys.stderr)
            failed = True

    if not failed:
        print("\nAll settings applied. Upload the logo via @BotFather → /setuserpic")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
