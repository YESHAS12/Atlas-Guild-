import os
import requests

SERPAPI_ENDPOINT = "https://serpapi.com/search.json"

def serpapi_search(query, num_results=3, api_key=None):
    """
    Query SerpAPI for web results. Returns list of dicts: {title, link, snippet}
    """
    key = api_key or os.environ.get("SERPAPI_API_KEY")
    if not key:
        raise RuntimeError("❌ SERPAPI_API_KEY not set in environment. Did you run setx and restart your terminal?")

    params = {
        "engine": "google",
        "q": query,
        "num": num_results,
        "api_key": key,
        "google_domain": "google.com",
        "gl": "us",
        "hl": "en"
    }

    resp = requests.get(SERPAPI_ENDPOINT, params=params, timeout=15)

    if resp.status_code != 200:
        raise RuntimeError(f"❌ Search failed (HTTP {resp.status_code}): {resp.text}")

    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"❌ SerpAPI error: {data['error']}")

    results = []
    for o in data.get("organic_results", [])[:num_results]:
        title = o.get("title") or o.get("serpapi_link") or ""
        link = o.get("link") or o.get("url") or ""
        snippet = o.get("snippet") or o.get("snippet_highlighted") or ""
        if link:
            results.append({"title": title, "link": link, "snippet": snippet})
        if len(results) >= num_results:
            break

    return results
