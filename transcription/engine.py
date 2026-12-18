"""Transcription chain: 16 kHz PCM → voice detection → (chunking) → speech recognition (recognizer.py) → text cleanup."""
import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import transcribe_cpp

from . import chunking, models, primer, text, timestamps, vad
from .recognizer import Recognizer

log = logging.getLogger("transcription")
RATE = 16000


class Cancelled(Exception):
    """The client left (closed its connection): the work stops between two chunks, the lock goes to the next one."""


def _never() -> bool:
    return False


@dataclass
class Result:
    text: str
    audio_duration: float       # seconds received
    speech_duration: float      # seconds kept after voice detection (before padding)
    times: dict = field(default_factory=dict)


@dataclass
class TimestampedResult:
    words: list[timestamps.Word]
    chunks: list[tuple[float, float, str]]   # (start, end, text) of each transcribed chunk
    language: str | None
    audio_duration: float
    times: dict = field(default_factory=dict)

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


class CustomWords:
    """Text file, one word or phrase per line (# for a comment); reloaded when it changes."""

    def __init__(self, path: str | None):
        self.path = Path(path) if path else None
        self._mtime = None
        self._words: list[str] = []

    def get(self) -> list[str]:
        if not self.path or not self.path.exists():
            return []
        mtime = self.path.stat().st_mtime
        if mtime != self._mtime:
            lines = self.path.read_text(encoding="utf-8").splitlines()
            self._words = [l.strip() for l in lines if l.strip() and not l.lstrip().startswith("#")]
            self._mtime = mtime
            log.info("custom words: %d", len(self._words))
        return self._words


class Engine:
    def __init__(self, recognizer: Recognizer, custom_words: str | None = None):
        cpu = next(d for d in transcribe_cpp.backends() if d.device_type == "cpu")
        t = time.perf_counter()
        self.recognizer = recognizer
        self.silero = transcribe_cpp.Model(models.fetch(models.VAD), device=cpu)
        self.vad_session = self.silero.vad_session(n_threads=1)
        self.frame = self.silero.vad_info.frame_samples
        self.lock = threading.Lock()   # one transcription at a time: it already takes the whole processor (or card)
        self.words = CustomWords(custom_words)
        log.info("voice detection loaded in %.1f s (VAD frame %d)", time.perf_counter() - t, self.frame)

    def transcribe(self, pcm: np.ndarray, language: str | None, cancelled=_never) -> Result:
        self.recognizer.check_language(language)
        times = {}
        with self.lock:
            if cancelled():                    # gone while waiting for the lock
                raise Cancelled()
            t = time.perf_counter()
            probs = self.vad_session.run(pcm).probs
            speech = vad.keep_speech(pcm, probs, self.frame)
            times["vad"] = time.perf_counter() - t
            res = Result("", len(pcm) / RATE, len(speech) / RATE, times)
            if len(speech) == 0:
                return res

            t = time.perf_counter()
            chunks = [speech]
            if len(speech) > chunking.SINGLE:
                seg = self.vad_session.run(speech, threshold=0.5, neg_threshold=0.35, min_speech_ms=250,
                                           min_silence_ms=100, speech_pad_ms=30).segments
                bounds = [0, *chunking.cuts(len(speech), chunking.pauses(seg, len(speech))), len(speech)]
                chunks = [speech[a:b] for a, b in zip(bounds, bounds[1:])]
            texts = []
            for c in chunks:
                if cancelled():
                    raise Cancelled()
                texts.append(primer.transcribe(lambda a: self.recognizer.text(a, language), c,
                                               language if self.recognizer.primed else None))
            times["asr"] = time.perf_counter() - t
            times["chunks"] = len(chunks)

        t = time.perf_counter()
        res.text = text.clean(" ".join(x for x in texts if x), language, self.words.get())
        times["text"] = time.perf_counter() - t
        return res

    def transcribe_timestamped(self, pcm: np.ndarray, language: str | None, cancelled=_never) -> TimestampedResult:
        """Timestamped words on the original timeline (subtitles): see timestamps.py.
        No custom words here (they rewrite groups of words), only filler words. `cancelled()` is checked before each
        chunk (about 30 s of speech): a client that leaves stops the work within seconds."""
        self.recognizer.check_language(language)
        times = {}
        with self.lock:
            if cancelled():
                raise Cancelled()
            t = time.perf_counter()
            seg = self.vad_session.run(pcm, threshold=0.5, neg_threshold=0.35, min_speech_ms=250,
                                       min_silence_ms=100, speech_pad_ms=30).segments
            chunks = timestamps.group([(x.start_sample, x.end_sample) for x in seg], len(pcm))
            times["vad"] = time.perf_counter() - t
            t = time.perf_counter()
            words, details, seen_language = [], [], None
            for a, b in chunks:
                if cancelled():
                    raise Cancelled()
                heard = self.recognizer.timed(pcm[a:b], language)
                offset = a / RATE
                words.extend(timestamps.Word(w.text, offset + w.start, offset + w.end) for w in heard.words)
                details.append((a / RATE, b / RATE, heard.text))
                seen_language = seen_language or heard.language
            times["asr"] = time.perf_counter() - t
            times["chunks"] = len(chunks)
        final_language = language or seen_language or None
        return TimestampedResult(timestamps.clean_words(words, final_language), details, final_language,
                                 len(pcm) / RATE, times)
