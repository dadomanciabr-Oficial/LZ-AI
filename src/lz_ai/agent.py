"""Ciclo de ferramentas da LZ AI com confirmação explícita para edições."""

from __future__ import annotations

import ast
import json
import threading
from typing import Any, Callable

from lz_ai.filesystem import FileAccessError, WorkspaceFiles
from lz_ai.model import ModelError, OpenAICompatibleModel
from lz_ai.sandbox import SandboxRunner, SandboxUnavailableError


_SAFE_TOOL_PROGRESS = {
    "list_project_files": "Estou verificando a estrutura do projeto.",
    "read_project_file": "Estou lendo os arquivos necessários.",
    "validate_python_project": "Estou verificando a sintaxe dos arquivos Python.",
    "edit_project_file": "Estou preparando uma alteração; vou pedir sua autorização antes de salvar.",
    "run_project_command": "Estou verificando a execução solicitada.",
}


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
            "description": (
                "Lê um trecho de um arquivo UTF-8 do workspace. Para continuar em arquivos "
                "grandes, faça outra chamada usando o next_offset retornado."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Caminho relativo do arquivo."},
                    "offset_bytes": {"type": "integer", "description": "Offset de bytes retornado pela chamada anterior; padrão 0."},
                    "max_lines": {"type": "integer", "description": "Quantidade de linhas, de 1 a 500."},
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "validate_python_project",
            "description": (
                "Verifica a sintaxe de arquivos Python do workspace sem executar o código. "
                "Use depois de criar ou alterar arquivos .py. Analisa até 100 arquivos "
                "visíveis e informa erros de sintaxe e arquivos que não puderam ser lidos."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_project_file",
            "description": (
                "Propõe uma edição de arquivo no workspace, inclusive em subpastas "
                "que ainda não existem. A LZ AI deve apresentar o diff e aguardar a "
                "confirmação explícita do usuário; pastas intermediárias só serão criadas "
                "depois dessa aprovação."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Caminho relativo do arquivo."},
                    "content": {"type": "string", "description": "Conteúdo completo novo do arquivo."},
                },
                "required": ["path", "content"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_project_command",
            "description": "Solicita um comando predefinido de teste, build ou consulta Git. O usuário precisa aprová-lo no terminal.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Argumentos separados, sem shell. Exemplo: python, -m, unittest.",
                    },
                },
                "required": ["command"],
                "additionalProperties": False,
            },
        },
    },
]


