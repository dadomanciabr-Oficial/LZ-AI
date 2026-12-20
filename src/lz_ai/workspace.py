"""Resolução segura de caminhos dentro de um workspace autorizado."""

from __future__ import annotations

from pathlib import Path


class WorkspaceError(ValueError):
    """Erro ao acessar um caminho fora do workspace autorizado."""


class Workspace:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()
        if not self.root.exists() or not self.root.is_dir():
            raise WorkspaceError(f"Workspace inválido: {self.root}")

    def resolve(self, relative_path: str | Path = ".") -> Path:
        """Resolve um caminho e impede sair da pasta autorizada."""
        candidate = (self.root / relative_path).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise WorkspaceError(
                f"O caminho solicitado fica fora do workspace: {relative_path}"
            ) from exc
        return candidate
