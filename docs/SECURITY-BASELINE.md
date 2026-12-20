# LZ AI — segurança da fundação

Esta etapa é intencionalmente somente de leitura.

## Limites atuais

- O agente ainda não está conectado a nenhum modelo de IA.
- Não há execução de comandos, controle de mouse/teclado ou alteração de arquivos.
- Ferramentas de arquivos recebem um objeto `Workspace` criado a partir de uma pasta escolhida pelo usuário.
- Caminhos são resolvidos e precisam permanecer dentro do workspace.
- Links simbólicos são ignorados pelas ferramentas de listagem e leitura.
- A leitura de texto tem limite padrão de 1 MB por arquivo.
- A listagem ignora diretórios de dependências e metadados como `.git` e `node_modules`.

## Próximas etapas de segurança

Antes de habilitar escrita ou execução de comandos, implementar:
1. permissões por ferramenta e por workspace;
2. confirmação explícita para operações destrutivas ou administrativas;
3. registro de ações e resultados;
4. limites de tempo, saída e tamanho para processos;
5. testes contra traversal, links simbólicos e condições de corrida.

Nunca armazenar tokens de API, senhas ou chaves privadas no Git. Usar variáveis de ambiente ou arquivos locais ignorados pelo Git.
