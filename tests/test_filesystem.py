"""Testes das ferramentas de leitura e escrita do workspace."""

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

    def test_preview_does_not_modify_existing_file(self) -> None:
        with TemporaryDirectory() as folder:
            target = Path(folder, "note.txt")
            target.write_text("versão antiga\n", encoding="utf-8")
            files = WorkspaceFiles(Workspace(folder))
            old, diff = files.preview_text_write("note.txt", "versão nova\n")
            self.assertEqual(old, "versão antiga\n")
            self.assertIn("-versão antiga", diff)
            self.assertEqual(target.read_text(encoding="utf-8"), "versão antiga\n")

    def test_writes_only_after_expected_content_matches(self) -> None:
        with TemporaryDirectory() as folder:
            target = Path(folder, "note.txt")
            target.write_text("antes", encoding="utf-8")
            files = WorkspaceFiles(Workspace(folder))
            old, _ = files.preview_text_write("note.txt", "depois")
            files.write_text("note.txt", "depois", expected_current=old)
            self.assertEqual(target.read_text(encoding="utf-8"), "depois")

    def test_refuses_to_overwrite_if_file_changed_after_preview(self) -> None:
        with TemporaryDirectory() as folder:
            target = Path(folder, "note.txt")
            target.write_text("antes", encoding="utf-8")
            files = WorkspaceFiles(Workspace(folder))
            old, _ = files.preview_text_write("note.txt", "alteração da IA")
            target.write_text("mudou por fora", encoding="utf-8")
            with self.assertRaises(FileAccessError):
                files.write_text("note.txt", "alteração da IA", expected_current=old)
            self.assertEqual(target.read_text(encoding="utf-8"), "mudou por fora")

    def test_can_create_file_in_existing_directory(self) -> None:
        with TemporaryDirectory() as folder:
            files = WorkspaceFiles(Workspace(folder))
            old, diff = files.preview_text_write("new.txt", "novo arquivo\n")
            self.assertIsNone(old)
            self.assertIn("novo arquivo", diff)
            files.write_text("new.txt", "novo arquivo\n", expected_current=old)
            self.assertEqual(Path(folder, "new.txt").read_text(encoding="utf-8"), "novo arquivo\n")

    def test_preview_nested_file_does_not_create_directories(self) -> None:
        with TemporaryDirectory() as folder:
            files = WorkspaceFiles(Workspace(folder))
            old, diff = files.preview_text_write("src/ui/main.py", "print('oi')\\n")
            self.assertIsNone(old)
            self.assertIn("src/ui/main.py", diff)
            self.assertFalse(Path(folder, "src").exists())

    def test_write_creates_nested_directories_after_preview(self) -> None:
        with TemporaryDirectory() as folder:
            files = WorkspaceFiles(Workspace(folder))
            old, _ = files.preview_text_write("src/ui/main.py", "print('oi')\\n")
            files.write_text(
                "src/ui/main.py", "print('oi')\\n", expected_current=old
            )
            self.assertEqual(
                Path(folder, "src", "ui", "main.py").read_text(encoding="utf-8"),
                "print('oi')\\n",
            )

    def test_nested_directory_creation_still_blocks_secret_paths(self) -> None:
        with TemporaryDirectory() as folder:
            files = WorkspaceFiles(Workspace(folder))
            with self.assertRaises(FileAccessError):
                files.preview_text_write("secrets/nested/token.txt", "secret")
            with self.assertRaises(FileAccessError):
                files.preview_text_write("src/.hidden/config.py", "hidden")

    def test_rejects_hidden_and_credential_file_edits(self) -> None:
        with TemporaryDirectory() as folder:
            files = WorkspaceFiles(Workspace(folder))
            with self.assertRaises(FileAccessError):
                files.preview_text_write(".env", "API_KEY=exposed")
            with self.assertRaises(FileAccessError):
                files.preview_text_write("id_rsa", "private key")

    def test_rejects_listing_hidden_directory_directly(self) -> None:
        with TemporaryDirectory() as folder:
            hidden = Path(folder, ".git")
            hidden.mkdir()
            Path(hidden, "config").write_text("secret-ish", encoding="utf-8")
            files = WorkspaceFiles(Workspace(folder))
            with self.assertRaises(FileAccessError):
                files.list_files(".git")

    def test_blocks_secret_directories_and_env_suffixes(self) -> None:
        with TemporaryDirectory() as folder:
            secrets = Path(folder, "credentials")
            secrets.mkdir()
            Path(secrets, "token.txt").write_text("token", encoding="utf-8")
            Path(folder, "production.env").write_text("PASSWORD=x", encoding="utf-8")
            files = WorkspaceFiles(Workspace(folder))
            self.assertEqual(files.list_files(), [])
            with self.assertRaises(FileAccessError):
                files.read_text("credentials/token.txt")
            with self.assertRaises(FileAccessError):
                files.read_text("production.env")

    def test_reads_large_text_in_sequential_byte_chunks(self) -> None:
        with TemporaryDirectory() as folder:
            # Bytes explícitos deixam o fixture independente do newline do host.
            Path(folder, "large.txt").write_bytes(
                b"linha 1\nlinha 2\nlinha 3\nlinha 4\n"
            )
            files = WorkspaceFiles(Workspace(folder))
            first, next_offset, has_more = files.read_text_chunk(
                "large.txt", offset_bytes=0, max_lines=2
            )
            self.assertEqual(first, "linha 1\nlinha 2\n")
            self.assertEqual(next_offset, len(first.encode("utf-8")))
            self.assertTrue(has_more)
            second, next_offset, has_more = files.read_text_chunk(
                "large.txt", offset_bytes=next_offset, max_lines=2
            )
            self.assertEqual(second, "linha 3\nlinha 4\n")
            self.assertFalse(has_more)

    def test_rejects_offset_in_the_middle_of_a_line(self) -> None:
        with TemporaryDirectory() as folder:
            Path(folder, "lines.txt").write_text("linha um\nlinha dois\n", encoding="utf-8")
            files = WorkspaceFiles(Workspace(folder))
            with self.assertRaises(FileAccessError):
                files.read_text_chunk("lines.txt", offset_bytes=2)

    def test_rejects_single_line_larger_than_chunk_limit(self) -> None:
        with TemporaryDirectory() as folder:
            Path(folder, "huge-line.txt").write_text("x" * 20, encoding="utf-8")
            files = WorkspaceFiles(Workspace(folder))
            with self.assertRaises(FileAccessError):
                files.read_text_chunk("huge-line.txt", max_bytes=10)


if __name__ == "__main__":
    unittest.main()
