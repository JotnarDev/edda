"""Notifications to one webhook: ntfy, Discord, a Telegram bot, or any server that takes JSON."""
import threading
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException

from . import settings
from .config import UA

router = APIRouter()
TEXT = {
    "test": ("Edda can reach you here.", "Edda puede avisarte por aquí."),
    "arrived": ("New in your library: {names}", "Nuevo en tu biblioteca: {names}"),
    "processed": ("New arrivals processed: {n}. To check by hand: {pending}.",
                  "Recién llegados procesados: {n}. Por revisar a mano: {pending}."),
}


def message(event: str, **values) -> str:
    return TEXT[event][settings.get("webhook_lang") == "es"].format(**values)


def send(event: str, **values):
    """Post one notification. Raises HTTPException when it cannot be delivered."""
    url = settings.get("webhook_url")
    if not url:
        raise HTTPException(400, "no webhook is set")
    parts = urlsplit(url)
    host, text = (parts.hostname or "").lower(), message(event, **values)
    args: dict = {"json": {"title": "Edda", "event": event, "message": text}}
    if host.endswith(("discord.com", "discordapp.com")):
        args = {"json": {"content": text, "allowed_mentions": {"parse": []}}}  # an album name never pings anyone
    elif host == "api.telegram.org":  # .../bot<token>/sendMessage?chat_id=<id>
        args = {"json": {"text": text, **dict(p.split("=", 1) for p in parts.query.split("&") if "=" in p)}}
    elif "ntfy" in host:
        args = {"content": text.encode(), "headers": {"Title": "Edda"}}
    args["headers"] = {"User-Agent": UA, **args.get("headers", {})}
    try:
        r = httpx.post(url, timeout=15, **args)
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise HTTPException(502, f"the webhook did not answer ({type(e).__name__})") from None
    if r.status_code >= 300:
        raise HTTPException(502, f"the webhook answered {r.status_code}")


def send_later(event: str, **values):
    """From background work: never waits and never fails what was being done."""
    if not settings.get("webhook_url"):
        return

    def go():
        try:
            send(event, **values)
        except Exception as e:
            print(f"Edda: notification not sent: {getattr(e, 'detail', None) or e}", flush=True)

    threading.Thread(target=go, daemon=True).start()


@router.post("/api/notify/test")
def test():
    send("test")
    return {"ok": True}
