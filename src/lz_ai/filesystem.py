"""Ferramentas locais de leitura, limitadas ao workspace autorizado."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from lz_ai.workspace import Workspace, WorkspaceError


class FileAccessError(ValueError):
    """Erro ao listar ou ler um arquivo do workspace."""


@dataclass(frozen=True, slots=True)
class FileEntry:
    """Informações básicas de um arquivo, sem carregar seu conteúdo."""

    path: str
    size_bytes: int


def _is_credential_path(relative: Path) -> bool:
    """Identifica nomes comuns de arquivos que podem conter credenciais."""
    parts = [part.lower() for part in relative.parts]
    filename = parts[-1] if parts else ""
    protected_names = {
        ".netrc", "credentials", "credentials.json", "secrets", "secrets.json",
        "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
    }
    return (
        filename in protected_names
        or filename.startswith(("id_rsa.", "id_ed25519.", "id_ecdsa.", "id_dsa."))
        or filename.endswith((".pem", ".key", ".p12", ".pfx", ".p8", ".jks"))
    )


class WorkspaceFiles:
    """Oferece listagem e leitura somente dentro de um workspace."""

    def __init__(self, workspace: Workspace) -> None:
        self.workspace = workspace

    def list_files(
        self,
        relative_path: str | Path = ".",
        *,
        recursive: bool = True,
        max_entries: int = 100,
        include_hidden: bool = False,
    ) -> list[FileEntry]:
        if max_entries < 1:
            raise ValueError("max_entries precisa ser maior que zero.")
        try:
            start = self.workspace.resolve(relative_path)
        except WorkspaceError as exc:
            raise FileAccessError(str(exc)) from exc
        if not start.is_dir():
            raise FileAccessError(f"Não é uma pasta: {relative_path}")

        entries: list[FileEntry] = []
        for current, directories, filenames in os.walk(start, followlinks=False):
            current_path = Path(current)
            directories[:] = sorted(
                name for name in directories
                if (include_hidden or not name.startswith("."))
                and not (current_path / name).is_symlink()
            )
            for filename in sorted(filenames):
                if not include_hidden and filename.startswith("."):
                    continue
                candidate = current_path / filename
                if candidate.is_symlink() or not candidate.is_file():
                    continue
                try:
                    safe_path = self.workspace.resolve(candidate)
                except WorkspaceError:
                    continue
                relative = safe_path.relative_to(self.workspace.root)
                if _is_credential_path(relative):
                    continue
                entries.append(FileEntry(
                    path=relative.as_posix(),
                    size_bytes=safe_path.stat().st_size,
                ))
                if len(entries) >= max_entries:
                    return entries
            if not recursive:
                break
        return entries

    def read_text(
        self,
        relative_path: str | Path,
        *,
        max_bytes: int = 200_000,
    ) -> str:
        if max_bytes < 1:
            raise ValueError("max_bytes precisa ser maior que zero.")
        try:
            path = self.workspace.resolve(relative_path)
        except WorkspaceError as exc:
            raise FileAccessError(str(exc)) from exc
        relative = path.relative_to(self.workspace.root)
        if any(part.startswith(".") for part in relative.parts) or _is_credential_path(relative):
            raise FileAccessError("A leitura de arquivos ocultos ou de credenciais é bloqueada.")
        if path.is_symlink() or not path.is_file():
            raise FileAccessError(f"Não é um arquivo regular: {relative_path}")
        try:
            with path.open("rb") as stream:
                content = stream.read(max_bytes + 1)
        except OSError as exc:
            raise FileAccessError(f"Não foi possível ler {relative_path}: {exc}") from exc
        if len(content) > max_bytes:
            raise FileAccessError(
                f"Arquivo excede o limite de leitura de {max_bytes} bytes."
            )
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise FileAccessError(
                f"O arquivo não é texto UTF-8: {relative_path}"
            ) from exc
