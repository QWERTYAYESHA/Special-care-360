"""Serves files from the temporary Google Drive storage (FILE_STORAGE_BACKEND=drive).

The link itself is the permission: it is issued by the documents or progress-video
routes only after their access check, is HMAC-signed, and expires after five
minutes. No login header is needed, so it works for downloads and <video> tags.
"""
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

import drive_storage
import file_storage

router = APIRouter(prefix="/api/files", tags=["files"])
PASS_THROUGH = ("Content-Length", "Content-Range", "Accept-Ranges")


@router.get("/{token}")
async def serve(token: str, request: Request):
    if not file_storage.uses_drive():
        raise HTTPException(404, "Not found.")
    key, download_name = drive_storage.read_token(token)
    upstream, mime = await run_in_threadpool(drive_storage.open_stream, key, request.headers.get("range"))
    headers = {name: upstream.headers[name] for name in PASS_THROUGH if name in upstream.headers}
    headers.update({
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none'",
        "Referrer-Policy": "no-referrer",
    })
    if download_name:
        headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(download_name)}"

    def chunks():
        try:
            yield from upstream.iter_content(256 * 1024)
        finally:
            upstream.close()

    return StreamingResponse(chunks(), status_code=upstream.status_code, media_type=mime, headers=headers)
