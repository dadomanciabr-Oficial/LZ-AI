"""Ferramentas locais de arquivos, limitadas ao workspace autorizado."""

from __future__ import annotations

import difflib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from lz_ai.workspace import Workspace, WorkspaceError


class FileAccessError(ValueError):
    """Erro ao listar, ler ou escrever um arquivo do workspace."""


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
    protected_directories = {"credentials", "secrets", "private", "keys"}
    return (
        any(part in protected_directories for part in parts[:-1])
        or filename in protected_names
        or filename.startswith(("id_rsa.", "id_ed25519.", "id_ecdsa.", "id_dsa."))
        or filename.endswith((".env", ".pem", ".key", ".p12", ".pfx", ".p8", ".jks"))
    )


def _encode_content(content: str, max_bytes: int) -> bytes:
    if max_bytes < 1:
        raise ValueError("max_bytes precisa ser maior que zero.")
    if not isinstance(content, str) or "\x00" in content:
        raise FileAccessError("O novo conteúdo precisa ser texto UTF-8 válido.")
    try:
        encoded = content.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise FileAccessError("O novo conteúdo não é texto UTF-8 válido.") from exc
    if len(encoded) > max_bytes:
        raise FileAccessError(f"O novo conteúdo excede {max_bytes} bytes.")
    return encoded


