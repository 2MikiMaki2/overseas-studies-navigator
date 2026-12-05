"""Verbatim-quote check shared by the eval scorer and the in-product verifier, so the two can't disagree."""
import re
import unicodedata

LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")  # [text](url) -> text
MARKUP = re.compile(r"[*_`#>\[\]]")  # emphasis, headings, quotes; stray brackets of a link quoted without its URL
ELLIPSIS = re.compile(r"\.\.\.|…")
QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def normalize(text):
    """Lowercase, plain quotes/dashes, no markdown links, emphasis or brackets, single spaces."""
    text = unicodedata.normalize("NFKC", text).translate(QUOTES)
    return " ".join(MARKUP.sub("", LINK.sub(r"\1", text)).lower().split())


def quote_found(quote, chunk_text):
    """Every '...'-separated piece of the quote appears verbatim (after normalize) in the chunk."""
    pieces = [normalize(p) for p in ELLIPSIS.split(quote)]
    pieces = [p for p in pieces if p]
    return bool(pieces) and all(p in normalize(chunk_text) for p in pieces)
