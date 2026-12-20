# LZ AI

Assistente pessoal de IA para desenvolvimento de software, automação e análise de arquivos.

> **Objetivo:** criar um agente de desenvolvimento para uso pessoal, capaz de entender projetos, editar código, executar testes, observar aplicações e ajudar a produzir aplicativos para Windows, Linux e macOS.

## Princípios do projeto

- **Projeto próprio:** arquitetura e implementação desenvolvidas para a LZ AI.
- **Modelo intercambiável:** permitir provedores remotos e modelos locais, sem prender o projeto a um único fornecedor.
- **Controle do usuário:** ações de escrita exigem aprovação explícita; ações destrutivas, administrativas ou externas terão controles adicionais.
- **Workspace protegido:** o agente trabalha apenas em pastas explicitamente autorizadas.
- **Verificação antes da entrega:** executar testes e conferir resultados sempre que possível.
- **Transparência:** mostrar diffs antes de salvar e informar o que foi lido ou alterado.
- **Arquivos grandes:** processar conteúdo localmente e em partes quando necessário; limites de APIs externas continuam valendo quando forem usadas.

## Começar

Requisitos: Python 3.11 ou superior.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e .
lz-ai --help
```

No Linux/macOS, crie e ative o ambiente virtual com `python3 -m venv .venv` e o comando de ativação apropriado ao shell.

## Modos de uso

Configure `LZ_AI_BASE_URL`, `LZ_AI_MODEL` e, para provedores remotos, `LZ_AI_API_KEY`. Veja [docs/MODELS.md](docs/MODELS.md).

- `lz-ai --chat`: conversa sem acessar arquivos.
- `lz-ai --agent --workspace "C:\\caminho\\do\\projeto"`: agente que lista, lê, propõe edições e solicita comandos predefinidos. Edições e comandos exigem confirmação no terminal.

O modo agente exige um modelo/provedor com suporte a chamadas de ferramentas. Chamadas remotas podem gerar cobrança; o conteúdo dos arquivos lidos é enviado ao provedor configurado. Não salve chaves de API no repositório.

## Estado atual

A LZ AI já possui conversa, leitura e edição de projetos com aprovação, além de uma primeira execução controlada de testes, builds e consultas Git. Os comandos disponíveis são limitados, executados sem shell e exigem confirmação no terminal. A execução de código do próprio projeto ainda pode acessar recursos do sistema; o workspace define o diretório de trabalho, não uma sandbox. A LZ AI ainda não controla mouse/teclado, navega na rede ou processa anexos multimídia.

## Licenças e referências

A LZ AI será implementada de forma independente. Repositórios de terceiros, incluindo projetos de agentes de programação, podem ser estudados como referência, mas código só será reutilizado após verificar sua licença e compatibilidade. Consulte também as licenças de cada dependência adicionada.
