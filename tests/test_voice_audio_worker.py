"""Testes do worker serial de áudio do agente."""

import threading
import time
import unittest

from lz_ai.voice_agent import _VoiceAudioWorker


class FakeVoiceIO:
    def __init__(self):
        self.transcripts = ["mensagem de voz"]
        self.active = 0
        self.overlap = False
        self.lock = threading.Lock()

    def _enter(self):
        with self.lock:
            self.active += 1
            if self.active > 1:
                self.overlap = True

    def _leave(self):
        with self.lock:
            self.active -= 1

    def listen_and_transcribe(self, *, timeout_seconds, announce):
        self._enter()
        try:
            time.sleep(0.01)
            return self.transcripts.pop(0) if self.transcripts else ""
        finally:
            self._leave()

    def speak(self, text):
        self._enter()
        try:
            time.sleep(0.01)
            return "pare" if text == "resposta" else None
        finally:
            self._leave()


class VoiceAudioWorkerTests(unittest.TestCase):
    def test_transcribes_in_background_and_speaks_serially(self):
        voice_io = FakeVoiceIO()
        worker = _VoiceAudioWorker(voice_io)
        worker.start()
        try:
            event = worker.events.get(timeout=1)
            self.assertEqual(event, ("transcript", "mensagem de voz", None))

            worker.speak("resposta")
            event = worker.events.get(timeout=1)
            self.assertEqual(event, ("spoken", "pare", None))
            self.assertFalse(voice_io.overlap)
        finally:
            worker.close()

    def test_speaks_long_answers_in_sentence_chunks(self):
        class RecordingVoiceIO(FakeVoiceIO):
            def __init__(self):
                super().__init__()
                self.spoken = []

            def speak(self, text):
                self.spoken.append(text)
                return None

        voice_io = RecordingVoiceIO()
        worker = _VoiceAudioWorker(voice_io)
        worker.start()
        try:
            worker.speak("Primeira frase. Segunda frase! Terceira frase?")
            deadline = time.monotonic() + 2
            while len(voice_io.spoken) < 3 and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(
                voice_io.spoken,
                ["Primeira frase.", "Segunda frase!", "Terceira frase?"],
            )
            self.assertEqual(worker.events.get(timeout=1), ("spoken", None, None))
            self.assertFalse(voice_io.overlap)
        finally:
            worker.close()

    def test_stops_remaining_chunks_after_barge_in(self):
        class InterruptingVoiceIO(FakeVoiceIO):
            def __init__(self):
                super().__init__()
                self.spoken = []

            def speak(self, text):
                self.spoken.append(text)
                return "pode parar" if len(self.spoken) == 1 else None

        voice_io = InterruptingVoiceIO()
        worker = _VoiceAudioWorker(voice_io)
        worker.start()
        try:
            worker.speak("Primeira frase. Segunda frase. Terceira frase.")
            self.assertEqual(
                worker.events.get(timeout=1), ("spoken", "pode parar", None)
            )
            self.assertEqual(voice_io.spoken, ["Primeira frase."])
        finally:
            worker.close()


    def test_barge_in_discards_later_queued_chunks_for_same_task(self):
        class InterruptingVoiceIO(FakeVoiceIO):
            def __init__(self):
                super().__init__()
                self.spoken = []
            def speak(self, text):
                self.spoken.append(text)
                return "pare agora" if text == "Primeira." else None

        voice_io = InterruptingVoiceIO()
        worker = _VoiceAudioWorker(voice_io)
        worker.start()
        try:
            worker.speak("Primeira.", "task-1")
            worker.speak("Segunda.", "task-1")
            self.assertEqual(
                worker.events.get(timeout=1), ("spoken", "pare agora", "task-1")
            )
            deadline = time.monotonic() + 1
            while len(voice_io.spoken) < 1 and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(voice_io.spoken, ["Primeira."])
            discarded = worker.events.get(timeout=1)
            self.assertEqual(discarded, ("discarded", None, "task-1"))
        finally:
            worker.close()

    def test_audio_error_is_reported_to_coordinator(self):
        class BrokenVoiceIO:
            def listen_and_transcribe(self, *, timeout_seconds, announce):
                raise RuntimeError("microfone indisponível")

            def speak(self, text):
                return None

        worker = _VoiceAudioWorker(BrokenVoiceIO())
        worker.start()
        try:
            self.assertEqual(
                worker.events.get(timeout=1),
                ("error", "microfone indisponível", None),
            )
        finally:
            worker.close()


if __name__ == "__main__":
    unittest.main()
