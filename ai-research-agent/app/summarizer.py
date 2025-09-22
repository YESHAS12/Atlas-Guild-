# app/summarizer.py
import os
import re
import time
from typing import List, Dict, Any

# Try to import Ollama client (optional). If not present, functions will raise friendly errors.
try:
    import ollama
except Exception:
    ollama = None

MODEL_NAME = os.environ.get("OLLAMA_MODEL", "mistral")


def _ensure_ollama_available():
    if ollama is None:
        raise RuntimeError("Ollama Python package not installed. Run: pip install ollama")
    # The Ollama daemon/app must also be running locally.


def messages_to_prompt(messages: List[Dict[str, str]]) -> str:
    """Flatten chat messages into a single prompt text for local models."""
    pieces = []
    for m in messages:
        role = (m.get("role") or "").upper()
        content = m.get("content", "")
        pieces.append(f"{role}:\n{content}\n")
    return "\n".join(pieces)


def normalize_model_output(obj: Any) -> str:
    """
    Normalize different possible model-return shapes into clean text:
    - dict with message/content
    - object with .message.content
    - raw string
    Also trims whitespace, collapses multiple blank lines, normalizes bullets.
    """
    text = None
    try:
        # dict-like
        if isinstance(obj, dict):
            if "message" in obj and isinstance(obj["message"], dict):
                text = obj["message"].get("content")
            elif "choices" in obj and obj["choices"]:
                choice0 = obj["choices"][0]
                if isinstance(choice0, dict):
                    text = (choice0.get("message") or {}).get("content") or choice0.get("text")
            elif "output" in obj:
                text = obj.get("output")
        # some clients return objects with .message
        elif hasattr(obj, "message"):
            msg = getattr(obj, "message")
            if isinstance(msg, dict):
                text = msg.get("content")
            elif hasattr(msg, "content"):
                text = getattr(msg, "content")
        # otherwise fallback to str
    except Exception:
        text = None

    if text is None:
        try:
            text = str(obj)
        except Exception:
            text = ""

    # Post-process the text
    text = text.strip()
    # collapse repeated blank lines
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    # fix leading/trailing spaces per line
    text = "\n".join(line.rstrip() for line in text.splitlines())
    # normalize common bullet markers: convert leading whitespace + number. to "1. "
    text = re.sub(r"^\s*([0-9]+)\.\s+", lambda m: m.group(1) + ". ", text, flags=re.M)
    text = re.sub(r"^\s*-\s+", "- ", text, flags=re.M)
    # remove extraneous "Message(...)" representations sometimes produced by reprs
    text = re.sub(r"Message\(.*?content='(.*?)'\).*", r"\1", text, flags=re.S)
    return text.strip()


def _safe_ollama_chat(messages: List[Dict[str, str]], model: str = MODEL_NAME, max_tokens: int = 512, retries: int = 3) -> str:
    """
    Sends messages to an Ollama model and returns the model text.
    Retries on transient errors.
    """
    _ensure_ollama_available()
    prompt = messages_to_prompt(messages)
    last_err = None
    for attempt in range(retries):
        try:
            # Use ollama.chat which returns a dict-like object in many versions
            resp = ollama.chat(model=model, messages=[{"role": "user", "content": prompt}])
            return normalize_model_output(resp)
        except Exception as e:
            last_err = e
            # Exponential/backoff-ish
            time.sleep(1 + attempt * 2)
    raise RuntimeError(f"Ollama API failed after {retries} tries: {last_err}")


def chunk_text(text: str, max_chars: int = 8000) -> List[str]:
    """Naive character-based chunking."""
    if not text:
        return []
    return [text[i:i + max_chars] for i in range(0, len(text), max_chars)]


