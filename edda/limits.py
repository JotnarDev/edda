"""Refuse request bodies too big to be real, whether or not they announce their size.

The largest legitimate one is a cover sent as base64: 25 MB of image is about 34 MB of text.
"""
from fastapi import HTTPException
from fastapi.responses import JSONResponse

MAX_BODY = 40_000_000
TOO_LARGE = "request too large (40 MB at most)"


class BodyLimit:
    def __init__(self, app, limit: int = MAX_BODY):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = 4_000_000_000 if scope["path"] == "/api/backup/restore" else self.limit  # a backup is streamed to disk
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > limit:
            return await JSONResponse({"detail": TOO_LARGE}, status_code=413)(scope, receive, send)
        received = 0

        async def counted():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:  # FastAPI passes an HTTPException through while it reads the body
                raise HTTPException(413, TOO_LARGE)
            return message

        await self.app(scope, counted, send)
