# LZ AI

Assistente pessoal de IA para desenvolvimento de software, automação e análise de arquivos.

> **Objetivo:** criar um agente de desenvolvimento para uso pessoal, capaz de entender projetos, editar código, executar testes, observar aplicações e ajudar a produzir aplicativos para Windows, Linux e macOS.

## Princípios do projeto

- **Projeto próprio:** arquitetura e implementação desenvolvidas para a LZ AI.
- **Modelo intercambiável:** permitir provedores remotos e modelos locais, sem prender o projeto a um único fornecedor.
- **Controle do usuário:** ações destrutivas, administrativas ou externas exigem confirmação.
- **Workspace protegido:** o agente começa trabalhando apenas em pastas explicitamente autorizadas.
- **Verificação antes da entrega:** executar testes e conferir resultados sempre que possível.
- **Transparência:** registrar o que o agente leu, alterou, executou e por quê.
- **Arquivos grandes:** processar conteúdo localmente e em partes quando necessário; limites de APIs externas continuam valendo quando forem usadas.

## Plano de desenvolvimento

1. **Fundação:** estrutura Python, configuração, workspace seguro e testes.
2. **Agente:** conversa com um modelo de IA e ciclo de ferramentas.
3. **Ferramentas de desenvolvimento:** leitura/edição de arquivos, terminal controlado, Git e testes.
4. **Visão:** capturas de tela e análise de interfaces.
5. **Autocorreção:** executar, observar logs/tela, diagnosticar, corrigir e testar novamente.
6. **Interface desktop:** aplicativo gráfico com histórico e acompanhamento das tarefas.
7. **Builds:** empacotamento para Windows e preparação de builds Linux/macOS em ambientes compatíveis.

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

## Estado atual

A fundação inicial está em construção. Ainda não há conexão com modelo de IA, execução autônoma de comandos ou controle de mouse/teclado. Esses recursos serão adicionados em etapas, com permissões explícitas e testes.

## Licenças e referências

A LZ AI será implementada de forma independente. Repositórios de terceiros, incluindo projetos de agentes de programação, podem ser estudados como referência, mas código só será reutilizado após verificar sua licença e compatibilidade. Consulte também as licenças de cada dependência adicionada.
