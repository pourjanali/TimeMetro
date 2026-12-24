"""
Cloudflare Worker entry — Telegram + Bale webhooks for TimeMetro bot.

Routes:
    POST /webhook       → Telegram (TELEGRAM_BOT_TOKEN)
    POST /webhook/bale  → Bale     (BALE_BOT_TOKEN, optional)
    GET  /health        → readiness probe

Deploy (from telegram-bot/):
    uv sync
    uv run pywrangler secret put TELEGRAM_BOT_TOKEN
    uv run pywrangler deploy
    # then register the webhook (see scripts/set_webhook.py)

Stateless: every Update is processed independently; all state lives in
callback_data. Timetable data is bundled via bot/timetables.py.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
from typing import Any
from urllib.parse import urlparse

from workers import Response, WorkerEntrypoint, fetch

from bot.data import load_metro_data
from bot.platform import BALE, TELEGRAM, Platform
from bot.webhook import handle_update

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("timemetro.worker")

# Load timetable once at cold start (module scope)
try:
    METRO = load_metro_data(index_path=None)  # falls back to timetables.py
    logger.info("Timetable loaded: %d stations", len(METRO.stations))
except Exception:
    logger.exception("Failed to load timetable")
    METRO = None  # type: ignore[assignment]


def _get_secret(env: Any, name: str) -> str:
    """Read a Worker secret/env var. Returns '' when missing."""
    value = None
    try:
        value = getattr(env, name, None)
    except Exception:  # noqa: BLE001 — env proxy can raise for missing keys
        value = None
    if value is None:
        return ""
    return str(value).strip()


def _header(request: Any, name: str) -> str:
    """Read a request header. JS Headers.get takes exactly one argument."""
    try:
        got = request.headers.get(name)
    except Exception:  # noqa: BLE001
        return ""
    return "" if got is None else str(got)


def _valid_secret_header(request: Any, env: Any, platform: Platform) -> bool:
    """
    Telegram: if WEBHOOK_SECRET is configured, require it on every request
    (X-Telegram-Bot-Api-Secret-Token header). If unset, allow.
    Bale: setWebhook has no secret_token — skip the header check.
    """
    if not platform.supports_webhook_secret:
        return True
    expected = _get_secret(env, "WEBHOOK_SECRET")
    if not expected:
        return True
    got = _header(request, "X-Telegram-Bot-Api-Secret-Token")
    return hmac.compare_digest(got, expected)


# path → (platform, secret env var)
_ROUTES: dict[str, tuple[Platform, str]] = {
    "/webhook": (TELEGRAM, "TELEGRAM_BOT_TOKEN"),
    "/webhook/bale": (BALE, "BALE_BOT_TOKEN"),
}


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        path = urlparse(request.url).path

        if path == "/health":
            return Response.json(
                {
                    "ok": METRO is not None,
                    "stations": len(METRO.stations) if METRO else 0,
                    "has_token": bool(_get_secret(self.env, "TELEGRAM_BOT_TOKEN")),
                    "has_bale_token": bool(_get_secret(self.env, "BALE_BOT_TOKEN")),
                    "has_webhook_secret": bool(
                        _get_secret(self.env, "WEBHOOK_SECRET")
                    ),
                }
            )

        route = _ROUTES.get(path)
        if route is None:
            return Response.json({"error": "not found"}, status=404)
        platform, token_env = route

        if request.method != "POST":
            return Response.json({"error": "method not allowed"}, status=405)

        if METRO is None:
            return Response.json({"error": "timetable not loaded"}, status=500)

        if not _valid_secret_header(request, self.env, platform):
            logger.warning("%s webhook rejected: bad/missing secret token", platform.name)
            return Response.json({"error": "unauthorized"}, status=401)

        token = _get_secret(self.env, token_env)
        if not token:
            # Bale is optional: 404 keeps it invisible until configured
            if platform is BALE:
                return Response.json({"error": "not found"}, status=404)
            logger.error("%s secret is not set", token_env)
            return Response.json({"error": "server misconfigured"}, status=500)

        try:
            # json.loads(await request.text()) guarantees a plain Python dict
            # regardless of FFI proxy quirks.
            update: dict = json.loads(await request.text())
        except Exception:
            logger.warning("%s webhook rejected: invalid JSON body", platform.name)
            return Response.json({"error": "invalid JSON"}, status=400)

        if not isinstance(update, dict):
            return Response.json({"error": "invalid update shape"}, status=400)

        try:
            calls = handle_update(update, METRO, platform=platform)
        except Exception:
            logger.exception("handle_update failed (%s)", platform.name)
            # 200 so the messenger doesn't retry a poison message forever
            return Response.json({"ok": False, "handled": False})

        results = await _execute_async(token, calls, platform.api_base)

        failed = [r for r in results if r.get("error") or r.get("status", 200) >= 400]
        if failed:
            # Non-2xx so the messenger schedules a retry and getWebhookInfo
            # surfaces last_error_message for debugging.
            logger.error("%s API failures: %s", platform.name, failed)
            return Response.json(
                {"ok": False, "calls": len(calls), "failures": failed},
                status=502,
            )

        return Response.json({"ok": True, "calls": len(calls), "results": len(results)})


async def _execute_async(token: str, calls: list, api_base: str) -> list[dict]:
    """Execute Bot API calls concurrently via the Workers-native fetch.

    All calls are independent (answer / delete / send), so running them
    in parallel makes the wall-clock cost ≈ one RTT instead of N.
    `api_base` is https://api.telegram.org or https://tapi.bale.ai.
    """

    async def _one(call) -> dict[str, Any]:
        url = f"{api_base}/bot{token}/{call.method}"
        try:
            resp = await fetch(
                url,
                method="POST",
                headers={"Content-Type": "application/json"},
                body=json.dumps(call.payload),
            )
            status = int(resp.status)
            body_text = await resp.text()
            entry: dict[str, Any] = {"method": call.method, "status": status}
            if status >= 400:
                # Include the API's error description (never the token)
                entry["detail"] = body_text[:300]
            return entry
        except Exception as exc:  # noqa: BLE001
            logger.warning("API call %s failed: %s", call.method, exc)
            return {"method": call.method, "error": str(exc)}

    # gather preserves input order in results
    return list(await asyncio.gather(*(_one(c) for c in calls)))
