"""ASGI middleware.

FastAPI parses a multipart body BEFORE any dependency runs, so a size check inside the
endpoint would only happen after the whole upload was already received. This middleware
rejects oversized (or length-less) uploads from the headers alone, before reading the body.
The endpoint still enforces the exact file-size limit while streaming (defence in depth).
"""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# Multipart boundaries and part headers add a little on top of the file itself.
_MULTIPART_OVERHEAD_BYTES = 64 * 1024


class UploadSizeLimitMiddleware:
    def __init__(self, app: ASGIApp, *, upload_path: str, max_file_bytes: int) -> None:
        self.app = app
        self.upload_path = upload_path
        self.max_body_bytes = max_file_bytes + _MULTIPART_OVERHEAD_BYTES

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != self.upload_path:
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope["headers"]}
        raw_length = headers.get(b"content-length")
        if raw_length is None:
            response = JSONResponse(
                {"detail": "Content-Length header is required for uploads"}, status_code=411
            )
        else:
            try:
                length = int(raw_length)
            except ValueError:
                length = -1
            if length < 0:
                response = JSONResponse({"detail": "Invalid Content-Length header"}, status_code=400)
            elif length > self.max_body_bytes:
                response = JSONResponse({"detail": "File is too large"}, status_code=413)
            else:
                await self.app(scope, receive, send)
                return
        await response(scope, receive, send)
