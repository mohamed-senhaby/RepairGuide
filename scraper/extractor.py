"""
=============================================================================
RAW CONTENT EXTRACTOR
=============================================================================
Strategy: extract EVERYTHING from the source, hand to AI for classification.
The AI (not regex) decides what is relevant, what type it is, and how to
structure it into the RepairGuide schema.

This is the correct division of responsibilities:
  - Extractor: get all text/structure from the source (100% recall)
  - AI:        classify, filter, and structure it (high precision)

One extractor per source type because each has different structure,
but all return the same format: a plain text string ready for the AI.
=============================================================================
"""

import re
import requests
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}


def _fetch_with_playwright(url: str, timeout: int = 30) -> str:
    """Fetch page HTML using a stealth Chromium browser in a dedicated thread.

    Runs in a separate thread so it gets its own event loop, which avoids the
    NotImplementedError that occurs when sync_playwright() is called inside
    Streamlit's (or any other framework's) existing event loop on Windows.
    """
    import threading

    result = {}

    def _run():
        from playwright.sync_api import sync_playwright
        try:
            from playwright_stealth import Stealth as _Stealth
            apply_stealth = _Stealth().apply_stealth_sync
        except ImportError:
            apply_stealth = None

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=False,  # Akamai detects headless; window moved off-screen
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--window-position=-10000,-10000",
                ],
            )
            context = browser.new_context(
                user_agent=HEADERS["User-Agent"],
                locale="en-US",
                viewport={"width": 1280, "height": 800},
                java_script_enabled=True,
            )
            page = context.new_page()
            if apply_stealth:
                apply_stealth(page)
            page.goto(url, wait_until="networkidle", timeout=timeout * 1000)
            page.wait_for_timeout(3000)
            result["html"] = page.content()
            browser.close()

    t = threading.Thread(target=_run)
    t.start()
    t.join(timeout=timeout + 15)

    if "html" not in result:
        raise RuntimeError(f"Playwright thread timed out or failed for: {url}")
    return result["html"]


def _get(url: str, timeout: int = 20) -> "requests.Response":
    """HTTP GET; falls back to Playwright on 403 (anti-bot protected sites)."""
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    if resp.status_code != 403:
        resp.raise_for_status()
        return resp

    # 403 → site has bot protection; use real browser
    html = _fetch_with_playwright(url, timeout=timeout)

    # Wrap in a fake response object so callers can use .text uniformly
    class _FakeResponse:
        def __init__(self, text):
            self.text = text
        def raise_for_status(self):
            pass

    return _FakeResponse(html)


# ─────────────────────────────────────────────────────────────────────────────
# SOURCE TYPE DETECTION
# ─────────────────────────────────────────────────────────────────────────────

def detect_source_type(url: str) -> str:
    url_lower = url.lower()
    if "ifixit.com"       in url_lower: return "ifixit"
    if any(b in url_lower for b in [
        "bosch","samsung","miele","siemens","whirlpool",
        "lg.com","electrolux","beko","zanussi","aeg.com",
        "neff","gaggenau","hotpoint","indesit"]):          return "manufacturer"
    if "reddit.com"       in url_lower: return "reddit"
    if any(x in url_lower for x in ["youtube.com","youtu.be"]): return "youtube"
    if url_lower.endswith(".pdf"):      return "pdf"
    return "manufacturer"  # default: treat unknown as generic HTML


# ─────────────────────────────────────────────────────────────────────────────
# IFIXIT EXTRACTOR
# ─────────────────────────────────────────────────────────────────────────────

