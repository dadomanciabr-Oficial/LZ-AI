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
    def __init__(self, result=None, available=True):
        self.available = available
        self.result = result or SandboxResult(return_code=0, output="isolado")
        self.calls = []

    def run(self, command, policy):
        self.calls.append((command, policy))
        return self.result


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

    def test_rejects_boolean_values_for_integer_limits(self):
        with TemporaryDirectory() as folder:
            for field in (
                "timeout_seconds",
                "memory_limit_mb",
                "process_limit",
                "max_output_bytes",
            ):
                with self.subTest(field=field), self.assertRaises(ValueError):
                    SandboxPolicy(Path(folder), **{field: True})

    def test_rejects_non_boolean_network_policy(self):
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "allow_network"):
                SandboxPolicy(Path(folder), allow_network="false")

    def test_unavailable_backend_fails_closed_without_fallback(self):
        with TemporaryDirectory() as folder:
            runner = SandboxRunner(folder, backend=UnavailableSandboxBackend())
            with self.assertRaisesRegex(SandboxUnavailableError, "não haverá fallback"):
                runner.run(["python", "-m", "unittest"])

    def test_non_boolean_backend_availability_fails_closed(self):
        with TemporaryDirectory() as folder:
            backend = FakeBackend(available=1)
            runner = SandboxRunner(folder, backend=backend)
            with self.assertRaisesRegex(SandboxUnavailableError, "indisponível ou inválido"):
                runner.run(["python", "-m", "unittest"])
            self.assertEqual(backend.calls, [])

    def test_available_backend_receives_policy_and_returns_isolated_result(self):
        with TemporaryDirectory() as folder:
            backend = FakeBackend()
            runner = SandboxRunner(
                folder,
                backend=backend,
                confirm_command=lambda command, workspace: True,
            )
            result = runner.run(["python", "-m", "unittest"])
            self.assertEqual(result["return_code"], 0)
            self.assertTrue(result["isolated"])
            self.assertEqual(backend.calls[0][0], ("python", "-m", "unittest"))
            self.assertFalse(backend.calls[0][1].allow_network)

    def test_unexpected_backend_failure_is_normalized_without_fallback(self):
        with TemporaryDirectory() as folder:
            class BrokenBackend(FakeBackend):
                def run(self, command, policy):
                    self.calls.append((command, policy))
                    raise OSError("falha interna de teste")

            backend = BrokenBackend()
            runner = SandboxRunner(
                folder,
                backend=backend,
                confirm_command=lambda command, workspace: True,
            )
            with self.assertRaisesRegex(SandboxUnavailableError, "não haverá fallback"):
                runner.run(["python", "-m", "unittest"])
            self.assertEqual(len(backend.calls), 1)

    def test_backend_output_is_limited_by_utf8_bytes(self):
        with TemporaryDirectory() as folder:
            backend = FakeBackend(
                result=SandboxResult(return_code=0, output="á" * 600)
            )
            policy = SandboxPolicy(Path(folder), max_output_bytes=1024)
            runner = SandboxRunner(
                folder,
                backend=backend,
                policy=policy,
                confirm_command=lambda command, workspace: True,
            )
            result = runner.run(["python", "-m", "unittest"])
            self.assertLessEqual(len(result["output"].encode("utf-8")), 1024)
            self.assertTrue(result["output_truncated"])

    def test_rejects_malformed_backend_result(self):
        with TemporaryDirectory() as folder:
            backend = FakeBackend(
                result=SandboxResult(return_code=True, output="isolado")
            )
            runner = SandboxRunner(
                folder,
                backend=backend,
                confirm_command=lambda command, workspace: True,
            )
            with self.assertRaisesRegex(SandboxUnavailableError, "campos do resultado"):
                runner.run(["python", "-m", "unittest"])

    def test_workspace_must_match_explicit_policy(self):
        with TemporaryDirectory() as first, TemporaryDirectory() as second:
            policy = SandboxPolicy(Path(first))
            with self.assertRaises(ValueError):
                SandboxRunner(second, policy=policy)

    def test_rejects_invalid_command_arguments_before_backend(self):
        with TemporaryDirectory() as folder:
            backend = FakeBackend()
            runner = SandboxRunner(
                folder,
                backend=backend,
                confirm_command=lambda command, workspace: True,
            )
            for command in ([], ["python", "bad" + chr(0) + "arg"], ["python"] * 65):
                with self.subTest(command=command), self.assertRaises(ValueError):
                    runner.run(command)
            self.assertEqual(backend.calls, [])


if __name__ == "__main__":
    unittest.main()
