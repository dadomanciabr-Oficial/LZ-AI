# Execução protegida no Windows e criação de programas para Windows/Linux

## Objetivo correto do produto

O LZ-AI será instalado e executado **somente no Windows 11 do usuário**. Não haverá versões Linux ou macOS do próprio LZ-AI no escopo atual.

O agente deverá, porém, ajudar a criar, compilar, empacotar e testar programas destinados a:
- **Windows 10/11**;
- **Linux**, usando toolchains e um ambiente Linux apropriado, preferencialmente WSL2 quando necessário.

**macOS está fora do escopo atual.** Não implementar backend de sandbox, instalador ou pipeline de build para macOS nesta fase.

É importante separar duas capacidades:
1. **Plataforma hospedeira:** onde o LZ-AI roda — Windows 11.
2. **Plataforma-alvo:** para qual sistema operacional o LZ-AI está desenvolvendo o programa — Windows ou Linux.

## Estado e regra de segurança

Este documento descreve o desenho pretendido; **não significa que a sandbox já está implementada**. O executor atual é execução controlada, não execução segura de código não confiável.

Regra obrigatória: se o backend de isolamento do Windows não estiver disponível, falhar ao iniciar ou não conseguir aplicar todas as restrições exigidas, a execução protegida deve ser recusada. Nunca fazer fallback silencioso para subprocess comum.

A aprovação do usuário confirma a intenção de executar uma tarefa; **não transforma o código em confiável e não substitui isolamento técnico**.

## Modelo de ameaça

O código executado pode ser malicioso ou comprometido. Deve-se presumir que ele tentará:
- ler, modificar ou apagar arquivos fora do projeto;
- acessar credenciais, variáveis de ambiente, diretórios pessoais e configurações;
- abrir conexões de rede ou escutar portas;
- iniciar processos filhos e mantê-los vivos após timeout/cancelamento;
- consumir CPU, memória, disco e gerar saída ilimitada;
- explorar configurações herdadas, executáveis e ferramentas externas.

## Política padrão do executor Windows

- Workspace explicitamente escolhido: leitura e escrita apenas nesse diretório.
- Diretório temporário exclusivo por execução, descartado ao terminar.
- Rede desabilitada por padrão.
- Sem acesso ao perfil do usuário, documentos, downloads, chaves SSH, tokens, navegadores ou outros projetos.
- Sem herdar variáveis de ambiente que contenham credenciais ou caminhos de inicialização/injeção.
- Sem privilégios administrativos; sem dispositivos, sockets ou IPC do host salvo necessidade justificada.
- Limites de tempo, memória, CPU, processos e saída.
- Encerrar a árvore inteira de processos no timeout/cancelamento.
- Não conceder ao processo executado acesso à chave/API key do provedor de IA.
- Aprovação e diff continuam obrigatórios para alterações que serão aplicadas ao projeto.

Permissões adicionais pontuais (por exemplo, rede para instalar dependências) devem ser explícitas, temporárias, visíveis e nunca ativadas por padrão.

## Interface Python inicial (implementada; backend ainda indisponível)

O módulo `lz_ai.sandbox` define `SandboxPolicy`, `SandboxBackend`, `SandboxResult` e `SandboxRunner`. A política exige workspace existente, rede desabilitada por padrão e limites explícitos de tempo, memória, processos e saída. O backend padrão (`UnavailableSandboxBackend`) informa indisponibilidade; o runner recusa a execução antes de iniciar qualquer processo. Não existe fallback para `subprocess` comum. Falhas inesperadas durante a chamada do backend são convertidas em erro controlado de indisponibilidade; também não ativam fallback. O backend concreto ainda será responsável por encerrar e limpar qualquer processo que tenha iniciado antes de falhar.

