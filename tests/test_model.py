"""Testes do adaptador de modelo compatível com OpenAI."""

import json
import os
import unittest
from unittest.mock import patch

from lz_ai.model import ModelConfig, ModelError, OpenAICompatibleModel


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self) -> bytes:
        return self.payload


class FakeStreamingResponse:
    def __init__(self, lines: list[str]) -> None:
        self.lines = iter(line.encode("utf-8") for line in lines)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def readline(self) -> bytes:
        return next(self.lines, b"")


class ModelConfigTests(unittest.TestCase):
    def test_requires_model_name(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ModelError):
                ModelConfig.from_env()

    def test_local_endpoint_does_not_require_api_key(self) -> None:
        env = {
            "LZ_AI_BASE_URL": "http://localhost:11434/v1",
            "LZ_AI_MODEL": "qwen2.5-coder",
        }
        with patch.dict(os.environ, env, clear=True):
            config = ModelConfig.from_env()
        self.assertIsNone(config.api_key)


class ModelClientTests(unittest.TestCase):
    @patch("lz_ai.model.urlopen")
    def test_extracts_assistant_content(self, mock_urlopen) -> None:
        mock_urlopen.return_value = FakeResponse(
            {"choices": [{"message": {"content": "Olá! "}}]}
        )
        client = OpenAICompatibleModel(
            ModelConfig("https://example.invalid/v1", "test-model", "test-key")
        )
        answer = client.reply([{"role": "user", "content": "Oi"}])
        self.assertEqual(answer, "Olá!")

    @patch("lz_ai.model.urlopen")
    def test_rejects_unexpected_response(self, mock_urlopen) -> None:
        mock_urlopen.return_value = FakeResponse({"unexpected": True})
        client = OpenAICompatibleModel(
            ModelConfig("https://example.invalid/v1", "test-model", "test-key")
        )
        with self.assertRaises(ModelError):
            client.reply([{"role": "user", "content": "Oi"}])

    @patch("lz_ai.model.urlopen")
    def test_complete_sends_tool_definitions(self, mock_urlopen) -> None:
        mock_urlopen.return_value = FakeResponse(
            {"choices": [{"message": {"content": None, "tool_calls": []}}]}
        )
        client = OpenAICompatibleModel(
            ModelConfig("https://example.invalid/v1", "test-model", "test-key")
        )
        tools = [{"type": "function", "function": {"name": "read_project_file"}}]
        message = client.complete(
            [{"role": "user", "content": "Leia o README"}], tools=tools
        )
        sent = json.loads(mock_urlopen.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(sent["tools"], tools)
        self.assertEqual(sent["tool_choice"], "auto")
        self.assertEqual(message["tool_calls"], [])

    @patch("lz_ai.model.urlopen")
    def test_stream_reply_yields_incremental_content(self, mock_urlopen) -> None:
        mock_urlopen.return_value = FakeStreamingResponse([
            'data: {"choices":[{"delta":{"role":"assistant"}}]}\n',
            'data: {"choices":[{"delta":{"content":"Olá "}}]}\n',
            ': keep-alive\n',
            'data: {"choices":[{"delta":{"content":"mundo!"}}]}\n',
            'data: [DONE]\n',
        ])
        client = OpenAICompatibleModel(
            ModelConfig("http://localhost:11434/v1", "local-model")
        )
        fragments = list(client.stream_reply([{"role": "user", "content": "Oi"}]))
        self.assertEqual(fragments, ["Olá ", "mundo!"])
        sent = json.loads(mock_urlopen.call_args.args[0].data.decode("utf-8"))
        self.assertTrue(sent["stream"])

    @patch("lz_ai.model.urlopen")
    def test_stream_reply_rejects_invalid_event(self, mock_urlopen) -> None:
        mock_urlopen.return_value = FakeStreamingResponse(["data: not-json\n"])
        client = OpenAICompatibleModel(
            ModelConfig("http://localhost:11434/v1", "local-model")
        )
        with self.assertRaises(ModelError):
            list(client.stream_reply([{"role": "user", "content": "Oi"}]))


if __name__ == "__main__":
    unittest.main()
