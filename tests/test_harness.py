"""Offline test: infrastructure failures are unscored, not failed. Run: python -m unittest tests.test_harness"""
import unittest
from unittest import mock

from evals import harness


class HarnessTests(unittest.TestCase):
    def test_generator_error_is_unscored_and_not_judged(self):
        trace = {"outcome": "generator_error", "generator_error": "is_error=True: usage limit", "parsed": None}
        with mock.patch.object(harness, "judge_claims") as jc, mock.patch.object(harness, "judge_rubric") as jr:
            result = harness.evaluate({"accepted_status": ["answer"], "key_chunks": []}, trace, {})
        self.assertIsNone(result["scores"]["case_pass"])
        self.assertIn("usage limit", result["details"]["unscored"])
        jc.assert_not_called()
        jr.assert_not_called()

    def test_verifier_unavailable_is_unscored_and_not_judged(self):
        trace = {"outcome": "verifier_unavailable", "generator_error": None, "parsed": None,
                 "verifier": [{"error": "VerifierUnavailable: 503"}]}
        with mock.patch.object(harness, "judge_claims") as jc, mock.patch.object(harness, "judge_rubric") as jr:
            result = harness.evaluate({"accepted_status": ["answer"], "key_chunks": []}, trace, {})
        self.assertIsNone(result["scores"]["case_pass"])
        self.assertIn("503", result["details"]["unscored"])
        jc.assert_not_called(), jr.assert_not_called()

    def test_invalid_output_still_fails(self):
        trace = {"outcome": "invalid_output", "parsed": None, "retrieved": []}
        result = harness.evaluate({"accepted_status": ["answer"], "key_chunks": []}, trace, {})
        self.assertEqual(result["scores"]["case_pass"], 0)


if __name__ == "__main__":
    unittest.main()
