"""Detecção somente de leitura da plataforma hospedeira e do WSL."""

from __future__ import annotations

from dataclasses import dataclass
import platform
import re
import shutil
import subprocess
import sys
from typing import Callable


@dataclass(frozen=True)
class HostInfo:
    """Informações da plataforma onde o LZ-AI está sendo executado."""
    system: str
    is_windows_11: bool
    windows_build: int | None


@dataclass(frozen=True)
class WslDistribution:
    """Distribuição registrada no WSL e sua versão (1 ou 2)."""
    name: str
    version: int


@dataclass(frozen=True)
class WslInfo:
    """Resultado da consulta ao WSL, sem instalar ou alterar componentes."""
    executable: str | None
    distributions: tuple[WslDistribution, ...]
    error: str | None = None

    @property
    def available(self) -> bool:
        return self.executable is not None and self.error is None

    @property
    def has_wsl2(self) -> bool:
        return any(item.version == 2 for item in self.distributions)


def detect_host(*, system: str | None = None, windows_build: int | None = None) -> HostInfo:
    """Detecta o host. Não confunde Windows 10 com Windows 11."""
    current_system = system or platform.system()
    build = windows_build
    if current_system == "Windows" and build is None:
        try:
            build = sys.getwindowsversion().build
        except (AttributeError, OSError):
            build = None
    return HostInfo(
        system=current_system,
        is_windows_11=current_system == "Windows" and build is not None and build >= 22000,
        windows_build=build,
    )


def _decode_wsl_output(raw: bytes | str) -> str:
    if isinstance(raw, str):
        return raw.replace("\x00", "")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeError:
            pass
    if b"\x00" in raw:
        return raw.decode("utf-16le", errors="replace")
    return raw.decode("utf-8", errors="replace")


def parse_wsl_verbose_output(output: bytes | str) -> tuple[WslDistribution, ...]:
    """Interpreta a saída de wsl --list --verbose; ignora cabeçalho e linhas inválidas."""
    text = _decode_wsl_output(output)
    found: list[WslDistribution] = []
    for line in text.splitlines():
        cleaned = line.strip().lstrip("*").strip()
        match = re.match(r"^(.+?)\s+\S+\s+([12])$", cleaned)
        if not match:
            continue
        name = match.group(1).strip()
        if name:
            found.append(WslDistribution(name=name, version=int(match.group(2))))
    return tuple(found)


def detect_wsl(
    *,
    system: str | None = None,
    which: Callable[[str], str | None] = shutil.which,
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> WslInfo:
    """Consulta distribuições WSL sem shell, instalação ou alteração de estado."""
    if (system or platform.system()) != "Windows":
        return WslInfo(executable=None, distributions=(), error="WSL só pode ser consultado no Windows.")
    executable = which("wsl.exe") or which("wsl")
    if not executable:
        return WslInfo(executable=None, distributions=(), error="Executável do WSL não encontrado.")
    try:
        result = run(
            [executable, "--list", "--verbose"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=5,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return WslInfo(executable=executable, distributions=(), error=f"Falha ao consultar WSL: {exc}")
    if result.returncode != 0:
        error_text = _decode_wsl_output(result.stderr).strip()
        return WslInfo(
            executable=executable,
            distributions=(),
            error=error_text or f"WSL retornou código {result.returncode}.",
        )
    return WslInfo(executable=executable, distributions=parse_wsl_verbose_output(result.stdout))
