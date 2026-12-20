"""Testes da proteção de caminhos do workspace."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lz_ai.workspace import Workspace, WorkspaceError


class WorkspaceTests(unittest.TestCase):
    def test_resolves_path_inside_workspace(self) -> None:
        with TemporaryDirectory() as folder:
            workspace = Workspace(folder)
            expected = (Path(folder) / "src" / "main.py").resolve()
            self.assertEqual(workspace.resolve("src/main.py"), expected)

    def test_rejects_parent_directory_escape(self) -> None:
        with TemporaryDirectory() as folder:
            workspace = Workspace(folder)
            with self.assertRaises(WorkspaceError):
                workspace.resolve("../outside.txt")

    def test_rejects_absolute_path_outside_workspace(self) -> None:
        with TemporaryDirectory() as folder:
            workspace = Workspace(folder)
            with self.assertRaises(WorkspaceError):
                workspace.resolve(Path(folder).parent / "outside.txt")


if __name__ == "__main__":
    unittest.main()
