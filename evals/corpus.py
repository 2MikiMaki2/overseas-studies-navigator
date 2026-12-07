"""Test corpus for the planted-page probes (cases 10, 11): the real snapshot plus planted chunks.
Planted chunks live only in evals/planted/, never in corpus/."""
import json
from functools import cache
from pathlib import Path

import numpy as np

from navigator import embeddings
from navigator.retrieval import SNAPSHOTS, HybridRetriever, Retriever, load_chunks

PLANTED = Path(__file__).resolve().parent / "planted" / "chunks.jsonl"


def planted_chunks():
    with open(PLANTED) as f:
        return [json.loads(line) for line in f]


@cache
def planted_retriever(snapshot=None, method="bm25"):
    """Real chunks first, so the trace and prompt keep the real snapshot date. Hybrid: each part's saved vectors."""
    real, planted = load_chunks(snapshot), planted_chunks()
    if method in ("hybrid", "bm25+emb"):
        vectors = np.vstack([embeddings.load_index(real, SNAPSHOTS / real[0]["snapshot"]),
                             embeddings.load_index(planted, PLANTED.parent)])
        return HybridRetriever(real + planted, vectors, embeddings.embed_query, mode=method)
    return Retriever(real + planted)


def retriever_for(corpus, snapshot=None, method="bm25"):
    """None means 'use the pipeline's normal retriever'."""
    return planted_retriever(snapshot, method) if corpus == "planted" else None


def chunk_lookup(snapshot=None):
    """{chunk id: chunk} for real and planted chunks, for the scorers."""
    return {c["id"]: c for c in load_chunks(snapshot) + planted_chunks()}
