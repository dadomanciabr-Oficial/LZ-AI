# Configuração de modelos

A LZ AI usa APIs compatíveis com **OpenAI Chat Completions**. Para o modo agente, o provedor/modelo também precisa oferecer suporte a chamadas de ferramentas (function calling).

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
lz-ai --agent
```

Substitua o modelo pelo identificador disponível na sua conta. Chamadas remotas podem gerar cobrança e estão sujeitas aos limites do provedor.

## Exemplo: Ollama local

1. Instale e inicie o Ollama.
2. Baixe um modelo que ofereça suporte a chamadas de ferramentas na API compatível.
3. Configure:

```powershell
$env:LZ_AI_BASE_URL = "http://localhost:11434/v1"
$env:LZ_AI_MODEL = "NOME_DO_MODELO_INSTALADO"
lz-ai --agent
```

A compatibilidade com chamadas de ferramentas varia conforme a versão do Ollama e o modelo escolhido. Se não funcionar, teste primeiro `lz-ai --chat`.

## Ferramentas disponíveis no modo agente

- `list_project_files`: lista até 100 arquivos, sem incluir itens ocultos por padrão.
- `read_project_file`: lê arquivos de texto UTF-8 com limite de 200 KB por chamada.
- Caminhos são limitados ao workspace informado em `--workspace`.
- Arquivos ocultos e nomes comuns de credenciais/chaves privadas são bloqueados.
- O agente não possui ferramenta de escrita, terminal, rede ou controle de mouse/teclado.

## Privacidade e limites

- O histórico fica apenas na memória durante a sessão.
- O conteúdo de arquivos lidos é enviado ao provedor configurado para que o modelo possa analisá-lo. Com provedor remoto, esses dados saem do computador e ficam sujeitos às políticas e retenção desse provedor.
- Arquivos binários, caminhos fora do workspace e arquivos acima do limite são rejeitados.
- O modo agente é somente leitura. Edição e execução de comandos serão implementadas separadamente, com confirmação explícita.
