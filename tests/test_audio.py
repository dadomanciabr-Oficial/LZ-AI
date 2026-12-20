"""Testes sem hardware para os adaptadores de áudio local."""

import unittest
from unittest.mock import patch

from lz_ai.audio import LocalVoiceIO, VoiceAudioError


class AudioHelperTests(unittest.TestCase):
    def test_rms_for_silence_is_zero(self):
        self.assertEqual(LocalVoiceIO._rms(b"\x00\x00" * 16), 0)

    def test_rms_detects_nonzero_samples(self):
        self.assertGreater(LocalVoiceIO._rms(b"\x10\x00" * 16), 0)

    @patch.object(LocalVoiceIO, "_resolve_executable", return_value="fake-audio-tool")
    @patch("pathlib.Path.is_file", return_value=True)
    def test_constructor_stores_barge_in_threshold(self, is_file, resolve):
        audio = LocalVoiceIO(
            "whisper", "whisper.bin", "piper", "voice.onnx",
            threshold=500, barge_in_threshold=1750,
        )
        self.assertEqual(audio.threshold, 500)
        self.assertEqual(audio.barge_in_threshold, 1750)

    @patch.object(LocalVoiceIO, "_resolve_executable", return_value="fake-audio-tool")
    @patch("pathlib.Path.is_file", return_value=True)
    def test_constructor_rejects_invalid_barge_in_threshold(self, is_file, resolve):
        with self.assertRaises(VoiceAudioError):
            LocalVoiceIO(
                "whisper", "whisper.bin", "piper", "voice.onnx",
                barge_in_threshold=50,
            )

    @patch.object(LocalVoiceIO, "_resolve_executable", return_value="fake-audio-tool")
    @patch("pathlib.Path.is_file", return_value=True)
    def test_constructor_rejects_invalid_audio_time_limits(self, is_file, resolve):
        invalid_values = (
            {"silence_seconds": 0},
            {"silence_seconds": float("nan")},
            {"max_utterance_seconds": 0.5},
            {"max_utterance_seconds": float("inf")},
            {"listen_timeout_seconds": 0},
            {"listen_timeout_seconds": 301},
        )
        for options in invalid_values:
            with self.subTest(options=options):
                with self.assertRaises(VoiceAudioError):
                    LocalVoiceIO(
                        "whisper", "whisper.bin", "piper", "voice.onnx",
                        **options,
                    )

    @patch("lz_ai.audio.os.getenv")
    def test_from_env_reports_all_missing_settings(self, getenv):
        getenv.return_value = None
        with self.assertRaises(VoiceAudioError) as error:
            LocalVoiceIO.from_env()
        self.assertIn("LZ_AI_WHISPER_CPP", str(error.exception))
        self.assertIn("LZ_AI_PIPER_MODEL", str(error.exception))


if __name__ == "__main__":
    unittest.main()
