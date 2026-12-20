"""Fila serial de tarefas para sessões de voz e agente.

Este módulo não inicia threads de áudio nem altera o agente existente. Ele fornece
um executor serial, limitado e testável para a futura integração com a interface.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
import queue
import threading
from typing import Any


class TaskQueueClosedError(RuntimeError):
    """A fila já foi encerrada e não aceita novas tarefas."""


class TaskEventKind(str, Enum):
    STARTED = "started"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class TaskEvent:
    task_id: str
    kind: TaskEventKind
    result: Any = None
    error: str | None = None


@dataclass(slots=True)
class _Task:
    task_id: str
    operation: Callable[[threading.Event], Any]
    cancel: threading.Event


class SerialTaskQueue:
    """Executa uma tarefa por vez e limita o número de tarefas aguardando.

    A função recebe um Event de cancelamento cooperativo. Cancelar não reverte
    efeitos que a tarefa já tenha concluído; operações protegidas continuam
    responsáveis por suas próprias confirmações e verificações.
    """

    def __init__(self, *, max_pending: int = 3) -> None:
        if max_pending < 1:
            raise ValueError("max_pending precisa ser pelo menos 1.")
        self._pending: queue.Queue[_Task | None] = queue.Queue(maxsize=max_pending)
        self._events: queue.Queue[TaskEvent] = queue.Queue()
        self._lock = threading.Lock()
        self._closed = False
        self._active: _Task | None = None
        self._worker = threading.Thread(
            target=self._work, name="lz-ai-task-worker", daemon=True
        )
        self._worker.start()

    def submit(
        self, task_id: str, operation: Callable[[threading.Event], Any]
    ) -> bool:
        """Enfileira uma tarefa; retorna False se a fila limitada estiver cheia."""
        if not task_id or not callable(operation):
            raise ValueError("Informe um identificador e uma operação válida.")
        with self._lock:
            if self._closed:
                raise TaskQueueClosedError("A fila de tarefas foi encerrada.")
            task = _Task(task_id, operation, threading.Event())
            try:
                self._pending.put_nowait(task)
            except queue.Full:
                return False
            return True

    def cancel_active(self) -> bool:
        """Solicita cancelamento cooperativo da tarefa atualmente em execução."""
        with self._lock:
            if self._active is None:
                return False
            self._active.cancel.set()
            return True

    def cancel_pending(self) -> int:
        """Marca tarefas aguardando para que sejam ignoradas pelo worker."""
        cancelled = 0
        with self._lock:
            while True:
                try:
                    task = self._pending.get_nowait()
                except queue.Empty:
                    break
                if task is not None:
                    task.cancel.set()
                    self._events.put(TaskEvent(task.task_id, TaskEventKind.CANCELLED))
                    cancelled += 1
                self._pending.task_done()
        return cancelled

    def get_event(self, timeout: float | None = None) -> TaskEvent:
        """Obtém o próximo evento de início, conclusão, erro ou cancelamento."""
        return self._events.get(timeout=timeout)

    def close(self, *, wait: bool = True, cancel_pending: bool = True) -> None:
        """Impede novas tarefas e encerra o worker após o trabalho permitido."""
        if threading.current_thread() is self._worker:
            raise RuntimeError("O worker não pode encerrar a própria fila.")
        enqueue_stop = False
        with self._lock:
            if self._closed:
                worker = self._worker
            else:
                self._closed = True
                if cancel_pending:
                    while True:
                        try:
                            task = self._pending.get_nowait()
                        except queue.Empty:
                            break
                        if task is not None:
                            task.cancel.set()
                            self._events.put(
                                TaskEvent(task.task_id, TaskEventKind.CANCELLED)
                            )
                        self._pending.task_done()
                enqueue_stop = True
                worker = self._worker
        if enqueue_stop:
            # Fora do lock: com cancel_pending=False, a fila pode estar cheia
            # e o worker precisa continuar livre para consumir seus itens.
            self._pending.put(None)
        if wait:
            worker.join()

    def _work(self) -> None:
        while True:
            task = self._pending.get()
            try:
                if task is None:
                    return
                if task.cancel.is_set():
                    self._events.put(
                        TaskEvent(task.task_id, TaskEventKind.CANCELLED)
                    )
                    continue
                with self._lock:
                    self._active = task
                self._events.put(TaskEvent(task.task_id, TaskEventKind.STARTED))
                try:
                    result = task.operation(task.cancel)
                except Exception as exc:
                    if task.cancel.is_set():
                        self._events.put(
                            TaskEvent(task.task_id, TaskEventKind.CANCELLED)
                        )
                    else:
                        self._events.put(
                            TaskEvent(
                                task.task_id, TaskEventKind.FAILED, error=str(exc)
                            )
                        )
                else:
                    kind = (
                        TaskEventKind.CANCELLED
                        if task.cancel.is_set()
                        else TaskEventKind.SUCCEEDED
                    )
                    self._events.put(TaskEvent(task.task_id, kind, result=result))
                finally:
                    with self._lock:
                        self._active = None
            finally:
                self._pending.task_done()
