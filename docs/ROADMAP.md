# Roadmap

## Direção do produto

- **Aplicação hospedeira:** o LZ-AI será executado somente no Windows 11.
- **Sistemas-alvo dos projetos:** Windows e Linux.
- **Linux:** integração opcional com WSL2 para usar toolchains Linux, compilar, empacotar e testar artefatos.
- **macOS:** fora do escopo atual; não criar versão do LZ-AI nem pipeline de build macOS nesta fase.

## Fase 0 — Fundação
- [x] Criar pacote Python e configuração inicial.
- [x] Criar CLI mínima.
- [x] Criar validação de caminhos do workspace.
- [x] Adicionar testes da fronteira do workspace.
- [x] Executar testes em Python 3.11, 3.12 e 3.13 no GitHub Actions.

## Fase 1 — Primeiro agente
- [x] Implementar adaptador inicial para API compatível com OpenAI Chat Completions.
- [x] Configurar credenciais por variáveis de ambiente, sem commit de segredos.
- [x] Implementar conversa de texto com histórico durante a sessão.
- [x] Criar ferramentas de listar e ler arquivos com limites, somente no workspace.
- [x] Implementar ciclo inicial de chamadas de ferramentas.
- [x] Criar edição de arquivos com diff e confirmação explícita.
- [ ] Adicionar streaming e persistência opcional de conversas.

## Fase 2 — Desenvolvimento assistido
- [x] Terminal inicial com lista restrita de comandos e aprovação explícita.
- [x] Consultas Git somente de leitura (status, diff, histórico e arquivos rastreados).
- [x] Execução inicial de testes Python e compilação com limites de tempo e saída.
- [ ] Criar checkpoints Git e permitir operações de escrita com confirmação.
- [ ] Implementar ciclo de correção com limite de tentativas e revisão do diff antes de aplicar.
- [x] Definir contrato Python de política/backend/resultado e falha fechada, sem fallback para subprocess comum.
- [ ] Implementar backend real AppContainer + Job Objects e validar runtime/workspace antes de liberar execução.

## Fase 3 — Visão e interface
- [ ] Captura de tela sob solicitação.
- [ ] Análise de imagens e screenshots.
- [ ] Interface desktop com chat, anexos e progresso.
- [ ] Automação visual com confirmação para ações sensíveis.

## Fase 4 — Arquivos e multimodalidade
- [ ] Ingestão de PDF, documentos, planilhas, imagens, áudio e vídeo.
- [ ] Extração e processamento em partes.
- [ ] Indexação local opcional para projetos grandes.

## Fase 5 — Builds para sistemas-alvo
- [ ] Empacotamento Windows (EXE/instalador conforme a tecnologia do projeto).
- [x] Detectar o host Windows 11 e consultar distribuições/versões WSL sem alterar o sistema (`lz-ai --doctor`).
- [x] Documentar a arquitetura segura da integração WSL2 para builds Linux (seleção explícita, staging, argv sem shell, limites e avisos de segurança).
- [ ] Preparar workspace Linux controlado e integração explícita de arquivos.
- [ ] Compilar e empacotar projetos Linux dentro do ambiente Linux/WSL2.
- [ ] Testar artefatos em distribuições e versões-alvo documentadas.
- [ ] Não prometer compatibilidade universal entre distribuições sem testes.

## Execução de comandos — primeira versão
- [x] Execução sem shell e com lista de comandos predefinidos.
- [x] Aprovação explícita no terminal para cada comando.
- [x] Timeout de 120 segundos por padrão e limite de 10 comandos por sessão.
- [x] Remoção de variáveis de ambiente comuns de segredos antes de iniciar o processo filho.
- [x] Limitar a memória da captura de saída e continuar drenando o pipe para evitar bloqueio do processo.
- [x] Criar interface Python de sandbox com política explícita, backend substituível e recusa por padrão quando indisponível.
- [x] Provar em CI Windows que AppContainer acessa o workspace explicitamente autorizado e recebe `ERROR_ACCESS_DENIED` para leitura, escrita e exclusão de canários externos.
- [x] Provar em CI Windows que um listener TCP IPv4 loopback validado não recebe conexão do processo AppContainer sem capabilities de rede.
- [x] Provar em CI Windows que a variável-canário `LZAI_TEST_SECRET` do processo pai não é transmitida ao processo filho pelo ambiente filtrado; `LOCALAPPDATA` permanece na allowlist mínima usada pelo launcher.
- [x] Provar em CI Windows que o processo AppContainer recebe o workspace autorizado como diretório de trabalho, sem herdar o diretório atual arbitrário do processo pai.
- [x] Testar em CI Windows um caso controlado de Job Object encerrando um processo auxiliar e seu descendente; isso não prova controle completo de árvores arbitrárias.
- [x] Testar em CI Windows `ActiveProcessLimit = 1` e confirmar que uma tentativa de criar processo adicional falha com `ERROR_NOT_ENOUGH_QUOTA`.
- [x] Validar em CI Windows que o Job Object aceita e reporta um limite de memória de processo de 64 MiB.
- [ ] Comprovar em CI/VM Windows que o limite de memória é efetivamente imposto a alocações do processo.
- [ ] Implementar e testar isolamento real de processos no Windows 11; sem confundir diretório de trabalho com isolamento.
- [ ] Projetar integração WSL2 separada, sem tratar o WSL como sandbox automaticamente.
- [ ] Expandir comandos de build para outras linguagens após testes de segurança e compatibilidade.

**Limitação atual:** os testes nativos demonstram somente controles específicos do AppContainer em um runner Windows descartável: acesso ao workspace autorizado, bloqueio de três operações em arquivos externos e ausência de conexão em uma tentativa TCP IPv4 para loopback. O teste de ambiente comprova somente que `LZAI_TEST_SECRET` não foi transmitida pelo bloco de ambiente construído pelo launcher; não comprova proteção contra credenciais obtidas por outros meios. Os testes também não comprovam bloqueio universal de rede, isolamento do runtime Python, controle completo de processos descendentes ou todos os limites de recursos. O teste de `ActiveProcessLimit` confirma somente o bloqueio de uma tentativa controlada de criação acima do limite configurado. O teste de memória confirma somente que o Job Object aceita e reporta um limite configurado de 64 MiB; a tentativa de alocação de 128 MiB não foi bloqueada no runner e, portanto, a imposição efetiva desse limite permanece não comprovada. Um teste separado confirma apenas que `TerminateJobObject` encerra um processo auxiliar e um descendente simples criados no próprio teste. O executor não é uma sandbox pronta para uso geral: código Python executado nos testes ainda pode acessar recursos permitidos à conta do usuário. A integração WSL2 para builds Linux também ainda não está implementada. O isolamento real e os fluxos de build devem ser validados antes de anunciar essas capacidades.