def extract_ifixit(url: str) -> str:
    """
    Extract all content from an iFixit guide.
    iFixit has consistent structure, so we can extract rich content.
    """
    resp = _get(url, timeout=20)
    soup = BeautifulSoup(resp.text, "lxml")

    sections = []

    # Title
    h1 = soup.select_one("h1")
    if h1: sections.append(f"TITLE: {h1.get_text(strip=True)}")

    # Metadata
    for sel, label in [
        (".difficulty",               "DIFFICULTY"),
        ("[class*='time']",            "TIME_REQUIRED"),
        (".author-name, .guide-author a", "AUTHOR"),
    ]:
        tag = soup.select_one(sel)
        if tag: sections.append(f"{label}: {tag.get_text(strip=True)}")

    # Tags / categories
    tags = []
    for tag in soup.select(".guide-tag, [class*='tag'], .guideTags a"):
        t = tag.get_text(strip=True)
        if t and t not in tags: tags.append(t)
    if tags:
        sections.append(f"TAGS: {', '.join(tags)}")

    # Compatible devices
    compat = []
    for tag in soup.select(".guide-applies-to a, .device-name, [class*='compatible']"):
        t = tag.get_text(strip=True)
        if t and t not in compat: compat.append(t)
    if compat:
        sections.append(f"COMPATIBLE_DEVICES: {', '.join(compat)}")

    # Introduction
    intro = soup.select_one(".introduction, .guide-introduction, .intro")
    if intro: sections.append(f"INTRODUCTION:\n{intro.get_text(separator=' ', strip=True)}")

    # Tools
    sections.append("--- TOOLS ---")
    for tool in soup.select(".tools li, .toolid, ul.tools li"):
        t = tool.get_text(strip=True)
        if t: sections.append(f"TOOL: {t}")

    # Parts
    parts_found = False
    for part in soup.select(".parts li, .part, [class*='parts'] li"):
        if not parts_found:
            sections.append("--- PARTS ---")
            parts_found = True
        t = part.get_text(strip=True)
        if t: sections.append(f"PART: {t}")

    # Steps
    sections.append("--- REPAIR STEPS ---")
    step_containers = soup.select(".step, .guide-step, li.step, [id*='step']")
    for i, container in enumerate(step_containers, 1):
        # Step heading
        heading = container.select_one("h2,h3,.step-title,strong")
        title_text = heading.get_text(strip=True) if heading else f"Step {i}"

        # All text blocks in the step
        body_parts = []
        for el in container.select(".step-text, .step-body, p"):
            t = el.get_text(separator=" ", strip=True)
            if t and len(t) > 5: body_parts.append(t)
        if not body_parts:
            body_parts = [container.get_text(separator=" ", strip=True)]
        body_text = " ".join(body_parts)

        # Step-level callouts with severity labels
        callouts = []
        for callout in container.select(".callout, [class*='callout']"):
            cls   = " ".join(callout.get("class", []))
            ctype = ("DANGER"  if "danger"  in cls else
                     "WARNING" if "warning" in cls else
                     "CAUTION" if "caution" in cls else
                     "INFO"    if "info"    in cls else "NOTE")
            ct = callout.get_text(separator=" ", strip=True)
            if ct: callouts.append(f"{ctype}: {ct[:250]}")

        # Step images with alt text (AR-relevant: spatial context)
        imgs = []
        for img in container.select("img"):
            src = img.get("src","") or img.get("data-src","")
            alt = img.get("alt","")
            if src and len(src) > 5:
                imgs.append(f"{alt or 'image'} | {src}")

        step_block = f"STEP {i}: {title_text}\nINSTRUCTION: {body_text}"
        if callouts:
            step_block += "\n" + "\n".join(callouts)
        if imgs:
            step_block += f"\nSTEP_IMAGES: {'; '.join(imgs[:3])}"
        sections.append(step_block)

    # Global warnings / callouts
    sections.append("--- WARNINGS / SAFETY NOTICES ---")
    for w in soup.select(".callout, .callout-warning, .callout-caution, "
                         ".callout-danger, .step-warning, .warningbox"):
        cls   = " ".join(w.get("class", []))
        ctype = ("DANGER"  if "danger"  in cls else
                 "WARNING" if "warning" in cls else
                 "CAUTION" if "caution" in cls else "NOTE")
        text = w.get_text(separator=" ", strip=True)
        if text and len(text) > 10:
            sections.append(f"{ctype}: {text[:400]}")

    # Conclusion
    conclusion = soup.select_one(".conclusion, .guide-conclusion")
    if conclusion:
        sections.append(f"CONCLUSION:\n{conclusion.get_text(separator=' ', strip=True)}")

    # Troubleshooting tips
    for tag in soup.select(".troubleshooting li, .tips li, .callout-yellow"):
        text = tag.get_text(strip=True)
        if text and len(text) > 15:
            sections.append(f"TROUBLESHOOTING_TIP: {text[:300]}")

    # User comments — often contain valuable real-world repair tips
    sections.append("--- USER COMMENTS ---")
    comment_count = 0
    for comment in soup.select(".comment, .guide-comment, [class*='comment-body']"):
        if comment_count >= 15: break
        text = comment.get_text(separator=" ", strip=True)
        if text and len(text) > 30:
            sections.append(f"USER_COMMENT: {text[:400]}")
            comment_count += 1

    return "\n\n".join(sections)


