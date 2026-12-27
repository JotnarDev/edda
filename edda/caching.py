"""ETags for covers, photos and logos: a browser (or Skald) that already has the image gets an empty 304."""
import hashlib
from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse, Response


def _known(request: Request, etag: str) -> bool:
    sent = request.headers.get("if-none-match", "")
    return etag in (value.strip().removeprefix("W/") for value in sent.split(","))


def cached_file(request: Request, path: Path, headers: dict, media_type: str | None = None) -> Response:
    st = path.stat()
    etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
    headers = {**headers, "ETag": etag}
    if _known(request, etag):
        return Response(status_code=304, headers=headers)
    return FileResponse(path, media_type=media_type, headers=headers)


def cached_bytes(request: Request, data: bytes, headers: dict, media_type: str) -> Response:
    etag = f'"{hashlib.sha1(data).hexdigest()}"'
    headers = {**headers, "ETag": etag}
    if _known(request, etag):
        return Response(status_code=304, headers=headers)
    return Response(data, media_type=media_type, headers=headers)
