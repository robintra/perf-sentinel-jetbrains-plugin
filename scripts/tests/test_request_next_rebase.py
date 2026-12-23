import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "ci/request-next-rebase.py"
spec = importlib.util.spec_from_file_location("request_next_rebase", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def pull(number, behind=True, failed=False, matured=True, automerge=True):
    return {"number": number, "behind": behind, "failed": failed, "matured": matured, "automerge": automerge}


class NextRebaseTests(unittest.TestCase):
    def test_picks_only_the_oldest_outdated_pull_request(self):
        self.assertEqual(1, module.next_rebase([pull(2), pull(1)]))

    def test_waits_while_an_up_to_date_pull_request_can_still_merge(self):
        self.assertIsNone(module.next_rebase([pull(1, behind=False), pull(2)]))

    def test_moves_past_a_pull_request_that_fails_on_current_main(self):
        self.assertEqual(2, module.next_rebase([pull(1, behind=False, failed=True), pull(2)]))

    def test_prefers_matured_then_automerged(self):
        self.assertEqual(3, module.next_rebase([pull(1, matured=False), pull(2, automerge=False), pull(3)]))

    def test_any_red_check_fails_a_pull_request_but_a_pending_one_does_not(self):
        self.assertTrue(module.has_failed([{"conclusion": "success"}, {"conclusion": "failure"}]))
        self.assertFalse(module.has_failed([{"conclusion": c} for c in (None, "success", "neutral", "skipped")]))

    def test_hourly_runs_wait_for_a_matured_pull_request_that_can_progress(self):
        self.assertTrue(module.can_progress([pull(1, matured=False), pull(2)]))
        self.assertTrue(module.can_progress([pull(1, behind=False)]))
        self.assertTrue(module.can_progress([pull(1, failed=True)]))
        for stuck in (pull(1, matured=False), pull(1, automerge=False), pull(1, behind=False, failed=True)):
            self.assertFalse(module.can_progress([stuck]))

    def test_nothing_to_do(self):
        self.assertIsNone(module.next_rebase([]))


if __name__ == "__main__":
    unittest.main()
