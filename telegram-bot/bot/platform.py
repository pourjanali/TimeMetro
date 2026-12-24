"""Messaging platform abstraction — Telegram vs Bale.

Both APIs share the Update/Message/InlineKeyboard shape, but differ in:

            Telegram                     Bale
  API base  api.telegram.org             tapi.bale.ai
  formatting parse_mode=HTML             no parse_mode — always Markdown
                                        ( *bold* ,  _italic_  with spaces)
  webhook   secret_token supported       url only
  legacy    —                            callback_query_id starting with '1'
                                         → old client, no answerCallbackQuery

Message builders in messages.py always emit Telegram HTML; this module
converts at the API boundary so the core stays single-source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


def html_to_bale_markdown(text: str) -> str:
    """Convert the bot's Telegram-HTML subset to Bale's Markdown dialect.

    Bale rules (docs.bale.ai → «قالب‌بندی متن»):
      bold   — space before the first * and after the second *
      italic — space before the first _ and after the second _
    <code>/<s> have no Bale equivalent → content kept as plain text.
    """
    text = re.sub(r"<b>(.*?)</b>", r" *\1* ", text, flags=re.DOTALL)
    text = re.sub(r"<i>(.*?)</i>", r" _\1_ ", text, flags=re.DOTALL)
    text = re.sub(r"<code>(.*?)</code>", r"\1", text, flags=re.DOTALL)
    text = re.sub(r"<s>(.*?)</s>", r"\1", text, flags=re.DOTALL)
    # strip any leftover tags (defensive — builders use only the above)
    text = re.sub(r"</?[a-zA-Z][^>]*>", "", text)
    # collapse the extra spaces the bold/italic rules introduce
    # (keep newlines intact)
    text = re.sub(r"[^\S\n]{2,}", " ", text)
    return text


@dataclass(frozen=True)
class Platform:
    name: str
    api_base: str
    supports_html: bool
    supports_webhook_secret: bool
    # Bale: answerCallbackQuery ids starting with '1' are old clients
    # that do not support the method — skip it for them.
    skip_legacy_callback_answer: bool = False

    def format_text(self, text: str) -> str:
        if self.supports_html:
            return text
        return html_to_bale_markdown(text)


TELEGRAM = Platform(
    name="telegram",
    api_base="https://api.telegram.org",
    supports_html=True,
    supports_webhook_secret=True,
)

BALE = Platform(
    name="bale",
    api_base="https://tapi.bale.ai",
    supports_html=False,
    supports_webhook_secret=False,
    skip_legacy_callback_answer=True,
)
