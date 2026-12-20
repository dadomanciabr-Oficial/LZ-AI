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
        if not 1 <= self.timeout_seconds <= 300:
            raise ValueError("timeout_seconds precisa ficar entre 1 e 300.")
        if not 64 <= self.memory_limit_mb <= 8192:
            raise ValueError("memory_limit_mb precisa ficar entre 64 e 8192.")
        if not 1 <= self.process_limit <= 128:
            raise ValueError("process_limit precisa ficar entre 1 e 128.")
        if not 1024 <= self.max_output_bytes <= 10_000_000:
            raise ValueError("max_output_bytes precisa ficar entre 1024 e 10000000.")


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
            not isinstance(part, str) or not part or "\\x00" in part or len(part) > 2000
            for part in command
        ):
            raise ValueError("Argumentos inválidos ou excessivamente longos.")
        try:
            available = self.backend.available
        except Exception as exc:
            raise SandboxUnavailableError(
                "Não foi possível verificar o backend; execução recusada."
            ) from exc
        if not available:
            raise SandboxUnavailableError(
                "Execução bloqueada: backend de sandbox real indisponível. "
                "Nenhum comando foi iniciado e não haverá fallback sem isolamento."
            )
        try:
            approved = (
                self.confirm_command(list(command), self.policy.workspace)
                if self.confirm_command else False
            )
        except (EOFError, KeyboardInterrupt):
            approved = False
        if not approved:
            return {
                "approved": False,
                "return_code": None,
                "timed_out": False,
                "output": "Execução cancelada ou sem confirmação local.",
                "output_truncated": False,
                "cancelled": True,
                "isolated": False,
            }
        result = self.backend.run(tuple(command), self.policy)
        if not isinstance(result, SandboxResult):
            raise SandboxUnavailableError(
                "Backend inválido: resultado não corresponde ao contrato da sandbox."
            )
        return {
            "approved": True,
            "return_code": result.return_code,
            "timed_out": result.timed_out,
            "output": result.output,
            "output_truncated": result.output_truncated,
            "cancelled": result.cancelled,
            "isolated": True,
        }
