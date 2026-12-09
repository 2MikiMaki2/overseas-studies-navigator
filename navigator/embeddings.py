"""Gemini embeddings for hybrid retrieval (Exp 3). Chunk vectors are computed once per corpus folder and saved next to
its chunks (`embeddings-<model>.npz`); a question is embedded when it is asked.
    python -m navigator.embeddings      # build the index for the latest snapshot and the planted test pages"""
import hashlib
import threading
import time
from pathlib import Path

import numpy as np

MODEL = "gemini-embedding-001"  # text-only model with task types (gemini-embedding-2 is multimodal, prefix-based)
BATCH = 50
_client, _lock = None, threading.Lock()


def _gemini():
    """One shared client, created once. The lock matters: parallel trials (and Streamlit) call this from several
    threads; without it two threads could each create a client, and the discarded one is closed while still in use
    ("Cannot send a request, as the client has been closed": 3 BM25 fallbacks in Exp 3b)."""
    global _client
    with _lock:
        if _client is None:  # lazy: the pipeline works without google-genai when retrieval is BM25 only
            from dotenv import load_dotenv
            from google import genai
            load_dotenv()
            _client = genai.Client()  # reads GEMINI_API_KEY
    return _client


def embed(texts, task_type, retries=4):
    """Unit-length float32 vectors, shape (len(texts), dims). Retries rate limits and server errors with backoff."""
    from google.genai import errors, types
    config = types.EmbedContentConfig(task_type=task_type)
    rows = []
    for i in range(0, len(texts), BATCH):
        for attempt in range(retries + 1):
            try:
                r = _gemini().models.embed_content(model=MODEL, contents=texts[i:i + BATCH], config=config)
                break
            except errors.APIError as e:
                if e.code not in (429, 500, 503) or attempt == retries:
                    raise
                time.sleep(5 * 2 ** attempt)
        rows += [e.values for e in r.embeddings]
    v = np.array(rows, dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def embed_query(question):
    return embed([question], "RETRIEVAL_QUERY")[0]


def index_path(folder):
    return Path(folder) / f"embeddings-{MODEL}.npz"


def text_hashes(chunks):
    """A short hash of exactly what is embedded for each chunk. Chunk IDs can stay the same while the text changes
    (Exp 4 re-chunked the CPA form's page 4 under the same IDs), so the index is checked by text, not just by ID."""
    from .retrieval import search_text
    return np.array([hashlib.sha256(search_text(c).encode()).hexdigest()[:16] for c in chunks])


def build_index(chunks, folder):
    """Embed every chunk (the same title + headings + text that BM25 sees) and save the vectors with their IDs."""
    from .retrieval import search_text
    vectors = embed([search_text(c) for c in chunks], "RETRIEVAL_DOCUMENT")
    np.savez_compressed(index_path(folder), ids=np.array([c["id"] for c in chunks]), hashes=text_hashes(chunks),
                        vectors=vectors)
    return index_path(folder)


def load_index(chunks, folder):
    """Vectors in the same order as `chunks`. Raises if the saved index lacks a chunk or a chunk's text changed
    since it was embedded (re-run the build)."""
    data = np.load(index_path(folder))
    pos = {cid: n for n, cid in enumerate(data["ids"].tolist())}
    missing = [c["id"] for c in chunks if c["id"] not in pos]
    if missing:
        raise ValueError(f"{index_path(folder)} lacks {len(missing)} chunks (e.g. {missing[0]}); rebuild it")
    if "hashes" not in data.files:
        raise ValueError(f"{index_path(folder)} has no text hashes (built before Exp 4); rebuild it")
    stale = [c["id"] for c, h in zip(chunks, text_hashes(chunks)) if data["hashes"][pos[c["id"]]] != h]
    if stale:
        raise ValueError(f"{index_path(folder)}: {len(stale)} chunks changed since it was built (e.g. {stale[0]}); "
                         "rebuild it")
    return data["vectors"][[pos[c["id"]] for c in chunks]]


def main():
    from .retrieval import SNAPSHOTS, load_chunks
    chunks = load_chunks()
    planted_folder = Path(__file__).resolve().parent.parent / "evals" / "planted"
    from evals.corpus import planted_chunks
    for chunks_, folder in ((chunks, SNAPSHOTS / chunks[0]["snapshot"]), (planted_chunks(), planted_folder)):
        print(f"{len(chunks_)} chunks -> {build_index(chunks_, folder)}")


if __name__ == "__main__":
    main()
