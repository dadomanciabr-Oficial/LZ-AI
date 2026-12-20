# Configurar voz local no Windows 11

O modo de voz inicial usa ferramentas locais e não envia gravações de áudio para a internet.

## O que esta primeira versão já faz

- Escuta pelo microfone e detecta o fim de uma frase por silêncio.
- Transcreve em português com Whisper.cpp.
- Envia o texto transcrito ao modelo configurado no LZ-AI.
- No modo conversa, recebe a resposta do modelo em streaming e começa a falar por frases completas com Piper, sem esperar o texto inteiro.
- Funciona com `--chat --voice` ou `--agent --voice`.

**Interrupção por voz:** durante a reprodução, o LZ-AI mantém o microfone aberto em modo duplex. Ao detectar sua voz, interrompe a reprodução, transcreve o que você disse e trata a transcrição como uma nova mensagem. Use fones de ouvido para reduzir o risco de o microfone captar a própria voz do assistente. A detecção usa limiar de volume ajustável; não há cancelamento acústico de eco avançado nesta versão. No modo conversa, cada frase completa é sintetizada assim que chega do modelo. No modo agente, as mensagens de voz e texto entram na mesma fila serial enquanto uma tarefa está em andamento; a resposta é falada depois que a tarefa termina.

## Diagnosticar antes de iniciar

Execute `lz-ai --voice-doctor` para verificar os caminhos de Whisper.cpp e Piper, os modelos locais e a instalação de `sounddevice`, além de listar os dispositivos de entrada e saída disponíveis. O diagnóstico não grava, reproduz nem envia áudio. Corrija os itens marcados como `[FALTA]` antes de iniciar a conversa.

## 1. Instalar a dependência de áudio

Dentro do ambiente virtual do LZ-AI:

```powershell
pip install -e ".[voice]"
```

Isso instala somente a ponte de áudio para o dispositivo. O pacote não baixa modelos grandes automaticamente.

## 2. Preparar Whisper.cpp

Baixe uma compilação para Windows e um modelo GGML compatível a partir do repositório oficial:

https://github.com/ggml-org/whisper.cpp

Localize o executável `whisper-cli.exe` (algumas distribuições podem usar outro nome) e o arquivo do modelo, por exemplo um modelo multilíngue quantizado. O modelo precisa reconhecer português; modelos somente em inglês não servem.

## 3. Preparar Piper

Baixe uma versão do Piper e uma voz pt-BR a partir dos projetos oficiais:

- https://github.com/OHF-Voice/piper1-gpl
- https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/VOICES.md
- https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md

A voz precisa incluir o arquivo de modelo ONNX e o arquivo JSON correspondente. Confira a licença específica da voz escolhida antes de redistribuí-la ou usá-la em um produto distribuído.

## 4. Configurar caminhos no PowerShell

Substitua os exemplos abaixo pelos caminhos reais no seu computador. Eles valem para a janela atual do PowerShell:

```powershell
$env:LZ_AI_WHISPER_CPP = "C:\Ferramentas\whisper.cpp\whisper-cli.exe"
$env:LZ_AI_WHISPER_MODEL = "C:\Modelos\ggml-small.bin"
$env:LZ_AI_PIPER = "C:\Ferramentas\piper\piper.exe"
$env:LZ_AI_PIPER_MODEL = "C:\Modelos\voz-pt_BR.onnx"
```

Opcionalmente, ajuste a sensibilidade do microfone. O valor padrão é 500 para a escuta normal e 1200 para detectar interrupções durante a fala:

```powershell
$env:LZ_AI_VOICE_THRESHOLD = "500"
$env:LZ_AI_BARGE_IN_THRESHOLD = "1200"
```

Se o microfone não detectar sua voz, experimente valores menores; se captar ruído constante ou a voz do próprio assistente, experimente valores maiores. Fones de ouvido ajudam a evitar eco acústico.

## 5. Configurar o modelo de linguagem

A voz não substitui o cérebro do LZ-AI. Configure um modelo local compatível com a API OpenAI, por exemplo Ollama, para não depender de uma API paga:

```powershell
$env:LZ_AI_BASE_URL = "http://localhost:11434/v1"
$env:LZ_AI_MODEL = "NOME_EXATO_DO_MODELO_INSTALADO"
```

O modelo precisa estar instalado e disponível no Ollama. A inferência local não exige chave de API, mas consome RAM/CPU/GPU e espaço em disco.

Se você configurar um provedor remoto, **o áudio continua sendo processado localmente, mas o texto transcrito será enviado ao provedor**. Leia a documentação do provedor e considere custos antes de usá-lo.

## 6. Iniciar

```powershell
lz-ai --chat --voice
```

Para usar o agente no workspace atual:

```powershell
lz-ai --agent --voice --workspace "C:\Projetos\MeuProjeto"
```

Diga "sair" para encerrar a sessão ou use Ctrl+C. No modo agente, as mesmas confirmações de edição permanecem obrigatórias. O modo de voz não autoriza automaticamente alterações ou execução de comandos.

## Privacidade e solução de problemas

- A captura é ativada somente quando o modo `--voice` está em execução. No modo agente, o coordenador alterna pequenas janelas de escuta com a reprodução duplex; durante a fala do assistente, o microfone monitora interrupções.
- Áudio temporário é mantido em pasta temporária e removido ao fim da transcrição/síntese.
- O LZ-AI não grava um histórico de áudio.
- Se o módulo `sounddevice` estiver ausente, instale `pip install -e ".[voice]"`.
- Se o dispositivo não abrir, confira Permissões de microfone do Windows e o dispositivo padrão.
- Se Whisper/Piper não forem encontrados, confira as quatro variáveis de ambiente e os arquivos de modelo.
- A qualidade e latência dependem do modelo local, do microfone e do hardware.
