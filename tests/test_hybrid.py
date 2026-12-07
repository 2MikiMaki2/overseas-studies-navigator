"""Offline tests for hybrid retrieval (Exp 3): embeddings are faked. Run: python -m unittest tests.test_hybrid"""
import tempfile
import unittest
from unittest import mock

import numpy as np

from navigator import embeddings
from navigator.retrieval import RRF_K, HybridRetriever, Retriever


def chunk(cid, text):
    return {"id": cid, "title": cid, "heading_path": [], "text": text}


CHUNKS = [chunk("a", "minimum GPA requirement for study abroad"), chunk("b", "course pre-approval form signatures"),
          chunk("c", "visa for Italy"), chunk("d", "housing in Maastricht")]
# unit vectors: the query vector is closest to "b", then "d"
VECTORS = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0.6, 0.8]], dtype=np.float32)
QUERY = np.array([0, 1, 0], dtype=np.float32)


class HybridTests(unittest.TestCase):
    def test_fusion_uses_both_rankings(self):
        h = HybridRetriever(CHUNKS, VECTORS, lambda q: QUERY)
        bm25, dense, fused, scores, bm25_rank, dense_rank = h.rankings("GPA requirement", QUERY)
        self.assertEqual(CHUNKS[bm25[0]]["id"], "a")
        self.assertEqual(CHUNKS[dense[0]]["id"], "b")
        self.assertAlmostEqual(scores[0], 1 / (RRF_K + 1) + 1 / (RRF_K + dense_rank[0]))
        ranked, info = h.retrieve("GPA requirement", k=2)
        self.assertEqual(info["method"], "hybrid")
        self.assertEqual({c["id"] for _, c in ranked}, {"a", "b"})  # each method's #1 makes the top 2
        self.assertEqual(sorted(info["ranks"][0]), ["bm25", "dense"])

    def test_embedding_failure_falls_back_to_bm25(self):
        def down(q):
            raise RuntimeError("503 unavailable")
        ranked, info = HybridRetriever(CHUNKS, VECTORS, down).retrieve("visa Italy", k=3)
        self.assertEqual(info["method"], "bm25-fallback")
        self.assertIn("503", info["error"])
        self.assertEqual([c["id"] for _, c in ranked], [c["id"] for _, c in Retriever(CHUNKS).search("visa Italy", 3)])

    def test_bm25_retrieve_matches_search(self):
        r = Retriever(CHUNKS)
        ranked, info = r.retrieve("housing", 2)
        self.assertEqual((ranked, info), (r.search("housing", 2), {"method": "bm25"}))

    def test_index_round_trip_and_mismatch(self):
        fake = lambda texts, task: np.eye(len(texts), 5, dtype=np.float32)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(embeddings, "embed", side_effect=fake):
            embeddings.build_index(CHUNKS, d)
            v = embeddings.load_index(list(reversed(CHUNKS)), d)  # rows follow the order asked for
            self.assertEqual(v[0].argmax(), 3)
            with self.assertRaises(ValueError):
                embeddings.load_index(CHUNKS + [chunk("new", "x")], d)


if __name__ == "__main__":
    unittest.main()
