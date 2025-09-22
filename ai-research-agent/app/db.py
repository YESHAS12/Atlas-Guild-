import sqlite3
import json
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "reports.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT,
        created_at TEXT,
        summary TEXT,
        sources_json TEXT,
        raw_json TEXT,
        status TEXT
    )
    """)
    conn.commit()
    conn.close()

def save_report(query, summary, sources, raw_texts, status="done"):
    conn = get_conn()
    cur = conn.cursor()
    created_at = datetime.utcnow().isoformat()
    cur.execute(
        "INSERT INTO reports (query, created_at, summary, sources_json, raw_json, status) VALUES (?, ?, ?, ?, ?, ?)",
        (query, created_at, summary, json.dumps(sources, ensure_ascii=False), json.dumps(raw_texts, ensure_ascii=False), status)
    )
    rid = cur.lastrowid
    conn.commit()
    conn.close()
    return rid

def list_reports(limit=100):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id, query, created_at, summary, status FROM reports ORDER BY id DESC LIMIT ?", (limit,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_report(report_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM reports WHERE id = ?", (report_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    r = dict(row)
    r['sources'] = json.loads(r['sources_json']) if r['sources_json'] else []
    r['raw'] = json.loads(r['raw_json']) if r['raw_json'] else {}
    return r

# initialize DB on import
init_db()
