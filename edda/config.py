"""Settings from the environment, and the fixed names and limits the rest of the app shares.

Every setting is documented in .env.example. Values are read once, when the app starts.
"""
import os
from pathlib import Path

from . import __version__


def _flag(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


MUSIC = Path(os.environ.get("MUSIC_DIR", "/music")).resolve()
DATA = Path(os.environ.get("DATA_DIR", "/data"))
# Optional: the JSON cache of an external lyrics job that knows which songs are instrumental. Empty = not used.
LYRICS_JOB_CACHE = Path(os.environ["LYRICS_JOB_CACHE"]) if os.environ.get("LYRICS_JOB_CACHE", "").strip() else None
FANART_KEY = os.environ.get("FANART_API_KEY", "")

# AI (artist summaries and lyrics translation). EDDA_AI_PROVIDER: "gemini", "openai" (any OpenAI-compatible
# API: OpenAI, OpenRouter, Ollama, LM Studio...) or "none". Unset: gemini when GEMINI_API_KEY is set, openai
# when EDDA_AI_BASE_URL or EDDA_AI_API_KEY is set, else none.
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
AI_KEY = os.environ.get("EDDA_AI_API_KEY", "") or GEMINI_KEY
AI_BASE_URL = os.environ.get("EDDA_AI_BASE_URL", "").strip().rstrip("/")
AI_PROVIDER = os.environ.get("EDDA_AI_PROVIDER", "").strip().lower() or (
    "gemini" if GEMINI_KEY else "openai" if AI_BASE_URL or os.environ.get("EDDA_AI_API_KEY") else "none")
AI_MODEL = (os.environ.get("EDDA_AI_MODEL", "") or os.environ.get("GEMINI_MODEL", "")).strip() or {
    "gemini": "gemini-flash-latest", "openai": "gpt-4o-mini"}.get(AI_PROVIDER, "")
if AI_PROVIDER == "openai" and not AI_BASE_URL:
    AI_BASE_URL = "https://api.openai.com/v1"

# Lyrics translation: target language code (es, de, fr, pt-BR, es-419...). Empty = no translations.
# Saved next to the song as Song.<language>.lrc (es-419 -> Song.es.lrc).
TRANSLATE_TO = os.environ.get("EDDA_TRANSLATE_TO", "").strip()

# Skald (Android player) integration: /api/skald/* and the logo previews sized for it. Off by default.
SKALD = _flag("EDDA_SKALD")

# Access. EDDA_AUTH: "password" (default: a login page), "proxy" (a reverse proxy such as Authelia or
# Authentik has already logged the user in and passes the name in EDDA_PROXY_HEADER, believed only from
# EDDA_TRUSTED_PROXIES) or "none".
AUTH_MODE = os.environ.get("EDDA_AUTH", "password").strip().lower()
USERNAME = os.environ.get("EDDA_USERNAME", "admin").strip() or "admin"
PASSWORD = os.environ.get("EDDA_PASSWORD", "")  # empty: a random one is created and printed in the log
PROXY_HEADER = os.environ.get("EDDA_PROXY_HEADER", "Remote-User")
# Addresses or networks of your reverse proxy, comma separated. Required with EDDA_AUTH=proxy.
TRUSTED_PROXIES = os.environ.get("EDDA_TRUSTED_PROXIES", "")
API_TOKEN = os.environ.get("EDDA_API_TOKEN", "")  # read-only access for players and scripts (Bearer token)
READ_ONLY = _flag("EDDA_READ_ONLY")  # browse and compare, but never write to the music folder
SESSION_DAYS = int(os.environ.get("EDDA_SESSION_DAYS", "30"))

# AcoustID: identifies songs by their sound. An application key from https://acoustid.org/new-application and, from
# 2027, the key of an AcoustID user (https://acoustid.org/api-key). Empty = the button is not shown.
ACOUSTID_KEY = os.environ.get("ACOUSTID_API_KEY", "").strip()
ACOUSTID_USER_KEY = os.environ.get("ACOUSTID_USER_KEY", "").strip()
BUILD = os.environ.get("EDDA_BUILD", "").strip()[:7]  # the commit the image was built from, shown next to the version

TRASH = MUSIC / ".edda-trash"  # duplicate albums set aside: inside the music folder, so moving there is instant
HISTORY = DATA / "history.jsonl"
COVERS_BAK = DATA / "covers-backup"
THUMBS = DATA / "thumbs"
LOGO_CANDS = DATA / "logo-candidates"
DISCO_FILE = DATA / "discography-cache.json"
ALBUM_FACTS_FILE = DATA / "album-facts.json"  # Skald: the Wikipedia intro and one fun fact per album
AUTH_FILE = DATA / "auth.json"  # generated login (password hash) and the key that signs sessions

AUDIO = {".mp3", ".flac", ".m4a", ".ogg", ".opus", ".wav", ".aiff", ".aif", ".dsf", ".wv", ".ape", ".wma"}
IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
LOGO_EXT = {".png", ".svg", ".webp"}
FOLDER_COVER_NAMES = {"cover", "folder", "front"}  # what music servers look for before the embedded picture
MAX_COVER = 1400  # px, longest side of an embedded cover
# Cover suggestions from iTunes and Deezer too (they get the artist and album title). Off unless whoever runs Edda
# turns them on: those services' terms do not clearly allow saving their artwork into files.
DIGITAL_COVERS = os.environ.get("EDDA_DIGITAL_COVERS", "").strip().lower() in ("1", "true", "yes", "on")

# MusicBrainz and the other services ask for an app name, version and a way to reach whoever runs it.
CONTACT = os.environ.get("EDDA_CONTACT", "").strip() or "https://github.com/JotnarDev/edda"
UA = f"Edda/{__version__} ( {CONTACT} )"
MB = "https://musicbrainz.org/ws/2"
LRCLIB = "https://lrclib.net/api"
AUDIODB = "https://www.theaudiodb.com/api/v1/json/123"  # TheAudioDB public key, same as Skald
