"""Who may use Edda: a login page with a signed session cookie, a trusted reverse-proxy header, or nobody
checks (EDDA_AUTH=none). Plus a read-only API token for players and scripts, and the read-only mode.

Only the standard library is used: scrypt for the password hash and HMAC-SHA256 for the session cookie.
Change the generated password with:   docker exec -it edda python -m edda.auth passwd
"""
import base64
import getpass
import hashlib
import hmac
import ipaddress
import json
import math
import os
import secrets
import sys
import threading
import time

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel

from . import config

MIN_PASSWORD = 8
router = APIRouter()
COOKIE = "edda_session"
PUBLIC_API = {"/api/login", "/api/logout", "/api/me"}
END_SESSIONS = "/api/sessions/end-all"  # writes no music, so read-only mode allows it
READING_POSTS = {"/api/organize/preview", "/api/batch/preview"}  # POST only because the album list is long: nothing is written
_state: dict = {}  # username, hash (scrypt), secret, generation of the sessions, trusted proxy networks
_fails: dict = {}  # ("ip", address) or ("user", name) -> (attempts that failed, time of the last one)
_fails_lock = threading.Lock()
_refused: set = set()  # addresses already reported for sending the proxy header without being trusted
FORGET_AFTER = 3600  # seconds without attempts after which the count starts again
# (attempts before any wait, longest wait in seconds). The wait starts at 30 s and doubles. Per user it stays short:
# anyone can type the user name, and they must not be able to keep its owner out for long.
LIMITS = {"ip": (5, 900), "user": (20, 60)}


# ---------------------------------------------------------------- passwords

def hash_password(password: str, salt: bytes | None = None) -> dict:
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return {"salt": salt.hex(), "hash": h.hex(), "n": 2**14, "r": 8, "p": 1}


def check_password(password: str, stored: dict) -> bool:
    h = hashlib.scrypt(password.encode(), salt=bytes.fromhex(stored["salt"]), n=stored["n"], r=stored["r"],
                       p=stored["p"], dklen=32)
    return hmac.compare_digest(h.hex(), stored["hash"])


def _read_auth_file() -> dict:
    try:
        return json.loads(config.AUTH_FILE.read_text())
    except (OSError, ValueError):
        return {}


def _write_auth_file(data: dict):
    config.AUTH_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = config.AUTH_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    os.chmod(tmp, 0o600)
    tmp.replace(config.AUTH_FILE)


def setup():
    """At startup: load or create the session key and, in password mode, the login."""
    data = _read_auth_file()
    changed = False
    if not data.get("secret"):
        data["secret"] = secrets.token_hex(32)
        changed = True
    if config.AUTH_MODE == "password" and not config.PASSWORD and not data.get("password"):
        pw = secrets.token_urlsafe(12)
        data.update(username=config.USERNAME, password=hash_password(pw))
        changed = True
        print(f"Edda: created the login  {config.USERNAME} / {pw}  (change it with EDDA_PASSWORD, or with "
              "`python -m edda.auth passwd` inside the container)", flush=True)
    if changed:
        _write_auth_file(data)
    _state.clear()
    _state["secret"] = bytes.fromhex(data["secret"])
    if config.PASSWORD:  # the environment wins over the generated login
        _state.update(username=config.USERNAME, hash=hash_password(config.PASSWORD))
    else:
        _state.update(username=data.get("username", config.USERNAME), hash=data.get("password"))
    if config.AUTH_MODE not in ("password", "proxy", "none"):
        raise SystemExit(f"EDDA_AUTH must be password, proxy or none (it is {config.AUTH_MODE!r})")
    _state["generation"] = data.get("generation", 0)
    _state["proxies"] = _networks(config.TRUSTED_PROXIES)
    if config.AUTH_MODE == "proxy" and not _state["proxies"]:
        raise SystemExit("EDDA_AUTH=proxy needs EDDA_TRUSTED_PROXIES: the address or network your proxy connects "
                         "from (for example 172.18.0.0/16)")
    if config.AUTH_MODE == "password" and config.PASSWORD and len(config.PASSWORD) < MIN_PASSWORD:
        raise SystemExit(f"EDDA_PASSWORD must have at least {MIN_PASSWORD} characters")
    if config.AUTH_MODE == "none":
        print("Edda: EDDA_AUTH=none, anyone who can reach this port can edit the library", flush=True)


# ---------------------------------------------------------------- proxies

def _networks(text: str) -> list:
    try:
        return [ipaddress.ip_network(part.strip(), strict=False) for part in text.split(",") if part.strip()]
    except ValueError as e:
        raise SystemExit(f"EDDA_TRUSTED_PROXIES: {e}") from e


