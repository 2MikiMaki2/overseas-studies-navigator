"""Offline tests: no model calls. Run: python -m unittest"""
import json
import tempfile
import unittest
from pathlib import Path

from navigator import pipeline
from navigator.render import render, chunks_index
from navigator.schema import parse_output

CIT = [{"chunk_id": "osp-faq#is-there-a-minimum-required-gpa-0", "quote": "3.0"}]
ANSWER = {"status": "answer", "claims": [{"text": "The minimum GPA is 3.0.", "citations": CIT}]}
ABSTAIN = {"status": "abstain", "claims": [], "gaps": ["Monthly rent is not stated."]}
REQUIRED = ["run_id", "timestamp", "git_commit", "git_dirty", "snapshot", "config", "model_reported", "profile",
            "question", "retrieved", "prompt", "raw_output", "parsed", "validation_error", "verifier", "revisions",
            "outcome", "gaps", "usage", "cost_usd", "duration_ms"]
CONFIG = ["k", "retrieval", "profile_filter", "verifier", "model_requested", "prompt_version"]


def fake_gen(payload):
    def gen(system, user):
        return dict(raw_output=payload if isinstance(payload, str) else json.dumps(payload),
                    model_reported=["claude-sonnet-5-5"], usage={"input_tokens": 1}, cost_usd=0.0,
                    duration_ms=1, error=None)
    return gen


class Parsing(unittest.TestCase):
    def test_plain_json(self):
        r, err = parse_output(json.dumps(ANSWER))
        self.assertIsNone(err), self.assertEqual(r.status, "answer")

    def test_fenced_json(self):
        for fence in ("```json\n%s\n```", "```\n%s\n```"):
            r, err = parse_output(fence % json.dumps(ANSWER))
            self.assertIsNone(err), self.assertEqual(r.status, "answer")

    def test_invalid_json(self):
        r, err = parse_output("Sure! Here is the answer: 3.0")
        self.assertIsNone(r), self.assertIn("invalid JSON", err)


class StatusRules(unittest.TestCase):
    def ok(self, d): self.assertIsNone(parse_output(json.dumps(d))[1])
    def bad(self, d): self.assertIsNotNone(parse_output(json.dumps(d))[1])

    def test_answer(self):
        self.ok(ANSWER)
        self.bad({"status": "answer", "claims": []})
        self.bad({"status": "answer", "claims": [{"text": "x", "citations": []}]})  # uncited claim

    def test_abstain(self):
        self.ok(ABSTAIN)
        self.bad({"status": "abstain", "claims": [], "gaps": []})
        self.bad({**ABSTAIN, "claims": ANSWER["claims"]})

    def test_clarify(self):
        self.ok({"status": "clarify", "clarifying_question": "What is your major?"})
        self.bad({"status": "clarify"})

    def test_decline(self):
        self.ok({"status": "decline", "declined": "Advisors decide.", "claims": ANSWER["claims"]})
        self.bad({"status": "decline"})

    def test_partial_answer(self):
        self.ok({**ANSWER, "gaps": ["Deadline not stated."]})

    def test_unknown_status(self):
        self.bad({"status": "maybe"})


class Pipeline(unittest.TestCase):
    def run_pipeline(self, payload):
        with tempfile.TemporaryDirectory() as d:
            trace, path = pipeline.run("What is the minimum GPA?", {"major": "Cognitive Science"},
                                       generate=fake_gen(payload), trace_dir=d)
            self.assertEqual(json.loads(Path(path).read_text())["run_id"], trace["run_id"])
        return trace

    def test_trace_has_every_field(self):
        t = self.run_pipeline(ANSWER)
        for f in REQUIRED: self.assertIn(f, t)
        for f in CONFIG: self.assertIn(f, t["config"])
        self.assertEqual(len(t["retrieved"]), 8)
        self.assertIn("Source passages", t["prompt"]["user"]), self.assertIn("ONLY", t["prompt"]["system"])
        self.assertEqual(t["outcome"], "answer")

    def test_invalid_output_keeps_raw_text(self):
        t = self.run_pipeline("not json")
        self.assertEqual(t["outcome"], "invalid_output")
        self.assertEqual(t["raw_output"], "not json"), self.assertIsNone(t["parsed"]), self.assertTrue(t["validation_error"])

    def test_generator_error(self):
        def gen(s, u): return dict(raw_output="", model_reported=None, usage=None, cost_usd=None, duration_ms=None, error="boom")
        with tempfile.TemporaryDirectory() as d:
            t, _ = pipeline.run("q", {}, generate=gen, trace_dir=d)
        self.assertEqual(t["outcome"], "generator_error"), self.assertEqual(t["generator_error"], "boom")

    def test_gaps_copied_out(self):
        self.assertEqual(self.run_pipeline(ABSTAIN)["gaps"], ABSTAIN["gaps"])


class Render(unittest.TestCase):
    def test_abstention_has_snapshot_and_checked_titles(self):
        t = self.run_trace = Pipeline().run_pipeline(ABSTAIN)
        idx = chunks_index()
        text = render(t, idx)
        self.assertIn("Not found in sources", text), self.assertIn(t["snapshot"], text)
        for r in t["retrieved"]: self.assertIn(idx[r["chunk_id"]]["title"], text)

    def test_answer_has_markers_sources_and_unknown_citation_is_safe(self):
        d = {"status": "answer", "claims": [
            {"text": "A.", "citations": CIT},
            {"text": "B.", "citations": [{"chunk_id": "nope#x-0", "quote": "q"}]}]}
        text = render(Pipeline().run_pipeline(d), chunks_index())
        self.assertIn("A. [1]", text), self.assertIn("[unknown source]", text), self.assertIn("Sources:", text)

    def test_related_courses_label(self):
        d = {**ANSWER, "related_courses": [{"usc_course": "PSYC 304L", "usc_chunk_id": CIT[0]["chunk_id"],
                                            "host_course": "SSC2062", "host_chunk_id": CIT[0]["chunk_id"]}]}
        self.assertIn("This is not an approved equivalency.", render(Pipeline().run_pipeline(d), chunks_index()))


if __name__ == "__main__":
    unittest.main()
