"""Testes concorrentes determinísticos para a fila serial de tarefas."""

import threading
import unittest

from lz_ai.task_queue import (
    SerialTaskQueue,
    TaskEventKind,
    TaskQueueClosedError,
)


class SerialTaskQueueTests(unittest.TestCase):
    def test_runs_tasks_in_order_and_only_one_at_a_time(self):
        queue = SerialTaskQueue(max_pending=2)
        gate = threading.Event()
        active = 0
        maximum_active = 0
        guard = threading.Lock()
        order = []

        def operation(number):
            def run(cancel):
                nonlocal active, maximum_active
                with guard:
                    active += 1
                    maximum_active = max(maximum_active, active)
                if number == 1:
                    gate.wait(timeout=2)
                order.append(number)
                with guard:
                    active -= 1
                return number * 10
            return run

        try:
            self.assertTrue(queue.submit("one", operation(1)))
            first = queue.get_event(timeout=1)
            self.assertEqual(first.kind, TaskEventKind.STARTED)
            self.assertTrue(queue.submit("two", operation(2)))
            gate.set()
            events = [queue.get_event(timeout=1) for _ in range(3)]
            self.assertEqual(
                [(event.task_id, event.kind) for event in events],
                [
                    ("one", TaskEventKind.SUCCEEDED),
                    ("two", TaskEventKind.STARTED),
                    ("two", TaskEventKind.SUCCEEDED),
                ],
            )
            self.assertEqual(order, [1, 2])
            self.assertEqual(maximum_active, 1)
        finally:
            gate.set()
            queue.close()

    def test_rejects_new_task_when_pending_capacity_is_full(self):
        queue = SerialTaskQueue(max_pending=1)
        gate = threading.Event()
        started = threading.Event()

        def blocking(cancel):
            started.set()
            gate.wait(timeout=2)

        try:
            self.assertTrue(queue.submit("active", blocking))
            self.assertEqual(queue.get_event(timeout=1).kind, TaskEventKind.STARTED)
            self.assertTrue(queue.submit("pending", lambda cancel: None))
            self.assertFalse(queue.submit("overflow", lambda cancel: None))
        finally:
            gate.set()
            queue.close()

    def test_cancel_active_is_cooperative(self):
        queue = SerialTaskQueue()
        observed = threading.Event()

        def operation(cancel):
            cancel.wait(timeout=2)
            observed.set()
            return "stopped"

        try:
            self.assertTrue(queue.submit("cancel-me", operation))
            self.assertEqual(queue.get_event(timeout=1).kind, TaskEventKind.STARTED)
            self.assertTrue(queue.cancel_active())
            event = queue.get_event(timeout=1)
            self.assertEqual(event.kind, TaskEventKind.CANCELLED)
            self.assertTrue(observed.is_set())
        finally:
            queue.close()


    def test_cancelled_task_that_raises_is_not_reported_as_failure(self):
        queue = SerialTaskQueue()
        try:
            def operation(cancel):
                cancel.wait(timeout=2)
                raise RuntimeError("cancelled by caller")
            queue.submit("cancel-raises", operation)
            self.assertEqual(queue.get_event(timeout=1).kind, TaskEventKind.STARTED)
            self.assertTrue(queue.cancel_active())
            event = queue.get_event(timeout=1)
            self.assertEqual(event.kind, TaskEventKind.CANCELLED)
            self.assertIsNone(event.error)
        finally:
            queue.close()

    def test_cancel_pending_reports_cancelled_without_running(self):
        queue = SerialTaskQueue(max_pending=2)
        gate = threading.Event()
        started = threading.Event()
        ran = []

        def blocking(cancel):
            started.set()
            gate.wait(timeout=2)

        try:
            queue.submit("active", blocking)
            queue.get_event(timeout=1)
            queue.submit("pending", lambda cancel: ran.append(True))
            self.assertEqual(queue.cancel_pending(), 1)
            event = queue.get_event(timeout=1)
            self.assertEqual((event.task_id, event.kind), ("pending", TaskEventKind.CANCELLED))
            gate.set()
            queue.get_event(timeout=1)  # active task completion
            self.assertEqual(ran, [])
        finally:
            gate.set()
            queue.close()

    def test_task_errors_are_reported_and_worker_survives(self):
        queue = SerialTaskQueue()
        try:
            queue.submit("bad", lambda cancel: (_ for _ in ()).throw(RuntimeError("boom")))
            self.assertEqual(queue.get_event(timeout=1).kind, TaskEventKind.STARTED)
            failed = queue.get_event(timeout=1)
            self.assertEqual(failed.kind, TaskEventKind.FAILED)
            self.assertEqual(failed.error, "boom")
            queue.submit("good", lambda cancel: "ok")
            self.assertEqual(queue.get_event(timeout=1).kind, TaskEventKind.STARTED)
            succeeded = queue.get_event(timeout=1)
            self.assertEqual(succeeded.result, "ok")
        finally:
            queue.close()

    def test_close_without_cancelling_runs_pending_tasks_before_exit(self):
        queue = SerialTaskQueue(max_pending=1)
        gate = threading.Event()
        ran = []

        def blocking(cancel):
            gate.wait(timeout=2)

        try:
            queue.submit("active", blocking)
            queue.get_event(timeout=1)
            queue.submit("pending", lambda cancel: ran.append("done"))
            closer = threading.Thread(
                target=lambda: queue.close(wait=True, cancel_pending=False)
            )
            closer.start()
            gate.set()
            closer.join(timeout=2)
            self.assertFalse(closer.is_alive())
            self.assertEqual(ran, ["done"])
        finally:
            gate.set()
            queue.close()

    def test_closed_queue_rejects_submissions(self):
        queue = SerialTaskQueue()
        queue.close()
        with self.assertRaises(TaskQueueClosedError):
            queue.submit("late", lambda cancel: None)

    def test_requires_positive_pending_capacity(self):
        with self.assertRaises(ValueError):
            SerialTaskQueue(max_pending=0)


if __name__ == "__main__":
    unittest.main()
