# Configuração de modelos

A primeira integração usa o formato **OpenAI Chat Completions**, sem dependências Python adicionais. O provedor pode ser remoto ou local, desde que implemente `POST /v1/chat/completions`.

## Variáveis de ambiente

- `LZ_AI_BASE_URL`: endereço base da API. Padrão: `https://api.openai.com/v1`.
- `LZ_AI_MODEL`: identificador exato do modelo no provedor.
- `LZ_AI_API_KEY`: chave da API. Obrigatória para endpoints remotos; opcional para `localhost`.

Nunca coloque chaves em arquivos versionados, prints ou mensagens. Configure-as apenas no ambiente do seu usuário ou em um arquivo local ignorado pelo Git.

## Exemplo: PowerShell com provedor remoto

```powershell
$env:LZ_AI_BASE_URL = "https://api.openai.com/v1"
$env:LZ_AI_MODEL = "SEU_MODELO"
$env:LZ_AI_API_KEY = "SUA_CHAVE"
lz-ai --chat
```

Substitua o modelo pelo identificador disponível na sua conta. Chamadas remotas podem gerar cobrança e estão sujeitas aos limites do provedor.

## Exemplo: Ollama local

1. Instale e inicie o Ollama.
2. Baixe um modelo compatível com chat.
3. Configure:

```powershell
$env:LZ_AI_BASE_URL = "http://localhost:11434/v1"
$env:LZ_AI_MODEL = "NOME_DO_MODELO_INSTALADO"
lz-ai --chat
```

O suporte depende da compatibilidade do modelo e da API OpenAI do Ollama.

## Limitações desta etapa

- É uma conversa de texto, sem ferramentas, visão, anexos ou controle do computador.
- O histórico fica apenas na memória durante a sessão.
- Não há streaming ainda.
- O conteúdo enviado a um provedor remoto sai do computador e fica sujeito às políticas e retenção desse provedor.
- Para arquivos e tarefas de desenvolvimento, serão adicionadas permissões e confirmações em etapas posteriores.
