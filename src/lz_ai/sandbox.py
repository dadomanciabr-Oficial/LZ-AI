"""Interface de política e backend para execução realmente isolada.

Este módulo falha fechado: sem backend concreto e validado, nenhum processo é iniciado.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol, Sequence


class SandboxUnavailableError(RuntimeError):
    """O backend isolado não está disponível ou não pode cumprir a política."""


@dataclass(frozen=True)
class SandboxPolicy:
    """Permissões e limites solicitados para uma execução protegida."""

    workspace: Path
    allow_network: bool = False
    timeout_seconds: int = 120
    memory_limit_mb: int = 512
    process_limit: int = 16
    max_output_bytes: int = 80_000

    def __post_init__(self) -> None:
        resolved = Path(self.workspace).expanduser().resolve()
        if not resolved.is_dir():
            raise ValueError("O workspace da sandbox precisa ser uma pasta existente.")
        object.__setattr__(self, "workspace", resolved)
        if not isinstance(self.allow_network, bool):
            raise ValueError("allow_network precisa ser booleano.")
        integer_limits = {
            "timeout_seconds": (self.timeout_seconds, 1, 300),
            "memory_limit_mb": (self.memory_limit_mb, 64, 8192),
            "process_limit": (self.process_limit, 1, 128),
            "max_output_bytes": (self.max_output_bytes, 1024, 10_000_000),
        }
        for name, (value, minimum, maximum) in integer_limits.items():
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"{name} precisa ser um número inteiro.")
            if not minimum <= value <= maximum:
                raise ValueError(
                    f"{name} precisa ficar entre {minimum} e {maximum}."
                )


@dataclass(frozen=True)
class SandboxResult:
    """Resultado normalizado de uma execução isolada."""

    return_code: int | None
    output: str
    timed_out: bool = False
    output_truncated: bool = False
    cancelled: bool = False


class SandboxBackend(Protocol):
    """Contrato que um backend nativo precisa implementar."""

    @property
    def available(self) -> bool:
        """Indica se todos os pré-requisitos do backend estão presentes."""

    def run(
        self, command: Sequence[str], policy: SandboxPolicy
    ) -> SandboxResult:
        """Executa o comando aplicando integralmente a política ou falha."""


class UnavailableSandboxBackend:
    """Backend padrão deliberadamente indisponível; nunca usa subprocess comum."""

    @property
    def available(self) -> bool:
        return False

    def run(
        self, command: Sequence[str], policy: SandboxPolicy
    ) -> SandboxResult:
        raise SandboxUnavailableError(
            "Sandbox protegida indisponível: nenhum backend isolado foi configurado."
        )


class SandboxRunner:
    """Valida a solicitação e delega exclusivamente a um backend isolado."""

    def __init__(
        self,
        workspace: str | Path,
        *,
        backend: SandboxBackend | None = None,
        policy: SandboxPolicy | None = None,
        confirm_command: Callable[[list[str], Path], bool] | None = None,
    ) -> None:
        self.policy = policy or SandboxPolicy(workspace=Path(workspace))
        if Path(workspace).expanduser().resolve() != self.policy.workspace:
            raise ValueError("A política da sandbox precisa corresponder ao workspace.")
        self.backend = backend or UnavailableSandboxBackend()
        self.confirm_command = confirm_command

    def run(self, command: Sequence[str]) -> dict[str, object]:
        if not isinstance(command, (list, tuple)) or not command:
            raise ValueError("O comando precisa ser uma lista de argumentos.")
        if len(command) > 64 or any(
            not isinstance(part, str) or not part or chr(0) in part or len(part) > 2000
            for part in command
        ):
            raise ValueError("Argumentos inválidos ou excessivamente longos.")
        try:
            available = self.backend.available
        except Exception as exc:
            raise SandboxUnavailableError(
                "Não foi possível verificar o backend; execução recusada."
            ) from exc
        if available is not True:
            raise SandboxUnavailableError(
                "Execução bloqueada: backend de sandbox real indisponível ou inválido. "
                "Nenhum comando foi iniciado e não haverá fallback sem isolamento."
            )
        try:
            approved = (
                self.confirm_command(list(command), self.policy.workspace)
                if self.confirm_command else False
            )
        except (EOFError, KeyboardInterrupt):
            approved = False
        if approved is not True:
            return {
                "approved": False,
                "return_code": None,
                "timed_out": False,
                "output": "Execução cancelada ou sem confirmação local.",
                "output_truncated": False,
                "cancelled": True,
                "isolated": False,
            }
        try:
            result = self.backend.run(tuple(command), self.policy)
        except SandboxUnavailableError:
            raise
        except Exception as exc:
            raise SandboxUnavailableError(
                "O backend de sandbox falhou durante a execução. "
                "A solicitação foi interrompida e não haverá fallback sem isolamento."
            ) from exc
        if not isinstance(result, SandboxResult):
            raise SandboxUnavailableError(
                "Backend inválido: resultado não corresponde ao contrato da sandbox."
            )
        if (
            (result.return_code is not None and (
                not isinstance(result.return_code, int)
                or isinstance(result.return_code, bool)
            ))
            or not isinstance(result.output, str)
            or not isinstance(result.timed_out, bool)
            or not isinstance(result.output_truncated, bool)
            or not isinstance(result.cancelled, bool)
        ):
            raise SandboxUnavailableError(
                "Backend inválido: campos do resultado possuem tipos inesperados."
            )

        output_bytes = result.output.encode("utf-8", errors="replace")
        output_truncated = result.output_truncated or (
            len(output_bytes) > self.policy.max_output_bytes
        )
        if output_truncated:
            output = output_bytes[:self.policy.max_output_bytes].decode(
                "utf-8", errors="ignore"
            )
        else:
            output = result.output
        return {
            "approved": True,
            "return_code": result.return_code,
            "timed_out": result.timed_out,
            "output": output,
            "output_truncated": output_truncated,
            "cancelled": result.cancelled,
            "isolated": True,
        }
