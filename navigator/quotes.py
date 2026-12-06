"""Verbatim-quote check shared by the eval scorer and the in-product verifier, so the two can't disagree."""
import re
import unicodedata

LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")  # [text](url) -> text
HALF_LINK = re.compile(r"\]\([^)\s]*\)")  # "...text](url)" left when a quote starts inside a link
MARKUP = re.compile(r"[*_`#>\[\]]")  # emphasis, headings, quotes; stray brackets of a link quoted without its URL
ELLIPSIS = re.compile(r"\.\.\.|…")
QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def normalize(text):
    """Lowercase, plain quotes/dashes, no markdown links (whole or half), emphasis or brackets, single spaces."""
    text = unicodedata.normalize("NFKC", text).translate(QUOTES)
    text = HALF_LINK.sub("", LINK.sub(r"\1", text))
    return " ".join(MARKUP.sub("", text).lower().split())


def passage_text(chunk):
    """Everything the generator sees for a passage: title, section and text (quotes may come from any of them)."""
    return "\n".join([chunk["title"], " > ".join(chunk["heading_path"]), chunk["text"]])


def quote_found(quote, chunk_text):
    """Every '...'-separated piece of the quote appears verbatim (after normalize) in the chunk."""
    pieces = [normalize(p) for p in ELLIPSIS.split(quote)]
    pieces = [p for p in pieces if p]
    return bool(pieces) and all(p in normalize(chunk_text) for p in pieces)
