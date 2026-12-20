# Modo de voz com agente interativo

Use `lz-ai --agent --voice` para conversar com o agente por voz enquanto ele executa tarefas seriais.

## Comportamento

- Whisper.cpp transcreve localmente; Piper sintetiza localmente. O áudio não é enviado à rede.
- Uma thread dedicada é a única proprietária dos dispositivos de áudio. Ela alterna captura/transcrição e reprodução; nunca abre dois streams concorrentes.
- A thread principal continua processando fila do agente, mensagens digitadas e aprovações enquanto Whisper.cpp ou Piper trabalham. A captura/transcrição local não bloqueia a coordenação da sessão.
- Enquanto o agente trabalha, a interface faz pequenas janelas de escuta e aceita novas mensagens por voz ou texto. A transcrição pode levar alguns segundos; durante esse processamento, a thread de áudio aguarda o Whisper.cpp terminar antes de iniciar outra captura, enquanto a coordenadora principal continua responsiva.
- Uma tarefa é executada por vez; mensagens seguintes entram na fila limitada e recebem o histórico atualizado.
- Ao iniciar uma tarefa, a voz anuncia uma frase fixa. Durante a execução, ferramentas conhecidas também geram avisos curtos e predeterminados (estrutura do projeto, leitura, preparação de edição ou execução solicitada); esses avisos não usam argumentos, caminhos, conteúdo de arquivos, resultados nem texto intermediário do modelo. Ao surgir uma aprovação, anuncia apenas que a autorização é necessária no terminal.
- Durante a fala do Piper, o fluxo duplex existente permite interromper o assistente falando. A transcrição da interrupção é enfileirada como nova mensagem.
- O microfone não fica aberto em paralelo com outro leitor de áudio; a escuta ociosa e a reprodução duplex são coordenadas pela mesma thread.
- Para aprovar uma edição, use o terminal: `/aprovar ID_COMPLETO` ou `/negar ID_COMPLETO`. Voz e texto comum nunca aprovam alterações.
- A execução de comandos continua bloqueada sem backend de sandbox validado.

## Limitações conhecidas

- A detecção usa RMS com piso de ruído adaptativo e histerese: aprende lentamente o ruído enquanto não há fala e usa limiares separados para iniciar/encerrar um turno. O ajuste é local e não substitui calibração em microfones reais; ambientes muito ruidosos ainda podem exigir alteração de `LZ_AI_VOICE_THRESHOLD` e `LZ_AI_BARGE_IN_THRESHOLD`.
- Durante a síntese/reprodução, a captura de interrupção usa o limiar de barge-in existente. Headphones são recomendados para reduzir eco acústico.
- O encerramento aguarda a tarefa ativa terminar; cancelamento real de chamadas do modelo ainda não está implementado.
- Esta integração precisa ser validada em hardware Windows real com microfone, alto-falantes/headset e modelos locais instalados. CI não comprova compatibilidade de dispositivos de áudio.
