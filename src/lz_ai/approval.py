"""Ponte thread-safe para aprovações que devem ocorrer no primeiro plano.

O agente pode solicitar uma aprovação em seu worker, mas somente a thread da
interface recebe o pedido e decide. Ausência de resposta nunca significa aprovar.
"""

from __future__ import annotations

from dataclasses import dataclass
import queue
import threading
import uuid


@dataclass(frozen=True, slots=True)
class ApprovalRequest:
    request_id: str
    kind: str
    summary: str
    details: str


@dataclass(slots=True)
class _PendingApproval:
    request: ApprovalRequest
    completed: threading.Event
    approved: bool = False


class ApprovalBrokerClosedError(RuntimeError):
    """O canal de aprovação foi encerrado."""


class ForegroundApprovalBroker:
    """Encaminha pedidos ao primeiro plano e bloqueia o worker até a decisão."""

    def __init__(self) -> None:
        self._requests: queue.Queue[ApprovalRequest] = queue.Queue()
        self._pending: dict[str, _PendingApproval] = {}
        self._lock = threading.Lock()
        self._closed = False

    def request(self, kind: str, summary: str, details: str) -> bool:
        """Solicita aprovação e aguarda a decisão explícita do primeiro plano."""
        if not all(isinstance(value, str) and value.strip()
                   for value in (kind, summary, details)):
            raise ValueError("Tipo, resumo e detalhes da aprovação são obrigatórios.")
        request = ApprovalRequest(
            request_id=uuid.uuid4().hex,
            kind=kind,
            summary=summary,
            details=details,
        )
        pending = _PendingApproval(request, threading.Event())
        with self._lock:
            if self._closed:
                raise ApprovalBrokerClosedError("Canal de aprovação encerrado.")
            self._pending[request.request_id] = pending
            self._requests.put_nowait(request)

        pending.completed.wait()
        with self._lock:
            self._pending.pop(request.request_id, None)
            return pending.approved and not self._closed

    def next_request(self, timeout: float | None = None) -> ApprovalRequest:
        """Obtém o próximo pedido para exibição e decisão pela interface."""
        return self._requests.get(timeout=timeout)

    def resolve(self, request_id: str, approved: bool) -> bool:
        """Resolve um pedido pendente; IDs desconhecidos ou repetidos são rejeitados."""
        if not isinstance(approved, bool):
            raise ValueError("A decisão precisa ser booleana.")
        with self._lock:
            pending = self._pending.get(request_id)
            if self._closed or pending is None or pending.completed.is_set():
                return False
            pending.approved = approved
            pending.completed.set()
            return True

    def close(self) -> None:
        """Encerra o canal negando todos os pedidos ainda pendentes."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            for pending in self._pending.values():
                pending.approved = False
                pending.completed.set()

    @property
    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending)


__all__ = [
    "ApprovalBrokerClosedError",
    "ApprovalRequest",
    "ForegroundApprovalBroker",
]
