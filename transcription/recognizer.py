"""Speech recognition behind a port: the chain (engine.py) asks for text or timed words and does not know the model.

`Recognizer` is the port. `TranscribeCpp` is its adapter for transcribe.cpp, which runs every model of the catalogue
(models.SPEECH): what differs from one model to the next is data there, not code here. An engine of another kind
(a remote API, another library) would be a second adapter with the same three members.
"""
import logging
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import transcribe_cpp

from . import models
from .timestamps import Word

log = logging.getLogger("transcription")
RATE = 16000
SHORTEST = 2 * RATE          # a clip that makes the model loop is not cut below this


class UnsupportedLanguage(ValueError):
    """The language of the request is not one of the model's."""


@dataclass
class Heard:
    text: str
    words: list[Word]            # seconds from the start of the clip
    language: str | None         # None: the model does not say


class Recognizer(Protocol):
    primed: bool                 # very short clips go after a known sentence (primer.py)

    def check_language(self, language: str | None) -> None:
        """Raises UnsupportedLanguage, before any work, for a language the model cannot be asked for."""

    def text(self, pcm: np.ndarray, language: str | None) -> str: ...

    def timed(self, pcm: np.ndarray, language: str | None) -> Heard: ...


def base(language: str | None) -> str | None:
    """"fr-FR", "fr_FR", "FR" → "fr"."""
    return (language or "").replace("_", "-").split("-")[0].strip().lower() or None


def pick_device(devices, wanted: str):
    """`cpu`, `gpu` (a graphics card, else the graphics chip of the processor) or a part of a device's name ("arc",
    "nvidia"), for a machine that has several."""
    wanted = (wanted or "cpu").strip().lower()
    if wanted == "gpu":
        found = sorted((d for d in devices if d.device_type in ("gpu", "igpu")), key=lambda d: d.device_type != "gpu")
    else:
        found = [d for d in devices if (d.device_type == "cpu" if wanted == "cpu" else wanted in d.description.lower())]
    if not found:
        raise RuntimeError(f"no device \"{wanted}\" for the transcription; this machine has: "
                           + ", ".join(f"{d.description} ({d.device_type})" for d in devices))
    return found[0]


def quietest(pcm: np.ndarray) -> int:
    """Where to cut a clip in two: the quietest tenth of a second of its middle half."""
    step = RATE // 10
    first = len(pcm) // 4 // step
    levels = [float(np.square(pcm[i * step:(i + 1) * step]).sum()) for i in range(first, max(first + 1, len(pcm) * 3 // 4 // step))]
    return (first + int(np.argmin(levels))) * step + step // 2


class TranscribeCpp:
    def __init__(self, model: models.SpeechModel, quantization: str | None = None, device: str = "cpu", threads: int = 0):
        self.primed = model.primed
        self.device = pick_device(transcribe_cpp.backends(), device)
        self._model = transcribe_cpp.Model(models.fetch(model.file(quantization)), device=self.device)
        self._languages = self._model.capabilities.languages if model.told_language else None
        self._session = self._model.session(n_threads=threads)

    def check_language(self, language):
        code = base(language)
        if self._languages and code and code not in self._languages:
            raise UnsupportedLanguage(f"language \"{code}\" is not supported by this model: {', '.join(self._languages)}")

    def _run(self, pcm, language, **options):
        if self._languages and base(language):
            options["language"] = base(language)
        return list(self._pieces(pcm, 0, options))

    def _pieces(self, pcm, offset, options):
        """(start in seconds, result) of the clip. A model that writes its text word after word (Cohere) can, rarely,
        repeat one word until its limit: the clip is then cut in two and each half is heard alone."""
        try:
            yield offset / RATE, self._session.run(pcm, **options)
        except (transcribe_cpp.OutputTruncated, transcribe_cpp.OutputRepetition):
            if len(pcm) < 2 * SHORTEST:
                log.warning("the model repeats itself on %.1f s of audio: left out", len(pcm) / RATE)
                return
            log.warning("the model repeats itself on %.1f s of audio: cut in two", len(pcm) / RATE)
            cut = quietest(pcm)
            yield from self._pieces(pcm[:cut], offset, options)
            yield from self._pieces(pcm[cut:], offset + cut, options)

    def text(self, pcm, language):
        return " ".join(t for _, r in self._run(pcm, language) if (t := r.text.strip()))

    def timed(self, pcm, language):
        heard = self._run(pcm, language, timestamps="word")
        return Heard(" ".join(t for _, r in heard if (t := r.text.strip())),
                     [Word(w.text, start + w.t0_ms / 1000, start + w.t1_ms / 1000) for start, r in heard for w in r.words],
                     next((r.language for _, r in heard if getattr(r, "language", None)), None))
