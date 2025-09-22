# app/extractor.py
import requests
import trafilatura
from bs4 import BeautifulSoup
from pypdf import PdfReader
import io
import sys
from readability import Document

# Browser-like headers to reduce 403/blocked responses
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9"
}


def fetch_url(url: str, timeout: int = 15) -> dict:
    """
    Try to fetch and extract main text from a URL.
    Returns dict: {"url": url, "text": <str or None>, "error": <str or None>, "title": <str or None>}
    """
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        resp.raise_for_status()
    except requests.HTTPError as e:
        # HTTP-level problem (403, 404, 500, ...)
        return {"url": url, "text": None, "error": f"fetch error: {e}", "title": None}
    except Exception as e:
        return {"url": url, "text": None, "error": f"fetch error: {e}", "title": None}

    ctype = resp.headers.get("Content-Type", "").lower()
    html = resp.text

    # PDF handling
    if "application/pdf" in ctype or url.lower().endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(resp.content))
            text_parts = []
            for page in reader.pages:
                try:
                    page_text = page.extract_text() or ""
                except Exception:
                    page_text = ""
                text_parts.append(page_text)
            text = "\n\n".join([p for p in text_parts if p])
            title = None
            if text and len(text) > 50:
                return {"url": url, "text": text, "error": None, "title": title}
            else:
                return {"url": url, "text": None, "error": "pdf parse returned empty text", "title": title}
        except Exception as e:
            return {"url": url, "text": None, "error": f"pdf parse error: {e}", "title": None}

    # Try trafilatura extraction first (good at article body)
    try:
        extracted = trafilatura.extract(html, include_tables=False, include_comments=False)
        if extracted and len(extracted.strip()) > 100:
            # get safe title if present
            soup = BeautifulSoup(html, "html.parser")
            title_tag = soup.find("title")
            title = title_tag.get_text().strip() if title_tag else None
            return {"url": url, "text": extracted.strip(), "error": None, "title": title}
    except Exception:
        # fall through to next method
        pass

    # Try readability (Document.summary) then strip HTML tags
    try:
        doc = Document(html)
        summary_html = doc.summary()
        if summary_html:
            soup = BeautifulSoup(summary_html, "html.parser")
            text = soup.get_text(separator="\n").strip()
            title_tag = BeautifulSoup(html, "html.parser").find("title")
            title = title_tag.get_text().strip() if title_tag else None
            if text and len(text) > 80:
                return {"url": url, "text": text, "error": None, "title": title}
    except Exception:
        pass

    # Fallback: basic BeautifulSoup text (clean scripts/styles)
    try:
        soup = BeautifulSoup(html, "html.parser")
        for s in soup(["script", "style", "noscript", "header", "footer", "form"]):
            s.decompose()
        text = soup.get_text(separator="\n")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        text = "\n".join(lines)
        title_tag = soup.find("title")
        title = title_tag.get_text().strip() if title_tag else None
        if text and len(text) > 50:
            return {"url": url, "text": text, "error": None, "title": title}
        else:
            return {"url": url, "text": None, "error": "extraction returned empty text", "title": title}
    except Exception as e:
        return {"url": url, "text": None, "error": f"html fallback error: {e}", "title": None}
