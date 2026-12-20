# Projeto de isolamento de execução (sandbox)

## Estado e regra de segurança

Este documento descreve o desenho pretendido; **não significa que a sandbox já está implementada**. Até que cada plataforma passe por testes de isolamento, o executor atual continua sendo execução controlada, não execução segura de código não confiável.

Regra obrigatória: se o backend de isolamento não estiver disponível, falhar ao iniciar ou não conseguir aplicar todas as restrições exigidas, a execução protegida deve ser recusada. Nunca fazer fallback silencioso para subprocess comum.

## Modelo de ameaça

O código executado pode ser malicioso ou comprometido. Deve-se presumir que ele tentará:
- ler, modificar ou apagar arquivos fora do projeto;
- acessar credenciais, variáveis de ambiente, diretórios pessoais e configurações;
- abrir conexões de rede ou escutar portas;
- iniciar processos filhos e mantê-los vivos após timeout/cancelamento;
- consumir CPU, memória, disco e gerar saída ilimitada;
- explorar configurações herdadas, executáveis e ferramentas externas.

A aprovação do usuário confirma a intenção de executar uma tarefa; **não transforma o código em confiável e não substitui isolamento técnico**.

## Política padrão

- Workspace explicitamente escolhido: leitura e escrita apenas nesse diretório.
- Diretório temporário exclusivo por execução, descartado ao terminar.
- Rede desabilitada por padrão.
- Sem acesso a home, perfil do usuário, pastas de documentos/downloads, chaves SSH, tokens, navegadores ou outros projetos.
- Sem herdar variáveis de ambiente que contenham credenciais ou caminhos de inicialização/injeção.
- Sem privilégios administrativos; sem dispositivos, sockets ou IPC do host salvo necessidade justificada.
- Limites de tempo, memória, CPU, processos e saída.
- Encerrar a árvore inteira de processos no timeout/cancelamento.
- Logs e resultados retornam apenas ao agente, com limites e sanitização.
- Aprovação e diff continuam obrigatórios para alterações que serão aplicadas ao projeto.

A política pode futuramente oferecer permissões adicionais pontuais (por exemplo, rede para instalar dependências), mas cada permissão deve ser explícita, temporária, visível e nunca ativada por padrão.

## Arquitetura proposta

Separar o agente do mecanismo de execução por uma interface pequena, independente de plataforma:

- SandboxPolicy: caminhos permitidos, rede, limites e permissões.
- SandboxBackend: verifica pré-requisitos e inicia um processo isolado.
- SandboxResult: código de saída, timeout/cancelamento, saída limitada e diagnóstico.
- Backends por sistema operacional. O backend não pode declarar sucesso até confirmar que as restrições foram aplicadas.

O CommandRunner atual deve continuar como modo legado claramente rotulado como **não isolado** durante a transição. O modo protegido só usa um backend real. Não misturar os dois comportamentos sob o mesmo rótulo.

## Windows 11 — primeira plataforma

### Candidato técnico

Investigar AppContainer/Low Privilege AppContainer para isolamento de arquivos, registro, rede, credenciais e processos. A documentação Microsoft descreve AppContainer como ambiente de execução restrito e documenta o lançamento de processos com capacidades e recursos explicitamente concedidos:
- [AppContainer isolation](https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation)
- [Launch an AppContainer](https://learn.microsoft.com/en-us/windows/win32/secauthz/implementing-an-appcontainer)
- [Windows 11 application isolation](https://learn.microsoft.com/en-us/windows/security/book/application-security-application-isolation)

Usar Job Objects para controlar a árvore de processos e impor limites/encerramento em grupo. Job Objects **não substituem** AppContainer: sozinhos não restringem acesso a arquivos ou rede.
- [Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)

### Pontos que precisam ser provados

- Criar/obter uma identidade AppContainer exclusiva para a execução.
- Iniciar o interpretador e seus processos filhos dentro do AppContainer, sem herdar handles perigosos.
- Conceder acesso somente de leitura aos binários/runtime e bibliotecas estritamente necessários.
- Conceder leitura/escrita ao workspace escolhido e ao diretório temporário da execução, sem abrir o perfil do usuário.
- Confirmar bloqueio de rede de saída e entrada por padrão.
- Associar o processo a um Job Object com limites e encerramento de todos os processos descendentes.
- Não conceder acesso ao token/API key do provedor de IA.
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

## Linux

Avaliar Bubblewrap (bwrap) com namespaces de usuário, montagem, PID e rede, quando suportados pelo kernel e pela configuração da distribuição. Montar somente o runtime e dependências necessários, o workspace e um temporário; rede em namespace separado sem interface externa. Usar montagem somente leitura para o sistema e runtime sempre que possível.

Referência: [Bubblewrap README](https://github.com/containers/bubblewrap).

Se user namespaces ou os recursos requeridos estiverem desabilitados, recusar modo protegido. Não recorrer a execução sem isolamento nem exigir setuid/root como fallback automático.

## macOS

O App Sandbox da Apple é um mecanismo aplicado pelo sistema operacional via entitlements, com acesso a arquivos e rede concedido explicitamente. A documentação foca em apps configurados/assinados com os entitlements apropriados e em ferramentas auxiliares dentro de apps sandboxed:
- [App Sandbox](https://developer.apple.com/documentation/security/app-sandbox)
- [Configuring the macOS App Sandbox](https://developer.apple.com/documentation/xcode/configuring-the-macos-app-sandbox)

Portanto, não presumir que um CLI Python genérico possa ativar o App Sandbox por conta própria. O backend macOS permanece indisponível até existir um pacote/helper nativo com entitlements, assinatura e testes reais. Não usar sandbox-exec como promessa de suporte sem validar compatibilidade e suporte nas versões-alvo.

## Fases de implementação

1. Definir interface, política e testes adversariais comuns.
2. Prototipar AppContainer + Job Objects em Windows 11 numa VM descartável.
3. Validar acesso ao runtime Python e workspace sem expor o perfil do usuário.
4. Implementar backend Windows; falha fechada e sem fallback.
5. Implementar backend Linux com Bubblewrap e testes equivalentes.
6. Projetar backend macOS junto do empacotamento nativo e entitlements.
7. Só depois habilitar execução de projetos não confiáveis e expandir ferramentas/comandos.

## Critério de conclusão

Uma plataforma só pode anunciar execução isolada quando os testes adversariais comprovarem restrições de filesystem, rede, processos filhos e recursos nessa plataforma. Até lá, a interface deve avisar claramente que a execução não está isolada.