# ─────────────────────────────────────────────────────────────────────────────
# MANUFACTURER / GENERIC HTML EXTRACTOR
# ─────────────────────────────────────────────────────────────────────────────

def extract_html(url: str) -> str:
    """
    Extract all repair-relevant content from a generic HTML page.
    Includes headings, paragraphs, lists, tables, warnings, error codes,
    FAQs, breadcrumbs, and emphasised text.
    The AI decides what is relevant.
    """
    resp = _get(url, timeout=20)
    soup = BeautifulSoup(resp.text, "lxml")

    # Remove non-content noise
    for tag in soup(["script", "style", "nav", "footer", "header",
                     "form", "[class*='cookie']", "[class*='banner']",
                     "[class*='popup']", "[class*='modal']"]):
        tag.decompose()

    sections = []

    # Page title
    if soup.title:
        sections.append(f"PAGE TITLE: {soup.title.get_text(strip=True)}")

    # Meta description
    desc = soup.find("meta", {"name": "description"})
    if desc:
        sections.append(f"META DESCRIPTION: {desc.get('content','')}")

    # OG title (often cleaner)
    og_title = soup.find("meta", {"property": "og:title"})
    if og_title:
        sections.append(f"OG_TITLE: {og_title.get('content','')}")

    # Breadcrumbs — identify device/product context
    breadcrumbs = []
    for b in soup.select(".breadcrumb a, .breadcrumbs a, nav[aria-label*='read'] a, [class*='breadcrumb'] a"):
        t = b.get_text(strip=True)
        if t: breadcrumbs.append(t)
    if breadcrumbs:
        sections.append(f"BREADCRUMB_PATH: {' > '.join(breadcrumbs)}")

    # All headings in document order
    sections.append("--- PAGE STRUCTURE (HEADINGS) ---")
    for h in soup.find_all(["h1", "h2", "h3", "h4"]):
        text = h.get_text(strip=True)
        if text:
            sections.append(f"{h.name.upper()}: {text}")

    # Safety / warning boxes
    sections.append("--- WARNINGS / SAFETY NOTICES ---")
    warning_selectors = [
        ".warning", ".caution", ".danger", ".alert",
        "[class*='warning']", "[class*='caution']", "[class*='danger']",
        "[class*='alert']", "[class*='notice']", "[class*='important']",
    ]
    seen_warnings = set()
    for sel in warning_selectors:
        for tag in soup.select(sel):
            text = tag.get_text(separator=" ", strip=True)
            if len(text) > 15 and text not in seen_warnings:
                seen_warnings.add(text)
                sections.append(f"WARNING_BOX: {text[:400]}")

    # Bold / strong text paragraphs (often signal important info)
    sections.append("--- EMPHASIZED TEXT ---")
    for strong in soup.find_all(["strong", "b", "em"]):
        text = strong.get_text(strip=True)
        if 10 < len(text) < 300:
            sections.append(f"EMPHASIZED: {text}")

    # Main content area
    main = (
        soup.select_one("main") or
        soup.select_one("article") or
        soup.select_one("[class*='content']") or
        soup.select_one("[class*='article']") or
        soup.select_one("[class*='post']") or
        soup.body
    )

    if main:
        sections.append("--- MAIN CONTENT ---")

        # All paragraphs
        for p in main.find_all("p"):
            text = p.get_text(separator=" ", strip=True)
            if len(text) > 20:
                sections.append(f"PARAGRAPH: {text}")

        # Ordered lists (likely steps)
        for ol in main.find_all("ol"):
            items = [li.get_text(separator=" ", strip=True)
                     for li in ol.find_all("li") if li.get_text(strip=True)]
            if items:
                sections.append("ORDERED_LIST (likely repair steps):")
                for i, item in enumerate(items, 1):
                    sections.append(f"  {i}. {item}")

        # Unordered lists (tools, tips, requirements)
        for ul in main.find_all("ul"):
            items = [li.get_text(separator=" ", strip=True)
                     for li in ul.find_all("li") if li.get_text(strip=True)]
            if items:
                sections.append("UNORDERED_LIST:")
                for item in items:
                    sections.append(f"  - {item}")

        # Definition lists (error codes, specs)
        for dl in main.find_all("dl"):
            items = []
            for dt, dd in zip(dl.find_all("dt"), dl.find_all("dd")):
                items.append(f"{dt.get_text(strip=True)}: {dd.get_text(strip=True)}")
            if items:
                sections.append("DEFINITION_LIST:")
                for item in items:
                    sections.append(f"  {item}")

        # Tables — error codes, troubleshooting tables
        for table in main.find_all("table"):
            # Try to detect if this is an error code / troubleshooting table
            caption = table.find("caption")
            table_label = ("ERROR_CODE_TABLE" if caption and any(
                k in caption.get_text(strip=True).lower()
                for k in ["error","code","fault","trouble"]
            ) else "TABLE")
            rows = []
            for tr in table.find_all("tr"):
                cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
                if any(cells):
                    rows.append(" | ".join(cells))
            if rows:
                sections.append(f"{table_label}:")
                sections.extend(rows[:40])

        # FAQ / accordion sections
        sections.append("--- FAQ / ACCORDION SECTIONS ---")
        for elem in main.select("[class*='faq'], [class*='accordion'], [class*='expand'], details"):
            q_tag = elem.select_one("summary, [class*='question'], h3, h4")
            a_text = elem.get_text(separator=" ", strip=True)
            if q_tag:
                q = q_tag.get_text(strip=True)
                sections.append(f"FAQ_Q: {q}")
                sections.append(f"FAQ_A: {a_text[:400]}")
            elif len(a_text) > 30:
                sections.append(f"EXPANDABLE_CONTENT: {a_text[:400]}")

        # Error codes mentioned explicitly in text
        sections.append("--- ERROR CODES ---")
        error_pattern = re.compile(
            r"\b(error|fault|code|f\d|e\d)[\s:]*([A-Z0-9]{2,6})\b",
            re.IGNORECASE
        )
        error_codes_seen = set()
        for p in main.find_all(["p", "li", "td"]):
            text = p.get_text(strip=True)
            for m in error_pattern.finditer(text):
                code = m.group(0).strip()
                if code not in error_codes_seen:
                    error_codes_seen.add(code)
                    sections.append(f"ERROR_CODE: {text[:200]}")

    # Images with alt text
    sections.append("--- IMAGES (for AR context) ---")
    for img in soup.find_all("img")[:40]:
        src = img.get("src", "") or img.get("data-src", "")
        alt = img.get("alt", "")
        if src and len(src) > 5:
            sections.append(f"IMAGE: {alt or 'no alt'} | URL: {src}")

    return "\n\n".join(sections)


