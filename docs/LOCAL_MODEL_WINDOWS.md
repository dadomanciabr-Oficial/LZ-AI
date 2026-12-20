# Modelo local e gratuito no Windows 11

O LZ-AI pode usar o Ollama instalado no próprio Windows. Com um modelo local, a conversa e os arquivos enviados ao modelo ficam no computador, sem chave de API ou cobrança por token. A primeira instalação precisa baixar o aplicativo e os pesos do modelo; isso usa internet e espaço em disco.

## 1. Instalar o Ollama

Baixe o instalador oficial para Windows em https://ollama.com/download/windows e conclua a instalação. O servidor local normalmente fica disponível em `http://localhost:11434`.

Documentação oficial:
- https://docs.ollama.com/windows
- https://docs.ollama.com/quickstart

## 2. Baixar um modelo de programação

Abra o PowerShell e execute:

```powershell
ollama pull qwen2.5-coder:7b
ollama list
```

O modelo 7B aparece no catálogo oficial com aproximadamente 4,7 GB e contexto de 32K. É a primeira opção para testar no computador com 32 GB de RAM. Se ficar lento demais, experimente a versão 3B, menor e mais rápida, mas com menor capacidade:

```powershell
ollama pull qwen2.5-coder:3b
```

Catálogo e detalhes:
- https://ollama.com/library/qwen2.5-coder
- https://ollama.com/library/qwen2.5-coder:7b

## 3. Configurar o LZ-AI

Execute:

```powershell
lz-ai --model-setup
```

Aceite o endereço padrão `http://localhost:11434/v1` e informe `qwen2.5-coder:7b` (ou `qwen2.5-coder:3b` se baixou o modelo menor).

O assistente salva somente o endereço local e o nome do modelo em `%LOCALAPPDATA%\LZ-AI\model.json`. Não salva chave de API. Variáveis de ambiente `LZ_AI_BASE_URL` e `LZ_AI_MODEL` continuam tendo prioridade.

Depois verifique:

```powershell
lz-ai --model-doctor
```

O diagnóstico consulta somente `GET /v1/models` no endereço local. Não envia prompt, arquivo ou áudio. Se o modelo selecionado não estiver instalado, o comando mostra a instrução `ollama pull` correspondente.

## 4. Conversar e usar o agente

```powershell
lz-ai --chat
lz-ai --agent --workspace "C:\caminho\do\projeto"
```

O modo agente exige chamadas de ferramentas compatíveis com o modelo. Se o modelo não conseguir usar ferramentas, teste primeiro o modo conversa e depois o agente. Edições continuam exigindo aprovação explícita; comandos continuam bloqueados sem sandbox validado.

## GPU e desempenho no seu computador

A aceleração depende do driver e do backend detectado pelo Ollama. A documentação atual informa que algumas placas Radeon RX 6000 podem não expor ROCm v7 no Windows; Vulkan é a alternativa recomendada quando disponível. A RX 6600 não deve ser tratada como aceleração garantida: se o backend não reconhecer a placa, o Ollama pode usar CPU. O Ryzen 5 4600G e 32 GB de RAM continuam como fallback, possivelmente com geração mais lenta.

- https://docs.ollama.com/gpu
- https://docs.ollama.com/windows

Comece com 7B. Se a geração estiver lenta ou consumir memória demais, teste 3B. Não baixe modelos de 14B/32B antes de medir o desempenho dos menores.

## Privacidade e modo somente local

O LZ-AI usa `localhost`, sem chave de API. O Ollama executa modelos locais e informa que prompts e respostas de execuções locais não são enviados ao serviço. Para desativar recursos de nuvem do próprio Ollama, consulte a opção `OLLAMA_NO_CLOUD=1` e reinicie o aplicativo Ollama depois de configurá-la:
- https://docs.ollama.com/faq

A configuração do modelo de conversa é separada da voz: Whisper.cpp e Piper continuam processando áudio localmente. Nenhum serviço pago é ativado automaticamente.
