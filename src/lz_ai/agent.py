"""Ciclo inicial de ferramentas da LZ AI, restrito à leitura do workspace."""

from __future__ import annotations

import json
from typing import Any

from lz_ai.filesystem import FileAccessError, WorkspaceFiles
from lz_ai.model import ModelError, OpenAICompatibleModel


TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_project_files",
            "description": "Lista arquivos do projeto dentro do workspace autorizado.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Pasta relativa; padrão '.'."},
                    "recursive": {"type": "boolean", "description": "Percorrer subpastas."},
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_project_file",
            "description": "Lê um arquivo de texto UTF-8 do workspace autorizado.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Caminho relativo do arquivo."},
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        },
    },
]


class ReadOnlyAgent:
    """Agente com duas ferramentas explícitas: listar e ler arquivos."""

    def __init__(
        self,
        model: OpenAICompatibleModel,
        files: WorkspaceFiles,
        *,
        max_tool_rounds: int = 5,
    ) -> None:
        if max_tool_rounds < 1:
            raise ValueError("max_tool_rounds precisa ser maior que zero.")
        self.model = model
        self.files = files
        self.max_tool_rounds = max_tool_rounds

    def _run_tool(self, name: str, arguments: dict[str, Any]) -> str:
        try:
            if name == "list_project_files":
                path = arguments.get("path", ".")
                recursive = arguments.get("recursive", True)
                if not isinstance(path, str) or not isinstance(recursive, bool):
                    return "Erro: path precisa ser texto e recursive precisa ser booleano."
                entries = self.files.list_files(
                    path, recursive=recursive, max_entries=100
                )
                return json.dumps(
                    [{"path": item.path, "size_bytes": item.size_bytes} for item in entries],
                    ensure_ascii=False,
                )
            if name == "read_project_file":
                path = arguments.get("path")
                if not isinstance(path, str) or not path:
                    return "Erro: informe um caminho de arquivo válido."
                return self.files.read_text(path, max_bytes=200_000)
            return f"Erro: ferramenta não permitida: {name}"
        except (FileAccessError, ValueError) as exc:
            return f"Erro ao acessar o workspace: {exc}"

    def run(self, messages: list[dict[str, Any]]) -> str:
        """Executa até max_tool_rounds ciclos; nunca altera arquivos ou roda comandos."""
        conversation = list(messages)
        for round_index in range(self.max_tool_rounds + 1):
            response = self.model.complete(conversation, tools=TOOLS)
            message = response.get("message", {})
            if not isinstance(message, dict):
                raise ModelError("O provedor retornou uma mensagem inválida.")
            tool_calls = message.get("tool_calls") or []
            content = message.get("content")
            if not tool_calls:
                if isinstance(content, str) and content.strip():
                    return content.strip()
                raise ModelError("O modelo não retornou texto nem chamadas de ferramenta.")
            if round_index >= self.max_tool_rounds:
                raise ModelError(
                    f"O modelo excedeu o limite de {self.max_tool_rounds} ciclos de ferramentas."
                )
            if not isinstance(tool_calls, list) or len(tool_calls) > 5:
                raise ModelError("O modelo retornou uma quantidade inválida de chamadas de ferramenta.")

            conversation.append({
                "role": "assistant",
                "content": content,
                "tool_calls": tool_calls,
            })
            for call in tool_calls:
                if not isinstance(call, dict):
                    raise ModelError("O provedor retornou uma chamada de ferramenta inválida.")
                call_id = call.get("id")
                function = call.get("function", {})
                if not isinstance(function, dict) or not isinstance(call_id, str) or not call_id:
                    raise ModelError("A chamada de ferramenta não possui identificação válida.")
                name = function.get("name", "")
                raw_arguments = function.get("arguments", "{}")
                try:
                    arguments = json.loads(raw_arguments)
                    if not isinstance(arguments, dict):
                        raise ValueError("Os argumentos precisam ser um objeto JSON.")
                    result = self._run_tool(name, arguments)
                except (json.JSONDecodeError, TypeError, ValueError) as exc:
                    result = f"Erro: argumentos da ferramenta inválidos: {exc}"
                conversation.append({
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": result[:200_000],
                })
        raise ModelError("O modelo encerrou sem fornecer uma resposta final.")
