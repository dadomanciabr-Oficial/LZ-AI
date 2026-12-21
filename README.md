# LZ-AI

Assistente pessoal de IA para desenvolvimento de software, automação e análise de arquivos.

> **Objetivo:** criar um agente de desenvolvimento que roda no Windows 11 e ajuda a criar, editar, compilar, empacotar e testar programas destinados ao Windows e ao Linux.

## Escopo do projeto

- **Aplicação hospedeira:** o LZ-AI será instalado e executado somente no Windows 11.
- **Sistemas-alvo dos projetos:** Windows e Linux.
- **Linux:** integração planejada com WSL2 para usar ferramentas Linux nativas, compilar, empacotar e testar projetos.
- **macOS:** fora do escopo atual. Não planejamos uma versão macOS do LZ-AI nem builds macOS nesta fase.

O LZ-AI não precisa ser executado no Linux para criar programas Linux. Ele continuará aberto no Windows enquanto usa, quando necessário, uma distribuição Linux via WSL2 como ambiente auxiliar de desenvolvimento.

## Princípios do projeto

- **Projeto próprio:** arquitetura e implementação desenvolvidas para a LZ-AI.
- **Modelo intercambiável:** permitir provedores remotos e modelos locais, sem prender o projeto a um único fornecedor.
- **Controle do usuário:** ações de escrita exigem aprovação explícita; ações destrutivas, administrativas ou externas terão controles adicionais.
- **Workspace autorizado:** o agente trabalha em pastas explicitamente escolhidas.
- **Verificação antes da entrega:** executar testes e conferir resultados sempre que possível.
- **Transparência:** mostrar diffs antes de salvar e informar o que foi lido ou alterado.
- **Arquivos grandes:** processar conteúdo localmente e em partes quando necessário; limites de APIs externas continuam valendo quando forem usadas.

## Começar no Windows 11

Requisitos: Windows 11 e Python 3.11 ou superior.

```powershell
py -3.11 -m venv .venv
& .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e .
lz-ai --help
```

## Primeira Beta gráfica para Windows

A primeira interface desktop usa Tkinter (incluído na distribuição padrão do Python para Windows), com tela de abertura, conversa central, seleção de workspace, aprovações em janela e painel lateral de arquivos. Execute `lz-ai --gui` ou use o atalho LZ-AI criado no menu Iniciar pelo instalador. O painel permite listar, abrir e salvar cópias de arquivos individuais, além de exportar o projeto em ZIP. A conversa também oferece um botão para solicitar o cancelamento da tarefa ativa. A Beta inicial ainda exige Ollama/modelo previamente instalados e configurados; voz na interface e instalação automática do Ollama ficam para atualizações posteriores. As ferramentas atuais do agente ainda não geram arquivos binários de imagem/vídeo.

## Modos de uso

Configure `LZ_AI_BASE_URL`, `LZ_AI_MODEL` e, para provedores remotos, `LZ_AI_API_KEY`. Veja [docs/MODELS.md](docs/MODELS.md).

- `lz-ai --doctor`: verifica o host Windows e lista distribuições WSL/versões sem instalar ou alterar componentes.
- `lz-ai --chat`: conversa sem acessar arquivos.
- `lz-ai --agent --workspace "C:\caminho\do\projeto"`: agente que lista, lê e propõe edições com confirmação. Também pode verificar a sintaxe de arquivos Python sem executá-los. A execução de comandos permanece bloqueada enquanto o backend de sandbox não estiver disponível.

O modo agente exige um modelo/provedor com suporte a chamadas de ferramentas. Chamadas remotas podem gerar cobrança; o conteúdo dos arquivos lidos é enviado ao provedor configurado. Não salve chaves de API no repositório.

## Modelo local gratuito

Para conversar sem chave de API ou cobrança por token, instale o Ollama e siga [o guia de modelo local para Windows](docs/LOCAL_MODEL_WINDOWS.md). Use `lz-ai --model-setup` para registrar o endereço local e o modelo, e `lz-ai --model-doctor` para verificar o servidor e os modelos instalados.

## Voz local no Windows

O modo de voz opcional usa Whisper.cpp e Piper localmente, sem assinatura ou envio do áudio. Consulte [o guia de instalação da voz no Windows](docs/VOICE_WINDOWS_SETUP.md), execute `lz-ai --voice-setup` para registrar os caminhos dos modelos e binários e depois `lz-ai --voice-doctor` para verificar a configuração. O assistente não baixa nem executa binários automaticamente.

No modo agente com voz, o planejamento e as chamadas de ferramentas continuam sem transmissão de áudio/resposta parcial. Depois que o agente termina as ferramentas, uma chamada separada, sem ferramentas habilitadas, transmite somente a resposta destinada ao usuário em frases. Isso evita falar argumentos ou texto interno do planejamento, mas pode exigir uma geração adicional e aumentar latência/consumo de tokens em provedores remotos. Com um modelo local no Ollama, não há cobrança por token. Interromper a fala solicita cancelamento cooperativo da geração e descarta os segmentos de áudio ainda enfileirados; o encerramento da chamada de rede depende do próximo fragmento recebido pelo provedor.

## Estado atual

O LZ-AI já possui conversa, leitura e edição de projetos com aprovação, além de validação estática da sintaxe Python. Essa verificação analisa os arquivos sem executar o código e ajuda a encontrar erros de sintaxe antes da entrega.

**Importante:** a execução de comandos pelo agente permanece bloqueada porque o backend de sandbox ainda não está integrado. O protótipo nativo AppContainer é apenas uma prova técnica em CI, não uma sandbox de produção. Não usamos subprocesso comum como alternativa.

O diagnóstico do WSL está disponível em `lz-ai --doctor`, mas a integração WSL2 para builds Linux e o empacotamento de aplicativos Windows/Linux ainda estão no planejamento. O LZ-AI também ainda não controla mouse/teclado, navega na rede ou processa anexos multimídia.

## Licenças e referências

A LZ-AI será implementada de forma independente. Repositórios de terceiros, incluindo projetos de agentes de programação, podem ser estudados como referência, mas código só será reutilizado após verificar sua licença e compatibilidade. Consulte também as licenças de cada dependência adicionada.
