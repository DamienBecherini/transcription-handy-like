"""GGUF models used, pinned (repository, revision, sha256 digest); Parakeet Ultra and Silero as in Handy v0.10.0's catalogue.

SPEECH lists the speech recognition models. A server loads one of them, and downloads only that one: on first start into the Hugging Face cache (a persistent volume with Docker); then
checked against their digest on every start.
"""
import hashlib
from dataclasses import dataclass
from pathlib import Path

from huggingface_hub import hf_hub_download


@dataclass(frozen=True)
class ModelFile:
    repo: str
    revision: str
    name: str
    sha256: str


@dataclass(frozen=True)
class SpeechModel:
    id: str                          # value of TRANSCRIPTION_MODEL, and name given by /v1/models
    files: dict[str, ModelFile]      # by quantization
    quantization: str                # the default one
    told_language: bool              # takes the language of the request; otherwise it only finds it by itself
    primed: bool                     # very short clips go after a known sentence (primer.py)

    def file(self, quantization: str | None = None) -> ModelFile:
        wanted = quantization or self.quantization
        if wanted not in self.files:
            raise ValueError(f"{self.id}: unknown quantization {wanted} (known: {', '.join(self.files)})")
        return self.files[wanted]


_ULTRA = ("handy-computer/parakeet-ultra-gguf", "39eeb55181f0d354fd934f06e92fd8d5037fed8e")
# Published quantizations (Handy's catalogue); Q8_0 is Handy's one and the default.
_PARAKEET = {
    "Q8_0": ModelFile(*_ULTRA, "parakeet-ultra-Q8_0.gguf", "007a59761e9258779f189df396b50d12b83bb5b79e66df4b955c230d2f2a0a59"),
    "Q6_K": ModelFile(*_ULTRA, "parakeet-ultra-Q6_K.gguf", "ba146253d9b5eb7c729dfa897174cb5bad0a7d05129863805e0caf7d571c7493"),
    "Q5_K_M": ModelFile(*_ULTRA, "parakeet-ultra-Q5_K_M.gguf", "f6e3d8172547a3bb468e92ff395696e6d2e0371a9e52690a27741b4e8561c997"),
    "Q4_K_M": ModelFile(*_ULTRA, "parakeet-ultra-Q4_K_M.gguf", "c69b7a5f9071a7afd8a1818ef7ae542c386c4b01ed0cac380c19a99947646bf9"),
}
# Word error rates on German table talk (2026-12-17, far voices): Q4_K_M is as good as Q8_0, for 1.4 GB instead of 2.4.
_COHERE2 = ("handy-computer/cohere-transcribe-2.0-gguf", "c5ee570b152bafdede71a08da15a10526d889209")
_COHERE = {
    "Q8_0": ModelFile(*_COHERE2, "cohere-transcribe-2.0-Q8_0.gguf", "5541edf296d1c2eac72aa299d653ad750dc1161c8986e1a3df560c3f1507d9ca"),
    "Q4_K_M": ModelFile(*_COHERE2, "cohere-transcribe-2.0-Q4_K_M.gguf", "27ce7f9d9a69bf00353e8d69a17a4a79f070fad993a3e836ab76514589da8890"),
}
SPEECH = {m.id: m for m in (
    SpeechModel("parakeet-ultra", _PARAKEET, "Q8_0", told_language=False, primed=True),
    SpeechModel("cohere-transcribe-2", _COHERE, "Q4_K_M", told_language=True, primed=False),
)}
DEFAULT = "parakeet-ultra"
LANGID = ModelFile("handy-computer/lang-id-voxlingua107-ecapa-gguf", "41cf26039e317c6b8883bf0a61b0785dc663fc26",
                   "lang-id-voxlingua107-ecapa-F16.gguf", "1f4f1a8279a3bf6eef63ff1fe2b6e5328adb184d43cacab55557592b6197530e")
VAD = ModelFile("handy-computer/silero-vad-v6.2-gguf", "97bbd75179f535e4708bccdf61e9278b8b60dfc7",
                "silero-vad-v6.2-F32.gguf", "0d871a800c420fdd5d1b17a3aea4296d1c39608f0ff4a9295eb76457eb1c88e6")


def speech(ident: str | None) -> SpeechModel:
    wanted = ident or DEFAULT
    if wanted not in SPEECH:
        raise ValueError(f"unknown model {wanted} (TRANSCRIPTION_MODEL: {', '.join(SPEECH)})")
    return SPEECH[wanted]


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(model_file: ModelFile) -> Path:
    """Local path of the file, downloaded if missing; refuses a file whose digest does not match."""
    path = Path(hf_hub_download(model_file.repo, model_file.name, revision=model_file.revision))
    if digest(path) != model_file.sha256:
        raise RuntimeError(f"{model_file.name}: unexpected sha256 digest ({path})")
    return path
