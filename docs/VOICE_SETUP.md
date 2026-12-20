# Configurar voz local no Windows 11

O modo de voz inicial usa ferramentas locais e não envia gravações de áudio para a internet.

## O que esta primeira versão já faz

- Escuta pelo microfone e detecta o fim de uma frase por silêncio.
- Transcreve em português com Whisper.cpp.
- Envia o texto transcrito ao modelo configurado no LZ-AI.
- Sintetiza a resposta com Piper e reproduz pelo dispositivo padrão.
- Funciona com `--chat --voice` ou `--agent --voice`.

**Limitação conhecida:** esta primeira entrega é de conversação por turnos, não full-duplex. O LZ-AI escuta, processa e fala; durante a reprodução ainda não interrompe a própria fala para ouvir você. Interrupção/barge-in e resposta falada incremental serão etapas seguintes.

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

Opcionalmente, ajuste a sensibilidade do microfone. O valor padrão é 500:

```powershell
$env:LZ_AI_VOICE_THRESHOLD = "500"
```

Se o microfone não detectar sua voz, experimente valores menores; se captar ruído constante, experimente valores maiores.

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

- A captura é ativada somente quando o modo `--voice` está em execução.
- Áudio temporário é mantido em pasta temporária e removido ao fim da transcrição/síntese.
- O LZ-AI não grava um histórico de áudio.
- Se o módulo `sounddevice` estiver ausente, instale `pip install -e ".[voice]"`.
- Se o dispositivo não abrir, confira Permissões de microfone do Windows e o dispositivo padrão.
- Se Whisper/Piper não forem encontrados, confira as quatro variáveis de ambiente e os arquivos de modelo.
- A qualidade e latência dependem do modelo local, do microfone e do hardware.
