"""The song itself, for the lyrics synchronizer to play."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from .config import AUDIO
from .paths import safe

router = APIRouter()

TYPES = {".mp3": "audio/mpeg", ".flac": "audio/flac", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".opus": "audio/ogg",
         ".wav": "audio/wav", ".aiff": "audio/aiff", ".aif": "audio/aiff"}


@router.get("/api/audio")
def audio(request: Request, file: str):
    # The read-only token is for other programs to read metadata, not to download the music.
    if getattr(request.state, "user", None) == "token":
        raise HTTPException(403, "the API token cannot play music")
    f = safe(file)
    if f.suffix.lower() not in AUDIO or not f.is_file():
        raise HTTPException(404, "file not found")
    # FileResponse answers Range requests, which the player needs to jump around the song.
    return FileResponse(f, media_type=TYPES.get(f.suffix.lower()), headers={"Cache-Control": "no-cache"})