class WorkspaceFiles:
    """Oferece operações de arquivos somente dentro de um workspace."""

    def __init__(self, workspace: Workspace) -> None:
        self.workspace = workspace

    def _safe_path(self, value: str | Path) -> Path:
        """Resolve um caminho e rejeita componentes simbólicos e escapes."""
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            candidate = self.workspace.root / candidate
        candidate = Path(os.path.abspath(candidate))
        try:
            relative = candidate.relative_to(self.workspace.root)
        except ValueError as exc:
            raise FileAccessError(f"Caminho fora do workspace: {value}") from exc

        current = self.workspace.root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise FileAccessError("Caminhos que passam por links simbólicos são bloqueados.")
        try:
            return self.workspace.resolve(candidate)
        except WorkspaceError as exc:
            raise FileAccessError(str(exc)) from exc

    def _check_visible_path(self, path: Path) -> Path:
        relative = path.relative_to(self.workspace.root)
        if any(part.startswith(".") for part in relative.parts) or _is_credential_path(relative):
            raise FileAccessError("Arquivos ocultos ou de credenciais são bloqueados.")
        return relative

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
        start = self._safe_path(relative_path)
        self._check_visible_path(start)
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
                    safe_path = self._safe_path(candidate)
                    relative = self._check_visible_path(safe_path)
                except FileAccessError:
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
        path = self._safe_path(relative_path)
        self._check_visible_path(path)
        if not path.is_file():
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
            decoded = content.decode("utf-8-sig")
            # Normaliza finais de linha como a leitura de texto do Python no Windows.
            return decoded.replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError as exc:
            raise FileAccessError(
                f"O arquivo não é texto UTF-8: {relative_path}"
            ) from exc

    def read_text_chunk(
        self,
        relative_path: str | Path,
        *,
        offset_bytes: int = 0,
        max_lines: int = 250,
        max_bytes: int = 200_000,
    ) -> tuple[str, int, bool]:
        """Lê um trecho limitado por linhas e retorna o offset para continuar."""
        if (
            not isinstance(offset_bytes, int) or isinstance(offset_bytes, bool)
            or offset_bytes < 0
        ):
            raise ValueError("offset_bytes precisa ser um inteiro não negativo.")
        if (
            not isinstance(max_lines, int) or isinstance(max_lines, bool)
            or not 1 <= max_lines <= 500
        ):
            raise ValueError("max_lines precisa ficar entre 1 e 500.")
        if max_bytes < 1:
            raise ValueError("max_bytes precisa ser maior que zero.")

        path = self._safe_path(relative_path)
        self._check_visible_path(path)
        if not path.is_file():
            raise FileAccessError(f"Não é um arquivo regular: {relative_path}")

        lines: list[bytes] = []
        total_bytes = 0
        try:
            with path.open("rb") as stream:
                file_size = os.fstat(stream.fileno()).st_size
                if offset_bytes > file_size:
                    raise FileAccessError("O offset solicitado ultrapassa o tamanho do arquivo.")
                if 0 < offset_bytes < file_size:
                    stream.seek(offset_bytes - 1)
                    if stream.read(1) != b"\n":
                        raise FileAccessError(
                            "O offset precisa apontar para o início de uma linha."
                        )
                stream.seek(offset_bytes)

                while len(lines) < max_lines:
                    position = stream.tell()
                    line = stream.readline(max_bytes + 1)
                    if not line:
                        break
                    if len(line) > max_bytes or total_bytes + len(line) > max_bytes:
                        stream.seek(position)
                        if not lines:
                            raise FileAccessError(
                                f"Uma linha excede o limite de {max_bytes} bytes."
                            )
                        break
                    lines.append(line)
                    total_bytes += len(line)
                next_offset = stream.tell()
                has_more = next_offset < file_size
        except OSError as exc:
            raise FileAccessError(f"Não foi possível ler {relative_path}: {exc}") from exc

        raw_content = b"".join(lines)
        encoding = "utf-8-sig" if offset_bytes == 0 else "utf-8"
        try:
            content = raw_content.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError as exc:
            raise FileAccessError(
                f"O trecho do arquivo não é texto UTF-8: {relative_path}"
            ) from exc
        return content, next_offset, has_more

    def preview_text_write(
        self,
        relative_path: str | Path,
        new_content: str,
        *,
        max_bytes: int = 200_000,
    ) -> tuple[str | None, str]:
        """Gera diff de uma edição sem alterar o arquivo."""
        _encode_content(new_content, max_bytes)
        path = self._safe_path(relative_path)
        relative = self._check_visible_path(path)
        if path.parent.exists():
            if not path.parent.is_dir():
                raise FileAccessError("A pasta de destino não é um diretório.")
        else:
            # A prévia não cria nada: apenas confirma que o ancestral existente é seguro.
            ancestor = path.parent
            while not ancestor.exists():
                ancestor = ancestor.parent
            if not ancestor.is_dir():
                raise FileAccessError("Um componente do caminho de destino não é uma pasta.")
        if path.exists():
            if not path.is_file():
                raise FileAccessError("O destino não é um arquivo regular.")
            old_content: str | None = self.read_text(relative, max_bytes=max_bytes)
        else:
            old_content = None

        old_lines = (old_content or "").splitlines(keepends=True)
        new_lines = new_content.splitlines(keepends=True)
        diff = "".join(difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"a/{relative.as_posix()}" if old_content is not None else "/dev/null",
            tofile=f"b/{relative.as_posix()}",
        ))
        return old_content, diff

    def _ensure_parent_directories(self, path: Path) -> None:
        """Cria pastas ausentes uma a uma, recusando links e componentes não-diretório."""
        try:
            relative_parent = path.parent.relative_to(self.workspace.root)
        except ValueError as exc:
            raise FileAccessError("Pasta de destino fora do workspace.") from exc

        current = self.workspace.root
        for part in relative_parent.parts:
            current = current / part
            if current.is_symlink():
                raise FileAccessError("Pastas que passam por links simbólicos são bloqueadas.")
            try:
                current.mkdir()
            except FileExistsError:
                if current.is_symlink() or not current.is_dir():
                    raise FileAccessError("Um componente do caminho de destino não é uma pasta.")
            except OSError as exc:
                raise FileAccessError(f"Não foi possível criar a pasta {current}: {exc}") from exc
            if self._safe_path(current) != current:
                raise FileAccessError("O caminho da pasta mudou durante a criação.")

    def write_text(
        self,
        relative_path: str | Path,
        new_content: str,
        *,
        expected_current: str | None,
        max_bytes: int = 200_000,
    ) -> None:
        """Grava texto atomicamente somente se o conteúdo não mudou desde a prévia."""
        encoded = _encode_content(new_content, max_bytes)
        path = self._safe_path(relative_path)
        self._check_visible_path(path)
        current_content: str | None
        if path.exists():
            if not path.is_file():
                raise FileAccessError("O destino não é um arquivo regular.")
            current_content = self.read_text(relative_path, max_bytes=max_bytes)
        else:
            current_content = None
        if current_content != expected_current:
            raise FileAccessError(
                "O arquivo mudou desde a prévia. Gere um novo diff antes de tentar novamente."
            )

        # Pastas intermediárias só são criadas depois da aprovação da edição.
        self._ensure_parent_directories(path)
        if self._safe_path(relative_path) != path:
            raise FileAccessError("O caminho de destino mudou durante a criação das pastas.")

        temporary_path: str | None = None
        try:
            descriptor, temporary_path = tempfile.mkstemp(
                prefix=".lz-ai-", suffix=".tmp", dir=path.parent
            )
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            if self._safe_path(relative_path) != path:
                raise FileAccessError("O caminho de destino mudou durante a edição.")
            os.replace(temporary_path, path)
            temporary_path = None
        except OSError as exc:
            raise FileAccessError(f"Não foi possível gravar {relative_path}: {exc}") from exc
        finally:
            if temporary_path is not None:
                try:
                    os.unlink(temporary_path)
                except FileNotFoundError:
                    pass
