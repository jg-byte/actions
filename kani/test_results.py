# SPDX-License-Identifier: GPL-3.0-only

import unittest

from results import verify


def completed():
    return {
        "run_state": "COMPLETE",
        "harness_selection": {"unmatched_filters": [], "matched_count": 1},
        "summary": {"total": 1, "successful": 1, "covers_total": 1, "covers_satisfied": 1},
        "harnesses": [
            {
                "name": "proof",
                "outcome": {"kind": "COMPLETED", "verdict": "SUCCESS"},
                "covers": {"total": 1, "satisfied": ["witness"]},
            }
        ],
    }


class VerificationTests(unittest.TestCase):
    def test_complete_run(self):
        self.assertIn("Verified 1", verify(completed()))

    def test_incomplete_run(self):
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            verify({"run_state": "INCOMPLETE"})

    def test_every_filter_must_match(self):
        report = completed()
        report["harness_selection"]["unmatched_filters"] = ["other"]
        with self.assertRaisesRegex(ValueError, "Unmatched"):
            verify(report)

    def test_empty_selection_is_not_a_pass(self):
        report = completed()
        report["harness_selection"]["matched_count"] = 0
        report["harnesses"] = []
        report["summary"] = dict.fromkeys(report["summary"], 0)
        with self.assertRaises(ValueError):
            verify(report)

    def test_summary_must_match_harness_results(self):
        for key in completed()["summary"]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                report = completed()
                report["summary"][key] = 0
                verify(report)

    def test_timed_out_harness(self):
        report = completed()
        report["harnesses"][0]["outcome"] = {"kind": "TIMEOUT"}
        with self.assertRaisesRegex(ValueError, "Unverified harness proof"):
            verify(report)

    def test_cover_requires_a_witness(self):
        report = completed()
        report["harnesses"][0]["covers"]["satisfied"] = []
        with self.assertRaisesRegex(ValueError, "Unsatisfied cover goals in proof"):
            verify(report)
