"""Testes do executor controlado de comandos."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock

from lz_ai.commands import CommandAccessError, CommandRunner, _allowed, _safe_output


class CommandPolicyTests(unittest.TestCase):
    def test_allows_only_predefined_development_commands(self):
        self.assertTrue(_allowed(["python", "-m", "unittest"]))
        self.assertTrue(_allowed(["git", "status", "--short"]))
        self.assertFalse(_allowed(["dotnet", "test"]))
        self.assertFalse(_allowed(["cargo", "build"]))
        self.assertFalse(_allowed(["go", "test", "./..."]))

    def test_rejects_shells_scripts_and_dangerous_git_commands(self):
        for command in (
            ["cmd", "/c", "whoami"],
            ["powershell", "-Command", "whoami"],
            ["python", "-c", "print('x')"],
            ["python", "script.py"],
            ["git", "clean", "-fdx"],
            ["git", "push"],
            ["git", "-c", "alias.x=!whoami", "x"],
            ["python.exe", "..\\python.exe", "-m", "unittest"],
        ):
            with self.subTest(command=command):
                self.assertFalse(_allowed(command))

    def test_sanitizes_and_truncates_output(self):
        output, truncated = _safe_output("ok\x1b[31mred\x1b[0m", 5)
        self.assertEqual(output, "ok[31")
        self.assertTrue(truncated)


class CommandRunnerTests(unittest.TestCase):
    def test_requires_approval_before_starting_process(self):
        with TemporaryDirectory() as folder:
            runner = CommandRunner(folder, confirm_command=lambda command, workspace: False)
            with patch("lz_ai.commands.subprocess.run") as run:
                result = runner.run(["python", "-m", "unittest"])
            run.assert_not_called()
            self.assertFalse(result["approved"])

    def test_runs_without_shell_and_inside_workspace_after_approval(self):
        with TemporaryDirectory() as folder:
            approval = Mock(return_value=True)
            runner = CommandRunner(folder, confirm_command=approval)
            completed = Mock(returncode=0, stdout="testes ok")
            with patch("lz_ai.commands.shutil.which", return_value="/usr/bin/python"), patch(
                "lz_ai.commands.subprocess.run", return_value=completed
            ) as run:
                result = runner.run(["python", "-m", "unittest"])
            self.assertEqual(result["return_code"], 0)
            self.assertEqual(result["output"], "testes ok")
            self.assertFalse(run.call_args.kwargs["shell"])
            self.assertEqual(run.call_args.kwargs["cwd"], Path(folder).resolve())
            approval.assert_called_once()

    def test_rejects_executable_inside_workspace(self):
        with TemporaryDirectory() as folder:
            runner = CommandRunner(folder, confirm_command=lambda command, workspace: True)
            with patch("lz_ai.commands.shutil.which", return_value=str(Path(folder) / "python")):
                with self.assertRaises(CommandAccessError):
                    runner.run(["python", "-m", "unittest"])

    def test_rejects_command_not_on_allowlist(self):
        with TemporaryDirectory() as folder:
            runner = CommandRunner(folder, confirm_command=lambda **kwargs: True)
            with self.assertRaises(CommandAccessError):
                runner.run(["python", "-c", "print(1)"])

    def test_confirmation_interrupt_cancels_without_starting_process(self):
        with TemporaryDirectory() as folder:
            def interrupted(command, workspace):
                raise KeyboardInterrupt()

            runner = CommandRunner(folder, confirm_command=interrupted)
            with patch("lz_ai.commands.shutil.which", return_value="/usr/bin/python"), patch(
                "lz_ai.commands.subprocess.run"
            ) as run:
                result = runner.run(["python", "-m", "unittest"])
            run.assert_not_called()
            self.assertFalse(result["approved"])


if __name__ == "__main__":
    unittest.main()
