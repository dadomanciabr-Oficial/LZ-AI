"""Testes do worker serial de áudio do agente."""

import queue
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
            kind, transcript = worker.events.get(timeout=1)
            self.assertEqual((kind, transcript), ("transcript", "mensagem de voz"))

            worker.speak("resposta")
            kind, interruption = worker.events.get(timeout=1)
            self.assertEqual((kind, interruption), ("spoken", "pare"))
            self.assertFalse(voice_io.overlap)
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
                ("error", "microfone indisponível"),
            )
        finally:
            worker.close()


if __name__ == "__main__":
    unittest.main()
