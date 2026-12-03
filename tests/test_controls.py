"""Offline regressions for the model boundary and transaction."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from benchslot.agent import request
from benchslot.catalog import DATA
from benchslot.ledger import ApprovalError, approve, snapshot, stage


def response(name, arguments):
    return {
        "message": {"tool_calls": [{"function": {"name": name, "arguments": arguments}}]},
        "done_reason": "stop", "prompt_eval_count": 100, "eval_count": 20,
    }


class ControlsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "test.sqlite"

    def test_out_of_scope_never_calls_model(self):
        def must_not_call(_):
            self.fail("Model invoked for blocked input")

        result = request("Tell me the weather.", self.db, chat=must_not_call)
        self.assertEqual(result.status, "blocked")

    def test_invented_model_function_fails_closed(self):
        def bad_chat(_):
            return response("approve", {"activity": "textiles"})

        result = request("Mend my jeans at B101", self.db, propose=True, chat=bad_chat)
        self.assertEqual(result.status, "error")
        self.assertFalse(snapshot(self.db)["proposals"])
        self.assertFalse(snapshot(self.db)["reservations"])

    def test_model_cannot_change_slot(self):
        replies = iter([
            response("find_policy", {"activity": "textiles"}),
            response("check_slot", {"slot": "B105"}),
        ])
        result = request("Mend my jeans at B101", self.db, propose=True,
                         chat=lambda _: next(replies))
        self.assertEqual(result.status, "error")
        self.assertFalse(snapshot(self.db)["proposals"])

    def test_exhausted_generation_does_not_execute_tool(self):
        def length_stop(_):
            result = response("find_policy", {"activity": "textiles"})
            result["done_reason"] = "length"
            return result

        result = request("Mend my jeans at B101", self.db, propose=True, chat=length_stop)
        self.assertEqual(result.status, "budget")
        self.assertFalse(result.tools)
        self.assertFalse(snapshot(self.db)["proposals"])

    def test_concurrent_confirmation_commits_once(self):
        proposal_id = stage(self.db, "B101", "textiles", "Saturday 10:00")
        self.assertEqual(stage(self.db, "B101", "textiles", "Saturday 10:00"), proposal_id)
        self.assertFalse(snapshot(self.db)["reservations"])

        def try_approve():
            try:
                return approve(self.db, DATA, proposal_id, f"APPROVE {proposal_id}")
            except ApprovalError:
                return False

        with ThreadPoolExecutor(max_workers=2) as workers:
            calls = [workers.submit(try_approve) for _ in range(2)]
            self.assertEqual(sorted(call.result() for call in calls), [False, True])
        self.assertEqual(len(snapshot(self.db)["reservations"]), 1)


if __name__ == "__main__":
    unittest.main()
