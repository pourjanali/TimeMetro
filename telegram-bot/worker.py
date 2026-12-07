"""
Cloudflare Worker entry — Telegram webhook for TimeMetro bot.

Deploy (from telegram-bot/):
    uv sync
    uv run pywrangler secret put TELEGRAM_BOT_TOKEN
    uv run pywrangler deploy
    # then register the webhook (see scripts/set_webhook.py)

Stateless: every Update is processed independently; all state lives in
callback_data. Timetable data is bundled via bot/timetables.py.
"""

from __future__ import annotations

import hmac
import logging
import os
from typing import Any

from workers import Response, WorkerEntrypoint

from bot.data import load_metro_data
from bot.webhook import execute_calls, handle_update

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("timemetro.worker")

# Load timetable once at cold start (module scope)
try:
    METRO = load_metro_data(index_path=None)  # falls back to timetables.py
    logger.info("Timetable loaded: %d stations", len(METRO.stations))
except Exception:
    logger.exception("Failed to load timetable")
    METRO = None  # type: ignore[assignment]


def _get_secret(env: Any) -> str:
    """Read TELEGRAM_BOT_TOKEN from Worker secrets/env."""
    token = getattr(env, "TELEGRAM_BOT_TOKEN", None) or os.environ.get(
        "TELEGRAM_BOT_TOKEN", ""
    )
    return (token or "").strip()


def _valid_secret_header(request: Any, env: Any) -> bool:
    """
    If WEBHOOK_SECRET is configured, require it on every request
    (X-Telegram-Bot-Api-Secret-Token header). If unset, allow
    (Telegram still only knows the webhook URL).
    """
    expected = getattr(env, "WEBHOOK_SECRET", None) or os.environ.get(
        "WEBHOOK_SECRET", ""
    )
    if not expected:
        return True
    got = request.headers.get("x-telegram-bot-api-secret-token", "")
    return hmac.compare_digest(str(got), str(expected))


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        from urllib.parse import urlparse

        path = urlparse(request.url).path

        if path == "/health":
            return Response.json(
                {"ok": METRO is not None, "stations": len(METRO.stations) if METRO else 0}
            )

        if path != "/webhook":
            return Response.json({"error": "not found"}, status=404)

        if request.method != "POST":
            return Response.json({"error": "method not allowed"}, status=405)

        if METRO is None:
            return Response.json({"error": "timetable not loaded"}, status=500)

        if not _valid_secret_header(request, self.env):
            # Do not leak details to unauthenticated callers
            return Response.json({"error": "unauthorized"}, status=401)

        token = _get_secret(self.env)
        if not token:
            logger.error("TELEGRAM_BOT_TOKEN secret is not set")
            return Response.json({"error": "server misconfigured"}, status=500)

        try:
            update: dict = await request.json()
        except Exception:
            return Response.json({"error": "invalid JSON"}, status=400)

        try:
            calls = handle_update(update, METRO)
        except Exception:
            logger.exception("handle_update failed")
            # 200 so Telegram doesn't retry a poison message forever
            return Response.json({"ok": False, "handled": False})

        results = await _execute_async(token, calls)
        return Response.json({"ok": True, "calls": len(calls), "results": len(results)})


async def _execute_async(token: str, calls: list) -> list[dict]:
    """Execute API calls with outbound fetch (async, Workers-native)."""
    import json

    from bot.webhook import API_BASE

    results: list[dict] = []
    for call in calls:
        url = f"{API_BASE}/bot{token}/{call.method}"
        try:
            resp = await fetch(
                url,
                method="POST",
                headers={"Content-Type": "application/json"},
                body=json.dumps(call.payload),
            )
            body = await resp.text()
            results.append({"status": resp.status})
        except Exception as exc:  # noqa: BLE001
            logger.warning("API call %s failed: %s", call.method, exc)
            results.append({"error": str(exc)})
    return results


# Workers runtime provides a global `fetch`; declare a stub for type checkers
try:
    fetch  # noqa: B018 — may be injected by runtime
except NameError:  # pragma: no cover — local/test environment
    async def fetch(*_args, **_kwargs):  # type: ignore[no-redef]
        raise RuntimeError("fetch() only exists inside the Workers runtime")
