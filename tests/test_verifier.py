"""Offline tests for navigator/verifier.py: Gemini is mocked. Run: python -m unittest tests.test_verifier"""
import json
import unittest

from navigator import verifier

PASSAGES = {"a#0": {"text": "By default, the credit offered will be elective credit.", "title": "Academics",
                    "heading_path": ["Types of Credit"]},
            "b#0": {"text": "Number of major requirements students can fulfill abroad: Four", "title": "PSY3382 Course",
                    "heading_path": ["Guidelines", "Cognitive Science"]}}


def resp(claims, related=(), conflicts=()):
    return {"status": "answer", "claims": claims, "related_courses": list(related), "conflicts": list(conflicts),
            "gaps": [], "clarifying_question": None, "declined": None}


def claim(text, cid, quote):
    return {"text": text, "citations": [{"chunk_id": cid, "quote": quote}]}


def label(n, support="supported", equivalency="none", reason="r"):
    return {"claim": n, "reason": reason, "support": support, "equivalency": equivalency}


class FakeGemini:
    """Returns the given raw outputs in order and records each user message."""
    def __init__(self, *outputs):
        self.outputs, self.messages = list(outputs), []

    def __call__(self, system, user):
        self.messages.append(user)
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return (out if isinstance(out, str) else json.dumps(out)), {"prompt_token_count": 10}


GOOD = [claim("Elective credit is the default.", "a#0", "elective credit"), claim("Four abroad.", "b#0", "Four")]


class VerifierTests(unittest.TestCase):
    def test_all_supported_passes_and_partial_passes_but_is_recorded(self):
        gem = FakeGemini([label(1), label(2, "partial")])
        r = verifier.verify(resp(GOOD), PASSAGES, call=gem)
        self.assertTrue(r["passed"])
        self.assertEqual([c["support"] for c in r["claims"]], ["supported", "partial"])
        self.assertEqual((r["problems"], r["calls"]), ([], 1))

    def test_unsupported_or_asserted_equivalency_fails_with_the_reason(self):
        gem = FakeGemini([label(1, "unsupported", reason="no passage says this"), label(2, equivalency="asserted")])
        r = verifier.verify(resp(GOOD), PASSAGES, call=gem)
        self.assertFalse(r["passed"])
        self.assertEqual(len(r["problems"]), 2)
        self.assertIn("no passage says this", r["problems"][0])

    def test_deterministic_failures_skip_the_semantic_check_for_that_claim(self):
        claims = [claim("Not seen.", "zzz#1", "x"), claim("Bad quote.", "a#0", "major credit"), GOOD[1]]
        gem = FakeGemini([label(3)])
        r = verifier.verify(resp(claims), PASSAGES, call=gem)
        self.assertFalse(r["passed"])
        self.assertNotIn("Claim 1:", gem.messages[0]), self.assertIn("Claim 3:", gem.messages[0])
        self.assertIn("not one of the passages", r["problems"][0])
        self.assertIn("word for word", r["problems"][1])

    def test_quote_from_the_title_passes_the_deterministic_check(self):
        r = verifier.verify(resp([claim("Course code.", "b#0", "PSY3382 Course")]), PASSAGES, call=FakeGemini([label(1)]))
        self.assertEqual(r["claims"][0]["deterministic"], [])

    def test_related_course_and_conflict_ids_must_be_passages(self):
        related = [{"usc_course": "PSYC 301", "usc_chunk_id": "a#0", "host_course": "SSC2062", "host_chunk_id": "zzz#2"}]
        conflicts = [{"topic": "t", "chunk_ids": ["a#0", "zzz#3"]}]
        r = verifier.verify(resp(GOOD, related, conflicts), PASSAGES, call=FakeGemini([label(1), label(2)]))
        self.assertFalse(r["passed"])
        self.assertEqual(len(r["problems"]), 2)

    def test_nothing_to_check_means_no_call(self):
        abstain = {**resp([]), "status": "abstain", "gaps": ["not stated"]}
        r = verifier.verify(abstain, PASSAGES, call=FakeGemini())
        self.assertEqual((r["passed"], r["calls"]), (True, 0))

    def test_bad_output_is_retried_once(self):
        gem = FakeGemini('[{"claim": 1, "reason": "bad \\q"}]', [label(1), label(2)])
        self.assertTrue(verifier.verify(resp(GOOD), PASSAGES, call=gem)["passed"])
        self.assertEqual(len(gem.messages), 2)

    def test_v2_shows_title_and_section_and_v1_reproduces_the_text_only_format(self):
        for version, shown in (("verifier-v2", True), ("verifier-v1", False)):
            gem = FakeGemini([label(1), label(2)])
            r = verifier.verify(resp(GOOD), PASSAGES, call=gem, version=version)
            self.assertEqual(r["version"], version)
            self.assertEqual("Title: PSY3382 Course · Section: Guidelines > Cognitive Science" in gem.messages[0], shown)
        self.assertEqual(verifier.PROMPT_VERSION, "verifier-v2")

    def test_unusable_output_or_api_failure_makes_the_verifier_unavailable(self):
        for outputs in (["not json", [label(1)]], [RuntimeError("503"), RuntimeError("503")]):
            with self.assertRaises(verifier.VerifierUnavailable):
                verifier.verify(resp(GOOD), PASSAGES, call=FakeGemini(*outputs))


if __name__ == "__main__":
    unittest.main()
