# Voz em tempo real — arquitetura e plano

## Objetivo

Adicionar ao LZ-AI, que roda no Windows 11, uma experiência opcional de conversa por voz contínua em português brasileiro. O usuário deve poder falar naturalmente, ouvir respostas faladas, interromper a fala do assistente (barge-in) e alternar para texto. O modo de voz deve reutilizar a mesma conversa e o mesmo agente de workspace, sem criar um caminho paralelo que ignore as aprovações existentes.

## Requisitos de produto

- Ativação explícita por opção de linha de comando e, futuramente, por botão na interface.
- Captura de microfone somente enquanto o modo estiver ativo; indicador visível de escuta e comando para parar imediatamente.
- Detecção de atividade de voz (VAD), transcrição incremental/por turnos e encerramento de turno com silêncio configurável.
- Resposta falada em partes assim que houver texto suficiente, em vez de esperar a resposta inteira.
- Interrupção imediata do áudio de saída quando o usuário começar a falar; descartar áudio pendente da resposta interrompida.
- Histórico coerente entre voz e texto.
- O modo agente mantém as mesmas confirmações de edição e execução. Voz nunca equivale a consentimento: confirmações sensíveis continuam exigindo uma ação explícita e inequívoca do usuário.
- Falha de microfone, alto-falante, modelo ou dependência não deve impedir o uso do modo texto.
- Nenhum áudio deve ser enviado à rede sem uma configuração e aviso explícitos. O padrão inicial é processamento de áudio local.

## Arquitetura recomendada, custo zero obrigatório

### Entrada de voz (STT)

Usar whisper.cpp como primeiro backend local. Ele oferece execução em Windows, CPU e Vulkan, além de VAD e API C/C++; isso permite começar sem chave de API e manter a captura/transcrição no computador. Avaliar tamanhos de modelo quantizados com testes reais no PC antes de escolher o padrão.

Referência: https://github.com/ggml-org/whisper.cpp

### Detecção de fala e áudio

Criar interfaces pequenas para captura, VAD, transcrição e reprodução, sem acoplar o loop de conversa a uma biblioteca específica. Captura em blocos curtos, buffer limitado e cancelamento cooperativo. Nunca gravar conversas em disco por padrão.

### Voz de saída (TTS)

Avaliar Piper (piper-tts) como primeiro mecanismo neural local. Escolher uma voz pt-BR somente depois de ouvir amostras e conferir o MODEL_CARD e a cadeia de licenças da voz escolhida. Não redistribuir pesos de voz sem incluir seus avisos/licenças. Manter Windows SAPI como fallback de acessibilidade/diagnóstico, não como qualidade principal.

Referências:
- https://github.com/OHF-Voice/piper1-gpl
- https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/VOICES.md
- https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md

**Candidato inicial para teste manual:** Cadu, voz masculina pt-BR de qualidade média, 22.050 Hz, do catálogo oficial `rhasspy/piper-voices`, com licença MIT. É uma escolha provisória pela compatibilidade de idioma e licença clara; a qualidade percebida ainda precisa ser ouvida e avaliada no Windows. A voz Miro High de TarcisoAmorim aparece como qualidade alta, mas sua licença é CC BY-NC-SA 4.0; não deve ser tratada como opção de redistribuição comercial e exige cumprir as condições dessa licença.

Referências de modelos e licenças:
- https://piperhub.org/model/cadu-brazilian-portuguese-medium-piper-voices/
- https://huggingface.co/rhasspy/piper-voices
- https://piperhub.org/model/miro-brazilian-portuguese-high-tarciso/

### Cérebro e streaming

O adaptador atual usa Chat Completions sem streaming. Evoluir a camada de modelo para streaming incremental, preservando o adaptador atual e compatibilidade com provedores OpenAI-compatible. A conversa local sem cobrança pode usar Ollama, se houver modelo instalado e compatível; provedores online serão opcionais e nunca serão ativados silenciosamente.

A GPU Radeon RX 6600 não aparece na lista atual de placas AMD com suporte ROCm no Windows do Ollama. A documentação indica Vulkan como caminho adicional no Windows, mas o desempenho e a compatibilidade dessa GPU precisam ser medidos; não prometer aceleração. CPU deve continuar como fallback funcional.

Referência: https://docs.ollama.com/gpu

### Orquestração em tempo real

Separar o ciclo de voz em estados explícitos: IDLE, LISTENING, TRANSCRIBING, THINKING, SPEAKING, INTERRUPTED e ERROR. Usar filas limitadas e cancelamento para impedir que uma resposta antiga continue falando depois de uma interrupção. A fala do assistente deve ser segmentada por frases, com pontuação e limites para evitar enviar fragmentos muito pequenos ao TTS.

No modo agente, chamadas de ferramenta podem exigir uma rodada adicional. O áudio deve comunicar que o agente está trabalhando, mas não simular que uma ação foi concluída antes do resultado real. A execução de comandos continua sujeita ao backend de sandbox validado e às confirmações locais existentes.

## Fases de implementação

1. Fundação e testes: interfaces de áudio/STT/TTS, configuração opcional, dependências extras e testes unitários sem hardware.
2. Primeiro ciclo local: captura de microfone, VAD, Whisper local e Piper local; comandos de início/parada e fallback para texto.
3. Resposta incremental: streaming de texto do modelo e TTS por segmentos, cancelamento de reprodução.
4. Interrupção real: detecção de voz durante a reprodução, parar o TTS imediatamente e iniciar novo turno.
5. Integração com agente: compartilhar histórico e manter todas as aprovações/limites do agente.
6. Interface gráfica futura: botão de microfone, indicador de escuta, animação de fala e controles de dispositivo/volume/velocidade.

## Critérios de aceite

- Instalação base sem extras continua funcionando sem alterações.
- Sem credenciais de API, o modo local funciona com modelos locais instalados; nenhuma cobrança é necessária.
- Se não houver modelo local configurado, explicar o que falta sem chamar serviços pagos automaticamente.
- Áudio não sai do computador no modo local.
- O usuário consegue interromper a voz do assistente e o áudio pendente não é reproduzido depois.
- Testes automatizados cobrem transições de estado, cancelamento, erros de dispositivo e preservação do histórico.
- Testes manuais no Windows 11 documentam latência, consumo de RAM/CPU/GPU e qualidade em português brasileiro.
- Nenhuma alteração habilita execução arbitrária ou enfraquece o sandbox/fluxo de confirmação existente.

## Custos e limitações

O código e os mecanismos locais podem ser usados sem mensalidade, mas o usuário ainda precisa baixar modelos e ter espaço em disco. Modelos locais podem responder mais devagar ou com menor qualidade que serviços comerciais. Não prometer qualidade idêntica ao ChatGPT/JARVIS com custo zero; otimizar a experiência dentro do hardware disponível.

## Decisões ainda abertas

- Seleção final do modelo LLM local depois de benchmark no hardware do usuário.
- Voz pt-BR do Piper depois de avaliar amostras e licenças.
- Biblioteca de captura/reprodução de áudio depois de testar compatibilidade no Windows 11.
