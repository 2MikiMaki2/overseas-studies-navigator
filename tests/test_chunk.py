"""Offline tests for the chunker's numbered-list rule (Exp 4). Run: python -m unittest tests.test_chunk"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
import chunk as C  # noqa: E402

STEPS = "Instructions:\n" + "\n".join(f"{n}. STEP{n}: do thing {n}\nwrapped line of step {n}" for n in range(1, 6))


class GroupListsTests(unittest.TestCase):
    def test_list_and_lead_in_become_one_part(self):
        parts = C.group_lists(["before", *STEPS.splitlines(), " ", "Tips:"])
        self.assertEqual(parts, ["before", STEPS, " ", "Tips:"])

    def test_blank_line_inside_a_list_is_kept_when_the_next_item_follows(self):
        lines = ["1. a", "2. b", " ", "3. c", " ", "after"]
        self.assertEqual(C.group_lists(lines), ["1. a\n2. b\n \n3. c", " ", "after"])

    def test_numbers_that_do_not_count_up_are_not_a_list(self):
        lines = ["1. only item", "5.5 = minimum passing grade", " ", "next"]
        self.assertEqual(C.group_lists(lines), lines)

    def test_list_longer_than_a_chunk_is_left_as_lines(self):
        lines = [f"{n}. " + "x" * 400 for n in range(1, 6)]
        self.assertEqual(C.group_lists(lines), lines)


class SplitLongTests(unittest.TestCase):
    def test_list_is_not_cut_when_it_fits(self):
        text = "\n".join(["filler " * 15] * 8) + "\n" + STEPS + "\n \nTips:\n" + "\n".join(["more " * 20] * 6)
        pieces = C.split_long(text)
        self.assertGreater(len(pieces), 1)
        self.assertTrue(any(STEPS in p for p in pieces))

    def test_cpa_steps_land_in_one_chunk(self):
        """The real case: steps 1-2 and 3-5 of the CPA form were in different chunks before Exp 4."""
        folder = C.SNAPSHOTS / "2026-11-30"
        header, body = C.read_snapshot(folder / "sta-maastricht-cpa.md")
        texts = [c["text"] for c in C.chunk_source(header, body, folder.name)]
        self.assertTrue(any("1. READ:" in t and "5. UPLOAD:" in t for t in texts))


if __name__ == "__main__":
    unittest.main()
