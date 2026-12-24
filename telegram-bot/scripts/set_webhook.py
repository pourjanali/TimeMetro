"""
Register the Telegram webhook with your deployed Worker URL.

Usage (from telegram-bot/):
    export TELEGRAM_BOT_TOKEN=...          # or .env
    export WEBHOOK_URL=https://timemetro-bot.<account>.workers.dev/webhook
    export WEBHOOK_SECRET=...              # optional, must match Worker secret
    .venv/bin/python scripts/set_webhook.py

Also prints how to verify with getWebhookInfo.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.webhook import build_set_webhook_url  # noqa: E402


def _post(url: str) -> dict:
    req = urllib.request.Request(url, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")

    token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    webhook_url = (os.environ.get("WEBHOOK_URL") or "").strip()
    secret = (os.environ.get("WEBHOOK_SECRET") or "").strip() or None

    if not token:
        print("ERROR: TELEGRAM_BOT_TOKEN not set", file=sys.stderr)
        return 1
    if not webhook_url:
        print(
            "ERROR: WEBHOOK_URL not set (e.g. https://timemetro-bot.<account>.workers.dev/webhook)",
            file=sys.stderr,
        )
        return 1
    if not webhook_url.endswith("/webhook"):
        print("WARNING: URL should end with /webhook", file=sys.stderr)

    result = _post(build_set_webhook_url(token, webhook_url, secret))
    print("setWebhook →", json.dumps(result, ensure_ascii=False))
    if not result.get("ok"):
        return 1

    info = _get(f"https://api.telegram.org/bot{token}/getWebhookInfo")
    print("getWebhookInfo →", json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
