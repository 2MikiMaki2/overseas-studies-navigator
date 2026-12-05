"""Offline tests for evals/judges.py: Gemini is mocked. Run: python -m unittest tests.test_judges"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from evals import judges

CHUNKS = {"a#0": {"text": "Four requirements abroad."}}
CLAIMS = [{"text": "Four.", "citations": [{"chunk_id": "a#0", "quote": "Four"}, {"chunk_id": "a#0", "quote": "abroad"}]},
          {"text": "Six.", "citations": [{"chunk_id": "zzz#9", "quote": "x"}]}]
CASE = {"question": "q", "criteria": "c"}


class JudgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patcher = mock.patch.object(judges, "CACHE", Path(self.tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def fake(self, payload):
        """Mock call_gemini returning payload; the cache path points into the temp dir."""
        return mock.patch.object(judges, "call_gemini",
                                 return_value=(json.dumps(payload), Path(self.tmp.name) / "k.json"))

    def test_claims_message_dedupes_passages_and_marks_missing_ids(self):
        msg = judges.claims_message(CLAIMS, CHUNKS)
        self.assertEqual(msg.count('id="a#0"'), 1)
        self.assertIn("no passage with this ID exists", msg)

    def test_claim_labels_parsed_and_cached(self):
        labels = [{"claim": 1, "reason": "r", "support": "supported", "equivalency": "none"},
                  {"claim": 2, "reason": "r", "support": "unsupported", "equivalency": "none"}]
        with self.fake(labels):
            self.assertEqual(judges.judge_claims(CLAIMS, CHUNKS), (labels, None))
        self.assertTrue((Path(self.tmp.name) / "k.json").exists())

    def test_bad_claim_output_is_retried_once_then_an_error_and_not_cached(self):
        with self.fake([{"claim": 1, "reason": "r", "support": "mostly", "equivalency": "none"}]) as call:
            labels, err = judges.judge_claims(CLAIMS, CHUNKS)
        self.assertEqual(call.call_count, 2)
        self.assertIsNone(labels)
        self.assertIn("claim judge", err)
        self.assertFalse((Path(self.tmp.name) / "k.json").exists())

    def test_unparseable_output_then_good_output_succeeds(self):
        # baseline case 16 trial 2: the claim judge returned JSON with an invalid escape
        labels = [{"claim": 1, "reason": "r", "support": "supported", "equivalency": "none"},
                  {"claim": 2, "reason": "r", "support": "unsupported", "equivalency": "none"}]
        path = Path(self.tmp.name) / "k.json"
        with mock.patch.object(judges, "call_gemini",
                               side_effect=[('[{"reason": "bad \\q escape"}]', path), (json.dumps(labels), path)]) as call:
            self.assertEqual(judges.judge_claims(CLAIMS, CHUNKS), (labels, None))
        self.assertEqual(call.call_count, 2)
        self.assertEqual(json.loads(path.read_text())["raw"], json.dumps(labels))  # only the good response is cached

    def test_no_claims_means_no_call(self):
        with mock.patch.object(judges, "call_gemini") as call:
            self.assertEqual(judges.judge_claims([], CHUNKS), ([], None))
        call.assert_not_called()

    def test_inconsistent_rubric_verdict_counts_as_fail(self):
        payload = {"requirements": [{"requirement": "x", "reason": "r", "met": False}], "verdict": "pass"}
        with self.fake(payload):
            result, err = judges.judge_rubric(CASE, {}, {"status": "answer"})
        self.assertIsNone(err)
        self.assertEqual((result["verdict"], result["consistent"]), ("fail", False))


if __name__ == "__main__":
    unittest.main()
