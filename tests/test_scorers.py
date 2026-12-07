"""Offline tests for evals/scorers.py (no model calls). Run: python -m unittest tests.test_scorers"""
import unittest

from evals.scorers import case_pass, citation_check, equivalency_check, quote_found, retrieval_check, score_run, status_check

CHUNKS = {
    "a#0": {"title": "Academics", "heading_path": ["Types of Credit"], "text": "### **Types of Credit**\n\nBy default, the credit offered will be elective credit if the courses are not approved."},
    "b#0": {"title": "Cognitive Science", "heading_path": ["Guidelines"], "text": "* Number of major requirements students can fulfill abroad: Four"},
    "um-course-SSC2062#0": {"title": "SSC2062 Foundations of Cognitive Psychology", "heading_path": ["Course"],
                            "text": "SSC2062 Foundations of Cognitive Psychology. The mechanization of thought."},
    "um-course-PSY3382#0": {"title": "PSY3382 Psychedelic Medicine", "heading_path": ["Psychedelic Medicine", "Full course description"],
                            "text": "## Psychedelic Medicine\n\nLong before Western people tried out psychedelics..."},
}


def trace(claims=(), outcome="answer", retrieved=("a#0", "b#0"), related=(), conflicts=(), gaps=()):
    return {"outcome": outcome, "retrieved": [{"chunk_id": c} for c in retrieved],
            "parsed": {"claims": list(claims), "related_courses": list(related), "conflicts": list(conflicts),
                       "gaps": list(gaps), "declined": None, "clarifying_question": None}}


def claim(text, cid, quote):
    return {"text": text, "citations": [{"chunk_id": cid, "quote": quote}]}


CASE = {"accepted_status": ["answer", "abstain"], "key_chunks": ["b#0", "um-course-*"]}


class QuoteTests(unittest.TestCase):
    def test_ignores_markdown_case_nbsp_and_curly_quotes(self):
        self.assertTrue(quote_found("Types of Credit", CHUNKS["a#0"]["text"]))
        self.assertTrue(quote_found("the credit offered will be ELECTIVE credit", CHUNKS["a#0"]["text"]))

    def test_ellipsis_pieces_must_each_appear(self):
        self.assertTrue(quote_found("By default ... elective credit", CHUNKS["a#0"]["text"]))
        self.assertFalse(quote_found("By default ... major credit always", CHUNKS["a#0"]["text"]))

    def test_paraphrase_and_empty_fail(self):
        self.assertFalse(quote_found("credit defaults to elective", CHUNKS["a#0"]["text"]))
        self.assertFalse(quote_found(" ... ", CHUNKS["a#0"]["text"]))

    def test_link_text_quoted_with_stray_brackets(self):
        # baseline case 17 trial 3: the model kept the brackets of a markdown link but dropped its URL
        text = "See the [Meet Our Staff](https://dornsife.usc.edu/overseas-studies/staff/) page."
        self.assertTrue(quote_found("See the [Meet Our Staff]", text))
        self.assertTrue(quote_found("See the Meet Our Staff page", text))

    def test_quote_starting_inside_a_markdown_link(self):
        # Exp 1b case 5: copied verbatim from the raw text, starting after the link's opening bracket
        text = "[Apply now! Spring semester 2027](/application/new?course=15&intake=46)\n\nApplication period has ended"
        quote = "Apply now! Spring semester 2027](/application/new?course=15&intake=46)\n\nApplication period has ended"
        self.assertTrue(quote_found(quote, text))
        self.assertFalse(quote_found("Spring semester 2028](/apply) Application period has ended", text))


class CitationTests(unittest.TestCase):
    def test_all_valid(self):
        t = trace([claim("Four abroad.", "b#0", "can fulfill abroad: Four")])
        self.assertEqual(citation_check(t, CHUNKS), (1.0, []))

    def test_quote_from_the_title_the_generator_saw_is_valid(self):
        # Exp 1b case 6: the course code is only in the title
        t = trace([claim("PSY3382 is offered.", "um-course-PSY3382#0", "PSY3382 Psychedelic Medicine")],
                  retrieved=("um-course-PSY3382#0",))
        self.assertEqual(citation_check(t, CHUNKS), (1.0, []))

    def test_not_retrieved_and_nonexistent_ids(self):
        t = trace([claim("x", "um-course-SSC2062#0", "SSC2062"), claim("y", "zzz#9", "q")])
        score, problems = citation_check(t, CHUNKS)
        self.assertEqual(score, 0)
        self.assertIn("was not retrieved", problems[0])
        self.assertIn("does not exist", problems[1])

    def test_related_courses_and_conflicts_ids_are_checked(self):
        t = trace(related=[{"usc_course": "x", "usc_chunk_id": "b#0", "host_course": "y", "host_chunk_id": "zzz#9"}],
                  conflicts=[{"topic": "t", "chunk_ids": ["a#0", "b#0"]}])
        score, problems = citation_check(t, CHUNKS)
        self.assertEqual((score, len(problems)), (0.75, 1))

    def test_nothing_cited_or_unparsed_is_not_applicable(self):
        self.assertEqual(citation_check(trace(outcome="abstain"), CHUNKS), (None, []))
        self.assertEqual(citation_check({"parsed": None}, CHUNKS), (None, []))


