"""Offline tests for claim relevance (Exp 5): the labeller and its place in the pipeline. No model calls.
Run: python -m unittest tests.test_relevance"""
import json
import tempfile
import time
import unittest

from navigator import pipeline, relevance
from tests.test_loop import ANSWER, CIT, FakeGen, check

THREE = {"status": "answer", "claims": [{"text": t, "citations": CIT} for t in ("Direct.", "Context.", "Unrelated.")]}
LABELS = [{"claim": 1, "relevance": "direct", "reason": "a"}, {"claim": 2, "relevance": "context", "reason": "b"},
          {"claim": 3, "relevance": "unrelated", "reason": "c"}]


def replies(*raws):
    """Fake Gemini call returning the given raw texts in order."""
    raws = list(raws)
    return lambda system, user: (raws.pop(0), {})


class LabelTests(unittest.TestCase):
    def test_labels_in_claim_order(self):
        r = relevance.label("Q?", {"major": "Cog Sci"}, THREE["claims"], call=replies(json.dumps(LABELS[::-1])))
        self.assertEqual([x["relevance"] for x in r["labels"]], ["direct", "context", "unrelated"])
        self.assertIsNone(r["error"])

    def test_bad_output_is_retried_once_then_gives_no_labels(self):
        good = relevance.label("Q?", {}, THREE["claims"], call=replies("not json", json.dumps(LABELS)))
        self.assertEqual(len(good["labels"]), 3)
        bad = relevance.label("Q?", {}, THREE["claims"], call=replies("[]", json.dumps([{**LABELS[0], "relevance": "x"}, *LABELS[1:]])))
        self.assertIsNone(bad["labels"])
        self.assertIn("unknown label", bad["error"])

    def test_message_has_question_profile_and_numbered_claims(self):
        m = relevance.message("Am I eligible?", {"major": "Cognitive Science", "gpa": None}, THREE["claims"])
        self.assertIn("Question: Am I eligible?", m)
        self.assertIn("Student profile: major: Cognitive Science", m)
        self.assertIn("Claim 3: Unrelated.", m)


def fake_label(delay=0.0):
    def label(question, profile, claims):
        time.sleep(delay)
        return {"labels": [{"claim": i, "relevance": "direct", "reason": c["text"]} for i, c in enumerate(claims, 1)],
                "error": None, "usage": [], "version": "test", "duration_ms": int(delay * 1000)}
    return label


def run(outputs, verdicts, **kwargs):
    with tempfile.TemporaryDirectory() as d:
        return pipeline.run("Q?", {"major": "Cognitive Science"}, trace_dir=d, generate=FakeGen(*outputs),
                            check=check(*verdicts), verify=True, **kwargs)[0]


class PipelineTests(unittest.TestCase):
    def test_off_by_default(self):
        t = run((ANSWER,), ("pass",), label=lambda *a: self.fail("labelled with sort_claims off"))
        self.assertIsNone(t["relevance"])
        self.assertNotIn("relevance_version", t["config"])

    def test_labels_belong_to_the_shown_attempt(self):
        revised = {"status": "answer", "claims": [{"text": "Revised.", "citations": CIT}]}
        t = run((ANSWER, revised), ("fail", "pass"), sort_claims=True, label=fake_label())
        self.assertEqual(t["relevance"]["labels"][0]["reason"], "Revised.")
        self.assertEqual(t["attempts"][0]["relevance"]["labels"][0]["reason"], ANSWER["claims"][0]["text"])

    def test_no_labels_when_nothing_verified_is_shown(self):
        self.assertIsNone(run((ANSWER,) * 3, ("fail",) * 3, sort_claims=True, label=fake_label())["relevance"])
        self.assertIsNone(run((ANSWER,), ("unavailable",), sort_claims=True, label=fake_label())["relevance"])

    def test_labelling_overlaps_the_verifier(self):
        def slow_check(parsed, passages):
            time.sleep(0.5)
            return {"passed": True, "claims": [], "problems": [], "usage": [], "duration_ms": 500}
        with tempfile.TemporaryDirectory() as d:
            t = pipeline.run("Q?", {}, trace_dir=d, generate=FakeGen(ANSWER), check=slow_check, verify=True,
                             sort_claims=True, label=fake_label(0.5))[0]
        self.assertLess(t["relevance_wait_ms"], 300)  # sequential would add the full 500 ms


if __name__ == "__main__":
    unittest.main()
