"""Testes das ferramentas de leitura do workspace."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lz_ai.filesystem import FileAccessError, WorkspaceFiles
from lz_ai.workspace import Workspace


class WorkspaceFilesTests(unittest.TestCase):
    def test_lists_files_without_hidden_entries(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "hello.txt").write_text("olá", encoding="utf-8")
            (root / ".secret").write_text("não listar", encoding="utf-8")
            (root / "sub").mkdir()
            (root / "sub" / "code.py").write_text("print('oi')", encoding="utf-8")
            files = WorkspaceFiles(Workspace(root)).list_files()
            self.assertEqual(
                [entry.path for entry in files],
                ["hello.txt", "sub/code.py"],
            )

    def test_reads_utf8_text(self) -> None:
        with TemporaryDirectory() as folder:
            Path(folder, "note.txt").write_text("Olá, LZ AI!", encoding="utf-8")
            files = WorkspaceFiles(Workspace(folder))
            self.assertEqual(files.read_text("note.txt"), "Olá, LZ AI!")

    def test_rejects_path_outside_workspace(self) -> None:
        with TemporaryDirectory() as folder:
            files = WorkspaceFiles(Workspace(folder))
            with self.assertRaises(FileAccessError):
                files.read_text("../outside.txt")

    def test_rejects_files_over_size_limit(self) -> None:
        with TemporaryDirectory() as folder:
            Path(folder, "large.txt").write_text("123456", encoding="utf-8")
            files = WorkspaceFiles(Workspace(folder))
            with self.assertRaises(FileAccessError):
                files.read_text("large.txt", max_bytes=5)

    def test_rejects_binary_files(self) -> None:
        with TemporaryDirectory() as folder:
            Path(folder, "image.bin").write_bytes(b"\xff\x00\xfe")
            files = WorkspaceFiles(Workspace(folder))
            with self.assertRaises(FileAccessError):
                files.read_text("image.bin")

    def test_limits_directory_listing(self) -> None:
        with TemporaryDirectory() as folder:
            for index in range(5):
                Path(folder, f"{index}.txt").write_text("x", encoding="utf-8")
            files = WorkspaceFiles(Workspace(folder))
            self.assertEqual(len(files.list_files(max_entries=3)), 3)

    def test_never_lists_or_reads_common_credential_files(self) -> None:
        with TemporaryDirectory() as folder:
            Path(folder, "README.md").write_text("safe", encoding="utf-8")
            Path(folder, "id_rsa").write_text("private key", encoding="utf-8")
            Path(folder, ".env").write_text("API_KEY=secret", encoding="utf-8")
            files = WorkspaceFiles(Workspace(folder))
            listed = [entry.path for entry in files.list_files()]
            self.assertEqual(listed, ["README.md"])
            with self.assertRaises(FileAccessError):
                files.read_text("id_rsa")
            with self.assertRaises(FileAccessError):
                files.read_text(".env")


if __name__ == "__main__":
    unittest.main()
