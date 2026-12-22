"""
Freezes a session of an installation into a test case. Reads the database read-only
(SQLite URI mode=ro) and the invitation PDF; writes nothing into the installation.

Taken from the session: transcript with the corrections of the working state (like
SessionStore.effective_sentences), speaker names, agenda (active TOPs), assignment,
committee and date. The invitation text is read once with the app's PDF extraction.
"""

from __future__ import annotations

import json
import re
import sqlite3
from difflib import SequenceMatcher
from pathlib import Path

from bench import llm  # noqa: F401  (puts app/backend on sys.path)
from bench import testcase
from bench.scoring import title_key

import extract_tops  # noqa: E402
import transcript  # noqa: E402


def _json(value):
    return json.loads(value) if isinstance(value, (str, bytes)) else value


def read_session(data_dir: Path, session_id: str) -> dict:
    db = data_dir / "protokoll.db"
    if not db.exists():
        raise FileNotFoundError(f"Datenbank {db} fehlt")
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        row = conn.execute("select title, meta from sessions where id = ?", (session_id,)).fetchone()
        if row is None:
            raise KeyError(f"Sitzung {session_id} nicht gefunden")
        title, meta = row[0], _json(row[1]) or {}
        doc = conn.execute("select data from session_documents where session_id = ? and name = 'transcript'",
                           (session_id,)).fetchone()
        if doc is None:
            raise KeyError(f"Sitzung {session_id} hat kein Transkript")
        state_row = conn.execute("select state, revision from session_states where session_id = ?",
                                 (session_id,)).fetchone()
    finally:
        conn.close()
    state = _json(state_row[0]) if state_row else None
    if not isinstance(state, dict) or not state.get("tops"):
        raise ValueError(f"Sitzung {session_id} hat keine Tagesordnung im Arbeitsstand")
    return {"title": title, "meta": meta, "transcript": _json(doc[0]), "state": state, "revision": state_row[1]}


def title_check(tops: list[dict], invitation_text: str) -> list[dict]:
    """Per TOP: is its title in the invitation text (normalised), else the most similar passage."""
    flat = title_key(invitation_text)
    words = flat.split()
    out = []
    for t in tops:
        key = title_key(t["title"])
        if key and key in flat:
            out.append({"nummer": t["number"], "titel": t["title"], "im_pdf": True})
            continue
        n = max(1, len(key.split()))
        best, best_text = 0.0, ""
        for i in range(max(1, len(words) - n + 1)):
            for m in (n - 1, n, n + 1):
                candidate = " ".join(words[i:i + max(1, m)])
                ratio = SequenceMatcher(None, key, candidate).ratio()
                if ratio > best:
                    best, best_text = ratio, candidate
        out.append({"nummer": t["number"], "titel": t["title"], "im_pdf": False,
                    "aehnlichste_stelle": best_text, "aehnlichkeit": round(best, 3)})
    return out


def freeze(data_dir: Path, session_id: str, target: Path, name: str | None = None) -> list[dict]:
    s = read_session(data_dir, session_id)
    state = s["state"]
    sentences = transcript.apply_edits(s["transcript"].get("sentences", []), state.get("transcriptEdits"))
    pdf = data_dir / "sessions" / session_id / (s["meta"].get("invitation_file") or "invitation.pdf")
    if not pdf.exists():
        raise FileNotFoundError(f"Einladung {pdf} fehlt")
    invitation_text = extract_tops.extract_text_from_pdf(str(pdf))
    ids = {x["id"] for x in sentences}
    top_ids = {t["id"] for t in state["tops"]}
    assignment = {sid: tid for sid, tid in (state.get("assignments") or {}).items() if sid in ids and tid in top_ids}
    meta = state.get("meta") or {}
    testcase.save(
        target, name=name or re.sub(r"[^\w-]+", "-", s["title"]).strip("-").lower(),
        invitation_text=invitation_text, sentences=sentences, speaker_names=state.get("speakerNames") or {},
        tops=state["tops"], committee=meta.get("committee"), date=meta.get("date"), assignment=assignment,
        source={"sitzung": session_id, "titel": s["title"], "revision_arbeitsstand": s["revision"]},
    )
    return title_check(state["tops"], invitation_text)
