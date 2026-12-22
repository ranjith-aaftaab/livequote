"""Speech to text. Local faster-whisper when installed; recorded transcripts in demo mode."""

import os
import re
import tempfile
from pathlib import Path

from app.paths import FIXTURES_DIR, demo_mode


class STTError(RuntimeError):
    """Shown as a friendly message; text input always remains available."""


def recorded_notes() -> list[str]:
    return sorted(p.stem for p in (FIXTURES_DIR / "stt").glob("*.txt"))


def transcribe(audio: bytes, fixture: str | None) -> tuple[str, str]:
    if demo_mode():
        name = re.sub(r"[^a-z0-9_]", "", (fixture or "").lower())
        path = FIXTURES_DIR / "stt" / f"{name}.txt"
        if not name or not path.exists():
            raise STTError("Demo mode replays recorded notes. Pick one or type the text.")
        return path.read_text(encoding="utf-8").strip(), "recorded demo transcript"
    try:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]
    except ImportError as exc:
        raise STTError(
            "Speech to text needs faster-whisper (pip install faster-whisper). "
            "Type the note instead."
        ) from exc
    with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as fh:
        fh.write(audio)
        path_str = fh.name
    try:
        model = WhisperModel(os.environ.get("WHISPER_MODEL", "small"), compute_type="int8")
        segments, _ = model.transcribe(path_str)
        text = " ".join(s.text.strip() for s in segments)
    finally:
        Path(path_str).unlink(missing_ok=True)
    return text, f"faster-whisper {os.environ.get('WHISPER_MODEL', 'small')}"
