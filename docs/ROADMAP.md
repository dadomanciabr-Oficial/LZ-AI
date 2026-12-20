# Roadmap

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
- [ ] Implementar isolamento real de processos por sistema operacional antes de ampliar a execução.

## Fase 3 — Visão e interface
- [ ] Captura de tela sob solicitação.
- [ ] Análise de imagens e screenshots.
- [ ] Interface desktop com chat, anexos e progresso.
- [ ] Automação visual com confirmação para ações sensíveis.

## Fase 4 — Arquivos e multimodalidade
- [ ] Ingestão de PDF, documentos, planilhas, imagens, áudio e vídeo.
- [ ] Extração e processamento em partes.
- [ ] Indexação local opcional para projetos grandes.

## Fase 5 — Builds
- [ ] Empacotamento Windows.
- [ ] Empacotamento Linux.
- [ ] Build e testes nativos macOS.

## Execução de comandos — primeira versão
- [x] Execução sem shell e com lista de comandos predefinidos.
- [x] Aprovação explícita no terminal para cada comando.
- [x] Timeout de 120 segundos por padrão e limite de 10 comandos por sessão.
- [x] Remoção de variáveis de ambiente comuns de segredos antes de iniciar o processo filho.
- [x] Limitar a memória da captura de saída e continuar drenando o pipe para evitar bloqueio do processo.
- [ ] Avaliar isolamento real de processos por sistema operacional (sandbox), sem confundir diretório de trabalho com isolamento.
- [ ] Expandir comandos de build para outras linguagens após testes de segurança e compatibilidade.

**Limitação atual:** o executor não é uma sandbox. Código Python executado nos testes ainda pode acessar recursos permitidos à conta do usuário. O isolamento real está sendo tratado separadamente antes de ampliar a execução.
