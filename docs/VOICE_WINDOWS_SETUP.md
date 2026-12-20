# Configurar voz local no Windows 11

Este guia prepara o Whisper.cpp (transcrição) e o Piper (voz sintetizada) sem serviços pagos. A captura, transcrição e síntese de áudio são locais. O LLM continua sendo uma configuração separada: se você escolher um provedor remoto para conversar, o texto da conversa pode sair do computador, mas o áudio bruto não é enviado por este módulo.

## 1. Instalar o suporte de áudio

Abra o PowerShell na pasta do LZ-AI, ative o ambiente virtual e instale o extra:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[voice]"
```

Se o ambiente virtual já existe, não precisa recriá-lo: ative-o e execute apenas o último comando.

## 2. Preparar o Whisper.cpp

1. Abra o repositório oficial: https://github.com/ggml-org/whisper.cpp
2. Baixe uma versão Windows x64 nas releases oficiais: https://github.com/ggml-org/whisper.cpp/releases
3. Extraia o pacote em uma pasta permanente, por exemplo `%LOCALAPPDATA%\LZ-AI\whisper\`.
4. Baixe um modelo multilíngue compatível com português. O catálogo e as instruções oficiais ficam em https://github.com/ggml-org/whisper.cpp/tree/master/models
5. Para começar, use um modelo base multilíngue; se a transcrição ficar fraca, teste o small. Modelos maiores ocupam mais espaço e podem demorar mais na CPU.

O executável pode se chamar `whisper-cli.exe` nas versões atuais. Use o nome real que veio no pacote.

## 3. Preparar o Piper e a voz pt-BR

Com o mesmo ambiente virtual ativo:

```powershell
python -m pip install piper-tts
```

Consulte o projeto oficial e a documentação de vozes/licenças:
- https://github.com/OHF-Voice/piper1-gpl
- https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/VOICES.md
- https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md

Cadu pt-BR medium é a candidata inicial documentada. Baixe o arquivo `.onnx` e seu `.onnx.json` correspondente do catálogo de vozes, mantendo ambos na mesma pasta. Confira sempre a licença e os avisos junto aos arquivos antes de redistribuir qualquer modelo:
- https://huggingface.co/rhasspy/piper-voices
- https://piperhub.org/model/cadu-brazilian-portuguese-medium-piper-voices/

## 4. Registrar os caminhos

Execute:

```powershell
lz-ai --voice-setup
```

Informe os caminhos de:
- `whisper-cli.exe`;
- modelo Whisper `.bin`;
- `piper.exe` do ambiente virtual (normalmente dentro de `.venv\Scripts\`);
- modelo Piper `.onnx`.

O comando salva somente esses quatro caminhos em `%LOCALAPPDATA%\LZ-AI\voice.json`. Ele não baixa nem executa os arquivos informados. Pressione Enter para manter um caminho já configurado.

As variáveis de ambiente `LZ_AI_WHISPER_CPP`, `LZ_AI_WHISPER_MODEL`, `LZ_AI_PIPER` e `LZ_AI_PIPER_MODEL`, quando definidas, têm prioridade sobre o arquivo de configuração.

## 5. Verificar e conversar

```powershell
lz-ai --voice-doctor
lz-ai --chat --voice
```

Para usar ferramentas do workspace com voz:

```powershell
lz-ai --agent --voice --workspace "C:\caminho\do\projeto"
```

O diagnóstico consulta os dispositivos, mas não grava nem reproduz áudio. O teste real de microfone e alto-falante acontece somente quando você inicia um modo de voz. Use fones para reduzir o retorno do áudio do assistente ao microfone.

## Privacidade, segurança e solução de problemas

- Não existe download automático nem execução automática de binários pelo assistente.
- O arquivo de configuração contém caminhos locais, não chaves de API nem gravações.
- O áudio é processado localmente por Whisper.cpp e Piper.
- O modelo de conversa pode ser local (por exemplo, Ollama) ou remoto, conforme configuração independente.
- Se o Windows bloquear o microfone, confira as permissões de privacidade do microfone e o dispositivo padrão em Configurações do Windows.
- Se `piper.exe` não estiver no PATH, informe o caminho completo em `.venv\Scripts\piper.exe`.
- Se a voz não carregar, confirme se o `.onnx.json` está ao lado do `.onnx`.
- Se a transcrição estiver lenta, teste o modelo base antes de tentar modelos maiores.
