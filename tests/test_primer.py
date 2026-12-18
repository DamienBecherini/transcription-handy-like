import unittest

import numpy as np

from transcription import primer, vad

SENTENCE = primer.PRIMERS["fr"]


class Model:
    """Answers in turn, and keeps the lengths of what it was given."""

    def __init__(self, *answers):
        self.answers, self.lengths = list(answers), []

    def __call__(self, audio):
        self.lengths.append(len(audio))
        return self.answers.pop(0)


def speech(seconds):
    return np.full(int(seconds * primer.RATE), 0.1, dtype=np.float32)


class TestPrimer(unittest.TestCase):
    def primed(self, clip):
        return len(primer.load("fr").audio) + primer.GAP + len(clip)

    def test_every_primer_has_its_sound(self):
        for language in primer.PRIMERS:
            seconds = len(primer.load(language).audio) / primer.RATE
            self.assertTrue(1 < seconds < 5, f"{language}: {seconds} s")

    def test_short_clip_follows_the_primer(self):
        clip = speech(0.8)
        for language in ("fr", "fr-FR", "FR"):
            model = Model(SENTENCE + " Non.")
            self.assertEqual(primer.transcribe(model, clip, language), "Non.")
            self.assertEqual(model.lengths, [self.primed(clip)])

    def test_sentence_removed_whatever_its_punctuation(self):
        p = primer.load("fr")
        self.assertEqual(p.remove("bonjour je vous réponds en français, à quinze heures."), "à quinze heures.")
        self.assertEqual(p.remove("Bonjour. Je vous réponds en français : oui"), "oui")

    def test_sentence_not_found_or_nothing_after_it(self):
        clip = speech(0.8)
        for heard in ("Bonjour, je réponds en français. Oui.", "Bonjour, je vous réponds en françaisoui", SENTENCE, ""):
            model = Model(heard, "Oui.")
            self.assertEqual(primer.transcribe(model, clip, "fr"), "Oui.", heard)
            self.assertEqual(model.lengths, [self.primed(clip), vad.PADDED_LENGTH])

    def test_untouched_without_primer_or_when_longer(self):
        for language, clip, sent in ((None, speech(0.8), vad.PADDED_LENGTH), ("en", speech(1.5), int(1.5 * primer.RATE)),
                                     ("fr", speech(2.5), int(2.5 * primer.RATE))):
            model = Model("Hello.")
            self.assertEqual(primer.transcribe(model, clip, language), "Hello.")
            self.assertEqual(model.lengths, [sent])


if __name__ == "__main__":
    unittest.main()
