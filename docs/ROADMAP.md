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
- [ ] Terminal com lista de comandos permitidos e aprovação.
- [ ] Integração Git e criação de checkpoints.
- [ ] Execução de testes e interpretação de logs.
- [ ] Ciclo de correção com limite de tentativas.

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
