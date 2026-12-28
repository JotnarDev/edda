"""Settings changed from the interface, saved in DATA_DIR/settings.json (mode 0600: it can hold the Navidrome password).

Environment variables always win: a setting that comes from the environment is shown with a lock and cannot be
changed here. Only things that are safe to change while Edda runs live in this file.
"""
import json
import os
import re
import threading

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import config

router = APIRouter()
_lock = threading.Lock()

# key -> (environment variable, default)
SETTINGS = {
    "navidrome_url": ("NAVIDROME_URL", ""),
    "navidrome_user": ("NAVIDROME_USER", ""),
    "navidrome_password": ("NAVIDROME_PASSWORD", ""),
    "navidrome_rescan": ("NAVIDROME_RESCAN", True),  # ask Navidrome to rescan after each save
    "navidrome_playlists": ("NAVIDROME_PLAYLISTS", True),  # let the Playlists section edit them
    "rename_template": ("EDDA_RENAME_TEMPLATE", ""),  # how Organize names folders and files (empty: the default)
    "webhook_url": ("EDDA_WEBHOOK_URL", ""),  # where notifications go: ntfy, Discord, Telegram or any JSON receiver
    "webhook_lang": ("EDDA_WEBHOOK_LANG", "en"),  # en or es
    "process_at": ("EDDA_PROCESS_AT", ""),  # HH:MM: process new arrivals every day at that time (empty: never)
    "process_organize": ("EDDA_PROCESS_ORGANIZE", False),  # ...and move them to the Organize template
    "jellyfin_url": ("JELLYFIN_URL", ""),
    "jellyfin_key": ("JELLYFIN_API_KEY", ""),
    "plex_url": ("PLEX_URL", ""),
    "plex_token": ("PLEX_TOKEN", ""),
    "lidarr_url": ("LIDARR_URL", ""),
    "lidarr_key": ("LIDARR_API_KEY", ""),
    "genre_split_slash": ("EDDA_GENRE_SPLIT_SLASH", False),  # "Pop/Rock" counts as two genres
    "health_checks": ("EDDA_HEALTH_CHECKS", ""),  # what the health score counts, comma separated (empty: the default)
}
HEALTH_CHECKS = ("cover", "mb", "genre", "tags", "lyrics", "synced", "photo", "summary", "facts", "logo")
HEALTH_DEFAULT = HEALTH_CHECKS[:5]  # the albums; the rest is a choice
# never sent back to the browser, nor written into a backup (a webhook URL usually carries its own token)
SECRET = {"navidrome_password", "webhook_url", "jellyfin_key", "plex_token", "lidarr_key"}
# saved secret -> the address it belongs to: a new address needs the secret typed again
GOES_TO = {"navidrome_password": "navidrome_url", "jellyfin_key": "jellyfin_url", "plex_token": "plex_url", "lidarr_key": "lidarr_url"}


def _file():
    return config.DATA / "settings.json"


def _read() -> dict:
    try:
        return json.loads(_file().read_text())
    except (OSError, ValueError):
        return {}


def _cast(default, raw: str):
    if isinstance(default, bool):
        return raw.strip().lower() in ("1", "true", "yes", "on")
    return raw


def locked(key: str) -> bool:
    return bool(os.environ.get(SETTINGS[key][0], "").strip())


def get(key: str):
    env, default = SETTINGS[key]
    if locked(key):
        return _cast(default, os.environ[env])
    return _read().get(key, default)


def _checks(text: str) -> list[str]:
    return [k.strip() for k in text.split(",") if k.strip() and k.strip() != "none"]


def health_checks() -> list[str]:
    """What counts, in a fixed order; "none" is nothing at all."""
    text = get("health_checks").strip()
    return [k for k in HEALTH_CHECKS if k in _checks(text)] if text else list(HEALTH_DEFAULT)


def _server(data: dict | None = None) -> tuple[str, str]:
    """(address, user) of Navidrome, as saved or as it would be after saving data."""
    def value(key):
        return get(key) if data is None or locked(key) else data.get(key, SETTINGS[key][1])
    return value("navidrome_url").rstrip("/"), value("navidrome_user")


def public() -> dict:
    """Every setting for the interface: secrets only say whether they are set."""
    out = {}
    for key in SETTINGS:
        v = get(key)
        out[key] = {"value": bool(v) if key in SECRET else v, "locked": locked(key), "env": SETTINGS[key][0]}
    return out


class SettingsUpdate(BaseModel):
    values: dict


@router.get("/api/settings")
def read_settings():
    return public()


@router.post("/api/settings")
def write_settings(req: SettingsUpdate):
    with _lock:
        data = _read()
        before = _server()
        saved_password = get("navidrome_password")
        for key, value in req.values.items():
            if key not in SETTINGS:
                raise HTTPException(400, f"unknown setting {key}")
            if locked(key):
                raise HTTPException(400, f"{key} comes from {SETTINGS[key][0]} and can only be changed there")
            default = SETTINGS[key][1]
            if value is None:  # forget a saved value (an empty secret field means "keep it")
                data.pop(key, None)
                continue
            if isinstance(default, bool):
                value = bool(value)
            else:
                value = str(value or "").strip()
                if key in SECRET and not value:
                    continue  # an empty password field means "keep the one saved"
                if key == "rename_template" and value:
                    from .organize import check_template  # here: organize reads these settings
                    value = check_template(value)
                if key == "health_checks" and set(_checks(value)) - set(HEALTH_CHECKS):
                    raise HTTPException(400, "unknown kind of check")
                if key.endswith("_url") and value and not value.startswith(("http://", "https://")):
                    raise HTTPException(400, "the address must start with http:// or https://")
                if key == "process_at" and value and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
                    raise HTTPException(400, "write the time as HH:MM")
            data[key] = value
        # the saved password only goes to the server it was given for: a new address or user needs it again
        url, user = _server(data)
        if url and (url, user) != before and saved_password and not str(req.values.get("navidrome_password") or "").strip():
            if locked("navidrome_password"):
                raise HTTPException(400, "the password comes from NAVIDROME_PASSWORD: set NAVIDROME_URL and NAVIDROME_USER there too")
            raise HTTPException(400, "enter the Navidrome password again to change the address or user")
        for secret, address in GOES_TO.items():
            if secret == "navidrome_password":
                continue  # checked above, with the user
            saved = get(secret)
            new = str(req.values.get(address) or "").strip().rstrip("/")
            if new and saved and new != str(get(address)).rstrip("/") and not str(req.values.get(secret) or "").strip():
                raise HTTPException(400, f"enter the key again to change the address ({address})")
        f = _file()
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2))
        os.chmod(tmp, 0o600)
        tmp.replace(f)
    return public()
