"""Interface de linha de comando inicial da LZ AI."""

from __future__ import annotations

import argparse
from pathlib import Path

from lz_ai import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lz-ai",
        description="Assistente pessoal de IA para desenvolvimento de software.",
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        default=Path.cwd(),
        help="Pasta de projeto que será usada como workspace (padrão: pasta atual).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    workspace = args.workspace.expanduser().resolve()

    if not workspace.exists() or not workspace.is_dir():
        print(f"Erro: workspace não encontrado ou não é uma pasta: {workspace}")
        return 2

    print("LZ AI — fundação inicial")
    print(f"Versão: {__version__}")
    print(f"Workspace selecionado: {workspace}")
    print("Ainda não há conexão com modelo de IA nem execução de ferramentas.")
    print("Próxima etapa: implementar permissões e ferramentas seguras de leitura.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
