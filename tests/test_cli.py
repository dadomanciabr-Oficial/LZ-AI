"""Testes da interface de terminal da LZ AI."""

from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

from lz_ai.cli import confirm_command, confirm_file_edit


class ConfirmFileEditTests(unittest.TestCase):
    def test_requires_explicit_s_to_approve(self):
        with patch("builtins.input", return_value="s"), patch("sys.stdout", new_callable=StringIO):
            self.assertTrue(confirm_file_edit("app.py", "+novo\n"))

    def test_defaults_to_rejection(self):
        with patch("builtins.input", return_value=""), patch("sys.stdout", new_callable=StringIO):
            self.assertFalse(confirm_file_edit("app.py", "+novo\n"))


    def test_command_requires_explicit_s_to_approve(self):
        with patch("builtins.input", return_value="s"), patch("sys.stdout", new_callable=StringIO):
            self.assertTrue(confirm_command(["python", "-m", "unittest"], Path(".")))

    def test_command_defaults_to_rejection(self):
        with patch("builtins.input", return_value=""), patch("sys.stdout", new_callable=StringIO):
            self.assertFalse(confirm_command(["python", "-m", "unittest"], Path(".")))

    def test_strips_terminal_escape_controls_from_diff(self):
        output = StringIO()
        with patch("builtins.input", return_value="n"), patch("sys.stdout", output):
            confirm_file_edit("app.py", "\x1b[31mtexto colorido\x1b[0m\n")
        rendered = output.getvalue()
        self.assertNotIn("\x1b", rendered)
        self.assertIn("[31mtexto colorido[0m", rendered)


if __name__ == "__main__":
    unittest.main()
