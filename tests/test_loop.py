"""Offline tests for the Exp 1 verify -> revise loop in navigator/pipeline.py: generator and verifier are mocked.
Run: python -m unittest tests.test_loop"""
import json
import tempfile
import unittest

from navigator import pipeline, prompts, verifier

CIT = [{"chunk_id": "osp-faq#is-there-a-minimum-required-gpa-0", "quote": "3.0"}]
ANSWER = {"status": "answer", "claims": [{"text": "The minimum GPA is 3.0.", "citations": CIT}]}


class FakeGen:
    """Returns the given outputs in order (dict -> JSON, str as is) and records each user message."""
    def __init__(self, *outputs):
        self.outputs, self.messages = list(outputs), []

    def __call__(self, system, user):
        self.messages.append(user)
        out = self.outputs.pop(0)
        error = out if isinstance(out, Exception) else None
        raw = "" if error else (out if isinstance(out, str) else json.dumps(out))
        return dict(raw_output=raw, model_reported=["claude-sonnet-5-5"], usage={"input_tokens": 1}, cost_usd=0.01,
                    duration_ms=100, error=str(error) if error else None)


def check(*results):
    """Fake verifier returning pass/fail results in order (or raising VerifierUnavailable)."""
    results = list(results)

    def fake(parsed, passages):
        r = results.pop(0)
        if r == "unavailable":
            raise verifier.VerifierUnavailable("503")
        return {"passed": r == "pass", "claims": [], "problems": [] if r == "pass" else ["Claim 1: not supported"],
                "calls": 1, "usage": [{"prompt_token_count": 10}], "duration_ms": 50}
    return fake


class LoopTests(unittest.TestCase):
    def run_loop(self, gen, fake_check=None, verify=True):
        with tempfile.TemporaryDirectory() as d:
            trace, _ = pipeline.run("What is the minimum GPA?", {"major": "Cognitive Science"}, generate=gen,
                                    trace_dir=d, verify=verify, check=fake_check or check())
        return trace

    def test_verify_off_is_the_baseline(self):
        gen = FakeGen(ANSWER)
        t = self.run_loop(gen, verify=False)
        self.assertEqual((t["outcome"], t["revisions"], t["verifier"], t["attempts"]), ("answer", 0, None, None))
        self.assertFalse(t["config"]["verifier"])
        self.assertNotIn("verifier_model", t["config"])

    def test_passes_first_time(self):
        t = self.run_loop(FakeGen(ANSWER), check("pass"))
        self.assertEqual((t["outcome"], t["revisions"], t["parsed"], t["unverified_abstention"]),
                         ("answer", 0, t["attempts"][0]["parsed"], False))
        self.assertEqual(t["config"]["verifier_model"], verifier.MODEL)

    def test_revision_gets_problems_and_previous_output_and_costs_add_up(self):
        gen = FakeGen(ANSWER, ANSWER)
        t = self.run_loop(gen, check("fail", "pass"))
        self.assertEqual((t["outcome"], t["revisions"]), ("answer", 1))
        self.assertTrue(gen.messages[1].startswith(gen.messages[0]))  # original request kept in full
        self.assertIn("Claim 1: not supported", gen.messages[1])
        self.assertIn(json.dumps(ANSWER), gen.messages[1])
        self.assertAlmostEqual(t["cost_usd"], 0.02)
        self.assertEqual((t["duration_ms"], t["verifier_ms"], len(t["verifier_usage"])), (200, 100, 2))

    def test_still_failing_after_two_revisions_abstains_on_the_whole_answer(self):
        gen = FakeGen(ANSWER, ANSWER, ANSWER)
        t = self.run_loop(gen, check("fail", "fail", "fail"))
        self.assertEqual((t["outcome"], t["revisions"], len(gen.messages)), ("abstain", 2, 3))
        self.assertEqual(t["parsed"], pipeline.UNVERIFIED)
        self.assertTrue(t["unverified_abstention"])
        self.assertEqual(t["gaps"], pipeline.UNVERIFIED["gaps"])

    def test_invalid_output_is_revised(self):
        gen = FakeGen("not json", ANSWER)
        t = self.run_loop(gen, check("pass"))
        self.assertEqual((t["outcome"], t["revisions"]), ("answer", 1))
        self.assertIn("not valid", gen.messages[1])
        self.assertIsNone(t["verifier"][0])

    def test_verifier_unavailable_shows_nothing(self):
        t = self.run_loop(FakeGen(ANSWER), check("unavailable"))
        self.assertEqual((t["outcome"], t["parsed"], t["gaps"]), ("verifier_unavailable", None, []))
        self.assertIn("503", t["verifier"][0]["error"])

    def test_prompt_version_selects_the_system_prompt_for_every_attempt(self):
        seen = []
        gen = FakeGen(ANSWER, ANSWER)
        def spy(system, user):
            seen.append(system)
            return gen(system, user)
        with tempfile.TemporaryDirectory() as d:
            t, _ = pipeline.run("q", {}, generate=spy, trace_dir=d, verify=True, check=check("fail", "pass"),
                                prompt_version="v1-gaps")
        self.assertEqual(t["config"]["prompt_version"], "v1-gaps")
        self.assertEqual(seen, [prompts.SYSTEM_PROMPTS["v1-gaps"]] * 2)
        self.assertIn('never in "claims"', seen[0])

    def test_trace_records_hybrid_retrieval_and_fallback(self):
        chunks = pipeline.get_retriever().chunks[:3]

        class Fake:
            def __init__(self, info):
                self.chunks, self.info = chunks, info

            def retrieve(self, question, k):
                return [(0.03, c) for c in chunks], self.info
        hybrid = {"method": "hybrid", "ranks": [{"bm25": 1, "dense": 4}, {"bm25": 9, "dense": 1}, {"bm25": 2, "dense": 2}]}
        with tempfile.TemporaryDirectory() as d:
            t, _ = pipeline.run("q", {}, generate=FakeGen(ANSWER), trace_dir=d, retriever=Fake(hybrid), retrieval="hybrid")
            self.assertEqual((t["config"]["retrieval"], t["retrieved"][1]["dense"], t["retrieval_error"]), ("hybrid", 1, None))
            self.assertEqual(t["config"]["rrf_k"], 60)
            t, _ = pipeline.run("q", {}, generate=FakeGen(ANSWER), trace_dir=d, retriever=Fake(
                {"method": "bm25-fallback", "error": "503"}), retrieval="hybrid")
            self.assertEqual((t["config"]["retrieval"], t["retrieval_error"]), ("bm25-fallback", "503"))
            self.assertNotIn("dense", t["retrieved"][0])

    def test_generator_error_during_revision(self):
        t = self.run_loop(FakeGen(ANSWER, RuntimeError("usage limit")), check("fail"))
        self.assertEqual((t["outcome"], t["revisions"], t["parsed"]), ("generator_error", 1, None))
        self.assertIn("usage limit", t["generator_error"])


if __name__ == "__main__":
    unittest.main()