O modo agente já aponta sua ferramenta de comandos para essa interface. Até que um backend nativo real seja integrado e aprovado nos testes adversariais, pedidos de execução são recusados. O `CommandRunner` legado permanece código separado e não é conectado ao agente padrão. Testes com backend falso verificam o contrato, não comprovam isolamento do sistema operacional.

## Arquitetura proposta

Separar o agente do mecanismo de execução por uma interface pequena:
- SandboxPolicy: caminhos permitidos, rede, limites e permissões.
- SandboxBackend: verifica pré-requisitos e inicia um processo isolado no Windows.
- SandboxResult: código de saída, timeout/cancelamento, saída limitada e diagnóstico.

O CommandRunner atual deve continuar como modo legado claramente rotulado como **não isolado** durante a transição. O modo protegido só usa um backend real. Não misturar os dois comportamentos sob o mesmo rótulo.

## Windows 11 — plataforma hospedeira e sandbox

### Candidato técnico

Investigar AppContainer/Low Privilege AppContainer para isolamento de arquivos, registro, rede, credenciais e processos. A documentação Microsoft descreve AppContainer como ambiente de execução restrito e documenta o lançamento de processos com capacidades e recursos explicitamente concedidos:
- [AppContainer isolation](https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation)
- [Launch an AppContainer](https://learn.microsoft.com/en-us/windows/win32/secauthz/implementing-an-appcontainer)
- [Windows 11 application isolation](https://learn.microsoft.com/en-us/windows/security/book/application-security-application-isolation)

Usar Job Objects para controlar a árvore de processos e impor limites/encerramento em grupo. Job Objects **não substituem** AppContainer: sozinhos não restringem acesso a arquivos ou rede.
- [Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)

### Prova inicial de allowlist do workspace (ainda não é backend de produção)

O protótipo nativo agora cria um diretório temporário exclusivo, adiciona uma ACE ao DACL desse diretório para o SID do AppContainer (com herança para arquivos e subpastas) e valida no processo restrito que consegue criar, escrever, ler e excluir um arquivo ali. Em paralelo, tenta ler, abrir para escrita e excluir três arquivos-canário irmãos, fora do workspace, exigindo `ERROR_ACCESS_DENIED` em cada tentativa.

Essa prova é deliberadamente estreita: o workspace é criado pelo próprio teste e a permissão é concedida diretamente por ACL. Ela ainda não demonstra que o LZ-AI consegue compartilhar com segurança qualquer pasta escolhida pelo usuário, nem que o runtime Python e suas dependências podem ser carregados sem ampliar o acesso. Também não cobre rede, credenciais, controle completo de processos descendentes ou limites completos. Um teste separado confirma somente que `ActiveProcessLimit = 1` bloqueia uma tentativa controlada de criar processo adicional. Não habilitar execução de código do agente com base somente nesta prova.

### Pontos que precisam ser provados

- Criar/obter uma identidade AppContainer exclusiva para a execução.
- Iniciar o interpretador e seus processos filhos dentro do AppContainer, sem herdar handles perigosos.
- Conceder acesso somente de leitura aos binários/runtime e bibliotecas estritamente necessários.
- Conceder leitura/escrita ao workspace escolhido e ao diretório temporário da execução, sem abrir o perfil do usuário.
- Confirmar bloqueio de rede de saída e entrada por padrão.
- Associar o processo a um Job Object com limites e encerramento de todos os processos descendentes. A prova atual de CI deve incluir ao menos uma árvore simples pai/filho e verificar ambos os términos; cenários mais complexos ainda exigem testes adversariais. A CI também deve provar que `ActiveProcessLimit = 1` bloqueia a criação de um processo adicional com `ERROR_NOT_ENOUGH_QUOTA`.
- Se o runtime Python instalado não puder ser usado com segurança dentro do contêiner, preparar um runtime dedicado e mínimo; não ampliar permissões para fazer o teste passar.

A implementação pode exigir um pequeno helper nativo (C/C++ ou Rust) para as APIs de criação de processo e atributos de segurança. Não simular AppContainer com apenas diretório temporário, usuário comum, diretório de trabalho ou Job Object.

### Critérios de teste Windows

Executar testes adversariais em VM descartável:
1. tentar ler um arquivo-canário fora do workspace;
2. tentar escrever/apagar um arquivo-canário fora do workspace;
3. tentar ler variáveis/arquivos de credenciais;
4. tentar abrir conexão local e conexão externa;
5. iniciar processo filho que sobreviva ao pai;
6. exceder tempo, memória, CPU e volume de saída;
7. verificar que o encerramento/cancelamento termina todos os descendentes;
8. verificar que a falha em qualquer pré-requisito bloqueia a execução.

Os testes devem comprovar o bloqueio pelo sistema operacional, não apenas verificar argumentos construídos pelo LZ-AI.

## Criação de programas para Linux a partir do Windows 11

O LZ-AI não precisa rodar no Linux para produzir programas Linux. Para isso, oferecer integração opcional com **WSL2** e uma distribuição Linux instalada pelo usuário.

Diretrizes:
- Detectar se WSL2 e uma distribuição adequada estão instalados; explicar como instalar/configurar se não estiverem.
- Executar toolchains Linux dentro da distribuição (por exemplo, compiladores, Python Linux, CMake e ferramentas de empacotamento), em vez de presumir que um executável Windows gera corretamente qualquer binário Linux.
- Para builds Linux, preferir manter uma cópia de trabalho do projeto no sistema de arquivos Linux da distribuição (por exemplo, no diretório home Linux), evitando depender de caminhos `/mnt/c` para o build.
- Não expor automaticamente todo o disco Windows ao ambiente de build. Configurar e testar cuidadosamente o acesso a arquivos, automount e interoperabilidade WSL; compartilhar apenas o workspace explicitamente selecionado.
- Tratar a integração WSL2 como um ambiente de build separado, não como prova de que o sandbox Windows protege processos Linux. Não afirmar isolamento seguro até haver uma implementação e testes específicos para esse fluxo.
- Capturar logs e artefatos de build com limites, mostrar os comandos e solicitar aprovação antes de operações que alterem o ambiente ou instalem dependências.
- Testar os artefatos em distribuição/versões-alvo apropriadas sempre que possível; não prometer compatibilidade universal com todas as distribuições.

O LZ-AI deve continuar funcionando e apresentando sua interface no Windows 11. WSL2 é apenas uma ferramenta auxiliar para desenvolver e testar alvos Linux.

## Fora do escopo atual: macOS

Não implementar nesta fase:
- versão macOS do LZ-AI;
- backend de sandbox macOS;
- pipeline de compilação/empacotamento macOS.

Esse escopo poderá ser reavaliado futuramente, mas não deve atrasar o suporte Windows/Linux.

## Fases de implementação

1. Manter o LZ-AI como aplicação Windows 11.
2. Definir interface, política e testes adversariais para sandbox no Windows.
3. Prototipar AppContainer + Job Objects em Windows 11 numa VM descartável.
4. Validar acesso ao runtime e workspace sem expor o perfil do usuário.
5. Implementar backend Windows; falha fechada e sem fallback.
6. Criar integração WSL2 opcional para toolchains e builds Linux, com workspace explicitamente compartilhado.
7. Testar criação, compilação, empacotamento e execução de artefatos Linux em ambiente apropriado.
8. Só depois habilitar execução mais ampla de projetos não confiáveis e expandir ferramentas/comandos.

## Critério de conclusão

O LZ-AI só pode anunciar execução isolada no Windows quando os testes adversariais comprovarem restrições de filesystem, rede, processos filhos e recursos nessa plataforma. O suporte a builds Linux só pode ser anunciado depois de testar a integração WSL2 e os artefatos produzidos. Até lá, a interface deve avisar claramente quais operações ainda não estão isoladas ou validadas.
