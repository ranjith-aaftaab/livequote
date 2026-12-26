"""Upload type and size checks, EXIF stripping and a virus-scan hook (v3 section 3.4)."""

import io
from collections.abc import Callable
from dataclasses import dataclass

from PIL import Image

KINDS: dict[str, tuple[str, ...]] = {
    "image": ("image/jpeg", "image/png", "image/webp"),
    "pdf": ("application/pdf",),
    "audio": (
        "audio/webm",
        "audio/ogg",
        "audio/mpeg",
        "audio/mp4",
        "audio/wav",
        "audio/x-wav",
        "video/webm",  # some browsers label MediaRecorder output this way
    ),
    "csv": ("text/csv", "application/vnd.ms-excel", "text/plain"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",),
    "transcript": ("text/vtt", "application/x-subrip", "text/plain", "application/octet-stream"),
}
LIMITS = {
    "image": 15_000_000,
    "pdf": 20_000_000,
    "audio": 25_000_000,
    "csv": 5_000_000,
    "xlsx": 10_000_000,
    "transcript": 2_000_000,
}
EXTENSIONS = {
    "image": (".jpg", ".jpeg", ".png", ".webp"),
    "pdf": (".pdf",),
    "audio": (".webm", ".ogg", ".mp3", ".m4a", ".mp4", ".wav"),
    "csv": (".csv",),
    "xlsx": (".xlsx",),
    "transcript": (".vtt", ".srt", ".txt"),
}


class UploadRejectedError(ValueError):
    pass


@dataclass(frozen=True)
class CheckedUpload:
    kind: str
    filename: str
    content_type: str
    data: bytes


def _sniff(kind: str, data: bytes) -> bool:
    head = data[:16]
    if kind == "image":
        return (
            head.startswith(b"\xff\xd8\xff")
            or head.startswith(b"\x89PNG")
            or (head[:4] == b"RIFF" and data[8:12] == b"WEBP")
        )
    if kind == "pdf":
        return head.startswith(b"%PDF-")
    if kind == "xlsx":
        return head.startswith(b"PK\x03\x04")
    if kind == "audio":
        return (
            head.startswith(b"\x1a\x45\xdf\xa3")  # webm / matroska
            or head.startswith(b"OggS")
            or head.startswith(b"ID3")
            or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")
            or (head[:4] == b"RIFF" and data[8:12] == b"WAVE")
            or data[4:8] == b"ftyp"
        )
    # text kinds: must decode as UTF-8 and contain no NUL bytes
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    return b"\x00" not in data


def strip_exif(data: bytes) -> bytes:
    """Re-encode the pixels only, dropping EXIF (including GPS), XMP and comments."""
    with Image.open(io.BytesIO(data)) as img:
        fmt = img.format or "PNG"
        clean = Image.new(img.mode, img.size)
        clean.putdata(list(img.getdata()))
        out = io.BytesIO()
        clean.save(out, format=fmt)
        return out.getvalue()


def _no_scan(_data: bytes, _name: str) -> None:
    """Hook point for a virus scanner (for example ClamAV). Raise UploadRejectedError to block."""


VIRUS_SCAN: Callable[[bytes, str], None] = _no_scan


def check_upload(kind: str, filename: str, content_type: str, data: bytes) -> CheckedUpload:
    if kind not in KINDS:
        raise UploadRejectedError(f"Unknown upload kind {kind}.")
    name = (filename or "upload").replace("\\", "/").rsplit("/", 1)[-1][:120]
    if not data:
        raise UploadRejectedError("The file is empty.")
    if len(data) > LIMITS[kind]:
        raise UploadRejectedError(f"The file is too large (limit {LIMITS[kind] // 1_000_000} MB).")
    ctype = (content_type or "").split(";")[0].strip().lower()
    if ctype and ctype not in KINDS[kind]:
        raise UploadRejectedError(f"This file type ({ctype}) is not accepted here.")
    if name != "upload" and not name.lower().endswith(EXTENSIONS[kind]):
        raise UploadRejectedError("The file extension does not match the expected type.")
    if not _sniff(kind, data):
        raise UploadRejectedError("The file content does not match its type.")
    VIRUS_SCAN(data, name)
    if kind == "image":
        data = strip_exif(data)
    return CheckedUpload(kind, name, ctype, data)