# ─────────────────────────────────────────────────────────────────────────────
# REDDIT EXTRACTOR
# ─────────────────────────────────────────────────────────────────────────────

def extract_reddit(url: str) -> str:
    """Extract repair post + top comments from Reddit via JSON API."""
    clean_url = url.split("?")[0].rstrip("/")
    json_url  = clean_url + ".json?limit=25&sort=top"

    resp = requests.get(json_url, headers={
        "User-Agent": "thesis-repair-scraper/2.0 (academic research)"
    }, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    if not isinstance(data, list) or len(data) < 2:
        raise ValueError("Unexpected Reddit JSON structure")

    post     = data[0]["data"]["children"][0]["data"]
    sections = []

    sections.append(f"POST_TITLE: {post.get('title','')}")
    sections.append(f"SUBREDDIT: r/{post.get('subreddit','')}")
    sections.append(f"AUTHOR: u/{post.get('author','')}")
    sections.append(f"SCORE: {post.get('score', 0)} upvotes")
    sections.append(f"FLAIR: {post.get('link_flair_text','')}")

    # Post body
    body = post.get("selftext","").strip()
    if body:
        sections.append(f"POST_BODY:\n{body[:3000]}")

    # Linked URL (often a repair manual or image)
    linked_url = post.get("url","")
    if linked_url and not linked_url.startswith("https://www.reddit.com"):
        sections.append(f"POST_LINKED_URL: {linked_url}")

    sections.append("--- TOP COMMENTS ---")
    for child in data[1]["data"]["children"]:
        if child.get("kind") != "t1": continue
        c    = child["data"]
        body = c.get("body", "").strip()
        if body in ("[deleted]", "[removed]", ""): continue
        if len(body) < 20: continue
        sections.append(
            f"COMMENT by u/{c.get('author','')} "
            f"(\u2191{c.get('score',0)} upvotes):\n{body[:1000]}"
        )
        # Include top replies
        replies = c.get("replies","")
        if isinstance(replies, dict):
            for reply_child in replies.get("data",{}).get("children",[])[:2]:
                if reply_child.get("kind") != "t1": continue
                r  = reply_child["data"]
                rb = r.get("body","").strip()
                if rb and len(rb) > 20 and rb not in ("[deleted]","[removed]"):
                    sections.append(f"  REPLY by u/{r.get('author','')} "
                                    f"(\u2191{r.get('score',0)}): {rb[:500]}")

    return "\n\n".join(sections)


# ─────────────────────────────────────────────────────────────────────────────
# YOUTUBE EXTRACTOR
# ─────────────────────────────────────────────────────────────────────────────

def extract_youtube(url: str) -> str:
    """Extract YouTube video title, description, chapters, and full transcript."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        raise ImportError("Install: pip install youtube-transcript-api --break-system-packages")

    # Get video ID
    m = re.search(r"(?:v=|/)([0-9A-Za-z_-]{11})", url)
    if not m:
        raise ValueError(f"Cannot extract video ID from: {url}")
    video_id = m.group(1)

    # Fetch full page (title + description + chapters)
    title       = ""
    description = ""
    chapters    = []
    try:
        r = requests.get(
            f"https://www.youtube.com/watch?v={video_id}",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=12,
        )
        # Title
        mt = re.search(r'"title":"([^"]+)"', r.text)
        if mt:
            title = mt.group(1).replace("\\u0026", "&").replace("\\u0027", "'")

        # Description (contains tools, part numbers, timestamps)
        md = re.search(r'"shortDescription":"((?:[^"\\]|\\.)*)"', r.text)
        if md:
            raw_desc = md.group(1)
            description = (
                raw_desc
                .replace("\\n", "\n")
                .replace("\\u0026", "&")
                .replace("\\u0027", "'")
                .replace("\\\\", "\\")
            )[:3000]

        # Chapters from description (timestamped sections)
        for line in description.split("\n"):
            if re.match(r"^\d{1,2}:\d{2}", line.strip()):
                chapters.append(line.strip())

    except Exception:
        pass

    # Get transcript
    api     = YouTubeTranscriptApi()
    fetched = api.fetch(video_id)
    segs    = [snip.text for snip in fetched.snippets]

    sections = []
    if title:       sections.append(f"VIDEO_TITLE: {title}")
    sections.append(f"VIDEO_ID: {video_id}")
    sections.append(f"VIDEO_URL: https://www.youtube.com/watch?v={video_id}")

    if description:
        sections.append(f"VIDEO_DESCRIPTION:\n{description}")

    if chapters:
        sections.append("--- CHAPTERS / TIMESTAMPS ---")
        for ch in chapters:
            sections.append(f"CHAPTER: {ch}")

    sections.append("--- FULL TRANSCRIPT ---")
    sections.append(" ".join(segs))

    return "\n\n".join(sections)


# ─────────────────────────────────────────────────────────────────────────────
# PDF EXTRACTOR
# ─────────────────────────────────────────────────────────────────────────────

def extract_pdf(url_or_path: str, pdf_bytes: bytes = None) -> str:
    """Extract all text from a PDF repair manual with structural markers."""
    try:
        import fitz
    except ImportError:
        raise ImportError("Install: pip install pymupdf --break-system-packages")

    if pdf_bytes:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    else:
        resp = requests.get(url_or_path, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        doc  = fitz.open(stream=resp.content, filetype="pdf")

    sections = [
        f"PDF_SOURCE: {url_or_path}",
        f"TOTAL_PAGES: {len(doc)}",
    ]

    # Heading detection patterns
    heading_pattern = re.compile(
        r'^(\d+\.?\s+[A-Z]|[A-Z][A-Z\s]{4,}|Chapter|Section|Appendix|SAFETY|WARNING|CAUTION)',
        re.MULTILINE
    )
    # Error code pattern
    error_pattern = re.compile(
        r'\b(Error|Fault|Code|Err[_ ]?\d|F\d{1,3}|E\d{1,3})\b',
        re.IGNORECASE
    )
    # Step detection pattern
    step_pattern = re.compile(
        r'^(\d+[\.\)]\s|Step\s+\d|Schritt\s+\d)',
        re.MULTILINE | re.IGNORECASE
    )

    all_text_blocks = []

    for i, page in enumerate(doc, 1):
        blocks = page.get_text("blocks")  # [(x0,y0,x1,y1,text,block_no,block_type)]
        page_sections = [f"--- PAGE {i} ---"]

        for block in blocks:
            text = block[4].strip() if len(block) > 4 else ""
            if not text or len(text) < 3:
                continue

            # Classify block type for AI context
            if error_pattern.search(text):
                page_sections.append(f"ERROR_CODE_CONTENT: {text}")
            elif heading_pattern.match(text):
                page_sections.append(f"SECTION_HEADING: {text}")
            elif step_pattern.match(text):
                page_sections.append(f"STEP_INSTRUCTION: {text}")
            elif any(kw in text.lower() for kw in
                     ["warning","caution","danger","attention","wichtig","achtung"]):
                page_sections.append(f"SAFETY_NOTICE: {text}")
            elif any(kw in text.lower() for kw in
                     ["tool","equipment","require","needed","werkzeug"]):
                page_sections.append(f"TOOLS_REQUIRED: {text}")
            else:
                page_sections.append(text)

        all_text_blocks.append("\n".join(page_sections))

    doc.close()
    sections.extend(all_text_blocks)
    return "\n\n".join(sections)


# ─────────────────────────────────────────────────────────────────────────────
# UNIFIED EXTRACTOR
# ─────────────────────────────────────────────────────────────────────────────

def extract_raw_content(
    url:        str,
    source_type: str  = "auto",
    pdf_bytes:  bytes = None,
) -> tuple[str, str]:
    """
    Extract raw content from any repair source.

    Returns:
        (raw_text, detected_source_type)
    """
    if source_type == "auto":
        source_type = detect_source_type(url)

    if source_type == "ifixit":
        return extract_ifixit(url), "ifixit"

    elif source_type == "reddit":
        return extract_reddit(url), "reddit"

    elif source_type == "youtube":
        return extract_youtube(url), "youtube"

    elif source_type == "pdf":
        return extract_pdf(url, pdf_bytes), "pdf"

    else:  # manufacturer or unknown
        return extract_html(url), source_type
