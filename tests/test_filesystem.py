"""Tests for bounded, read-only workspace file tools."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lz_ai.tools.filesystem import list_workspace_files, read_workspace_text
from lz_ai.workspace import Workspace, WorkspaceError


class FilesystemToolTests(unittest.TestCase):
    def test_lists_files_relative_to_workspace(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "src").mkdir()
            (root / "src" / "main.py").write_text("print('hello')", encoding="utf-8")
            (root / "node_modules").mkdir()
            (root / "node_modules" / "ignored.js").write_text("", encoding="utf-8")
            self.assertEqual(
                list_workspace_files(Workspace(root)),
                ["src/main.py"],
            )

    def test_reads_utf8_text(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "hello.txt").write_text("Olá, LZ!", encoding="utf-8")
            self.assertEqual(
                read_workspace_text(Workspace(root), "hello.txt"),
                "Olá, LZ!",
            )

    def test_rejects_parent_directory_escape(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder) / "workspace"
            root.mkdir()
            outside = Path(folder) / "outside.txt"
            outside.write_text("secret", encoding="utf-8")
            with self.assertRaises(WorkspaceError):
                read_workspace_text(Workspace(root), "../outside.txt")

    def test_enforces_file_size_limit(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "large.txt").write_text("123456", encoding="utf-8")
            with self.assertRaises(WorkspaceError):
                read_workspace_text(Workspace(root), "large.txt", max_bytes=5)

    def test_rejects_binary_content(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "binary.bin").write_bytes(b"\\xff\\xfe")
            with self.assertRaises(WorkspaceError):
                read_workspace_text(Workspace(root), "binary.bin")


if __
name__ == "__main__":
    unittest.main()
