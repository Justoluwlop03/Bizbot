"""Voice notes, free and on this machine.

Hearing: faster-whisper (Whisper model, int8 on CPU, no PyTorch).
Speaking: Kokoro via kokoro-onnx (quantized model, no PyTorch), encoded to OGG/Opus for Telegram.

Models are downloaded on first use into ``VOICE_MODELS_DIR`` (or ahead of time with
``python -m scripts.voice_models``). Everything here is synchronous; call it from a worker thread.
"""
from __future__ import annotations

import io
import logging
import re
import threading
import urllib.request
import uuid
from pathlib import Path

from .config import get_settings

log = logging.getLogger(__name__)

KOKORO_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_MODEL = "kokoro-v1.0.int8.onnx"
KOKORO_VOICES = "voices-v1.0.bin"

# Voices offered in the dashboard (Kokoro v1.0). a = American, b = British; f = female, m = male.
VOICES = {
    "af_heart": "Heart — American, female (warm)",
    "af_bella": "Bella — American, female",
    "af_nicole": "Nicole — American, female (soft)",
    "am_michael": "Michael — American, male",
    "am_adam": "Adam — American, male",
    "bf_emma": "Emma — British, female",
    "bf_isabella": "Isabella — British, female",
    "bm_george": "George — British, male",
    "bm_lewis": "Lewis — British, male",
}

# Helps Whisper spell shop words correctly.
HINT = "Gold jewellery shop in Nigeria. Naira, 18k, 21k, 22k, 24k, grams, chain, ring, bangle, earrings, Lagos, Ikeja, Lekki, Abuja."

_whisper = None
_kokoro = None
_whisper_lock = threading.Lock()
_kokoro_lock = threading.Lock()


class VoiceError(RuntimeError):
    pass


def _models_dir() -> Path:
    d = Path(get_settings().voice_models_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---- hearing ---------------------------------------------------------------------------

def _get_whisper():
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel

        size = get_settings().whisper_model
        log.info("Loading Whisper '%s' (first time downloads it)…", size)
        _whisper = WhisperModel(size, device="cpu", compute_type="int8",
                                download_root=str(_models_dir() / "whisper"))
    return _whisper


def _decode_16k(audio: bytes):
    """Any audio file -> mono float32 samples at 16 kHz (what Whisper expects).
    Done here rather than by faster-whisper so we don't depend on its PyAV version pinning."""
    import av
    import numpy as np

    chunks = []
    with av.open(io.BytesIO(audio), mode="r") as container:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in container.decode(audio=0):
            for f in resampler.resample(frame):
                chunks.append(f.to_ndarray().reshape(-1))
        for f in resampler.resample(None):
            chunks.append(f.to_ndarray().reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def transcribe(audio: bytes) -> str:
    """Turn a voice note (any format Telegram sends: OGG/Opus, MP3, M4A…) into text."""
    samples = _decode_16k(audio)
    if samples.size < 1600:  # under 0.1 s: nothing to hear
        return ""
    with _whisper_lock:
        model = _get_whisper()
        segments, info = model.transcribe(samples, beam_size=5, vad_filter=True, initial_prompt=HINT,
                                          condition_on_previous_text=False)
        text = " ".join(s.text.strip() for s in segments).strip()
    log.info("Transcribed %.1fs voice note (%s, p=%.2f): %s", info.duration, info.language,
             info.language_probability, text[:120])
    return text


# ---- speaking --------------------------------------------------------------------------

def _download(name: str) -> Path:
    path = _models_dir() / "kokoro" / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".part")
        log.info("Downloading Kokoro %s…", name)
        with urllib.request.urlopen(KOKORO_BASE + name, timeout=60) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        tmp.rename(path)
    return path


def _get_kokoro():
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro

        _kokoro = Kokoro(str(_download(KOKORO_MODEL)), str(_download(KOKORO_VOICES)))
    return _kokoro


_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
_URL = re.compile(r"https?://\S+")


def speakable(text: str, limit: int = 1200) -> str:
    """Rewrite a chat reply so it sounds right out loud."""
    t = _URL.sub("", text)
    t = _EMOJI.sub("", t)
    t = re.sub(r"(?<=\d),(?=\d{3})", "", t)                       # 1,250,000 -> 1250000
    t = re.sub(r"₦\s?(\d+(?:\.\d+)?)", r"\1 naira", t)
    t = re.sub(r"\bN(\d{3,})\b", r"\1 naira", t)
    t = re.sub(r"\b(\d{1,2})\s?k\b", r"\1 karat", t, flags=re.I)
    t = re.sub(r"\b(\d+(?:\.\d+)?)\s?g\b", r"\1 grams", t)
    t = re.sub(r"[*_#`>~|]", "", t)
    t = re.sub(r"^\s*[-•]\s*", "", t, flags=re.M)
    t = re.sub(r"\s*\n+\s*", ". ", t)
    t = re.sub(r"\.\s*\.", ".", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" .")
    if len(t) > limit:  # keep voice notes short; the full text is sent as well
        cut = t[:limit]
        end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
        t = cut[: end + 1] if end > limit // 3 else cut
    return t


def _to_ogg_opus(samples, sample_rate: int) -> bytes:
    import av
    import numpy as np

    pcm = np.asarray(samples, dtype=np.float32).reshape(1, -1)
    frame = av.AudioFrame.from_ndarray(pcm, format="flt", layout="mono")
    frame.sample_rate = sample_rate
    buf = io.BytesIO()
    with av.open(buf, "w", format="ogg") as out:
        stream = out.add_stream("libopus", rate=48000, layout="mono")
        stream.bit_rate = 32000
        resampler = av.AudioResampler(format="flt", layout="mono", rate=48000)
        for f in resampler.resample(frame) + resampler.resample(None):
            for packet in stream.encode(f):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return buf.getvalue()


def synthesize(text: str, voice: str = "af_heart", speed: float = 1.0) -> bytes:
    """Speak ``text`` and return an OGG/Opus voice note ready for Telegram."""
    line = speakable(text)
    if not line:
        raise VoiceError("Nothing to say")
    if voice not in VOICES:
        voice = "af_heart"
    lang = "en-gb" if voice.startswith("b") else "en-us"
    with _kokoro_lock:
        samples, sr = _get_kokoro().create(line, voice=voice, speed=speed, lang=lang)
    return _to_ogg_opus(samples, sr)


# ---- storage ---------------------------------------------------------------------------

def save_audio(data: bytes, ext: str = "ogg") -> str:
    """Keep a copy so the dashboard can play it. Returns its URL (local /media or Supabase Storage)."""
    from .storage import save_file

    key = f"voice/{uuid.uuid4().hex}.{ext}"
    ctype = {"ogg": "audio/ogg", "oga": "audio/ogg", "mp3": "audio/mpeg", "m4a": "audio/mp4", "mp4": "video/mp4"}
    try:
        return save_file(data, key, ctype.get(ext, "application/octet-stream"))
    except Exception:
        # Never let a storage hiccup break a chat: keep the recording on local disk instead.
        log.warning("Could not upload voice note; keeping it locally", exc_info=True)
        path = Path(get_settings().media_dir) / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return f"/media/{key}"


def warm_up() -> None:
    """Download and load both models (used by the setup script)."""
    _get_whisper()
    _get_kokoro()
