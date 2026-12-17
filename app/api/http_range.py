"""Respons HTTP dengan dukungan Range, supaya browser bisa mengukur durasi dan menggeser audio."""
import re
from dataclasses import dataclass
from urllib.parse import quote

from fastapi import Response

_RANGE = re.compile(r"bytes=(\d*)-(\d*)")
CACHE_CONTROL = "private, max-age=600"


class RangeNotSatisfiableError(ValueError):
    """Rentang byte yang diminta berada di luar ukuran data."""


@dataclass(frozen=True)
class ByteRange:
    start: int
    end: int  # inklusif


def parse_range(header: str | None, size: int) -> ByteRange | None:
    """None berarti kirim seluruh data (tanpa header, atau format tidak didukung)."""
    match = _RANGE.fullmatch((header or "").strip())
    if not match:
        return None
    first, last = match.groups()
    if not first and not last:
        return None
    if not first:  # suffix: "bytes=-500" = 500 byte terakhir
        length = int(last)
        if length == 0:
            raise RangeNotSatisfiableError
        return ByteRange(max(0, size - length), size - 1)
    start = int(first)
    end = min(int(last), size - 1) if last else size - 1
    if start >= size or start > end:
        raise RangeNotSatisfiableError
    return ByteRange(start, end)


def safe_filename(name: str, max_length: int = 120) -> str:
    """Membuang karakter yang tidak boleh dipakai pada nama berkas."""
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", name)
    return re.sub(r"\s+", " ", cleaned).strip(" .")[:max_length] or "audio"


def content_disposition(kind: str, filename: str) -> str:
    """kind: 'inline' (diputar) atau 'attachment' (diunduh). Nama non-ASCII memakai filename*."""
    ascii_name = filename.encode("ascii", "ignore").decode().replace('"', "") or "audio.ogg"
    return f"{kind}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


def audio_response(
    data: bytes,
    range_header: str | None,
    media_type: str,
    filename: str | None = None,
    attachment: bool = False,
) -> Response:
    headers = {"Accept-Ranges": "bytes", "Cache-Control": CACHE_CONTROL}
    if filename:
        headers["Content-Disposition"] = content_disposition("attachment" if attachment else "inline", filename)
    size = len(data)
    try:
        byte_range = parse_range(range_header, size)
    except RangeNotSatisfiableError:
        return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{size}"})
    if byte_range is None:
        return Response(data, media_type=media_type, headers=headers)
    headers["Content-Range"] = f"bytes {byte_range.start}-{byte_range.end}/{size}"
    return Response(
        data[byte_range.start : byte_range.end + 1],
        status_code=206,
        media_type=media_type,
        headers=headers,
    )
