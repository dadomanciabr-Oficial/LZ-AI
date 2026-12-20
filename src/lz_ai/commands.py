"""Execução de comandos de desenvolvimento com lista permitida e aprovação."""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import unicodedata
from typing import Callable, Sequence


class CommandAccessError(ValueError):
    """Comando não permitido ou falha controlada de execução."""


def _allowed(argv: list[str]) -> bool:
    if not argv or "/" in argv[0] or "\\" in argv[0]:
        return False
    executable = argv[0].lower()
    if executable.endswith(".exe"):
        executable = executable[:-4]
    args = argv[1:]

    if executable in {"python", "python3", "py"}:
        if executable == "py" and args and re.fullmatch(r"-3(?:\.\d+)?", args[0]):
            args = args[1:]
        return args in (
            ["-m", "unittest"],
            ["-m", "pytest"],
            ["-m", "compileall"],
        )

    if executable == "git" and args:
        subcommand, rest = args[0], args[1:]
        if subcommand == "status":
            return all(item in {"--short", "--branch", "--porcelain", "--untracked-files=no"} for item in rest)
        if subcommand == "diff":
            return all(item in {"--stat", "--name-only", "--name-status", "--cached", "--check", "--no-ext-diff", "--no-textconv"} for item in rest)
        if subcommand == "log":
            index = 0
            while index < len(rest):
                item = rest[index]
                if item in {"--oneline", "--graph", "--decorate"}:
                    index += 1
                elif item == "-n" and index + 1 < len(rest) and rest[index + 1].isdigit():
                    if not 1 <= int(rest[index + 1]) <= 100:
                        return False
                    index += 2
                else:
                    return False
            return True
        if subcommand == "branch":
            return rest in (["--show-current"], ["--list"])
        if subcommand == "rev-parse":
            return rest in (["--show-toplevel"], ["--is-inside-work-tree"], ["HEAD"])
        if subcommand == "ls-files":
            return not rest
        if subcommand == "show":
            return rest in (["--stat", "HEAD"], ["--oneline", "--no-patch", "HEAD"])
        return False

    return False


def _safe_output(value: str, limit: int) -> tuple[str, bool]:
    cleaned = "".join(
        char for char in value
        if char in "\n\r\t" or unicodedata.category(char) not in {"Cc", "Cf", "Cs"}
    )
    return cleaned[:limit], len(cleaned) > limit


def _capture_output(stream, limit_bytes: int) -> tuple[bytes, bool]:
    """Drena o pipe inteiro, mas mantém no máximo limit_bytes em memória."""
    captured = bytearray()
    truncated = False
    while True:
        chunk = stream.read(4096)
        if not chunk:
            break
        remaining = limit_bytes - len(captured)
        if remaining > 0:
            captured.extend(chunk[:remaining])
        if len(chunk) > remaining:
            truncated = True
    return bytes(captured), truncated


