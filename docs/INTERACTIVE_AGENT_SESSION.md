# Sessão interativa do agente

No modo `lz-ai --agent`, a interface mantém um único leitor do terminal e uma sessão serial de tarefas.

## Enviar mensagens durante o trabalho

- Uma tarefa do agente é executada por vez.
- Mensagens novas podem ser recebidas enquanto a tarefa atual está trabalhando.
- A fila aceita até três tarefas aguardando; entradas adicionais são recusadas com aviso quando a fila está cheia.
- O histórico é atualizado em ordem: cada tarefa recebe as respostas concluídas das tarefas anteriores.
- O buffer de entrada do terminal também é limitado para evitar acumular entradas sem limite.

## Aprovações

Uma edição proposta continua bloqueada até uma decisão explícita no terminal. A interface mostra o diff e um identificador completo do pedido. Use:

- `/aprovar ID_COMPLETO` para aprovar exatamente aquele pedido.
- `/negar ID_COMPLETO` para negar exatamente aquele pedido.

Texto comum, inclusive `s` ou `sim`, nunca autoriza uma edição. IDs desconhecidos, repetidos ou já resolvidos não autorizam nada. Ao encerrar a sessão, pedidos pendentes são negados.

## Limites desta etapa

Esta etapa não mantém o microfone ativo enquanto o agente trabalha e ainda não integra a fila com a experiência de voz. Também não habilita execução de comandos: sem backend de sandbox validado, os comandos continuam bloqueados. O encerramento aguarda a tarefa ativa terminar; cancelamento de chamadas de modelo ainda não está implementado.
