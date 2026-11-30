"""Show which chunks BM25 retrieves for a question, with scores.

Per the RAG lecture: test retrieval before building any answering. If the right chunk
isn't in this list, no prompt downstream can rescue the answer.

Usage:  python scripts/search.py "What GPA do I need?"
        python scripts/search.py "passport validity Maastricht" -k 8 --snapshot 2026-11-30
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from navigator.retrieval import Retriever, load_chunks  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question")
    parser.add_argument("-k", type=int, default=5, help="number of chunks to show (default 5)")
    parser.add_argument("--snapshot", help="snapshot folder name (default: latest chunked)")
    args = parser.parse_args()

    chunks = load_chunks(args.snapshot)
    print(f"snapshot {chunks[0]['snapshot']}, {len(chunks)} chunks\n")
    for rank, (score, chunk) in enumerate(Retriever(chunks).search(args.question, args.k), 1):
        preview = " ".join(chunk["text"].split())[:220]
        print(f"{rank}. {score:6.2f}  {chunk['id']}")
        print(f"   {' > '.join(chunk['heading_path']) or chunk['title']}")
        print(f"   {preview}\n")


if __name__ == "__main__":
    main()