class CommandRunner:
    """Executa apenas comandos conhecidos, sem shell e após aprovação local."""

    def __init__(
        self,
        workspace: str | Path,
        *,
        confirm_command: Callable[[list[str], Path], bool] | None = None,
        timeout_seconds: int = 120,
        max_output_chars: int = 20_000,
        max_commands_per_session: int = 10,
    ) -> None:
        self.workspace = Path(workspace).expanduser().resolve()
        if not self.workspace.is_dir():
            raise CommandAccessError("O workspace precisa ser uma pasta existente.")
        if not 1 <= timeout_seconds <= 300:
            raise ValueError("timeout_seconds precisa ficar entre 1 e 300.")
        if not 1 <= max_output_chars <= 100_000:
            raise ValueError("max_output_chars precisa ficar entre 1 e 100000.")
        if max_commands_per_session < 1:
            raise ValueError("max_commands_per_session precisa ser maior que zero.")
        self.confirm_command = confirm_command
        self.timeout_seconds = timeout_seconds
        self.max_output_chars = max_output_chars
        self.max_commands_per_session = max_commands_per_session
        self.commands_run = 0

    def run(self, command: Sequence[str]) -> dict[str, object]:
        if not isinstance(command, (list, tuple)) or not command:
            raise CommandAccessError("O comando precisa ser uma lista de argumentos.")
        if len(command) > 30 or any(
            not isinstance(part, str) or not part or "\x00" in part or len(part) > 2000
            for part in command
        ):
            raise CommandAccessError("Argumentos inválidos ou excessivamente longos.")
        argv = list(command)
        if argv[0].lower() == "git" and len(argv) > 1 and argv[1] == "diff":
            # Evita que a configuração Git do usuário invoque diff externo/textconv.
            for safety_flag in ("--no-ext-diff", "--no-textconv"):
                if safety_flag not in argv:
                    argv.append(safety_flag)
        if not _allowed(argv):
            raise CommandAccessError(
                "Comando não permitido. Use apenas testes, builds e consultas Git predefinidas."
            )
        executable = shutil.which(argv[0])
        if executable is None:
            raise CommandAccessError(f"Executável não encontrado no PATH: {argv[0]}")
        resolved_executable = Path(executable).resolve()
        try:
            resolved_executable.relative_to(self.workspace)
        except ValueError:
            pass
        else:
            raise CommandAccessError("O executável não pode estar dentro do workspace.")
        argv[0] = str(resolved_executable)

        if self.commands_run >= self.max_commands_per_session:
            raise CommandAccessError("Limite de comandos desta sessão atingido.")
        try:
            approved = self.confirm_command(list(argv), self.workspace) if self.confirm_command else False
        except (EOFError, KeyboardInterrupt):
            approved = False
        if not approved:
            return {
                "approved": False,
                "return_code": None,
                "timed_out": False,
                "output": "Execução cancelada ou sem confirmação local.",
                "output_truncated": False,
            }

        self.commands_run += 1
        env = {
            key: value for key, value in os.environ.items()
            if not any(marker in key.upper() for marker in (
                "KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL"
            ))
            and key.upper() not in {
                "PYTHONPATH", "PYTHONHOME", "NODE_OPTIONS", "GIT_CONFIG_COUNT"
            }
            and not key.upper().startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
        }
        env.update({
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "core.fsmonitor",
            "GIT_CONFIG_VALUE_0": "false",
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_PAGER": "cat",
        })
        process = None
        try:
            process = subprocess.Popen(
                argv,
                cwd=self.workspace,
                env=env,
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                bufsize=0,
            )
            captured: dict[str, object] = {}
            capture_limit = self.max_output_chars * 4
            reader = threading.Thread(
                target=lambda: captured.update(
                    zip(("data", "truncated"), _capture_output(process.stdout, capture_limit))
                ),
                daemon=True,
            )
            reader.start()
            timed_out = False
            try:
                return_code = process.wait(timeout=self.timeout_seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                process.kill()
                return_code = process.wait()
            reader.join(timeout=2)
            if reader.is_alive():
                # Um processo filho pode herdar o pipe; não deixamos a thread bloquear o agente.
                if process.stdout:
                    process.stdout.close()
                reader.join(timeout=1)
                captured["truncated"] = True
            raw = captured.get("data", b"")
            output_text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else ""
            output, char_truncated = _safe_output(output_text, self.max_output_chars)
            truncated = bool(captured.get("truncated", False)) or char_truncated
            if timed_out:
                output += "\n[Tempo máximo de execução excedido.]"
            return {
                "approved": True,
                "return_code": return_code,
                "timed_out": timed_out,
                "output": output,
                "output_truncated": truncated,
            }
        except OSError as exc:
            raise CommandAccessError(f"Não foi possível iniciar o comando: {exc}") from exc
        finally:
            if process is not None and process.stdout:
                process.stdout.close()
