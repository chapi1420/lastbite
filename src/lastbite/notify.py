"""Sending alerts to store owners: Telegram when configured, otherwise the server log."""

import json
import logging
import urllib.request

from lastbite.config import settings

log = logging.getLogger("lastbite.alerts")


def send_telegram(chat_id: str, text: str, token: str | None = None, opener=urllib.request.urlopen) -> bool:
    token = token if token is not None else settings.telegram_token
    if not token or not chat_id:
        return False
    body = json.dumps({"chat_id": chat_id, "text": text, "parse_mode": "HTML"}).encode()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=body, headers={"Content-Type": "application/json"}
    )
    try:
        with opener(request, timeout=10) as response:
            return json.load(response).get("ok", False)
    except Exception as error:  # never let a notification failure break the scan
        log.warning("Telegram send failed: %s", error)
        return False


def notify(chat_id: str, text: str, **kwargs) -> str:
    """Deliver an alert digest. Returns the channel used."""
    if send_telegram(chat_id, text, **kwargs):
        return "telegram"
    log.info("Alert digest:\n%s", text)
    return "log"
