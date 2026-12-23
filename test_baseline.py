"""Offline checks using synthetic records, never published as measurements."""

import copy
import unittest
from unittest.mock import patch

import baseline as b


def example():
    cfg = b.CONFIG
    return {
        "info": {
            "language": "en",
            "environment_info": {"domain_name": "retail"},
            "git_commit": cfg["revision"],
            "agent_info": {"llm": cfg["agent_model"], "implementation": "llm_agent"},
            "user_info": {"llm": cfg["user_model"], "implementation": "user_simulator"},
            "seed": cfg["seed"], "num_trials": 3,
        },
        "simulations": [
            {"task_id": tid, "trial": trial, "reward_info": {"reward": 1},
             "termination_reason": "user_stop", "messages": [{"content": "private"}]}
            for tid in cfg["baseline"]["tasks"] for trial in range(3)
        ],
    }


class BaselineTests(unittest.TestCase):
    def test_preview_is_offline(self):
        with patch("sys.argv", ["baseline.py", "smoke"]), patch("builtins.print"), \
                patch("baseline.prepare") as prepare, patch("subprocess.run") as run:
            b.main()
            prepare.assert_not_called()
            run.assert_not_called()

    def test_profiles(self):
        for name, n, trials in [("smoke", 5, 1), ("baseline", 10, 3)]:
            cmd = b.command(name)
            self.assertEqual(len(set(b.CONFIG[name]["tasks"])), n)
            self.assertEqual(cmd[cmd.index("--num-trials") + 1], str(trials))
            self.assertIn("--dry-run", cmd)
            self.assertNotIn("--dry-run", b.command(name, dry_run=False))
            self.assertEqual(cmd[cmd.index("--task-split-name") + 1], "train")
        self.assertLess(set(b.CONFIG["smoke"]["tasks"]), set(b.CONFIG["baseline"]["tasks"]))

    def test_one_failure_and_no_dialogue_export(self):
        data = example()
        data["simulations"][0]["reward_info"]["reward"] = 0
        report = b.summarize(data, "baseline")
        self.assertEqual(report["success_rate"], 29 / 30)
        self.assertEqual(report["all_trials_pass_rate"], 9 / 10)
        self.assertNotIn("private", str(report))

    def test_incomplete_scores(self):
        data = example()
        rows = data["simulations"]
        rows[0]["termination_reason"] = "infrastructure_error"
        rows[0]["reward_info"]["reward"] = 0
        rows[1]["reward_info"] = None
        rows.pop()
        report = b.summarize(data, "baseline")
        self.assertEqual(report["failed"], 0)
        self.assertEqual(len(report["infrastructure_errors"]), 1)
        self.assertEqual((report["unscored"], report["missing"]), (1, 1))
        self.assertIsNone(report["success_rate"])
        self.assertIsNone(report["all_trials_pass_rate"])

    def test_duplicate_or_unknown_trial(self):
        for change in [{"trial": 1}, {"trial": -1}, {"task_id": "not-in-plan"}]:
            data = example()
            data["simulations"][0].update(change)
            with self.assertRaises(ValueError):
                b.summarize(data, "baseline")

    def test_metadata_mismatch(self):
        data = example()
        for key, value in [("num_trials", 2), ("language", "zh"), ("seed", 42)]:
            other = copy.deepcopy(data)
            other["info"][key] = value
            with self.assertRaises(ValueError):
                b.summarize(other, "baseline")


if __name__ == "__main__":
    unittest.main()
