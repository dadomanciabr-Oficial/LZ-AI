"""Testes do agente de leitura restrito ao workspace."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lz_ai.agent import ReadOnlyAgent
from lz_ai.filesystem import WorkspaceFiles
from lz_ai.model import ModelError
from lz_ai.workspace import Workspace


class FakeModel:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = 0

    def complete(self, messages, *, tools=None):
        self.calls += 1
        return next(self.responses)


class ReadOnlyAgentTests(unittest.TestCase):
    def test_lists_then_reads_project_file(self):
        with TemporaryDirectory() as folder:
            Path(folder, "README.md").write_text("# Projeto", encoding="utf-8")
            model = FakeModel([
                {"message": {"content": None, "tool_calls": [{
                    "id": "call-1",
                    "function": {"name": "list_project_files", "arguments": "{}"},
                }]}},
                {"message": {"content": None, "tool_calls": [{
                    "id": "call-2",
                    "function": {
                        "name": "read_project_file",
                        "arguments": json.dumps({"path": "README.md"}),
                    },
                }]}},
                {"message": {"content": "O projeto tem um README."}},
            ])
            agent = ReadOnlyAgent(model, WorkspaceFiles(Workspace(folder)))
            answer = agent.run([{"role": "user", "content": "Analise o projeto"}])
            self.assertEqual(answer, "O projeto tem um README.")
            self.assertEqual(model.calls, 3)

    def test_unknown_tool_is_not_executed(self):
        with TemporaryDirectory() as folder:
            model = FakeModel([
                {"message": {"content": None, "tool_calls": [{
                    "id": "call-x",
                    "function": {"name": "run_shell_command", "arguments": "{}"},
                }]}},
                {"message": {"content": "Não executei comandos."}},
            ])
            agent = ReadOnlyAgent(model, WorkspaceFiles(Workspace(folder)))
            answer = agent.run([{"role": "user", "content": "Execute algo"}])
            self.assertEqual(answer, "Não executei comandos.")
            self.assertEqual(model.calls, 2)

    def test_stops_after_configured_tool_rounds(self):
        with TemporaryDirectory() as folder:
            repeated_tool_call = {"message": {"content": None, "tool_calls": [{
                "id": "call-1",
                "function": {"name": "list_project_files", "arguments": "{}"},
            }]}}
            model = FakeModel([repeated_tool_call, repeated_tool_call])
            agent = ReadOnlyAgent(
                model, WorkspaceFiles(Workspace(folder)), max_tool_rounds=1
            )
            with self.assertRaises(ModelError):
                agent.run([{"role": "user", "content": "Liste os arquivos"}])
            self.assertEqual(model.calls, 2)


if __name__ == "__main__":
    unittest.main()
