"""
Register a bot webhook (Telegram or Bale) with your deployed Worker URL.

Usage (from telegram-bot/):
    # Telegram (default)
    export TELEGRAM_BOT_TOKEN=...          # or .env
    export WEBHOOK_URL=https://timemetro-bot.<account>.workers.dev/webhook
    export WEBHOOK_SECRET=...              # optional, must match Worker secret
    .venv/bin/python scripts/set_webhook.py

    # Bale
    export BOT_PLATFORM=bale
    export BALE_BOT_TOKEN=...
    export WEBHOOK_URL=https://timemetro-bot.<account>.workers.dev/webhook/bale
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

from bot.platform import BALE, TELEGRAM  # noqa: E402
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

    which = (os.environ.get("BOT_PLATFORM") or "telegram").strip().lower()
    platform = BALE if which == "bale" else TELEGRAM

    if platform is BALE:
        token = (os.environ.get("BALE_BOT_TOKEN") or "").strip()
        default_suffix = "/webhook/bale"
        token_env = "BALE_BOT_TOKEN"
    else:
        token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
        default_suffix = "/webhook"
        token_env = "TELEGRAM_BOT_TOKEN"

    webhook_url = (os.environ.get("WEBHOOK_URL") or "").strip()
    secret = (os.environ.get("WEBHOOK_SECRET") or "").strip() or None

    if not token:
        print(f"ERROR: {token_env} not set", file=sys.stderr)
        return 1
    if not webhook_url:
        print(
            f"ERROR: WEBHOOK_URL not set (e.g. https://timemetro-bot.<account>.workers.dev{default_suffix})",
            file=sys.stderr,
        )
        return 1
    if not webhook_url.endswith(default_suffix):
        print(f"WARNING: URL should end with {default_suffix}", file=sys.stderr)

    result = _post(build_set_webhook_url(token, webhook_url, secret, platform))
    print(f"setWebhook ({platform.name}) →", json.dumps(result, ensure_ascii=False))
    if not result.get("ok"):
        return 1

    info = _get(f"{platform.api_base}/bot{token}/getWebhookInfo")
    print("getWebhookInfo →", json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
