"""Cliente mínimo para APIs compatíveis com OpenAI Chat Completions.

A chave é lida somente do ambiente; nunca deve ser salva no repositório.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from typing import Any, Iterator


class ModelError(RuntimeError):
    """Falha ao comunicar com o provedor de IA."""


@dataclass(frozen=True, slots=True)
class ModelConfig:
    base_url: str
    model: str
    api_key: str | None = None
    timeout_seconds: int = 90

    @classmethod
    def from_env(cls) -> "ModelConfig":
        base_url = os.getenv("LZ_AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        model = os.getenv("LZ_AI_MODEL")
        api_key = os.getenv("LZ_AI_API_KEY")

        if not model:
            raise ModelError("Defina LZ_AI_MODEL com o nome do modelo que deseja utilizar.")

        is_local = "localhost" in base_url or "127.0.0.1" in base_url
        if not api_key and not is_local:
            raise ModelError(
                "Defina LZ_AI_API_KEY. Para Ollama local, a chave pode ficar vazia."
            )
        return cls(base_url=base_url, model=model, api_key=api_key)


class OpenAICompatibleModel:
    """Adaptador para provedores que implementam /chat/completions."""

    def __init__(self, config: ModelConfig) -> None:
        self.config = config

    def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        request = Request(
            f"{self.config.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.config.timeout_seconds) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read(2000).decode("utf-8", errors="replace")
            raise ModelError(f"Provedor respondeu HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ModelError(f"Não foi possível conectar ao provedor: {exc}") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ModelError("O provedor retornou uma resposta inválida.") from exc

        try:
            message = result["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelError("A resposta do provedor não contém uma mensagem reconhecível.") from exc
        if not isinstance(message, dict):
            raise ModelError("O provedor retornou uma mensagem inválida.")
        return message

    def stream_reply(self, messages: list[dict[str, Any]]) -> Iterator[str]:
        """Produz fragmentos de texto conforme chegam do endpoint SSE.

        O chamador pode interromper a iteração para cancelar a leitura da resposta.
        O método não armazena áudio nem envia dados além das mensagens fornecidas.
        """
        payload = {
            "model": self.config.model,
            "messages": messages,
            "stream": True,
        }
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        request = Request(
            f"{self.config.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.config.timeout_seconds) as response:
                while True:
                    raw_line = response.readline()
                    if not raw_line:
                        break
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or line.startswith(":") or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        return
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError as exc:
                        raise ModelError("O provedor enviou um evento de streaming inválido.") from exc
                    try:
                        delta = event["choices"][0].get("delta", {})
                    except (KeyError, IndexError, TypeError) as exc:
                        raise ModelError("O provedor enviou um evento de streaming inesperado.") from exc
                    if not isinstance(delta, dict):
                        raise ModelError("O provedor enviou um fragmento inválido.")
                    content = delta.get("content")
                    if content is not None:
                        if not isinstance(content, str):
                            raise ModelError("O provedor enviou conteúdo de texto inválido.")
                        if content:
                            yield content
        except HTTPError as exc:
            detail = exc.read(2000).decode("utf-8", errors="replace")
            raise ModelError(f"Provedor respondeu HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ModelError(f"Não foi possível conectar ao provedor: {exc}") from exc

    def reply(self, messages: list[dict[str, Any]]) -> str:
        message = self.complete(messages)
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ModelError("O modelo retornou uma resposta vazia.")
        return content.strip()
