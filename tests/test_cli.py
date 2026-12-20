"""Testes da interface de terminal da LZ AI."""

from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

from lz_ai.approval import ForegroundApprovalBroker
from lz_ai.cli import (
    build_parser, confirm_command, confirm_file_edit,
    run_agent_with_foreground_approval, run_diagnostics, run_voice_diagnostics,
    _parse_approval_command, run_voice_setup, run_model_setup,
    run_model_diagnostics,
)



class ApprovalCommandParsingTests(unittest.TestCase):
    def test_requires_explicit_command_and_full_request_id(self):
        self.assertEqual(
            _parse_approval_command("/aprovar abc123"),
            ("approve", "abc123"),
        )
        self.assertEqual(
            _parse_approval_command("/negar abc123"),
            ("deny", "abc123"),
        )

    def test_normal_messages_are_not_approval_commands(self):
        for prompt in ("sim", "s", "aprovar abc123", "/aprovar", "/aprovar abc 123"):
            with self.subTest(prompt=prompt):
                self.assertIsNone(_parse_approval_command(prompt))



class ConfirmFileEditTests(unittest.TestCase):
    def test_requires_explicit_s_to_approve(self):
        with patch("builtins.input", return_value="s"), patch("sys.stdout", new_callable=StringIO):
            self.assertTrue(confirm_file_edit("app.py", "+novo\n"))

    def test_defaults_to_rejection(self):
        with patch("builtins.input", return_value=""), patch("sys.stdout", new_callable=StringIO):
            self.assertFalse(confirm_file_edit("app.py", "+novo\n"))


    def test_command_requires_explicit_s_to_approve(self):
        with patch("builtins.input", return_value="s"), patch("sys.stdout", new_callable=StringIO):
            self.assertTrue(confirm_command(["python", "-m", "unittest"], Path(".")))

    def test_command_defaults_to_rejection(self):
        with patch("builtins.input", return_value=""), patch("sys.stdout", new_callable=StringIO):
            self.assertFalse(confirm_command(["python", "-m", "unittest"], Path(".")))

    def test_strips_terminal_escape_controls_from_diff(self):
        output = StringIO()
        with patch("builtins.input", return_value="n"), patch("sys.stdout", output):
            confirm_file_edit("app.py", "\x1b[31mtexto colorido\x1b[0m\n")
        rendered = output.getvalue()
        self.assertNotIn("\x1b", rendered)
        self.assertIn("[31mtexto colorido[0m", rendered)


class ForegroundApprovalCliTests(unittest.TestCase):
    def test_worker_edit_request_is_shown_and_approved_in_terminal(self):
        broker = ForegroundApprovalBroker()

        class FakeAgent:
            def run(self, messages):
                approved = broker.request("file_edit", "Editar app.py", "+novo")
                return "salvo" if approved else "cancelado"

        output = StringIO()
        with patch("builtins.input", return_value="s"), patch("sys.stdout", output):
            answer = run_agent_with_foreground_approval(
                FakeAgent(), [{"role": "user", "content": "edite"}], broker
            )
        self.assertEqual(answer, "salvo")
        self.assertIn("Editar app.py", output.getvalue())
        self.assertIn("+novo", output.getvalue())
        broker.close()

    def test_empty_terminal_answer_rejects_foreground_request(self):
        broker = ForegroundApprovalBroker()

        class FakeAgent:
            def run(self, messages):
                approved = broker.request("file_edit", "Editar app.py", "+novo")
                return "salvo" if approved else "cancelado"

        with patch("builtins.input", return_value=""), patch("sys.stdout", new_callable=StringIO):
            answer = run_agent_with_foreground_approval(
                FakeAgent(), [{"role": "user", "content": "edite"}], broker
            )
        self.assertEqual(answer, "cancelado")
        broker.close()


class VoiceDiagnosticsTests(unittest.TestCase):
    def test_voice_doctor_flag_is_available(self):
        args = build_parser().parse_args(["--voice-doctor"])
        self.assertTrue(args.voice_doctor)

    def test_voice_doctor_reports_missing_local_setup_without_recording(self):
        output = StringIO()
        with patch.dict("os.environ", {}, clear=True), patch.dict(
            "sys.modules", {"sounddevice": None}
        ), patch("sys.stdout", output):
            self.assertEqual(run_voice_diagnostics(), 1)
        report = output.getvalue()
        self.assertIn("LZ_AI_WHISPER_CPP", report)
        self.assertIn("sounddevice", report)
        self.assertIn("não grava, reproduz nem envia áudio", report)


