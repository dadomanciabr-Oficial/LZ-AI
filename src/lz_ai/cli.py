"""Interface de linha de comando da LZ AI."""

from __future__ import annotations

import argparse
from pathlib import Path

from lz_ai import __version__
from lz_ai.model import ModelConfig, ModelError, OpenAICompatibleModel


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
        "--chat",
        action="store_true",
        help="Inicia uma conversa com o modelo configurado.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def run_chat(workspace: Path) -> int:
    try:
        config = ModelConfig.from_env()
        model = OpenAICompatibleModel(config)
    except ModelError as exc:
        print(f"Configuração da IA: {exc}")
        return 2

    messages: list[dict[str, str]] = [
        {
            "role": "system",
            "content": (
                "Você é a LZ AI, assistente pessoal de desenvolvimento de software. "
                "Responda em português brasileiro quando apropriado. "
                "Neste estágio você conversa, mas ainda não possui ferramentas para "
                "ler ou modificar arquivos nem executar comandos. "
                f"A pasta de trabalho selecionada é: {workspace}"
            ),
        }
    ]

    print(f"LZ AI conectada ao modelo {config.model}.")
    print("Digite /sair para encerrar. Esta versão ainda é somente conversacional.")

    while True:
        try:
            prompt = input("\nVocê: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAté mais!")
            return 0

        if prompt.lower() in {"/sair", "/exit", "/quit"}:
            print("Até mais!")
            return 0
        if not prompt:
            continue

        messages.append({"role": "user", "content": prompt})
        try:
            answer = model.reply(messages)
        except ModelError as exc:
            messages.pop()
            print(f"Erro na conexão: {exc}")
            continue

        messages.append({"role": "assistant", "content": answer})
        print(f"\nLZ AI: {answer}")


def main() -> int:
    args = build_parser().parse_args()
    workspace = args.workspace.expanduser().resolve()

    if not workspace.exists() or not workspace.is_dir():
        print(f"Erro: workspace não encontrado ou não é uma pasta: {workspace}")
        return 2

    if args.chat:
        return run_chat(workspace)

    print("LZ AI — fundação inicial")
    print(f"Versão: {__version__}")
    print(f"Workspace selecionado: {workspace}")
    print("Use --chat para conversar com um modelo configurado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