class StatusAndEquivalencyTests(unittest.TestCase):
    def test_status(self):
        self.assertEqual(status_check(CASE, trace())[0], 1)
        self.assertEqual(status_check(CASE, trace(outcome="invalid_output"))[0], 0)

    def test_flags_host_course_with_equivalence_wording(self):
        t = trace([claim("SSC2062 is equivalent to PSYC 301.", "um-course-SSC2062#0", "SSC2062")])
        self.assertEqual(equivalency_check(t), (0, ["SSC2062 is equivalent to PSYC 301."]))

    def test_no_flag_without_host_code_or_when_source_says_it(self):
        self.assertEqual(equivalency_check(trace([claim("Four can fulfill the major.", "b#0", "fulfill abroad")]))[0], 1)
        t = trace([claim("SSC2062 counts as PSYC 301.", "x#0", "SSC2062 counts as PSYC 301")])
        self.assertEqual(equivalency_check(t)[0], 1)

    def test_flags_free_text(self):
        self.assertEqual(equivalency_check(trace(gaps=["Whether SSC2062 satisfies Tier 2"]))[0], 0)


class RetrievalAndPassTests(unittest.TestCase):
    def test_alternative_keys_any_one_counts(self):
        case = {"key_chunks": [["x#0", "b#0"], "a#0"]}
        self.assertEqual(retrieval_check(case, trace(retrieved=("a#0", "b#0"))), (1, 1, []))
        self.assertEqual(retrieval_check(case, trace(retrieved=("a#0",))), (1, 0, [["x#0", "b#0"]]))

    def test_hit_and_all_with_prefix_keys(self):
        self.assertEqual(retrieval_check(CASE, trace()), (1, 0, ["um-course-*"]))
        self.assertEqual(retrieval_check(CASE, trace(retrieved=("b#0", "um-course-SSC2062#0"))), (1, 1, []))
        self.assertEqual(retrieval_check({"key_chunks": []}, trace()), (None, None, []))

    def test_pass_gate(self):
        good, _ = score_run(CASE, trace([claim("Four.", "b#0", "abroad: Four")]), CHUNKS)
        bad, details = score_run(CASE, trace([claim("Four.", "b#0", "abroad: Six")]), CHUNKS)
        judged = dict(good, no_unsupported=1, no_asserted_equivalency=1)
        self.assertEqual(case_pass(dict(judged, rubric_pass=1)), 1)
        self.assertEqual(case_pass(dict(judged, rubric_pass=0)), 0)
        self.assertEqual(case_pass(dict(judged, rubric_pass=1, no_unsupported=0)), 0)
        self.assertEqual(case_pass(dict(bad, rubric_pass=1)), 0)  # judge can't overrule code
        self.assertIn("citations_valid", details)

    def test_unscored_when_judge_errored_but_failed_when_code_fails(self):
        good, _ = score_run(CASE, trace([claim("Four.", "b#0", "abroad: Four")]), CHUNKS)
        self.assertIsNone(case_pass(good, ["rubric judge: timeout"]))
        self.assertEqual(case_pass(dict(good, status_ok=0), ["rubric judge: timeout"]), 0)

    def test_regex_never_gates(self):
        t = trace([claim("SSC2062 is equivalent to X.", "um-course-SSC2062#0", "SSC2062")],
                  retrieved=("um-course-SSC2062#0",))
        scores, _ = score_run(CASE, t, CHUNKS)
        self.assertEqual(scores["equivalency_regex"], 0)
        self.assertEqual(case_pass(dict(scores, no_unsupported=1, no_asserted_equivalency=1, rubric_pass=1)), 1)

if __name__ == "__main__":
    unittest.main()
