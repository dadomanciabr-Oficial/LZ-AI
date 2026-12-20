"""Cliente mínimo para APIs compatíveis com OpenAI Chat Completions.

A chave é lida somente do ambiente; nunca deve ser salva no repositório.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from typing import Any, Iterator


class ModelError(RuntimeError):
    """Falha ao comunicar com o provedor de IA."""


def model_config_path() -> Path:
    """Arquivo por usuário para preferências locais de modelo, sem credenciais."""
    local_app_data = os.getenv("LOCALAPPDATA")
    if os.name == "nt" and local_app_data:
        return Path(local_app_data) / "LZ-AI" / "model.json"
    try:
        home = Path.home()
    except RuntimeError:
        home = Path.cwd()
    return home / ".config" / "lz-ai" / "model.json"


def is_local_endpoint(base_url: str) -> bool:
    """Aceita apenas loopback HTTP para a configuração local sem chave."""
    try:
        parsed = urlsplit(base_url)
        return (
            parsed.scheme == "http"
            and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            and parsed.path in {"", "/", "/v1"}
            and parsed.username is None
            and parsed.password is None
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


def load_model_preferences() -> dict[str, str]:
    path = model_config_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelError(f"Configuração local de modelo inválida em {path}.") from exc
    if (
        not isinstance(data, dict)
        or set(data) != {"base_url", "model"}
        or not all(isinstance(value, str) and value.strip() for value in data.values())
        or not is_local_endpoint(data["base_url"])
    ):
        raise ModelError(f"Formato inválido na configuração local de modelo: {path}")
    return data


def save_model_preferences(base_url: str, model: str) -> Path:
    if not is_local_endpoint(base_url) or not isinstance(model, str) or not model.strip():
        raise ModelError("Informe um endereço local e um nome de modelo válido.")
    normalized_url = base_url.rstrip("/")
    if urlsplit(normalized_url).path in {"", "/"}:
        normalized_url += "/v1"
    path = model_config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps({"base_url": normalized_url, "model": model.strip()}, indent=2)
            + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)
    except OSError as exc:
        raise ModelError(f"Não foi possível salvar a configuração local: {exc}") from exc
    return path


@dataclass(frozen=True, slots=True)
class ModelConfig:
    base_url: str
    model: str
    api_key: str | None = None
    timeout_seconds: int = 90

    @classmethod
    def from_env(cls) -> "ModelConfig":
        preferences = load_model_preferences()
        base_url = (
            os.getenv("LZ_AI_BASE_URL")
            or preferences.get("base_url")
            or "https://api.openai.com/v1"
        ).rstrip("/")
        model = os.getenv("LZ_AI_MODEL") or preferences.get("model")
        api_key = os.getenv("LZ_AI_API_KEY")

        if not model:
            raise ModelError("Defina LZ_AI_MODEL ou execute lz-ai --model-setup.")

        local = is_local_endpoint(base_url)
        if not api_key and not local:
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

    def list_models(self) -> list[str]:
        """Lista modelos instalados no endpoint local; não envia prompts."""
        if not is_local_endpoint(self.config.base_url):
            raise ModelError("A verificação de modelos só aceita um endpoint local.")
        request = Request(
            f"{self.config.base_url}/models",
            headers={"Content-Type": "application/json"},
            method="GET",
        )
        try:
            with urlopen(request, timeout=min(self.config.timeout_seconds, 10)) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise ModelError(f"O servidor local respondeu HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ModelError(f"Não foi possível acessar o servidor local: {exc}") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ModelError("O servidor local retornou uma lista de modelos inválida.") from exc
        data = result.get("data") if isinstance(result, dict) else None
        if not isinstance(data, list):
            raise ModelError("O servidor local não retornou a lista OpenAI-compatible de modelos.")
        names = []
        for item in data:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                names.append(item["id"])
        return names

    def reply(self, messages: list[dict[str, Any]]) -> str:
        message = self.complete(messages)
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ModelError("O modelo retornou uma resposta vazia.")
        return content.strip()
