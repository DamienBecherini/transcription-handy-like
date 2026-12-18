"""A known sentence in front of very short clips, so that the model hears which language is spoken.

Parakeet Ultra finds the language by itself, from the sound. One word said alone is not enough: "Non." comes out as
"No." or "Ну". Naming the language does not help, the model takes no such setting. So a clip of less than 2 s of speech
is transcribed after a sentence spoken in the language of the request, whose text is then removed. If that text is not
found at the start, or if nothing follows it, the clip is transcribed alone, as before.

Measured on 2026-12-16 (Q8_0, six synthetic French voices): single words right 22/36 alone, 27/36 with the primer; short
sentences unchanged; 0.3 s more per clip on a 4-core server. Languages without a primer are not affected.

One entry of PRIMERS per language: the exact text of primers/<language>.wav (16 kHz mono, 16-bit, silences removed).
"""
import re
import wave
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import vad

RATE = 16000
SHORT = 2 * RATE                   # longer speech is transcribed alone
GAP = int(0.3 * RATE)              # silence between the primer and the clip
PRIMERS = {"fr": "Bonjour, je vous réponds en français."}


@dataclass(frozen=True)
class Primer:
    audio: np.ndarray
    text: str

    def remove(self, heard: str) -> str:
        """What follows the sentence of the primer; "" if the sentence is not there."""
        m = re.match(r"\W*" + r"\W+".join(map(re.escape, re.findall(r"\w+", self.text))) + r"\b\W*", heard, re.I)
        return heard[m.end():].strip() if m else ""


@lru_cache
def load(language: str | None) -> Primer | None:
    code = re.split(r"[-_]", language or "")[0].lower()
    if code not in PRIMERS:
        return None
    with wave.open(str(Path(__file__).parent / "primers" / f"{code}.wav")) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise ValueError(f"primers/{code}.wav: 16 kHz mono 16-bit expected")
        audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return Primer(audio, PRIMERS[code])


def transcribe(run, speech: np.ndarray, language: str | None) -> str:
    """Text of a clip that fits in one chunk. run: audio → text (the model)."""
    primer = load(language) if len(speech) <= SHORT else None
    if primer:
        heard = run(np.concatenate([primer.audio, np.zeros(GAP, dtype=np.float32), speech]))
        if rest := primer.remove(heard):
            return rest
    return run(vad.pad(speech))
