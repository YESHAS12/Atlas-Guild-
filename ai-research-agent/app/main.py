from dotenv import load_dotenv
load_dotenv()
import os
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from .search import serpapi_search
from .extractor import fetch_url
from .summarizer import summarize_sources
from .db import save_report, list_reports, get_report
import traceback


app = FastAPI(title="AI Research Agent")

BASE_DIR = os.path.dirname(__file__)
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    reports = list_reports()
    return templates.TemplateResponse("index.html", {"request": request, "reports": reports, "error": None})


@app.post("/search", response_class=HTMLResponse)
def do_search(request: Request, query: str = Form(...)):
    # Basic validation
    query = query.strip()
    if not query:
        return templates.TemplateResponse("index.html", {"request": request, "reports": list_reports(), "error": "Please enter a query."})

    # 1) Search via SerpAPI
    try:
        search_results = serpapi_search(query, num_results=3)
        if not search_results:
            return templates.TemplateResponse("index.html", {"request": request, "reports": list_reports(), "error": "No search results returned."})
    except Exception as e:
        return templates.TemplateResponse("index.html", {"request": request, "reports": list_reports(), "error": f"Search failed: {e}"})

    # 2) Fetch and extract up to 3 sources
    extracted = []
    raw_texts = {}
    for r in search_results:
        url = r.get("link")
        title = r.get("title") or ""
        try:
            ex = fetch_url(url)
        except Exception as e:
            ex = {"url": url, "text": None, "error": f"fetch exception: {e}", "title": title}
        # keep summary-friendly info
        extracted.append({"url": url, "title": title or ex.get("title"), "text": ex.get("text"), "error": ex.get("error")})
        # store raw (maybe large) truncated to some length to avoid DB bloat
        raw_texts[url] = (ex.get("text") or "")[:20000]  # keep first 20k chars

    # 3) Summarize with LLM
    try:
        per_source_summaries, final_report = summarize_sources(extracted)
    except Exception as e:
        per_source_summaries = []
        final_report = f"Summarization failed: {e}\n\n{traceback.format_exc()}"

    # 4) Save to DB
    sources_for_db = []
    for r, s in zip(search_results, per_source_summaries if per_source_summaries else [{}]*len(search_results)):
        sources_for_db.append({
            "title": r.get("title"),
            "url": r.get("link"),
            "snippet": r.get("snippet"),
            "summary": s.get("summary") if s else None,
            "note": s.get("note") if s else None
        })

    try:
        rid = save_report(query, final_report, sources_for_db, raw_texts, status="done")
    except Exception as e:
        return templates.TemplateResponse("index.html", {"request": request, "reports": list_reports(), "error": f"Failed to save report: {e}"})

    return RedirectResponse(url=f"/report/{rid}", status_code=303)


@app.get("/report/{report_id}", response_class=HTMLResponse)
def view_report(request: Request, report_id: int):
    report = get_report(report_id)
    if not report:
        return templates.TemplateResponse("index.html", {"request": request, "reports": list_reports(), "error": "Report not found."})
    return templates.TemplateResponse("report.html", {"request": request, "report": report})