class LocalModelSetupTests(unittest.TestCase):
    def test_model_setup_flag_is_available(self):
        args = build_parser().parse_args(["--model-setup"])
        self.assertTrue(args.model_setup)

    def test_model_doctor_flag_is_available(self):
        args = build_parser().parse_args(["--model-doctor"])
        self.assertTrue(args.model_doctor)

    def test_model_setup_saves_local_url_and_model(self):
        output = StringIO()
        with patch("lz_ai.cli.load_model_preferences", return_value={}), patch(
            "lz_ai.cli.model_config_path", return_value=Path("model.json")
        ), patch("lz_ai.cli.save_model_preferences") as save, patch(
            "builtins.input", side_effect=["http://localhost:11434", "qwen2.5-coder:7b"]
        ), patch("sys.stdout", output):
            self.assertEqual(run_model_setup(), 0)
        save.assert_called_once_with(
            "http://localhost:11434", "qwen2.5-coder:7b"
        )
        self.assertIn("somente o endereço local", output.getvalue().lower())

    def test_model_setup_rejects_remote_endpoint(self):
        output = StringIO()
        with patch("lz_ai.cli.load_model_preferences", return_value={}), patch(
            "lz_ai.cli.model_config_path", return_value=Path("model.json")
        ), patch(
            "builtins.input", side_effect=["https://example.com/v1", "remote-model"]
        ), patch("sys.stdout", output):
            self.assertEqual(run_model_setup(), 1)
        self.assertIn("somente localhost", output.getvalue())

    def test_model_doctor_reports_selected_model(self):
        from lz_ai.model import ModelConfig

        output = StringIO()
        with patch(
            "lz_ai.cli.ModelConfig.from_env",
            return_value=ModelConfig("http://localhost:11434/v1", "qwen2.5-coder:7b"),
        ), patch(
            "lz_ai.cli.OpenAICompatibleModel.list_models",
            return_value=["qwen2.5-coder:7b"],
        ), patch("sys.stdout", output):
            self.assertEqual(run_model_diagnostics(), 0)
        self.assertIn("Modelo selecionado", output.getvalue())

class VoiceSetupTests(unittest.TestCase):
    def test_voice_setup_flag_is_available(self):
        args = build_parser().parse_args(["--voice-setup"])
        self.assertTrue(args.voice_setup)

    def test_voice_setup_persists_validated_paths(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            whisper_model = root / "whisper.bin"
            piper_model = root / "voice.onnx"
            whisper_model.write_bytes(b"model")
            piper_model.write_bytes(b"model")
            (root / "voice.onnx.json").write_text("{}", encoding="utf-8")
            answers = [
                "whisper-cli.exe", str(whisper_model),
                "piper.exe", str(piper_model),
            ]
            saved = root / "voice.json"
            output = StringIO()
            with patch("lz_ai.cli.load_voice_config", return_value={}), patch(
                "lz_ai.cli.voice_config_path", return_value=saved
            ), patch("lz_ai.audio.voice_config_path", return_value=saved), patch(
                "lz_ai.cli.LocalVoiceIO._resolve_executable",
                side_effect=lambda value: value,
            ), patch("builtins.input", side_effect=answers), patch("sys.stdout", output):
                self.assertEqual(run_voice_setup(), 0)
            import json
            configured = json.loads(saved.read_text(encoding="utf-8"))
            self.assertEqual(configured["LZ_AI_WHISPER_CPP"], "whisper-cli.exe")
            self.assertEqual(configured["LZ_AI_PIPER"], "piper.exe")
            self.assertIn("Não baixa nem executa", output.getvalue())

class DiagnosticsTests(unittest.TestCase):
    def test_reports_windows_11_and_wsl2(self):
        from types import SimpleNamespace

        output = StringIO()
        host = SimpleNamespace(system="Windows", windows_build=22631, is_windows_11=True)
        wsl = SimpleNamespace(
            available=True,
            distributions=(SimpleNamespace(name="Ubuntu", version=2),),
            has_wsl2=True,
        )
        with patch("lz_ai.cli.detect_host", return_value=host), patch(
            "lz_ai.cli.detect_wsl", return_value=wsl
        ), patch("sys.stdout", output):
            self.assertEqual(run_diagnostics(), 0)
        self.assertIn("Windows 11", output.getvalue())
        self.assertIn("Ubuntu: WSL 2", output.getvalue())
        self.assertIn("ainda não estão habilitados", output.getvalue())

    def test_does_not_query_wsl_on_non_windows_host(self):
        from types import SimpleNamespace

        output = StringIO()
        host = SimpleNamespace(system="Linux", windows_build=None, is_windows_11=False)
        with patch("lz_ai.cli.detect_host", return_value=host), patch(
            "lz_ai.cli.detect_wsl"
        ) as detect_wsl_mock, patch("sys.stdout", output):
            self.assertEqual(run_diagnostics(), 0)
        detect_wsl_mock.assert_not_called()
        self.assertIn("planejado para rodar no Windows 11", output.getvalue())


if __name__ == "__main__":
    unittest.main()
