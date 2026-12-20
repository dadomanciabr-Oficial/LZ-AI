"""Testes da coordenação de voz e agente."""

import unittest

from lz_ai.voice_agent import _approval_command, _safe_text


class VoiceAgentApprovalCommandTests(unittest.TestCase):
    def test_requires_full_explicit_terminal_command(self):
        self.assertEqual(_approval_command("/aprovar abc123"), ("approve", "abc123"))
        self.assertEqual(_approval_command("/negar abc123"), ("deny", "abc123"))

    def test_plain_text_never_becomes_approval(self):
        for value in ("sim", "s", "aprovar abc123", "/aprovar", "/aprovar abc 123"):
            with self.subTest(value=value):
                self.assertIsNone(_approval_command(value))


    def test_terminal_output_removes_control_and_format_characters(self):
        sample = "ok" + chr(27) + "[31m" + chr(0x200b) + "\npróximo"
        self.assertEqual(_safe_text(sample), "ok[31m\npróximo")


if __name__ == "__main__":
    unittest.main()
