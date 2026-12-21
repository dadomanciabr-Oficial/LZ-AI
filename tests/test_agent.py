"""Testes do agente com leitura e edição aprovada pelo usuário."""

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


class WorkspaceAgentTests(unittest.TestCase):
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

    def test_tool_progress_uses_fixed_phrases_without_arguments(self):
        with TemporaryDirectory() as folder:
            model = FakeModel([
                {"message": {"content": None, "tool_calls": [{
                    "id": "call-progress",
                    "function": {
                        "name": "list_project_files",
                        "arguments": json.dumps({
                            "path": "PRIVATE_CUSTOMER_FOLDER",
                            "recursive": False,
                        }),
                    },
                }]}},
                {"message": {"content": "Estrutura analisada."}},
            ])
            spoken = []
            agent = ReadOnlyAgent(model, WorkspaceFiles(Workspace(folder)))
            agent.set_progress_callback(spoken.append)

            answer = agent.run([{"role": "user", "content": "Analise"}])

            self.assertEqual(answer, "Estrutura analisada.")
            self.assertEqual(
                spoken, ["Estou verificando a estrutura do projeto."]
            )
            self.assertNotIn("PRIVATE_CUSTOMER_FOLDER", " ".join(spoken))

    def test_progress_callback_failure_does_not_break_agent(self):
        with TemporaryDirectory() as folder:
            model = FakeModel([
                {"message": {"content": None, "tool_calls": [{
                    "id": "call-progress-error",
                    "function": {
                        "name": "list_project_files",
                        "arguments": "{}",
                    },
                }]}},
                {"message": {"content": "Continuei normalmente."}},
            ])
            def broken_callback(_message):
                raise RuntimeError("audio unavailable")
            agent = ReadOnlyAgent(model, WorkspaceFiles(Workspace(folder)))
            agent.set_progress_callback(broken_callback)
            self.assertEqual(
                agent.run([{"role": "user", "content": "Analise"}]),
                "Continuei normalmente.",
            )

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


    def test_only_separate_final_stream_is_sent_to_user_callback(self):
        with TemporaryDirectory() as folder:
            class StreamingModel(FakeModel):
                def stream_reply(self, messages):
                    yield "Resposta "
                    yield "final segura."
            model = StreamingModel([
                {"message": {"content": "INTERNAL_PLANNER_TEXT must never be spoken."}}
            ])
            spoken = []
            agent = ReadOnlyAgent(model, WorkspaceFiles(Workspace(folder)))
            answer = agent.run(
                [{"role": "user", "content": "Analise"}],
                on_response_chunk=spoken.append,
            )
            self.assertEqual(answer, "Resposta final segura.")
            self.assertEqual(spoken, ["Resposta ", "final segura."])
            self.assertNotIn("INTERNAL_PLANNER_TEXT", "".join(spoken))

    def test_streaming_checks_cancellation_and_closes_generator(self):
        with TemporaryDirectory() as folder:
            import threading
            closed = []
            cancel = threading.Event()
            class StreamingModel(FakeModel):
                def stream_reply(self, messages):
                    try:
                        yield "Primeira frase."
                        yield " Não deve chegar."
                    finally:
                        closed.append(True)
            model = StreamingModel([{"message": {"content": "planner text"}}])
            agent = ReadOnlyAgent(model, WorkspaceFiles(Workspace(folder)))
            spoken = []
            def receive(fragment):
                spoken.append(fragment)
                cancel.set()
            with self.assertRaises(ModelError):
                agent.run(
                    [{"role": "user", "content": "Responda"}],
                    cancel_event=cancel,
                    on_response_chunk=receive,
                )
            self.assertEqual(spoken, ["Primeira frase."])
            self.assertEqual(closed, [True])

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

    def test_edit_is_applied_only_after_approval(self):
        with TemporaryDirectory() as folder:
            target = Path(folder, "app.py")
            target.write_text("print('old')\n", encoding="utf-8")
            model = FakeModel([
                {"message": {"content": None, "tool_calls": [{
                    "id": "edit-1",
                    "function": {
                        "name": "edit_project_file",
                        "arguments": json.dumps({
                            "path": "app.py",
                            "content": "print('new')\n",
                        }),
                    },
                }]}},
                {"message": {"content": "Alteração aplicada."}},
            ])
            previews = []
            agent = ReadOnlyAgent(
                model,
                WorkspaceFiles(Workspace(folder)),
                confirm_edit=lambda path, diff: previews.append((path, diff)) or True,
            )
            answer = agent.run([{"role": "user", "content": "Atualize o app"}])
            self.assertEqual(answer, "Alteração aplicada.")
            self.assertEqual(target.read_text(encoding="utf-8"), "print('new')\n")
            self.assertEqual(previews[0][0], "app.py")
            self.assertIn("-print('old')", previews[0][1])

    def test_edit_uses_foreground_approval_request(self):
        with TemporaryDirectory() as folder:
            target = Path(folder, "app.py")
            target.write_text("print('old')\\n", encoding="utf-8")
            model = FakeModel([
                {"message": {"content": None, "tool_calls": [{
                    "id": "edit-foreground",
                    "function": {
                        "name": "edit_project_file",
                        "arguments": json.dumps({
                            "path": "app.py",
                            "content": "print('new')\\n",
                        }),
                    },
                }]}},
                {"message": {"content": "Alteração aplicada."}},
            ])
            requests = []
            def approve(kind, summary, details):
                requests.append((kind, summary, details))
                return True
            agent = ReadOnlyAgent(
                model,
                WorkspaceFiles(Workspace(folder)),
                approval_request=approve,
            )
            answer = agent.run([{"role": "user", "content": "Atualize o app"}])
            self.assertEqual(answer, "Alteração aplicada.")
            self.assertEqual(target.read_text(encoding="utf-8"), "print('new')\\n")
            self.assertEqual(requests[0][0], "file_edit")
            self.assertIn("app.py", requests[0][1])
            self.assertIn("-print('old')", requests[0][2])

    def test_foreground_approval_denial_keeps_file_unchanged(self):
        with TemporaryDirectory() as folder:
            target = Path(folder, "app.py")
            target.write_text("print('old')\\n", encoding="utf-8")
            model = FakeModel([
                {"message": {"content": None, "tool_calls": [{
                    "id": "edit-foreground-denied",
                    "function": {
                        "name": "edit_project_file",
                        "arguments": json.dumps({
                            "path": "app.py",
                            "content": "print('new')\\n",
                        }),
                    },
                }]}},
                {"message": {"content": "A edição foi cancelada."}},
            ])
            agent = ReadOnlyAgent(
                model,
                WorkspaceFiles(Workspace(folder)),
                approval_request=lambda kind, summary, details: False,
            )
            answer = agent.run([{"role": "user", "content": "Atualize o app"}])
            self.assertEqual(answer, "A edição foi cancelada.")
            self.assertEqual(target.read_text(encoding="utf-8"), "print('old')\\n")

    def test_edit_is_cancelled_when_user_denies(self):
        with TemporaryDirectory() as folder:
            target = Path(folder, "app.py")
            target.write_text("print('old')\n", encoding="utf-8")
            model = FakeModel([
                {"message": {"content": None, "tool_calls": [{
                    "id": "edit-2",
                    "function": {
                        "name": "edit_project_file",
                        "arguments": json.dumps({
                            "path": "app.py",
                            "content": "print('new')\n",
                        }),
                    },
                }]}},
                {"message": {"content": "A edição foi cancelada."}},
            ])
            agent = ReadOnlyAgent(
                model,
                WorkspaceFiles(Workspace(folder)),
                confirm_edit=lambda path, diff: False,
            )
            answer = agent.run([{"role": "user", "content": "Atualize o app"}])
            self.assertEqual(answer, "A edição foi cancelada.")
            self.assertEqual(target.read_text(encoding="utf-8"), "print('old')\n")

    def test_static_python_validation_finds_syntax_errors_without_execution(self):
        with TemporaryDirectory() as folder:
            marker = Path(folder, "SHOULD_NOT_EXIST.txt")
            Path(folder, "valid.py").write_text(
                "def soma(a, b):\n    return a + b\n",
                encoding="utf-8",
            )
            Path(folder, "broken.py").write_text(
                "def quebrado(:\n    marker = 'executado'\n",
                encoding="utf-8",
            )
            Path(folder, "side_effect.py").write_text(
                "from pathlib import Path\n"
                + f"Path({str(marker)!r}).write_text('executado')\n",
                encoding="utf-8",
            )
            agent = ReadOnlyAgent(
                FakeModel([]), WorkspaceFiles(Workspace(folder))
            )
            result = json.loads(
                agent._run_tool("validate_python_project", {})
            )
            self.assertEqual(result["checked_files"], 3)
            self.assertEqual(
                [item["path"] for item in result["syntax_errors"]],
                ["broken.py"],
            )
            self.assertFalse(result["ok"])
            self.assertFalse(result["executed_code"])
            self.assertFalse(marker.exists())

    def test_static_python_validation_reports_no_python_files(self):
        with TemporaryDirectory() as folder:
            Path(folder, "README.md").write_text("# Projeto", encoding="utf-8")
            agent = ReadOnlyAgent(
                FakeModel([]), WorkspaceFiles(Workspace(folder))
            )
            result = json.loads(
                agent._run_tool("validate_python_project", {})
            )
            self.assertEqual(result["checked_files"], 0)
            self.assertEqual(result["syntax_errors"], [])
            self.assertEqual(result["read_errors"], [])
            self.assertFalse(result["file_limit_reached"])
            self.assertFalse(result["executed_code"])
            self.assertTrue(result["ok"])
            self.assertIn("Nenhum arquivo Python", result["message"])

    def test_command_tool_uses_approved_runner(self):
        with TemporaryDirectory() as folder:
            class FakeRunner:
                def __init__(self):
                    self.commands = []

                def run(self, command):
                    self.commands.append(command)
                    return {"approved": True, "return_code": 0, "output": "testes ok"}

            runner = FakeRunner()
            model = FakeModel([
                {"message": {"content": None, "tool_calls": [{
                    "id": "command-1",
                    "function": {
                        "name": "run_project_command",
                        "arguments": json.dumps({"command": ["python", "-m", "unittest"]}),
                    },
                }]}},
                {"message": {"content": "Testes concluídos."}},
            ])
            agent = ReadOnlyAgent(
                model,
                WorkspaceFiles(Workspace(folder)),
                command_runner=runner,
            )
            answer = agent.run([{"role": "user", "content": "Execute os testes"}])
            self.assertEqual(answer, "Testes concluídos.")
            self.assertEqual(runner.commands, [["python", "-m", "unittest"]])

    def test_command_tool_is_blocked_without_approved_runner(self):
        with TemporaryDirectory() as folder:
            model = FakeModel([
                {"message": {"content": None, "tool_calls": [{
                    "id": "command-2",
                    "function": {
                        "name": "run_project_command",
                        "arguments": json.dumps({"command": ["python", "-m", "unittest"]}),
                    },
                }]}},
                {"message": {"content": "Execução indisponível."}},
            ])
            agent = ReadOnlyAgent(model, WorkspaceFiles(Workspace(folder)))
            answer = agent.run([{"role": "user", "content": "Execute os testes"}])
            self.assertEqual(answer, "Execução indisponível.")


