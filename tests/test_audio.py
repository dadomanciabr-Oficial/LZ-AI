"""Testes sem hardware para os adaptadores de áudio local."""

import unittest
from unittest.mock import patch

from lz_ai.audio import LocalVoiceIO, VoiceAudioError


class AudioHelperTests(unittest.TestCase):
    def test_rms_for_silence_is_zero(self):
        self.assertEqual(LocalVoiceIO._rms(b"\x00\x00" * 16), 0)

    def test_rms_detects_nonzero_samples(self):
        self.assertGreater(LocalVoiceIO._rms(b"\x10\x00" * 16), 0)

    @patch("lz_ai.audio.os.getenv")
    def test_from_env_reports_all_missing_settings(self, getenv):
        getenv.return_value = None
        with self.assertRaises(VoiceAudioError) as error:
            LocalVoiceIO.from_env()
        self.assertIn("LZ_AI_WHISPER_CPP", str(error.exception))
        self.assertIn("LZ_AI_PIPER_MODEL", str(error.exception))


if __name__ == "__main__":
    unittest.main()
