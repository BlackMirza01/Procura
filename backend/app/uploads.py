from __future__ import annotations

from fastapi import HTTPException, UploadFile, status

_CHUNK = 64 * 1024


async def read_limited(file: UploadFile, max_bytes: int) -> bytes:
    """Read an upload into memory, refusing anything larger than `max_bytes`.

    The framework has already spooled the request body by the time this runs,
    so also cap the request size at the reverse proxy in production.
    """
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(_CHUNK):
        total += len(chunk)
        if total > max_bytes:
            limit_mb = max(1, max_bytes // (1024 * 1024))
            raise HTTPException(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File too large (limit {limit_mb} MB)",
            )
        chunks.append(chunk)
    return b"".join(chunks)