def _trusted(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return any(ip in net for net in _state.get("proxies", []))


def _peer(request: Request) -> str:
    return request.client.host if request.client else "?"


def client_address(request: Request) -> str:
    """Who is asking: the connection's address, or behind a trusted proxy the last one it did not add itself
    (X-Forwarded-For: anything further left may have been written by the client)."""
    who = _peer(request)
    if not _trusted(who):
        return who
    for hop in reversed(request.headers.get("x-forwarded-for", "").split(",")):
        if hop.strip():
            who = hop.strip()
            if not _trusted(who):
                break
    return who


# ---------------------------------------------------------------- sessions

def make_session(user: str) -> str:
    payload = base64.urlsafe_b64encode(json.dumps({"u": user, "g": _state["generation"],
                                                   "e": int(time.time()) + config.SESSION_DAYS * 86400})
                                       .encode()).decode().rstrip("=")
    sig = hmac.new(_state["secret"], payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def read_session(value: str | None) -> str | None:
    if not value or "." not in value or "secret" not in _state:
        return None
    payload, sig = value.rsplit(".", 1)
    good = hmac.new(_state["secret"], payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, good):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except ValueError:
        return None
    if data.get("g") != _state["generation"]:  # closed with "close every session" or a password change
        return None
    return data.get("u") if data.get("e", 0) > time.time() else None


def current_user(request: Request) -> str | None:
    """The logged-in user, "token" for the read-only API token, or None."""
    if config.AUTH_MODE == "none":
        return "anonymous"
    authz = request.headers.get("authorization", "")
    if config.API_TOKEN and authz.startswith("Bearer ") and hmac.compare_digest(authz[7:].strip(), config.API_TOKEN):
        return "token"
    if config.AUTH_MODE == "proxy":
        name, peer = request.headers.get(config.PROXY_HEADER), _peer(request)
        if name and not _trusted(peer):
            if peer not in _refused and len(_refused) < 100:
                _refused.add(peer)
                print(f"Edda: ignoring {config.PROXY_HEADER} from {peer}, which is not in EDDA_TRUSTED_PROXIES", flush=True)
            return None
        return name or None
    return read_session(request.cookies.get(COOKIE))


# ---------------------------------------------------------------- middleware

async def guard(request: Request, call_next):
    """Runs before every request: logs in, read-only token and read-only mode."""
    path = request.url.path
    is_api = path.startswith("/api/")
    if (is_api and path in PUBLIC_API) or path == "/healthz":
        return await call_next(request)
    if not is_api and path not in ("/", "/index.html"):
        return await call_next(request)  # static files (the login page needs them); they hold no data
    user = current_user(request)
    if user is None:
        if is_api:
            return JSONResponse({"detail": "log in first"}, status_code=401)
        return RedirectResponse("/login.html", status_code=303)
    writing = request.method not in ("GET", "HEAD", "OPTIONS") and path not in READING_POSTS
    if writing and user == "token":
        return JSONResponse({"detail": "the API token is read-only"}, status_code=403)
    if writing and config.READ_ONLY and path != END_SESSIONS:
        return JSONResponse({"detail": "Edda is in read-only mode (EDDA_READ_ONLY)"}, status_code=403)
    request.state.user = user
    return await call_next(request)


# ---------------------------------------------------------------- endpoints

class LoginRequest(BaseModel):
    username: str
    password: str


def _wait(key: tuple, now: float) -> int:
    """Seconds this address or user must still wait before trying again."""
    n, last = _fails.get(key, (0, 0.0))
    free, longest = LIMITS[key[0]]
    if n < free or now - last >= FORGET_AFTER:
        return 0
    return max(0, math.ceil(last + min(30 * 2 ** min(n - free, 10), longest) - now))


def _attempt(keys: list):
    """Count the attempt before the password is checked, so parallel guesses cannot all slip through."""
    now = time.time()
    with _fails_lock:
        wait = max(_wait(k, now) for k in keys)
        if wait:
            raise HTTPException(429, f"too many wrong passwords, wait {wait} seconds", headers={"Retry-After": str(wait)})
        for k in [k for k, (_, last) in _fails.items() if now - last >= FORGET_AFTER]:
            del _fails[k]
        for k in keys:
            _fails[k] = (_fails.get(k, (0, 0.0))[0] + 1, now)


@router.post("/api/login")
def login(req: LoginRequest, request: Request, response: Response):
    if config.AUTH_MODE != "password":
        raise HTTPException(400, f"logins are not used here (EDDA_AUTH={config.AUTH_MODE})")
    username = req.username.strip()
    keys = [("ip", client_address(request)), ("user", username[:100])]
    _attempt(keys)
    stored = _state.get("hash")
    ok = (stored is not None and hmac.compare_digest(username.encode(), _state["username"].encode())
          and check_password(req.password, stored))
    if not ok:
        raise HTTPException(401, "wrong user or password")
    with _fails_lock:
        for k in keys:
            _fails.pop(k, None)
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(COOKIE, make_session(_state["username"]), max_age=config.SESSION_DAYS * 86400,
                        httponly=True, samesite="strict", secure=secure, path="/")
    return {"user": _state["username"]}


def _end_sessions(data: dict):
    data["generation"] = data.get("generation", 0) + 1


@router.post(END_SESSIONS)
def end_all_sessions(response: Response):
    """Log out every browser, this one included."""
    if config.AUTH_MODE != "password":
        raise HTTPException(400, f"logins are not used here (EDDA_AUTH={config.AUTH_MODE})")
    data = _read_auth_file()
    data.setdefault("secret", _state["secret"].hex())
    _end_sessions(data)
    _write_auth_file(data)
    _state["generation"] = data["generation"]
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.post("/api/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/api/me")
def me(request: Request):
    return {"user": current_user(request), "auth": config.AUTH_MODE, "readOnly": config.READ_ONLY}


# ---------------------------------------------------------------- command line

def _passwd():
    user = input(f"User [{config.USERNAME}]: ").strip() or config.USERNAME
    pw = getpass.getpass("New password: ")
    if len(pw) < MIN_PASSWORD or pw != getpass.getpass("Again: "):
        sys.exit(f"Passwords differ or are shorter than {MIN_PASSWORD} characters; nothing changed.")
    data = _read_auth_file()
    data.update(username=user, password=hash_password(pw))
    data.setdefault("secret", secrets.token_hex(32))
    _end_sessions(data)  # whoever knew the old password is logged out
    _write_auth_file(data)
    print("Saved. Restart Edda. (EDDA_PASSWORD, if set, still wins.)")


if __name__ == "__main__":
    if sys.argv[1:] == ["passwd"]:
        _passwd()
    else:
        sys.exit("usage: python -m edda.auth passwd")
