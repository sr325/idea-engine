import uuid
from pathlib import Path

import anthropic

from scraper.db import save
from scraper.filters import classify

_whisper_model = None


def _get_whisper():
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        _whisper_model = WhisperModel("base", device="cpu", compute_type="int8")
    return _whisper_model


def process_note(client: anthropic.Anthropic, conn, body: str, title: str = "", field: str = "") -> None:
    if not title:
        first_line = body.strip().split("\n")[0]
        title = first_line[:100] if first_line else "Untitled Note"
    item = {
        "source": "Personal Note",
        "url": f"note:{uuid.uuid4()}",
        "title": title,
        "body": body,
        "posted_at": None,
    }
    item.update(classify(client, item))
    if field:
        item["field"] = field.strip().lower()
    save(conn, item)


def process_voice(client: anthropic.Anthropic, conn, audio_path: Path, field: str = "") -> None:
    model = _get_whisper()
    segments, _ = model.transcribe(str(audio_path))
    transcript = " ".join(seg.text for seg in segments).strip()
    if not transcript:
        transcript = "[Empty recording]"
    process_note(client, conn, transcript, title="Voice recording", field=field)
