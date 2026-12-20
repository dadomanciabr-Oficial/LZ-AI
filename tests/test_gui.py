"""Testes sem janela para os componentes auxiliares da interface desktop."""
import tempfile
import unittest
import zipfile
from pathlib import Path

try:
    import tkinter  # noqa: F401
except ImportError as exc:
    raise unittest.SkipTest("Tkinter nao esta instalado neste ambiente de testes") from exc

from lz_ai.cli import build_parser
from lz_ai.filesystem import WorkspaceFiles
from lz_ai.gui import LZAIDesktop, export_workspace_zip
from lz_ai.workspace import Workspace


class DesktopGuiTests(unittest.TestCase):
    def test_gui_flag_is_available(self):
        args = build_parser().parse_args(["--gui"])
        self.assertTrue(args.gui)

    def test_project_export_includes_visible_files_and_excludes_secrets(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "app.py").write_text("print('hello')", encoding="utf-8")
            (root / "asset.bin").write_bytes(b"binary-data")
            (root / ".env").write_text("TOKEN=do-not-export", encoding="utf-8")
            (root / "secrets").mkdir()
            (root / "secrets" / "api.json").write_text("{}", encoding="utf-8")
            archive_path = root.parent / (root.name + "-export.zip")
            try:
                count = export_workspace_zip(WorkspaceFiles(Workspace(root)), archive_path)
                self.assertEqual(count, 2)
                with zipfile.ZipFile(archive_path) as archive:
                    self.assertEqual(set(archive.namelist()), {"app.py", "asset.bin"})
                    self.assertEqual(archive.read("asset.bin"), b"binary-data")
            finally:
                archive_path.unlink(missing_ok=True)

    def test_project_export_refuses_destination_inside_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "app.py").write_text("print('hello')", encoding="utf-8")
            files = WorkspaceFiles(Workspace(root))
            with self.assertRaisesRegex(ValueError, "fora da pasta do projeto"):
                export_workspace_zip(files, root / "project.zip")

    def test_file_size_formatting(self):
        self.assertEqual(LZAIDesktop._format_size(512), "512 B")
        self.assertEqual(LZAIDesktop._format_size(2048), "2.0 KB")
        self.assertEqual(LZAIDesktop._format_size(2 * 1024 * 1024), "2.0 MB")


if __name__ == "__main__":
    unittest.main()
