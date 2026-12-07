"""Retrieval over the chunks of one snapshot: BM25 keywords (baseline), or hybrid BM25 + embeddings (Exp 3).
No profile filtering."""
import json
import re
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

SNAPSHOTS = Path(__file__).resolve().parent.parent / "corpus" / "snapshots"
RRF_K = 60  # reciprocal rank fusion constant: the standard default, fixed before measuring (not tuned on the cases)
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")  # [text](url) -> text
TOKEN = re.compile(r"[a-z0-9]+(?:\.\d+)?")   # keeps "3.0", "ssc2062", "301"


def tokenize(text):
    return TOKEN.findall(text.lower())


def search_text(chunk):
    """What BM25 sees: title + heading path + text, with link URLs removed."""
    return LINK.sub(r"\1", " ".join([chunk["title"], *chunk["heading_path"], chunk["text"]]))


def load_chunks(snapshot=None):
    """Chunks of the given snapshot folder, or of the latest one that has been chunked."""
    folder = SNAPSHOTS / snapshot if snapshot else max(p.parent for p in SNAPSHOTS.glob("*/chunks.jsonl"))
    with open(folder / "chunks.jsonl") as f:
        return [json.loads(line) for line in f]


class Retriever:
    def __init__(self, chunks):
        self.chunks = chunks
        self.bm25 = BM25Okapi([tokenize(search_text(c)) for c in chunks])

    def search(self, question, k=5):
        """Top-k (score, chunk) pairs, best first."""
        scores = self.bm25.get_scores(tokenize(question))
        ranked = sorted(zip(scores, self.chunks), key=lambda pair: pair[0], reverse=True)
        return ranked[:k]

    def retrieve(self, question, k):
        """(top-k [(score, chunk)], info for the trace)."""
        return self.search(question, k), {"method": "bm25"}


class HybridRetriever(Retriever):
    """BM25 and embedding cosine similarity, merged by reciprocal rank fusion: score = 1/(60 + BM25 rank) +
    1/(60 + embedding rank). If the question can't be embedded (Gemini down), falls back to BM25 alone."""

    def __init__(self, chunks, vectors, embed_query):
        super().__init__(chunks)
        self.vectors, self.embed_query = vectors, embed_query  # vectors: unit length, one row per chunk

    def rankings(self, question, query_vector):
        """Full orders (chunk indices, best first) for BM25, embeddings and the fused score, plus the fused scores."""
        bm25_order = np.argsort(-self.bm25.get_scores(tokenize(question)), kind="stable")  # ties: corpus order, as search()
        dense_order = np.argsort(-(self.vectors @ query_vector), kind="stable")
        n = len(self.chunks)
        bm25_rank, dense_rank = np.empty(n, int), np.empty(n, int)
        bm25_rank[bm25_order], dense_rank[dense_order] = np.arange(1, n + 1), np.arange(1, n + 1)
        fused = 1 / (RRF_K + bm25_rank) + 1 / (RRF_K + dense_rank)
        return bm25_order, dense_order, np.argsort(-fused, kind="stable"), fused, bm25_rank, dense_rank

    def retrieve(self, question, k):
        try:
            query_vector = self.embed_query(question)
        except Exception as e:
            return self.search(question, k), {"method": "bm25-fallback", "error": f"{type(e).__name__}: {e}"}
        _, _, order, fused, bm25_rank, dense_rank = self.rankings(question, query_vector)
        top = order[:k]
        return ([(float(fused[i]), self.chunks[i]) for i in top],
                {"method": "hybrid", "ranks": [{"bm25": int(bm25_rank[i]), "dense": int(dense_rank[i])} for i in top]})
