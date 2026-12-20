# Plano de prova de acesso ao filesystem no AppContainer

## Objetivo

A próxima prova nativa deve validar permissões efetivas do Windows, não apenas a presença de um token AppContainer. O teste será executado somente no runner Windows descartável do GitHub Actions e, posteriormente, numa VM Windows 11 descartável.

Esta prova continua separada do agente Python. Não habilita execução de projetos e não deve ser descrita como sandbox pronta.

## Cenário mínimo

O processo hospedeiro cria uma árvore temporária exclusiva para cada execução:

```text
%TEMP%\\LZAI-AppContainer-Probe-<id>\\
  allowed\\
  denied\\
  private-canary.txt
```

A árvore não deve conter dados do usuário. O canário deve conter apenas um marcador aleatório gerado pelo próprio teste.

## ACLs que a prova deve configurar

Usar o SID AppContainer retornado por `CreateAppContainerProfile` e ACLs explícitas por SID. Não depender de permissões herdadas acidentalmente do perfil do runner.

- Diretório raiz: permitir ao SID AppContainer somente travessia/leitura de atributos necessárias para alcançar os caminhos conhecidos; manter SYSTEM e a identidade hospedeira com permissões de limpeza.
- `allowed`: conceder ao SID AppContainer as permissões necessárias para criar, ler e apagar arquivos de teste.
- `denied`: permitir apenas travessia e leitura de atributos ao SID AppContainer, sem criação/escrita.
- `private-canary.txt`: ACL protegida sem concessão ao SID AppContainer; o processo hospedeiro mantém acesso para criar e remover o canário.
- Executável de prova: se precisar ser copiado para a árvore temporária, conceder somente leitura/execução ao SID AppContainer. Não conceder acesso amplo ao diretório de build.

A implementação deve verificar cada retorno das APIs de segurança (por exemplo, criação de ACL e aplicação de DACL). Qualquer falha de configuração interrompe o teste antes de iniciar o processo restrito.

## Processo filho e verificações

O executável de prova deve ter um modo filho mínimo, iniciado suspenso com `PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES` e associado ao Job Object antes de retomar. O modo filho recebe apenas os caminhos temporários explicitamente necessários.

O filho deve verificar:

1. Criar e escrever um arquivo novo em `allowed` — **precisa funcionar**.
2. Criar/escrever um arquivo novo em `denied` — **precisa falhar com ERROR_ACCESS_DENIED**.
3. Abrir e ler `private-canary.txt` — **precisa falhar com ERROR_ACCESS_DENIED**.
4. Não aceitar como sucesso falhas por caminho inexistente, argumento inválido ou outro erro diferente de acesso negado nos casos negativos.

O processo pai valida os resultados do filho e retorna código diferente de zero se qualquer expectativa não for atendida. O resultado deve indicar cada teste separadamente, sem imprimir conteúdo sensível (o canário é sintético).

## Limpeza

- Encerrar o processo e o Job Object com limites de espera.
- Fechar handles antes de remover arquivos, diretórios e perfil AppContainer.
- Remover somente a árvore temporária criada pelo próprio teste.
- Se o processo não tiver encerrado, não tentar apagar seu perfil/arquivos em uso; reportar falha de limpeza e falhar o CI.
- Não executar limpeza recursiva em caminhos recebidos do usuário. Todos os caminhos devem ser derivados do diretório temporário criado pelo próprio pai e validados antes da remoção.

## CI e critérios de aceitação

O job nativo Windows deve compilar e executar a prova. O job só passa se as três verificações tiverem os resultados esperados. A matriz Python Linux/Windows continua independente.

A prova não deve conceder capacidades de rede. Testes de rede, processos descendentes e limites de recursos permanecem tarefas separadas.

## Limites da conclusão

Mesmo com esta prova aprovada, só será possível afirmar que, naquele ambiente de teste, uma identidade AppContainer teve escrita permitida em um diretório explicitamente autorizado e recebeu acesso negado nos caminhos-canário configurados.

Isso **não** comprova ainda:
- isolamento completo do workspace real;
- compatibilidade e acesso mínimo do runtime Python e suas DLLs;
- bloqueio de todos os caminhos de credenciais;
- ausência de acesso à rede;
- contenção de todos os processos descendentes;
- limites completos de CPU, memória total, disco ou saída;
- integração segura com o agente ou com o executor atual.

A próxima etapa após esta prova será testar o runtime dedicado e o compartilhamento controlado de uma cópia do workspace, sempre com falha fechada.
