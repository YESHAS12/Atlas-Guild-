# 🧠 AI Research Agent

Search · Extract · Summarize · Save

The AI Research Agent is a small research assistant that:
1. Takes a query (e.g., *"Impact of Mediterranean diet on heart health"*).
2. Searches the web for relevant sources.
3. Extracts and cleans the text from HTML or PDF.
4. Summarizes each source using a local LLM (via [Ollama](https://ollama.ai/)).
5. Synthesizes a final structured report.
6. Saves everything to a local SQLite database for future reference.

---

## ⚙️ How It Works

### Architecture
In simple steps:
1. **User query** → entered in the web UI.
2. **Fetcher/Extractor** → fetches raw content (via `requests`, `trafilatura`, `bs4`, `pypdf`).
3. **Summarizer** → uses Ollama’s local model (`mistral` by default) to summarize sources.
4. **Synthesizer** → merges per-source summaries into a final report.
5. **Database** → stores reports in SQLite.
6. **Web Interface** → Flask serves search, history, and report pages.


---

## 🚀 How to Run

### 1. Clone this repo
```bash
git clone https://github.com/yourusername/ai-research-agent.git
cd ai-research-agent
python -m venv svceenv
svceenv\Scripts\activate  
pip install -r requirements.txt
ollama pull mistral
python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000