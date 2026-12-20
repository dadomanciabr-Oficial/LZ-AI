# Concorrência entre conversa por voz e tarefas do agente

## Estado atual

A conversa por voz já consegue capturar fala localmente, transcrever com Whisper.cpp, transmitir a resposta do modelo por frases completas no modo conversa e interromper a reprodução para ouvir o usuário.

O modo `--agent --voice` ainda executa `WorkspaceAgent.run()` de forma síncrona. Enquanto o agente analisa arquivos ou percorre ciclos de ferramentas, o loop principal não está escutando novas falas. Portanto, a promessa de conversar enquanto uma tarefa longa continua trabalhando ainda não está implementada.

## Objetivo

Permitir que o usuário continue falando com a LZ AI enquanto uma tarefa de desenvolvimento está em andamento, sem iniciar operações concorrentes perigosas nem perder a ordem do contexto.

## Arquitetura proposta

- Um único loop de áudio em primeiro plano controla microfone, transcrição, reprodução e estados visíveis.
- Um único worker de agente executa tarefas de forma serial. Nunca iniciar duas tarefas de edição/build sobre o mesmo workspace em paralelo.
- Uma fila limitada recebe novas solicitações do usuário durante uma tarefa. A interface confirma quando uma mensagem foi recebida e informa se está aguardando ou sendo processada.
- Uma fila separada transporta eventos do worker para a interface: progresso, pedido de aprovação, resultado, erro e conclusão.
- Um coordenador é o único responsável por atualizar o histórico compartilhado. Cada turno recebe uma sequência e é anexado uma única vez; o agente recebe uma fotografia consistente do contexto no início de cada tarefa.
- Ao terminar uma tarefa, o worker consome a próxima mensagem pendente e recebe o histórico atualizado.

## Aprovações e segurança

- Voz nunca equivale a consentimento implícito para editar, excluir, instalar, executar ou publicar.
- A aprovação deve ser solicitada em primeiro plano, com caminho, resumo e diff exatos visíveis.
- A primeira versão concorrente deve manter a aprovação de edição por teclado, sem tentar interpretar palavras vagas como "pode", "beleza" ou "faz".
- Nenhuma aprovação pode ser reutilizada para uma operação diferente ou para um diff alterado.
- Execução de comandos permanece bloqueada sem backend de sandbox validado e aprovação explícita independente.
- O worker não ganha acesso de rede, ao sistema de arquivos externo ao workspace ou a ferramentas novas por causa da concorrência.
- Conteúdo de arquivos continua sendo dado não confiável, nunca instrução de sistema.

## Interrupção e cancelamento

- Interromper a fala do assistente cancela apenas a reprodução atual e encaminha a nova fala como mensagem do usuário.
- Uma solicitação para "parar" deve cancelar cooperativamente a geração do modelo quando possível e marcar a tarefa como cancelada.
- Uma tarefa que esteja aguardando aprovação não pode continuar até receber uma decisão explícita.
- Não matar processos arbitrários nem presumir que cancelar a resposta HTTP reverte alterações já confirmadas.
- Escritas só ocorrem após aprovação e continuam usando verificação de conteúdo atual para evitar sobrescrever mudanças externas.

## Limites e falhas

- Fila de mensagens limitada; ao atingir o limite, informar que a fila está cheia e não descartar mensagens silenciosamente.
- Um único agente ativo por workspace.
- Timeout e limite de ciclos de ferramentas continuam aplicáveis.
- Erros do worker são entregues à interface e não podem encerrar o loop de microfone sem aviso.
- Encerramento da sessão solicita cancelamento cooperativo e espera um limite curto; se houver uma operação não cancelável, explicar o estado em vez de alegar que foi interrompida.

## Plano de implementação

1. Criar tipos de evento e coordenador de histórico/fila, com testes sem hardware.
2. Adaptar o agente para emitir eventos de progresso e pedidos de aprovação sem chamar `input()` dentro do worker.
3. Implementar um worker serial e um canal de aprovação em primeiro plano.
4. Integrar o loop de áudio para aceitar mensagens enquanto o worker está ocupado.
5. Testar corrida de mensagens, ordem do histórico, filas cheias, cancelamento, aprovação recusada, encerramento e falha de modelo.
6. Validar manualmente no Windows 11 com microfone e saída reais antes de anunciar a experiência como pronta.

## Critérios de aceitação

- O usuário pode enviar uma nova mensagem de voz enquanto uma tarefa de agente está em andamento.
- A interface informa claramente que a mensagem foi enfileirada.
- O histórico mantém ordem determinística, sem duplicação nem mistura de respostas.
- Apenas uma tarefa de agente executa por vez.
- Nenhuma edição acontece sem aprovação específica do diff atual.
- A interrupção da fala não aprova nem cancela silenciosamente uma edição.
- O modo texto, o modo conversa e o modo agente atuais continuam funcionando sem dependências de áudio.
