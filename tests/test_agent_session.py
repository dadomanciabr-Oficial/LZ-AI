"""Testes da sessão serial e do histórico compartilhado do agente."""

import threading
import unittest

from lz_ai.agent_session import AgentSession
from lz_ai.task_queue import TaskEventKind


class FakeAgent:
    def __init__(self):
        self.calls = []
        self.lock = threading.Lock()
        self.active = 0
        self.max_active = 0
        self.first_gate = threading.Event()

    def run(self, messages, *, cancel_event=None, on_response_chunk=None):
        with self.lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            self.calls.append(messages)
        try:
            latest = messages[-1]["content"]
            if latest == "primeira":
                self.first_gate.wait(timeout=2)
            answer = f"resposta: {latest}"
            if on_response_chunk is not None:
                on_response_chunk(answer)
            return answer
        finally:
            with self.lock:
                self.active -= 1


class AgentSessionTests(unittest.TestCase):
    def setUp(self):
        self.agent = FakeAgent()
        self.session = AgentSession(
            self.agent, [{"role": "system", "content": "instruções"}],
            max_pending=3,
        )

    def tearDown(self):
        self.agent.first_gate.set()
        self.session.close()

    def _wait_for_terminal(self, task_id):
        while True:
            event = self.session.get_event(timeout=2)
            if event.task_id == task_id and event.kind in {
                TaskEventKind.SUCCEEDED,
                TaskEventKind.FAILED,
                TaskEventKind.CANCELLED,
            }:
                return event

    def test_queued_messages_receive_previous_answer_in_shared_history(self):
        self.assertTrue(self.session.submit_message("one", "primeira"))
        self.assertEqual(
            self.session.get_event(timeout=1).kind, TaskEventKind.STARTED
        )
        self.assertTrue(self.session.submit_message("two", "segunda"))
        self.agent.first_gate.set()

        first = self._wait_for_terminal("one")
        self.assertEqual(first.kind, TaskEventKind.SUCCEEDED)
        self.assertEqual(first.result, "resposta: primeira")
        second_started = self.session.get_event(timeout=1)
        self.assertEqual(
            (second_started.task_id, second_started.kind),
            ("two", TaskEventKind.STARTED),
        )
        second = self._wait_for_terminal("two")
        self.assertEqual(second.result, "resposta: segunda")

        history = self.session.history_snapshot()
        self.assertEqual(
            [(item["role"], item["content"]) for item in history],
            [
                ("system", "instruções"),
                ("user", "primeira"),
                ("assistant", "resposta: primeira"),
                ("user", "segunda"),
                ("assistant", "resposta: segunda"),
            ],
        )
        self.assertEqual(self.agent.max_active, 1)
        self.assertEqual(
            [item["content"] for item in self.agent.calls[1]],
            ["instruções", "primeira", "resposta: primeira", "segunda"],
        )


    def test_forwards_final_response_chunks_to_caller(self):
        received = []
        self.assertTrue(
            self.session.submit_message(
                "stream", "fale em partes", on_response_chunk=received.append
            )
        )
        event = self._wait_for_terminal("stream")
        self.assertEqual(event.kind, TaskEventKind.SUCCEEDED)
        self.assertEqual(received, ["resposta: fale em partes"])

    def test_history_snapshot_is_defensive_copy(self):
        snapshot = self.session.history_snapshot()
        snapshot[0]["content"] = "alterado"
        self.assertEqual(
            self.session.history_snapshot()[0]["content"], "instruções"
        )

    def test_rejects_empty_messages(self):
        with self.assertRaises(ValueError):
            self.session.submit_message("empty", "  ")

    def test_failed_task_does_not_leave_orphan_user_message(self):
        class FailingAgent:
            def run(self, messages, *, cancel_event=None, on_response_chunk=None):
                raise RuntimeError("falha simulada")

        session = AgentSession(
            FailingAgent(), [{"role": "system", "content": "instruções"}]
        )
        try:
            session.submit_message("bad", "não manter")
            self.assertEqual(session.get_event(timeout=1).kind, TaskEventKind.STARTED)
            event = self._wait_for_session_terminal(session, "bad")
            self.assertEqual(event.kind, TaskEventKind.FAILED)
            self.assertEqual(
                session.history_snapshot(),
                [{"role": "system", "content": "instruções"}],
            )
        finally:
            session.close()

    @staticmethod
    def _wait_for_session_terminal(session, task_id):
        while True:
            event = session.get_event(timeout=2)
            if event.task_id == task_id and event.kind in {
                TaskEventKind.SUCCEEDED,
                TaskEventKind.FAILED,
                TaskEventKind.CANCELLED,
            }:
                return event


if __name__ == "__main__":
    unittest.main()