def summarize_source(source_title: str, source_url: str, text: str) -> Dict[str, Any]:
    """
    Summarize a single source. Returns a dict with keys:
    {url, title, summary, note}
    """
    if not text:
        return {"url": source_url, "title": source_title, "summary": None, "note": "No text extracted"}

    chunks = chunk_text(text, max_chars=7000)
    chunk_summaries = []

    for c in chunks:
        messages = [
            {"role": "system", "content": "You are a helpful summarization assistant. Summarize the following source into 3 concise bullet points and a one-sentence takeaway. If the source mentions methods or reliability, mention those briefly."},
            {"role": "user", "content": f"SOURCE URL: {source_url}\nTITLE: {source_title}\n\nTEXT:\n{c}\n\nPlease produce: (1) three short bullet points (each 1 line), (2) one-line takeaway. Keep it concise."}
        ]
        try:
            raw = _safe_ollama_chat(messages, model=MODEL_NAME, max_tokens=300)
            out = normalize_model_output(raw)
        except Exception as e:
            out = f"[summary failed: {e}]"
        chunk_summaries.append(out)

    if len(chunk_summaries) == 1:
        combined = chunk_summaries[0]
    else:
        combine_prompt = "You are given multiple partial summaries for the same source. Combine them into a single unified summary: 3 bullets + 1-sentence takeaway. Avoid repetition."
        messages = [
            {"role": "system", "content": combine_prompt},
            {"role": "user", "content": "\n\n---\n".join(chunk_summaries)}
        ]
        try:
            raw_combined = _safe_ollama_chat(messages, model=MODEL_NAME, max_tokens=350)
            combined = normalize_model_output(raw_combined)
        except Exception as e:
            combined = "\n".join(chunk_summaries)

    return {"url": source_url, "title": source_title, "summary": combined, "note": None}


def simple_synthesis_fallback(query: str, per_source_summaries: List[Dict[str, Any]]) -> str:
    """
    Deterministic fallback: builds 1-sentence overall summary + up to 5 bullets
    from per_source_summaries. Safe, no LLM needed.
    """
    snippets = []
    for s in per_source_summaries:
        txt = s.get("summary") or ""
        if not txt:
            continue
        # pick first meaningful sentence from the summary
        first_line = txt.strip().splitlines()[0]
        # split by period for a short phrase
        cand = first_line.split('. ')[0].strip()
        if cand:
            snippets.append(cand)

    if snippets:
        overall = "Consensus from sources: " + "; ".join(snippets[:2]) + "."
    else:
        overall = f"No automated synthesis available for query: {query}"

    bullets = []
    seen = set()
    for s in per_source_summaries:
        txt = s.get("summary") or ""
        # take up to first 2 lines as bullets
        for ln in txt.strip().splitlines()[:2]:
            clean = ln.strip()
            if clean and clean not in seen:
                # ensure it ends with period
                if not clean.endswith('.'):
                    clean = clean + '.'
                bullets.append(clean)
                seen.add(clean)
            if len(bullets) >= 5:
                break
        if len(bullets) >= 5:
            break

    if not bullets:
        # fallback to titles/urls
        for s in per_source_summaries:
            t = (s.get("title") or s.get("url") or "").strip()
            if t and t not in seen:
                bullets.append((t if t.endswith('.') else t + '.'))
            if len(bullets) >= 5:
                break

    reliability = ("Reliability: This fallback uses only extracted source summaries (no model). "
                   "Check original sources for details and paywalled content.")

    out = overall + "\n\nKey points:\n"
    for b in bullets:
        out += f"- {b}\n"
    out += f"\n{reliability}"
    return out


