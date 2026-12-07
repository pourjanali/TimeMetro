"""
TimeMetro Telegram bot — local entry point (long polling).

Usage:
    export TELEGRAM_BOT_TOKEN=...   (or put it in telegram-bot/.env)
    python -m bot

Production (serverless webhook) uses worker.py + Cloudflare instead.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from telegram.ext import Application, CallbackQueryHandler, CommandHandler

from .data import load_metro_data
from .handlers import cmd_help, cmd_menu, cmd_start, on_full, on_station, on_unknown
from .handlers import on_day, on_select

logging.basicConfig(
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("timemetro.bot")


def main() -> int:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(env_path)

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token or token.startswith("12345"):
        logger.error(
            "TELEGRAM_BOT_TOKEN is not set. Put it in telegram-bot/.env "
            "(see .env.example) or export it before running."
        )
        return 1

    index_override = os.environ.get("TIMEMETRO_INDEX_PATH")
    index_path = Path(index_override) if index_override else None

    metro = load_metro_data(index_path)
    logger.info(
        "Loaded timetable: %d stations, %d normal rows, %d holiday rows",
        len(metro.stations),
        len(metro.normal.timetable),
        len(metro.holiday.timetable),
    )

    app = Application.builder().token(token).build()
    app.bot_data["metro"] = metro

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("menu", cmd_menu))

    app.add_handler(CallbackQueryHandler(cmd_menu, pattern=r"^menu$"))
    app.add_handler(CallbackQueryHandler(on_select, pattern=r"^sel:\d+:[anh]$"))
    app.add_handler(CallbackQueryHandler(on_station, pattern=r"^st:\d+:[anh]$"))
    app.add_handler(CallbackQueryHandler(on_full, pattern=r"^full:\d+:[anh]$"))
    app.add_handler(CallbackQueryHandler(on_day, pattern=r"^day:\d+:[anh]$"))
    app.add_handler(CallbackQueryHandler(on_unknown))  # catch-all last

    logger.info("Starting long polling…")
    app.run_polling(allowed_updates=["message", "callback_query"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
