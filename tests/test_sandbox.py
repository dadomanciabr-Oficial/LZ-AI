"""Testes do contrato de execução protegida e falha fechada."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lz_ai.sandbox import (
    SandboxPolicy,
    SandboxResult,
    SandboxRunner,
    SandboxUnavailableError,
    UnavailableSandboxBackend,
)


class FakeBackend:
    available = True

    def __init__(self):
        self.calls = []

    def run(self, command, policy):
        self.calls.append((command, policy))
        return SandboxResult(return_code=0, output="isolado")


class SandboxPolicyTests(unittest.TestCase):
    def test_defaults_are_restrictive_and_workspace_is_resolved(self):
        with TemporaryDirectory() as folder:
            policy = SandboxPolicy(Path(folder))
            self.assertEqual(policy.workspace, Path(folder).resolve())
            self.assertFalse(policy.allow_network)
            self.assertEqual(policy.timeout_seconds, 120)

    def test_rejects_invalid_limits_and_missing_workspace(self):
        with TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                SandboxPolicy(Path(folder), timeout_seconds=0)
            with self.assertRaises(ValueError):
                SandboxPolicy(Path(folder), process_limit=0)
        with self.assertRaises(ValueError):
            SandboxPolicy(Path("missing-workspace-lz-ai"))

    def test_unavailable_backend_fails_closed_without_fallback(self):
        with TemporaryDirectory() as folder:
            runner = SandboxRunner(folder, backend=UnavailableSandboxBackend())
            with self.assertRaisesRegex(SandboxUnavailableError, "não haverá fallback"):
                runner.run(["python", "-m", "unittest"])

    def test_available_backend_receives_policy_and_returns_isolated_result(self):
        with TemporaryDirectory() as folder:
            backend = FakeBackend()
            runner = SandboxRunner(folder, backend=backend, confirm_command=lambda command, workspace: True)
            result = runner.run(["python", "-m", "unittest"])
            self.assertEqual(result["return_code"], 0)
            self.assertTrue(result["isolated"])
            self.assertEqual(backend.calls[0][0], ("python", "-m", "unittest"))
            self.assertFalse(backend.calls[0][1].allow_network)

    def test_workspace_must_match_explicit_policy(self):
        with TemporaryDirectory() as first, TemporaryDirectory() as second:
            policy = SandboxPolicy(Path(first))
            with self.assertRaises(ValueError):
                SandboxRunner(second, policy=policy)

    def test_rejects_invalid_command_arguments_before_backend(self):
        with TemporaryDirectory() as folder:
            backend = FakeBackend()
            runner = SandboxRunner(folder, backend=backend, confirm_command=lambda command, workspace: True)
            for command in ([], ["python", "bad" + chr(0) + "arg"], ["python"] * 65):
                with self.subTest(command=command), self.assertRaises(ValueError):
                    runner.run(command)
            self.assertEqual(backend.calls, [])


if __name__ == "__main__":
    unittest.main()
