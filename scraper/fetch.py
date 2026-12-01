"""Fetch every source in corpus/sources.json into a dated snapshot folder.

Each source becomes corpus/snapshots/<YYYY-MM-DD>/<id>.md: a header (url, fetch
time, the source's own last-modified date if it has one, content hash) followed
by the page as markdown. The folder's _manifest.json records every result, and
the run ends with a report of new / changed / unchanged / failed sources compared
with the previous snapshot folder. Re-running on the same day overwrites that day.

Sources with fetcher "browser" are rendered in headless Chromium (Playwright):
JavaScript-only pages and sites behind a bot challenge.

Usage:  python scraper/fetch.py
        python scraper/fetch.py --only osp-apply ann-rome
"""
import argparse
import hashlib
import io
import json
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests
from bs4 import BeautifulSoup
from markdownify import markdownify
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "corpus" / "sources.json"
SNAPSHOTS = ROOT / "corpus" / "snapshots"
MANIFEST = "_manifest.json"
MIN_CHARS = 200  # less than this usually means a JavaScript-only page or a wrong selector

session = requests.Session()
session.headers["User-Agent"] = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0 Safari/537.36 (overseas-studies-navigator; USC student project)"
)


def get(url):
    resp = session.get(url, timeout=30)
    resp.raise_for_status()
    if resp.status_code != 200:  # e.g. an empty 202 from a bot challenge
        raise ValueError(f"HTTP {resp.status_code} with {len(resp.content)} bytes")
    time.sleep(1)  # be polite to small university sites
    return resp


def to_markdown(html, remove=(), unwrap_tables=False):
    """HTML -> markdown. `remove`: CSS selectors of junk to drop. `unwrap_tables`: for sites
    that lay out whole pages with tables (markdown table cells can't hold headings)."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "img", "svg", "iframe", "form"]):
        tag.decompose()
    for button in soup("button"):
        # Buttons are page controls ("Close", "Share"), except FAQ accordions, which keep each
        # question in a button: make those headings so every answer stays with its question.
        if "accordion-trigger" in button.get("class", []):
            heading = soup.new_tag("h4")
            heading.string = button.get_text(" ", strip=True)
            button.replace_with(heading)
        else:
            button.decompose()
    for selector in remove:
        for tag in soup.select(selector):
            tag.decompose()
    if unwrap_tables:
        for tag in soup(["table", "thead", "tbody", "tfoot", "tr", "td", "th"]):
            tag.name = "div"
    md = markdownify(str(soup), heading_style="ATX")
    md = re.sub(r"^[ \t]*[*+-][ \t]+(#{1,6}[ \t])", r"\1", md, flags=re.M)  # "* #### Q" -> "#### Q"
    return re.sub(r"\n{3,}", "\n\n", md).strip()


# --- Fetchers: each returns {"title", "body" (markdown), "source_modified"} ---

def fetch_wp_json(src):
    """Dornsife WordPress page, looked up by slug in its site's REST API."""
    u = urlparse(src["url"])
    segments = u.path.strip("/").split("/")
    api = f"{u.scheme}://{u.netloc}/{segments[0]}/wp-json/wp/v2/pages?slug={segments[-1]}"
    pages = [p for p in get(api).json() if p["link"].rstrip("/") == src["url"].rstrip("/")]
    if len(pages) != 1:
        raise ValueError(f"expected 1 WordPress page at {src['url']}, found {len(pages)}")
    page = pages[0]
    return {
        "title": BeautifulSoup(page["title"]["rendered"], "html.parser").get_text(),
        "body": to_markdown(page["content"]["rendered"]),
        "source_modified": page["modified_gmt"] + "Z",
    }


def fetch_sta_json(src):
    """studenttravelabroad (Terra Dotta): the page is built from a public JSON brochure."""
    u = urlparse(src["url"])
    program_id = parse_qs(u.query)["id"][0]
    api = f"{u.scheme}://{u.netloc}/models/services/REST/index.cfm?endpoint="
    name = get(f"{api}/program&id={program_id}").json()["PROGRAM_NAME"]
    brochure = get(f"{api}/v3/program/{program_id}/brochure").json()

    parts = []
    for section in brochure["current"]["sections"]:
        parts.append(f"## {section['sectionDisplayName']}")
        for widget in section["sectionWidgets"]:
            if widget["contentType"] == "information sheet":
                text = "\n".join(
                    f"- {p['parameterName']}: {'; '.join(p['assignedValues'])}"
                    for p in widget["contentInformationSheet"]["parameters"]
                )
            elif widget["contentType"] == "content":
                text = to_markdown(widget["contentHTML"] or "")
            else:
                continue  # media, buttons and apply widgets carry no text
            if text:
                parts.append(f"### {widget['headerText']}\n\n{text}" if widget["headerText"] else text)
    return {"title": name, "body": "\n\n".join(parts), "source_modified": brochure["dateModified"]}


def fetch_html(src):
    """Server-rendered page; keeps only the main content element."""
    resp = get(src["url"])
    soup = BeautifulSoup(resp.text, "html.parser")
    selector = src.get("selector", "main")
    main = soup.select_one(selector)
    if main is None:
        raise ValueError(f"selector {selector!r} matched nothing")
    for tag in main.select("nav, footer, aside"):
        tag.decompose()
    return {
        "title": soup.title.get_text(strip=True) if soup.title else src["id"],
        "body": to_markdown(str(main), src.get("remove", ()), src.get("unwrap_tables", False)),
        "source_modified": None,  # HTML Last-Modified headers are usually just "now"
    }


