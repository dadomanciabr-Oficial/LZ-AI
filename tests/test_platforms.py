"""Testes do diagnóstico de plataforma e WSL."""

from subprocess import CompletedProcess, TimeoutExpired
import unittest
from unittest.mock import Mock

from lz_ai.platforms import detect_host, detect_wsl, parse_wsl_verbose_output


class HostDetectionTests(unittest.TestCase):
    def test_detects_windows_11_by_build_number(self):
        self.assertTrue(detect_host(system="Windows", windows_build=22631).is_windows_11)

    def test_does_not_mistake_windows_10_for_windows_11(self):
        self.assertFalse(detect_host(system="Windows", windows_build=19045).is_windows_11)

    def test_other_host_is_not_windows_11(self):
        self.assertFalse(detect_host(system="Linux").is_windows_11)


class WslParsingTests(unittest.TestCase):
    def test_parses_wsl_versions_and_default_marker(self):
        output = "  NAME                   STATE           VERSION\n* Ubuntu                 Running         2\n  Debian                 Stopped         1\n"
        result = parse_wsl_verbose_output(output)
        self.assertEqual([(item.name, item.version) for item in result], [("Ubuntu", 2), ("Debian", 1)])

    def test_parses_utf16_output(self):
        output = "  NAME      STATE    VERSION\n* Ubuntu    Running  2\n".encode("utf-16")
        result = parse_wsl_verbose_output(output)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].version, 2)

    def test_parses_utf16le_without_bom(self):
        output = "  NAME      STATE    VERSION\n* Ubuntu    Running  2\n".encode("utf-16le")
        result = parse_wsl_verbose_output(output)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].name, "Ubuntu")


class WslDetectionTests(unittest.TestCase):
    def test_does_not_query_wsl_outside_windows(self):
        run = Mock()
        result = detect_wsl(system="Linux", which=Mock(), run=run)
        run.assert_not_called()
        self.assertFalse(result.available)

    def test_reports_missing_wsl_executable(self):
        result = detect_wsl(system="Windows", which=lambda name: None)
        self.assertFalse(result.available)
        self.assertIn("não encontrado", result.error)

    def test_detects_wsl2_distribution_without_modifying_system(self):
        run = Mock(return_value=CompletedProcess(
            args=["wsl.exe", "--list", "--verbose"],
            returncode=0,
            stdout="  NAME      STATE    VERSION\n* Ubuntu    Running  2\n",
            stderr="",
        ))
        result = detect_wsl(system="Windows", which=lambda name: "wsl.exe", run=run)
        self.assertTrue(result.available)
        self.assertTrue(result.has_wsl2)
        self.assertEqual(result.distributions[0].name, "Ubuntu")
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], ["wsl.exe", "--list", "--verbose"])
        self.assertFalse(run.call_args.kwargs["shell"])

    def test_reports_command_failure(self):
        run = Mock(return_value=CompletedProcess(args=[], returncode=1, stdout=b"", stderr=b"falhou"))
        result = detect_wsl(system="Windows", which=lambda name: "wsl.exe", run=run)
        self.assertFalse(result.available)
        self.assertEqual(result.error, "falhou")

    def test_handles_timeout(self):
        run = Mock(side_effect=TimeoutExpired("wsl.exe", 5))
        result = detect_wsl(system="Windows", which=lambda name: "wsl.exe", run=run)
        self.assertFalse(result.available)
        self.assertIn("Falha ao consultar WSL", result.error)


if __name__ == "__main__":
    unittest.main()
