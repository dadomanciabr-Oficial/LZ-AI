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
lz-ai --agent --workspace "C:\\caminho\\do\\projeto"
```

Substitua o modelo pelo identificador disponível na sua conta. Chamadas remotas podem gerar cobrança e estão sujeitas aos limites do provedor.

## Exemplo: Ollama local

1. Instale e inicie o Ollama.
2. Baixe um modelo que ofereça suporte a chamadas de ferramentas na API compatível.
3. Configure:

```powershell
$env:LZ_AI_BASE_URL = "http://localhost:11434/v1"
$env:LZ_AI_MODEL = "NOME_DO_MODELO_INSTALADO"
lz-ai --agent --workspace "C:\\caminho\\do\\projeto"
```

A compatibilidade com chamadas de ferramentas varia conforme a versão do Ollama e o modelo escolhido. Se não funcionar, teste primeiro `lz-ai --chat`.

## Ferramentas disponíveis no modo agente

- `list_project_files`: lista até 100 arquivos, sem incluir itens ocultos por padrão.
- `read_project_file`: lê até 250 linhas por chamada, com limite de 200 KB. Em arquivos maiores, o modelo pode continuar a partir de `next_offset` (até 500 linhas por chamada), sem reler os trechos anteriores.
- `edit_project_file`: prepara uma alteração e mostra um diff; só grava após o usuário digitar `S` no terminal.
- Caminhos são limitados ao workspace informado em `--workspace`.
- Arquivos ocultos e nomes comuns de credenciais/chaves privadas são bloqueados.
- Arquivos novos só podem ser criados dentro de pastas que já existem.
- O agente possui execução inicial de comandos Python e consultas Git com aprovação local. Não possui terminal irrestrito, navegação na rede ou controle de mouse/teclado.

## Privacidade e limites

- O histórico fica apenas na memória durante a sessão.
- O conteúdo de arquivos lidos é enviado ao provedor configurado para que o modelo possa analisá-lo. Com provedor remoto, esses dados saem do computador e ficam sujeitos às políticas e retenção desse provedor.
- Arquivos binários, caminhos fora do workspace e arquivos acima do limite são rejeitados.
- O diff é limitado a 30.000 caracteres por edição; alterações maiores precisam ser divididas.
- Antes de salvar, a LZ AI verifica se o arquivo continua igual ao conteúdo usado na prévia. Se alguém o alterar nesse intervalo, a gravação é cancelada.
- A execução de comandos é limitada à lista Python/Git descrita abaixo e sempre exige confirmação local.


## Execução controlada de comandos

No modo agente, a LZ AI pode solicitar um conjunto inicial e deliberadamente pequeno de comandos de desenvolvimento:

- Python: python -m unittest, python -m pytest e python -m compileall.
- Git: consultas de status, diff, histórico e arquivos rastreados.

Cada comando é apresentado no terminal e só executa após o usuário digitar S. O processo usa argumentos separados, sem shell, trabalha com o workspace como diretório atual, tem timeout máximo de 120 segundos por padrão e a saída exibida é truncada em 20.000 caracteres. Nesta primeira versão, apenas comandos Python de testes/compilação e consultas Git são permitidos. Há limite de 10 comandos por sessão. Variáveis de ambiente com nomes associados a chaves, tokens, senhas e credenciais são removidas do ambiente filho. A captura em memória é limitada a até quatro bytes por caractere configurado, e a saída apresentada também respeita o limite de caracteres.

**Limitação de segurança:** isso não é uma sandbox. Testes e builds executam código do projeto e podem acessar arquivos, processos ou rede conforme as permissões do usuário. Aprove somente comandos e projetos confiáveis. O agente não deve tentar contornar a lista permitida.
