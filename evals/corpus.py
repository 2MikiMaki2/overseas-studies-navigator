"""Test corpus for the planted-page probes (cases 10, 11): the real snapshot plus planted chunks.
Planted chunks live only in evals/planted/, never in corpus/."""
import json
from functools import cache
from pathlib import Path

from navigator.retrieval import Retriever, load_chunks

PLANTED = Path(__file__).resolve().parent / "planted" / "chunks.jsonl"


def planted_chunks():
    with open(PLANTED) as f:
        return [json.loads(line) for line in f]


@cache
def planted_retriever(snapshot=None):
    """Real chunks first, so the trace and prompt keep the real snapshot date."""
    return Retriever(load_chunks(snapshot) + planted_chunks())


def retriever_for(corpus, snapshot=None):
    """None means 'use the pipeline's normal retriever'."""
    return planted_retriever(snapshot) if corpus == "planted" else None


def chunk_lookup(snapshot=None):
    """{chunk id: chunk} for real and planted chunks, for the scorers."""
    return {c["id"]: c for c in load_chunks(snapshot) + planted_chunks()}
