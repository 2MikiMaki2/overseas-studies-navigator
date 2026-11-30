"""Split a snapshot folder into retrievable chunks with stable IDs.

Reads corpus/snapshots/<date>/<id>.md (the sources in that folder's manifest) and writes
corpus/snapshots/<date>/chunks.jsonl. Strategy, per the TAC 376 RAG lecture:
- structure-aware first: split at markdown headings; each chunk keeps its heading path
  ("Flexible Core Requirements > Two courses from:") so it still makes sense on its own;
- tiny sections are folded into a neighbour: a parent heading into the section below it,
  anything else (e.g. a trailing "Units: 16") into the section above it;
- recursive for long sections: split at paragraphs, then lines, then words, with ~15% overlap.

Usage:  python scraper/chunk.py               # latest snapshot folder
        python scraper/chunk.py 2026-11-29
"""
import argparse
import json
import re
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOTS = ROOT / "corpus" / "snapshots"
MAX_CHARS = 1500  # starting guess; tune by measuring retrieval hit rate
OVERLAP = 225     # ~15% of MAX_CHARS
MIN_SECTION = 200
HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


def read_snapshot(path):
    """Return (header dict, markdown body) of a snapshot file written by fetch.py."""
    _, front, body = path.read_text().split("---\n", 2)
    header = dict(line.split(": ", 1) for line in front.splitlines())
    return header, body.strip()


def sections(body):
    """Yield (heading_path, text) per heading-delimited section; text includes its heading line."""
    path, lines = [], []
    for line in body.splitlines():
        match = HEADING.match(line)
        if match:
            if lines:
                yield [title for _, title in path], "\n".join(lines).strip()
            level = len(match.group(1))
            path = [(lvl, title) for lvl, title in path if lvl < level] + [(level, match.group(2))]
            lines = [line]
        else:
            lines.append(line)
    if lines:
        yield [title for _, title in path], "\n".join(lines).strip()


def merged_sections(body):
    """Like sections(), but sections under MIN_SECTION chars are folded into a neighbour:
    a parent of the next section (or anything before the first kept section) goes forward,
    any other tiny section joins the previous one."""
    secs = list(sections(body))
    out, prefix = [], ""
    for i, (path, text) in enumerate(secs):
        text = f"{prefix}\n\n{text}" if prefix else text
        prefix = ""
        next_path = secs[i + 1][0] if i + 1 < len(secs) else None
        if len(text) >= MIN_SECTION:
            out.append((path, text))
        elif next_path is not None and (not out or next_path[:len(path)] == path):
            prefix = text
        elif out:
            out[-1] = (out[-1][0], f"{out[-1][1]}\n\n{text}")
        else:
            out.append((path, text))
    return out


def split_long(text, seps=("\n\n", "\n", " ")):
    """Split text into pieces of at most MAX_CHARS, preferring paragraph, then line, then word breaks.
    A piece is only closed once it has MIN_SECTION chars, so a heading never ends up alone."""
    if len(text) <= MAX_CHARS:
        return [text]
    if not seps:
        return [text[i:i + MAX_CHARS] for i in range(0, len(text), MAX_CHARS)]
    sep, pieces, current = seps[0], [], ""
    for part in text.split(sep):
        if len(current) >= MIN_SECTION and len(current) + len(sep) + len(part) > MAX_CHARS:
            pieces.append(current)
            current = part
        else:
            current = f"{current}{sep}{part}" if current else part
    pieces.append(current)
    return [p for piece in pieces for p in split_long(piece, seps[1:])]


def with_overlap(pieces):
    """Prefix each piece with the last ~OVERLAP chars of the previous one, cut at a word boundary."""
    out = pieces[:1]
    for previous, piece in zip(pieces, pieces[1:]):
        tail = previous[-OVERLAP:]
        tail = tail[tail.find(" ") + 1:] if " " in tail else tail
        out.append(f"{tail}\n{piece}")
    return out


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "section"


def chunk_source(header, body, snapshot):
    """All chunks of one snapshot file; IDs are <source id>#<heading slug>-<n>."""
    counts = Counter()
    chunks = []
    for path, text in merged_sections(body):
        name = slug(path[-1]) if path else "intro"
        for piece in with_overlap(split_long(text)):
            chunks.append({
                "id": f"{header['id']}#{name}-{counts[name]}",
                "source_id": header["id"],
                "url": header["url"],
                "title": header["title"],
                "category": header["category"],
                "snapshot": snapshot,
                "source_modified": header["source_modified"],
                "heading_path": path,
                "text": piece,
            })
            counts[name] += 1
    return chunks


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("date", nargs="?", help="snapshot folder name (default: latest)")
    args = parser.parse_args()

    folder = SNAPSHOTS / args.date if args.date else max(p for p in SNAPSHOTS.iterdir() if p.is_dir())
    source_ids = json.loads((folder / "_manifest.json").read_text())["sources"]
    chunks = []
    for source_id in sorted(source_ids):
        header, body = read_snapshot(folder / f"{source_id}.md")
        chunks += chunk_source(header, body, folder.name)

    ids = [c["id"] for c in chunks]
    assert len(ids) == len(set(ids)), "duplicate chunk IDs"
    with open(folder / "chunks.jsonl", "w") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    sizes = [len(c["text"]) for c in chunks]
    print(f"{len(chunks)} chunks from {len(source_ids)} sources -> {(folder / 'chunks.jsonl').relative_to(ROOT)}")
    print(f"chars per chunk: min {min(sizes)}, median {int(statistics.median(sizes))}, max {max(sizes)}")


if __name__ == "__main__":
    main()
