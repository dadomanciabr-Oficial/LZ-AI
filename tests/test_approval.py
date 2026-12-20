"""Testes do canal de aprovação em primeiro plano."""

import queue
import threading
import unittest

from lz_ai.approval import (
    ApprovalBrokerClosedError,
    ForegroundApprovalBroker,
)


class ForegroundApprovalBrokerTests(unittest.TestCase):
    def test_worker_waits_until_foreground_explicitly_approves(self):
        broker = ForegroundApprovalBroker()
        result = []
        finished = threading.Event()

        def worker():
            result.append(broker.request("file_edit", "Alterar app.py", "+novo"))
            finished.set()

        thread = threading.Thread(target=worker)
        thread.start()
        try:
            request = broker.next_request(timeout=1)
            self.assertEqual(request.kind, "file_edit")
            self.assertEqual(request.summary, "Alterar app.py")
            self.assertFalse(finished.is_set())
            self.assertTrue(broker.resolve(request.request_id, True))
            self.assertTrue(finished.wait(timeout=1))
            self.assertEqual(result, [True])
        finally:
            broker.close()
            thread.join(timeout=1)

    def test_rejection_is_returned_as_false(self):
        broker = ForegroundApprovalBroker()
        result = []
        thread = threading.Thread(
            target=lambda: result.append(
                broker.request("command", "Executar testes", "python -m unittest")
            )
        )
        thread.start()
        try:
            request = broker.next_request(timeout=1)
            self.assertTrue(broker.resolve(request.request_id, False))
            thread.join(timeout=1)
            self.assertEqual(result, [False])
        finally:
            broker.close()

    def test_close_denies_pending_request_and_future_requests(self):
        broker = ForegroundApprovalBroker()
        result = []
        thread = threading.Thread(
            target=lambda: result.append(
                broker.request("file_edit", "Editar", "diff")
            )
        )
        thread.start()
        broker.next_request(timeout=1)
        broker.close()
        thread.join(timeout=1)
        self.assertEqual(result, [False])
        with self.assertRaises(ApprovalBrokerClosedError):
            broker.request("file_edit", "Outra edição", "diff")

    def test_unknown_or_duplicate_decisions_are_rejected(self):
        broker = ForegroundApprovalBroker()
        result = []
        thread = threading.Thread(
            target=lambda: result.append(broker.request("file_edit", "Editar", "diff"))
        )
        thread.start()
        try:
            request = broker.next_request(timeout=1)
            self.assertFalse(broker.resolve("id-inexistente", True))
            self.assertTrue(broker.resolve(request.request_id, True))
            self.assertFalse(broker.resolve(request.request_id, False))
            thread.join(timeout=1)
            self.assertEqual(result, [True])
        finally:
            broker.close()

    def test_invalid_request_is_rejected(self):
        broker = ForegroundApprovalBroker()
        with self.assertRaises(ValueError):
            broker.request("file_edit", "", "diff")
        broker.close()

    def test_non_boolean_decision_is_rejected(self):
        broker = ForegroundApprovalBroker()
        with self.assertRaises(ValueError):
            broker.resolve("anything", "yes")
        broker.close()


if __name__ == "__main__":
    unittest.main()