class FinalResponseFallbackTests(unittest.TestCase):
    def test_returns_final_content_after_tool_without_second_stream_request(self):
        with TemporaryDirectory() as folder:
            class ModelWithFinalContent(FakeModel):
                def stream_reply(self, messages):
                    raise AssertionError("Não deveria fazer uma segunda requisição SSE")
            model = ModelWithFinalContent([
                {"message": {"content": None, "tool_calls": [{
                    "id": "list-1",
                    "function": {"name": "list_project_files", "arguments": "{}"},
                }]}},
                {"message": {"content": "Workspace analisado com sucesso.", "tool_calls": []}},
            ])
            chunks = []
            agent = ReadOnlyAgent(model, WorkspaceFiles(Workspace(folder)))
            answer = agent.run(
                [{"role": "user", "content": "Analise o projeto"}],
                on_response_chunk=chunks.append,
            )
            self.assertEqual(answer, "Workspace analisado com sucesso.")
            self.assertEqual(chunks, ["Workspace analisado com sucesso."])
            self.assertEqual(model.calls, 2)

    def test_falls_back_to_non_streaming_reply_when_stream_is_empty(self):
        with TemporaryDirectory() as folder:
            class ModelWithFallback(FakeModel):
                def stream_reply(self, messages):
                    return iter(())
                def reply(self, messages):
                    return "Resposta recuperada."
            model = ModelWithFallback([
                {"message": {"content": None, "tool_calls": []}}
            ])
            agent = ReadOnlyAgent(model, WorkspaceFiles(Workspace(folder)))
            self.assertEqual(
                agent.run([{"role": "user", "content": "teste"}]),
                "Resposta recuperada.",
            )


if __name__ == "__main__":
    unittest.main()
