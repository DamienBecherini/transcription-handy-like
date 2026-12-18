"""The choice of the model: catalogue, device, language; and what the chain asks of a model."""
import unittest
from types import SimpleNamespace as Obj
from unittest import mock

import numpy as np

from transcription import engine, models, recognizer
from transcription.recognizer import Heard, UnsupportedLanguage
from transcription.timestamps import Word

CPU = Obj(description="Intel(R) Core(TM) Ultra 9", device_type="cpu")
CHIP = Obj(description="Intel(R) Arc(TM) 140T GPU", device_type="igpu")
CARD = Obj(description="NVIDIA GeForce RTX 5070", device_type="gpu")


class Catalogue(unittest.TestCase):
    def test_parakeet_unless_told_otherwise(self):
        for nothing in (None, ""):
            self.assertEqual(models.speech(nothing).id, "parakeet-ultra")
        with self.assertRaisesRegex(ValueError, "cohere-transcribe-2"):
            models.speech("whisper")

    def test_every_model_has_its_default_file(self):
        for m in models.SPEECH.values():
            self.assertEqual(m.file(), m.files[m.quantization])
            with self.assertRaises(ValueError):
                m.file("Q1")


class Device(unittest.TestCase):
    def test_cpu_card_chip_or_name(self):
        every = [CHIP, CARD, CPU]
        for wanted, device in (("", CPU), ("cpu", CPU), ("gpu", CARD), ("arc", CHIP), ("NVIDIA", CARD)):
            self.assertIs(recognizer.pick_device(every, wanted), device, wanted)
        self.assertIs(recognizer.pick_device([CPU, CHIP], "gpu"), CHIP)

    def test_missing_device_is_an_error_that_lists_the_others(self):
        with self.assertRaisesRegex(RuntimeError, "Core"):
            recognizer.pick_device([CPU], "gpu")


def adapter(ident, languages=("fr", "de"), loops=lambda pcm: False):
    """The adapter of transcribe.cpp on a fake model, and the options each run received."""
    runs = []

    def run(pcm, **options):
        runs.append(options)
        if loops(pcm):
            raise recognizer.transcribe_cpp.OutputTruncated("limit")
        return Obj(text=" Oui. ", words=[Obj(text="Oui.", t0_ms=100, t1_ms=400)], language="")
    model = Obj(capabilities=Obj(languages=languages), session=lambda n_threads: Obj(run=run))
    with mock.patch.object(recognizer.transcribe_cpp, "backends", lambda: [CPU]), \
         mock.patch.object(recognizer.transcribe_cpp, "Model", lambda *_a, **_k: model), \
         mock.patch.object(recognizer.models, "fetch", lambda f: f.name):
        return recognizer.TranscribeCpp(models.speech(ident)), runs


class Language(unittest.TestCase):
    def test_told_to_cohere_only(self):
        for ident, sent in (("cohere-transcribe-2", {"language": "fr"}), ("parakeet-ultra", {})):
            a, runs = adapter(ident)
            self.assertEqual(a.text(np.zeros(1), "fr-FR"), "Oui.")
            a.text(np.zeros(1), None)
            self.assertEqual(runs, [sent, {}], ident)

    def test_language_the_model_does_not_know(self):
        a, _ = adapter("cohere-transcribe-2")
        a.check_language("DE"), a.check_language(None)
        with self.assertRaisesRegex(UnsupportedLanguage, "fr, de"):
            a.check_language("ro")
        adapter("parakeet-ultra")[0].check_language("ro")          # takes no language: nothing to refuse

    def test_timed_words_in_seconds(self):
        a, runs = adapter("cohere-transcribe-2")
        self.assertEqual(a.timed(np.zeros(1), "de"), Heard("Oui.", [Word("Oui.", 0.1, 0.4)], None))
        self.assertEqual(runs, [{"language": "de", "timestamps": "word"}])


class RepeatedWord(unittest.TestCase):
    """A model that repeats one word until its limit, on some clips."""

    def test_cut_in_two_where_it_is_quiet(self):
        pcm = np.ones(16000 * 10, np.float32)
        pcm[16000 * 6:16000 * 6 + 1600] = 0
        a, runs = adapter("cohere-transcribe-2", loops=lambda p: len(p) == 160000)
        heard = a.timed(pcm, "de")
        self.assertEqual((heard.text, [round(w.start, 2) for w in heard.words]), ("Oui. Oui.", [0.1, 6.15]))
        self.assertEqual(len(runs), 3)

    def test_gives_up_on_what_is_too_short(self):
        a, runs = adapter("cohere-transcribe-2", loops=lambda p: True)
        self.assertEqual(a.text(np.ones(16000 * 5, np.float32), "de"), "")
        self.assertEqual(a.timed(np.ones(16000 * 3, np.float32), "de"), Heard("", [], None))
        self.assertEqual(len(runs), 4)


class FakeRecognizer:
    def __init__(self, primed):
        self.primed, self.lengths = primed, []

    def check_language(self, language):
        if language == "xx":
            raise UnsupportedLanguage("xx")

    def text(self, pcm, language):
        self.lengths.append(len(pcm))
        return "Oui."

    def timed(self, pcm, language):
        return Heard("Oui.", [Word("Oui.", 0.1, 0.4)], None)


def chain(rec):
    """The chain around a fake model: every frame is speech, one segment from 1 s to 2 s."""
    with mock.patch.object(engine.models, "fetch", lambda f: f), \
         mock.patch.object(engine.transcribe_cpp, "backends", lambda: [CPU]), \
         mock.patch.object(engine.transcribe_cpp, "Model") as model:
        model.return_value.vad_info.frame_samples = 512
        e = engine.Engine(rec)
    e.vad_session.run = lambda pcm, **_k: Obj(probs=[1.0] * (len(pcm) // 512),
                                              segments=[Obj(start_sample=16000, end_sample=32000)])
    return e


class Chain(unittest.TestCase):
    def test_primer_only_for_the_models_that_need_it(self):
        clip = np.zeros(512 * 40, np.float32)                       # 1.3 s
        for primed, longer in ((True, True), (False, False)):
            rec = FakeRecognizer(primed)
            self.assertEqual(chain(rec).transcribe(clip, "fr").text, "Oui.")
            self.assertEqual(rec.lengths[0] > len(clip), longer)

    def test_words_on_the_timeline_of_the_recording(self):
        r = chain(FakeRecognizer(False)).transcribe_timestamped(np.zeros(48000, np.float32), "fr")
        self.assertEqual([(w.text, round(w.start, 2), round(w.end, 2)) for w in r.words], [("Oui.", 0.9, 1.2)])

    def test_unknown_language_refused_before_any_work(self):
        e = chain(FakeRecognizer(False))
        for work in (e.transcribe, e.transcribe_timestamped):
            with self.assertRaises(UnsupportedLanguage):
                work(np.zeros(16000, np.float32), "xx")


if __name__ == "__main__":
    unittest.main()
