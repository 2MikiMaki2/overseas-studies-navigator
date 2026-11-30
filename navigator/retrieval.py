"""BM25 keyword retrieval over the chunks of one snapshot (baseline: no profile filtering)."""
import json
import re
from pathlib import Path

from rank_bm25 import BM25Okapi

SNAPSHOTS = Path(__file__).resolve().parent.parent / "corpus" / "snapshots"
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