class WorkspaceAgent:
    """Agente de projeto: leitura e edição somente após aprovação local."""

    def __init__(
        self,
        model: OpenAICompatibleModel,
        files: WorkspaceFiles,
        *,
        confirm_edit: Callable[[str, str], bool] | None = None,
        approval_request: Callable[[str, str, str], bool] | None = None,
        command_runner: SandboxRunner | None = None,
        max_tool_rounds: int = 5,
    ) -> None:
        if max_tool_rounds < 1:
            raise ValueError("max_tool_rounds precisa ser maior que zero.")
        self.model = model
        self.files = files
        self.confirm_edit = confirm_edit
        self.approval_request = approval_request
        self.command_runner = command_runner
        self.max_tool_rounds = max_tool_rounds
        self.progress_callback: Callable[[str], None] | None = None

    def set_progress_callback(
        self, callback: Callable[[str], None] | None
    ) -> None:
        """Configura avisos de progresso; nunca recebe argumentos ou resultados da ferramenta."""
        self.progress_callback = callback

    def _notify_tool_progress(self, name: str) -> None:
        message = _SAFE_TOOL_PROGRESS.get(name)
        callback = self.progress_callback
        if message is None or callback is None:
            return
        try:
            callback(message)
        except Exception:
            # Um aviso de interface/áudio não pode interromper a tarefa do agente.
            pass

    def _run_tool(self, name: str, arguments: dict[str, Any]) -> str:
        self._notify_tool_progress(name)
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
                offset_bytes = arguments.get("offset_bytes", 0)
                max_lines = arguments.get("max_lines", 250)
                if (
                    not isinstance(offset_bytes, int) or isinstance(offset_bytes, bool)
                    or not isinstance(max_lines, int) or isinstance(max_lines, bool)
                ):
                    return "Erro: offset_bytes e max_lines precisam ser números inteiros."
                text, next_offset, has_more = self.files.read_text_chunk(
                    path, offset_bytes=offset_bytes, max_lines=max_lines
                )
                return json.dumps(
                    {
                        "offset_bytes": offset_bytes,
                        "next_offset": next_offset,
                        "has_more": has_more,
                        "content": text,
                    },
                    ensure_ascii=False,
                )

            if name == "validate_python_project":
                entries = self.files.list_files(
                    ".", recursive=True, max_entries=101
                )
                truncated = len(entries) > 100
                python_files = [
                    entry for entry in entries[:100]
                    if entry.path.lower().endswith(".py")
                ]
                if not python_files:
                    return json.dumps({
                        "checked_files": 0,
                        "syntax_errors": [],
                        "read_errors": [],
                        "file_limit_reached": truncated,
                        "executed_code": False,
                        "ok": not truncated,
                        "message": "Nenhum arquivo Python visível foi encontrado.",
                    }, ensure_ascii=False)

                syntax_errors: list[dict[str, object]] = []
                read_errors: list[dict[str, str]] = []
                for entry in python_files:
                    try:
                        source = self.files.read_text(
                            entry.path, max_bytes=200_000
                        )
                    except (FileAccessError, ValueError) as exc:
                        read_errors.append({
                            "path": entry.path,
                            "error": str(exc),
                        })
                        continue
                    try:
                        ast.parse(source, filename=entry.path)
                    except SyntaxError as exc:
                        syntax_errors.append({
                            "path": entry.path,
                            "line": exc.lineno,
                            "column": exc.offset,
                            "error": exc.msg,
                        })

                return json.dumps({
                    "checked_files": len(python_files),
                    "syntax_errors": syntax_errors[:50],
                    "read_errors": read_errors[:50],
                    "file_limit_reached": truncated,
                    "executed_code": False,
                    "ok": not syntax_errors and not read_errors and not truncated,
                }, ensure_ascii=False)

            if name == "run_project_command":
                command = arguments.get("command")
                if not isinstance(command, list) or not all(isinstance(part, str) for part in command):
                    return "Erro: command precisa ser uma lista de argumentos de texto."
                if self.command_runner is None:
                    return "Execução bloqueada: não existe executor com aprovação local configurado."
                result = self.command_runner.run(command)
                return json.dumps(result, ensure_ascii=False)

            if name == "edit_project_file":
                path = arguments.get("path")
                new_content = arguments.get("content")
                if not isinstance(path, str) or not path:
                    return "Erro: informe um caminho de arquivo válido."
                if not isinstance(new_content, str):
                    return "Erro: o conteúdo novo precisa ser texto."
                if self.confirm_edit is None and self.approval_request is None:
                    return "Edição bloqueada: não existe confirmação local configurada."
                old_content, diff = self.files.preview_text_write(path, new_content)
                if not diff:
                    return f"Nenhuma alteração necessária em {path}."
                if len(diff) > 30_000:
                    return "Edição não aplicada: o diff excede 30.000 caracteres; divida a alteração."
                try:
                    if self.approval_request is not None:
                        approved = self.approval_request(
                            "file_edit", f"Alterar arquivo: {path}", diff
                        )
                    else:
                        approved = self.confirm_edit(path, diff)  # type: ignore[misc]
                except (EOFError, KeyboardInterrupt):
                    approved = False
                if not approved:
                    return f"Edição cancelada pelo usuário: {path} não foi alterado."
                self.files.write_text(
                    path, new_content, expected_current=old_content
                )
                return f"Arquivo atualizado após confirmação: {path}."
            return f"Erro: ferramenta não permitida: {name}"
        except (FileAccessError, SandboxUnavailableError, ValueError) as exc:
            return f"Erro ao acessar o workspace: {exc}"

    def run(
        self,
        messages: list[dict[str, Any]],
        *,
        cancel_event: threading.Event | None = None,
        on_response_chunk: Callable[[str], None] | None = None,
    ) -> str:
        """Planeja ferramentas sem streaming e transmite somente a resposta final segura."""
        conversation = list(messages)
        tools_executed = False
        def check_cancelled() -> None:
            if cancel_event is not None and cancel_event.is_set():
                raise ModelError("Geração cancelada pelo usuário.")
        for round_index in range(self.max_tool_rounds + 1):
            check_cancelled()
            response = self.model.complete(conversation, tools=TOOLS)
            message = response.get("message", {})
            if not isinstance(message, dict):
                raise ModelError("O provedor retornou uma mensagem inválida.")
            tool_calls = message.get("tool_calls") or []
            content = message.get("content")
            if not tool_calls:
                # A resposta textual de complete() já é uma resposta final válida.
                # Antes, ela era descartada e o agente fazia uma segunda requisição
                # em streaming; modelos locais pequenos às vezes encerravam essa
                # segunda chamada sem tokens, causando "não transmitiu resposta final".
                if tools_executed and isinstance(content, str) and content.strip():
                    answer = content.strip()
                    check_cancelled()
                    if on_response_chunk is not None:
                        on_response_chunk(answer)
                    return answer

                stream_reply = getattr(self.model, "stream_reply", None)
                if callable(stream_reply):
                    parts: list[str] = []
                    stream = iter(stream_reply(conversation))
                    try:
                        for fragment in stream:
                            check_cancelled()
                            if not isinstance(fragment, str):
                                raise ModelError("O provedor transmitiu um fragmento inválido.")
                            if fragment:
                                parts.append(fragment)
                                if on_response_chunk is not None:
                                    on_response_chunk(fragment)
                    finally:
                        close = getattr(stream, "close", None)
                        if callable(close):
                            close()
                    check_cancelled()
                    answer = "".join(parts).strip()
                    if answer:
                        return answer

                # Última tentativa não-streaming para provedores que encerram SSE
                # sem conteúdo. Nunca transforma uma resposta vazia em sucesso.
                reply = getattr(self.model, "reply", None)
                if callable(reply):
                    check_cancelled()
                    answer = reply(conversation)
                    check_cancelled()
                    if isinstance(answer, str) and answer.strip():
                        answer = answer.strip()
                        if on_response_chunk is not None:
                            on_response_chunk(answer)
                        return answer
                raise ModelError(
                    "O modelo encerrou sem resposta. Tente novamente ou verifique "
                    "se o modelo local suporta chamadas de ferramentas."
                )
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
            tools_executed = True
            for call in tool_calls:
                check_cancelled()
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


# Compatibilidade para código que usava o nome anterior do agente somente de leitura.
ReadOnlyAgent = WorkspaceAgent
