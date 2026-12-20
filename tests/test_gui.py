"""Testes sem janela para os componentes auxiliares da interface desktop."""
import unittest

from lz_ai.cli import build_parser
from lz_ai.gui import LZAIDesktop


class DesktopGuiTests(unittest.TestCase):
    def test_gui_flag_is_available(self):
        args = build_parser().parse_args(["--gui"])
        self.assertTrue(args.gui)

    def test_file_size_formatting(self):
        self.assertEqual(LZAIDesktop._format_size(512), "512 B")
        self.assertEqual(LZAIDesktop._format_size(2048), "2.0 KB")
        self.assertEqual(LZAIDesktop._format_size(2 * 1024 * 1024), "2.0 MB")


if __name__ == "__main__":
    unittest.main()
