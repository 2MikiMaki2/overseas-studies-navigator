"""Offline tests for the Streamlit app and its pipeline hooks (no model calls). Run: python -m unittest tests.test_app"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from navigator import pipeline
from navigator.render import chunks_index, render
from tests.test_loop import ANSWER, CIT, FakeGen, check
from tests.test_relevance import LABELS, THREE

APP = str(Path(__file__).resolve().parent.parent / "app.py")
REAL_RUN = pipeline.run


def run_pipeline(directory, outputs=(ANSWER,), verdicts=("pass",), **kwargs):
    return pipeline.run("What is the minimum GPA?", {"major": "Cognitive Science"}, trace_dir=directory,
                        generate=FakeGen(*outputs), check=check(*verdicts), verify=True, **kwargs)[0]


class HookTests(unittest.TestCase):
    def test_on_stage_and_source_leave_the_trace_unchanged(self):
        stages = []
        with tempfile.TemporaryDirectory() as d:
            plain = run_pipeline(d, (ANSWER, ANSWER), ("fail", "pass"))
            hooked = run_pipeline(d, (ANSWER, ANSWER), ("fail", "pass"), on_stage=stages.append)
            from_app = run_pipeline(d, (ANSWER, ANSWER), ("fail", "pass"), source="app")
        self.assertEqual(stages, ["retrieving", "generating", "verifying", "revising", "verifying"])
        for t in (plain, hooked, from_app):
            del t["run_id"], t["timestamp"]
        self.assertEqual(plain, hooked)
        self.assertNotIn("source", plain)  # eval and CLI traces keep the old fields
        self.assertEqual(from_app.pop("source"), "app")
        self.assertEqual(plain, from_app)

    def test_unverified_abstention_is_not_called_not_found_and_counts_real_passages(self):
        with tempfile.TemporaryDirectory() as d:
            t = run_pipeline(d, (ANSWER,) * 3, ("fail",) * 3)
        t["config"]["k"] = 3  # bm25+emb retrieves more than k
        text = render(t, chunks_index())
        self.assertIn("Couldn't verify an answer (checked 8 passages", text)
        self.assertNotIn("Not found in sources", text)


class AppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.calls = []

    def app(self, outputs=(ANSWER,), verdicts=("pass",), checker=None, labels=None):
        def fake_run(question, profile, **kwargs):
            self.calls.append((question, profile, kwargs))
            sorting = dict(sort_claims=True, label=lambda q, p, claims: {
                "labels": labels, "error": None, "usage": [], "version": "test", "duration_ms": 0}) if labels else {}
            return REAL_RUN(question, profile, trace_dir=self.tmp.name, generate=FakeGen(*outputs),
                            check=checker or check(*verdicts), verify=True, source=kwargs["source"],
                            on_stage=kwargs["on_stage"], **sorting)

        for patch in (mock.patch.object(pipeline, "run", fake_run),
                      mock.patch.object(pipeline, "ROOT", Path(self.tmp.name)),  # profile.json goes here
                      mock.patch.object(pipeline, "git_state", lambda: (None, None))):
            patch.start()
            self.addCleanup(patch.stop)
        at = AppTest.from_file(APP, default_timeout=30).run()
        self.assertFalse(at.exception)
        return at

    def submit(self, at, question="What is the minimum GPA?"):
        at.text_area[0].input(question)
        at.button[0].click().run()
        self.assertFalse(at.exception)
        return " ".join(str(e.value) for kind in ("markdown", "info", "warning", "error", "caption") for e in at.get(kind))

    def test_only_submit_runs_the_pipeline_and_the_answer_survives_reruns(self):
        at = self.app()
        self.assertEqual(self.calls, [])
        self.assertIn("The minimum GPA is 3.0.", self.submit(at))
        at.sidebar.text_input[0].input("Cognitive Science").run()
        at.run()
        self.assertEqual(len(self.calls), 1)
        self.assertTrue(any("The minimum GPA is 3.0." in m.value for m in at.markdown))
        kwargs = self.calls[0][2]
        self.assertEqual(kwargs["source"], "app")
        self.assertEqual({k: kwargs[k] for k in pipeline.PRODUCT}, pipeline.PRODUCT)
        saved = json.loads((Path(self.tmp.name) / "profile.json").read_text())
        self.assertEqual(saved["major"], "Cognitive Science")

    def test_verifier_unavailable_shows_no_claim(self):
        text = self.submit(self.app(verdicts=("unavailable",)))
        self.assertIn("Couldn't verify an answer right now", text)
        self.assertNotIn("The minimum GPA is 3.0.", text)

    def test_abstention_and_failed_verification_read_differently(self):
        abstain = {"status": "abstain", "gaps": ["Housing prices are not stated."]}
        self.assertIn("Not found in sources", self.submit(self.app(outputs=(abstain,))))
        text = self.submit(self.app(outputs=(ANSWER,) * 3, verdicts=("fail",) * 3))
        self.assertIn("Couldn't verify an answer.", text)
        self.assertNotIn("The minimum GPA is 3.0.", text)

    def test_related_courses_conflicts_clarify_and_decline_render(self):
        cid = CIT[0]["chunk_id"]
        rich = {**ANSWER, "status": "answer", "gaps": ["A gap."], "conflicts": [{"topic": "GPA", "chunk_ids": [cid, cid]}],
                "related_courses": [{"usc_course": "USC X", "usc_chunk_id": cid, "host_course": "HOST Y",
                                     "host_chunk_id": cid}]}
        text = self.submit(self.app(outputs=(rich,)))
        for expected in ("This is not an approved equivalency.", "USC: USC X", "Host: HOST Y",
                         "These sources may disagree", "A gap."):
            self.assertIn(expected, text)
        clarify = {"status": "clarify", "clarifying_question": "What is your major?"}
        self.assertIn("What is your major?", self.submit(self.app(outputs=(clarify,))))
        decline = {"status": "decline", "declined": "Advisors decide."}
        self.assertIn("Advisors decide.", self.submit(self.app(outputs=(decline,))))


    def test_direct_claims_first_then_context_and_unrelated_collapsed(self):
        at = self.app(outputs=(THREE,), labels=LABELS)
        self.submit(at)
        self.assertEqual(at.expander[0].label, "Other facts, not about your question (1)")
        self.assertIn("Unrelated.", " ".join(m.value for m in at.expander[0].markdown))
        shown = [m.value for m in at.markdown if m.value.startswith("- ") and "Unrelated." not in m.value]
        self.assertEqual([c.split(" ")[1] for c in shown], ["Direct.", "Context."])  # direct first, context visible
        self.assertIn("3. Sorting", " ".join(m.value for m in at.expander[1].markdown))

    def test_no_direct_claim_says_so_and_shows_everything(self):
        text = self.submit(self.app(outputs=(THREE,), labels=[{**x, "relevance": "context"} for x in LABELS]))
        self.assertIn("None of the verified claims answers your question directly", text)
        self.assertIn("Unrelated.", text)

    def gaps_log(self):
        path = Path(self.tmp.name) / "traces" / "candidate_gaps.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_gaps_log_records_each_kind_once(self):
        self.submit(self.app())  # a full answer: nothing missing, nothing logged
        self.assertEqual(self.gaps_log(), [])
        abstain = {"status": "abstain", "gaps": ["No price."]}
        for outputs, verdicts in (((abstain,), ("pass",)), (({**ANSWER, "gaps": ["No date."]},), ("pass",)),
                                  ((ANSWER,) * 3, ("fail",) * 3), ((ANSWER,), ("unavailable",))):
            at = self.app(outputs=outputs, verdicts=verdicts)
            self.submit(at)
            at.run()  # a rerun must not log again
        self.assertEqual([e["kind"] for e in self.gaps_log()], ["not_found", "partial", "failed_verification"])
        self.assertEqual(self.gaps_log()[0]["gaps"], ["No price."])

    def test_panel_labels_rejected_claims_and_lists_passages(self):
        def reject_then_pass(parsed, passages, seen=[]):
            seen.append(1)
            ok = len(seen) > 1
            return {"passed": ok, "problems": [] if ok else ["Claim 1: no"], "usage": [], "duration_ms": 2000,
                    "claims": [{"claim": 1, "passed": ok, "deterministic": [], "reason": "Because.",
                                "support": "supported" if ok else "unsupported"}]}
        at = self.app(outputs=(ANSWER, ANSWER), checker=reject_then_pass)
        text = self.submit(at)
        self.assertEqual(at.expander[0].label, "How this answer was made")
        self.assertIn("Rejected, not part of the answer (unsupported)", text)
        self.assertIn("Passed (supported)", text)
        self.assertEqual([m.value for m in at.metric], ["1", "0 s", "4 s", "$0.020"])
        self.assertEqual(len(at.dataframe[0].value), 8)

    def test_conflict_shows_links_but_not_the_unverified_description(self):
        cid = "sta-maastricht-cpa#page-4-1"
        conflict = {**ANSWER, "conflicts": [{"topic": "UNCHECKED PROSE", "chunk_ids": [cid, CIT[0]["chunk_id"]]}]}
        text = self.submit(self.app(outputs=(conflict,)))
        self.assertNotIn("UNCHECKED PROSE", text)
        self.assertIn("[Maastricht Course Pre-Approval form](http", text)  # readable name, linked


if __name__ == "__main__":
    unittest.main()