def make_final_report(query: str, per_source_summaries: List[Dict[str, Any]]) -> str:
    """
    Try model-based synthesis; if empty or error, use simple_synthesis_fallback.
    """
    combined_input = ""
    for i, s in enumerate(per_source_summaries, start=1):
        combined_input += f"[{i}] TITLE: {s.get('title')}\nURL: {s.get('url')}\nSUMMARY:\n{s.get('summary') or 'No summary'}\n\n"

    prompt = (
        f"You are an assistant that synthesizes several source summaries into a short, structured report.\n"
        f"User query: {query}\n\n"
        f"Here are brief summaries of candidate sources:\n\n{combined_input}\n\n"
        "Produce a short structured report with sections:\n"
        "1) One-sentence overall summary.\n"
        "2) 5 key bullets.\n"
        "3) A short 'Reliability/Limitations' note.\n"
        "Keep under ~400-600 words."
    )

    messages = [
        {"role": "system", "content": "You synthesize short web-source summaries into a concise evidence summary."},
        {"role": "user", "content": prompt}
    ]

    try:
        raw = _safe_ollama_chat(messages, model=MODEL_NAME, max_tokens=800)
        output = normalize_model_output(raw)
        if not output or not output.strip():
            print("make_final_report: model returned empty — using fallback.")
            return simple_synthesis_fallback(query, per_source_summaries)
        print("make_final_report: model synthesis succeeded.")
        return output
    except Exception as e:
        print(f"make_final_report: model synthesis failed: {e} — using fallback.")
        return simple_synthesis_fallback(query, per_source_summaries)



def make_final_report(query: str, per_source_summaries: List[Dict[str, Any]]) -> str:
    """
    Synthesize per-source summaries into a final report string.
    Uses Ollama if available; if the model returns empty or errors, fallback to
    a deterministic non-LLM synthesis (simple_synthesis_fallback).
    """
    combined_input = ""
    for i, s in enumerate(per_source_summaries, start=1):
        combined_input += f"[{i}] TITLE: {s.get('title')}\nURL: {s.get('url')}\nSUMMARY:\n{s.get('summary') or 'No summary'}\n\n"

    prompt = (
        f"You are an assistant that synthesizes several source summaries into a short, structured report.\n"
        f"User query: {query}\n\n"
        f"Here are brief summaries of candidate sources:\n\n{combined_input}\n\n"
        "Produce a short structured report with sections:\n"
        "1) One-sentence overall summary of what the best available sources say.\n"
        "2) 5 key bullets (concise) that capture the most important findings/claims.\n"
        "3) A brief 'Reliability/Limitations' paragraph (1-2 sentences) noting any gaps or cautions.\n"
        "4) A numbered list of the original sources with url and a one-line note (from the summary).\n"
        "Keep the whole report under ~400-600 words and user-friendly."
    )

    messages = [
        {"role": "system", "content": "You synthesize short literature / web-source summaries into a concise evidence summary."},
        {"role": "user", "content": prompt}
    ]

    try:
        raw = _safe_ollama_chat(messages, model=MODEL_NAME, max_tokens=800)
        output = normalize_model_output(raw)
        # If model returned nothing or only whitespace, use fallback
        if not output or not output.strip():
            # log notice (prints to server console)
            print("make_final_report: Ollama returned empty output; using fallback synthesis.")
            return simple_synthesis_fallback(query, per_source_summaries)
        return output
    except Exception as e:
        # log the exception for debugging
        print(f"make_final_report: Ollama synthesis failed with error: {e}")
        # fallback to simple deterministic synthesis
        return simple_synthesis_fallback(query, per_source_summaries)



def summarize_sources(sources_extracted: List[Dict[str, Any]]):
    """
    Main entrypoint: receives sources_extracted (list of dicts with keys: title, url, text, error)
    Returns (per_source_summaries, final_report_text)
    """
    per_source_summaries = []
    for s in sources_extracted:
        title = s.get("title") or ""
        url = s.get("url")
        text = s.get("text")
        note = s.get("error")
        if note:
            per_source_summaries.append({"title": title, "url": url, "summary": None, "note": note})
            continue
        try:
            ss = summarize_source(title, url, text)
            per_source_summaries.append(ss)
        except Exception as e:
            per_source_summaries.append({"title": title, "url": url, "summary": None, "note": f"summarization error: {e}"})

    final_report = make_final_report(" / ".join([s.get("url", "") for s in sources_extracted]), per_source_summaries)
    return per_source_summaries, final_report
