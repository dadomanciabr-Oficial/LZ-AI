"""Sessão serial do agente com histórico compartilhado e ordenado."""

from __future__ import annotations

from copy import deepcopy
import threading
from typing import Any, Callable, Protocol

from lz_ai.task_queue import SerialTaskQueue, TaskEvent, TaskQueueClosedError


class AgentRunner(Protocol):
    """Contrato mínimo implementado pelo WorkspaceAgent."""

    def run(
        self,
        messages: list[dict[str, Any]],
        *,
        cancel_event: threading.Event | None = None,
        on_response_chunk: Callable[[str], None] | None = None,
    ) -> str:
        ...


class AgentSession:
    """Encaminha mensagens ao agente em série e centraliza o histórico.

    Somente a operação executada pelo worker acrescenta mensagens ao histórico.
    Pedidos recebidos durante uma tarefa ficam na fila; quando começam, recebem
    o contexto atualizado com as respostas das tarefas anteriores.
    """

    def __init__(
        self,
        agent: AgentRunner,
        initial_messages: list[dict[str, Any]],
        *,
        max_pending: int = 3,
    ) -> None:
        if not initial_messages:
            raise ValueError("O histórico inicial precisa conter a mensagem de sistema.")
        self._agent = agent
        self._history = deepcopy(initial_messages)
        self._history_lock = threading.RLock()
        self._tasks = SerialTaskQueue(max_pending=max_pending)

    def history_snapshot(self) -> list[dict[str, Any]]:
        """Retorna uma cópia isolada do histórico atual."""
        with self._history_lock:
            return deepcopy(self._history)

    def submit_message(
        self,
        task_id: str,
        text: str,
        *,
        on_response_chunk: Callable[[str], None] | None = None,
    ) -> bool:
        """Enfileira uma mensagem e opcionalmente encaminha fragmentos da resposta final."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("A mensagem do usuário não pode estar vazia.")
        user_text = text.strip()

        def execute(cancel: threading.Event) -> str:
            if cancel.is_set():
                return ""
            with self._history_lock:
                self._history.append({"role": "user", "content": user_text})
                context = deepcopy(self._history)
            try:
                answer = self._agent.run(
                    context,
                    cancel_event=cancel,
                    on_response_chunk=on_response_chunk,
                )
                if not isinstance(answer, str) or not answer.strip():
                    raise ValueError("O agente retornou uma resposta vazia ou inválida.")
            except Exception:
                with self._history_lock:
                    if (
                        self._history
                        and self._history[-1].get("role") == "user"
                        and self._history[-1].get("content") == user_text
                    ):
                        self._history.pop()
                raise
            with self._history_lock:
                self._history.append({"role": "assistant", "content": answer.strip()})
            return answer.strip()

        return self._tasks.submit(task_id, execute)

    def get_event(self, timeout: float | None = None) -> TaskEvent:
        """Obtém um evento da fila serial."""
        return self._tasks.get_event(timeout=timeout)

    def cancel_active(self) -> bool:
        """Solicita cancelamento cooperativo da geração/tarefa ativa."""
        return self._tasks.cancel_active()


    def cancel_pending(self) -> int:
        """Cancela as mensagens ainda não iniciadas."""
        return self._tasks.cancel_pending()

    def close(self, *, wait: bool = True, cancel_pending: bool = True) -> None:
        self._tasks.close(wait=wait, cancel_pending=cancel_pending)


__all__ = ["AgentSession", "AgentRunner", "TaskEvent", "TaskQueueClosedError"]