def fetch_pdf(src):
    """PDF; one '## Page N' section per page so answers can cite pages."""
    resp = get(src["url"])
    reader = PdfReader(io.BytesIO(resp.content))
    pages = [f"## Page {i}\n\n{page.extract_text().strip()}" for i, page in enumerate(reader.pages, 1)]
    title = (reader.metadata.title if reader.metadata else None) or src["id"]
    return {"title": title, "body": "\n\n".join(pages), "source_modified": resp.headers.get("Last-Modified")}


_browser = None  # (playwright, browser), started only if a source needs it


def fetch_browser(src):
    """Render in headless Chromium, wait for the selector (and text), keep that element."""
    global _browser
    if _browser is None:
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        _browser = (pw, pw.chromium.launch())
    page = _browser[1].new_page(user_agent=session.headers["User-Agent"])
    try:
        page.goto(src["url"], wait_until="domcontentloaded", timeout=60_000)
        element = page.locator(src["selector"], has_text=src.get("wait_for_text")).first
        element.wait_for(timeout=30_000)
        wait_until_stable(page, element)
        html, title = element.inner_html(), src.get("title") or page.title()
    finally:
        page.close()
    time.sleep(1)
    return {"title": title, "body": to_markdown(html, src.get("remove", ()), src.get("unwrap_tables", False)),
            "source_modified": None}


def wait_until_stable(page, element, timeout_s=20):
    """Apps like Maastricht's fill a page in several requests after it first appears:
    wait for the network to go quiet, then until the element's text stops changing."""
    page.wait_for_load_state("networkidle", timeout=timeout_s * 1000)
    previous, deadline = None, time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        text = element.inner_text()
        if text == previous:
            return
        previous = text
        page.wait_for_timeout(1000)
    raise TimeoutError(f"content still changing after {timeout_s}s")


def close_browser():
    if _browser is not None:
        _browser[1].close()
        _browser[0].stop()


FETCHERS = {
    "wp_json": fetch_wp_json,
    "sta_json": fetch_sta_json,
    "html": fetch_html,
    "pdf": fetch_pdf,
    "browser": fetch_browser,
}


# --- Snapshots and change report ---

def write_snapshot(folder, src, page, fetched_at):
    header = {
        "id": src["id"],
        "url": src["url"],
        "title": page["title"],
        "category": src["category"],
        "fetched_at": fetched_at,
        "source_modified": page["source_modified"] or "",
        "sha256": hashlib.sha256(page["body"].encode()).hexdigest(),
    }
    front = "\n".join(f"{key}: {value}" for key, value in header.items())
    (folder / f"{src['id']}.md").write_text(f"---\n{front}\n---\n\n{page['body']}\n")
    return header


def previous_manifest(today):
    """Sources recorded in the most recent snapshot folder before today."""
    if not SNAPSHOTS.exists():
        return {}
    earlier = sorted(p for p in SNAPSHOTS.iterdir() if p.is_dir() and p.name < today)
    if not earlier or not (earlier[-1] / MANIFEST).exists():
        return {}
    return json.loads((earlier[-1] / MANIFEST).read_text())["sources"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="+", metavar="ID", help="fetch only these source ids")
    args = parser.parse_args()

    sources = json.loads(SOURCES.read_text())
    if args.only:
        unknown = set(args.only) - {s["id"] for s in sources}
        if unknown:
            parser.error(f"unknown source ids: {', '.join(sorted(unknown))}")
        sources = [s for s in sources if s["id"] in args.only]

    today = date.today().isoformat()
    folder = SNAPSHOTS / today
    folder.mkdir(parents=True, exist_ok=True)
    manifest_path = folder / MANIFEST
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"sources": {}, "failed": {}}
    previous = previous_manifest(today)

    report = {"new": [], "changed": [], "unchanged": [], "failed": [], "skipped": []}
    try:
        fetch_all(sources, folder, manifest, previous, report)
    finally:
        close_browser()
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    print(f"Snapshot folder: {folder.relative_to(ROOT)}")
    for status, items in report.items():
        print(f"{status:>9}: {len(items)}")
        for item in items:
            print(f"           {item}")


def fetch_all(sources, folder, manifest, previous, report):
    for src in sources:
        sid = src["id"]
        fetcher = FETCHERS.get(src["fetcher"])
        if fetcher is None:
            report["skipped"].append(f"{sid} (no '{src['fetcher']}' fetcher yet)")
            continue
        fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            page = fetcher(src)
            if len(page["body"]) < MIN_CHARS:
                raise ValueError(f"only {len(page['body'])} characters extracted")
        except Exception as e:  # one broken site shouldn't stop the run
            manifest["failed"][sid] = f"{type(e).__name__}: {e}"
            manifest["sources"].pop(sid, None)
            (folder / f"{sid}.md").unlink(missing_ok=True)
            report["failed"].append(f"{sid}: {manifest['failed'][sid]}")
            continue
        header = write_snapshot(folder, src, page, fetched_at)
        manifest["sources"][sid] = header
        manifest["failed"].pop(sid, None)
        old = previous.get(sid)
        report["new" if old is None else "unchanged" if old["sha256"] == header["sha256"] else "changed"].append(sid)


if __name__ == "__main__":
    main()
