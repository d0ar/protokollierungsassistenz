import threading

import pytest

from conftest import wait_for
from summarize import SummarizationResult
from test_api import create_session, wait_transcribed
from conftest import gurl

LINES = [{"speaker": "Vorsitzender", "text": "Wir kommen zu TOP 1."},
         {"speaker": "Frau Müller", "text": "Keine Einwände."}]


@pytest.fixture
def fake_llm(monkeypatch):
    """Replaces the streaming LLM call; records the prompts it was called with."""
    import main

    calls = []
    gate = {"event": None, "fail": None, "text": "Die Niederschrift wurde genehmigt."}

    def fake_stream(system_prompt, label, lines, on_text, on_thinking=None):
        calls.append({"system_prompt": system_prompt, "label": label, "lines": list(lines)})
        if on_thinking:
            on_thinking(120)
        if gate["event"] is not None:
            gate["event"].wait(5)
        if gate["fail"]:
            raise RuntimeError(gate["fail"])
        for word in gate["text"].split(" "):
            on_text(word + " ")
        return SummarizationResult(gate["text"], 0.1, "stop")

    monkeypatch.setattr(main, "stream_summary", fake_stream)
    return calls, gate


def generate(client, sid, top_id="t1", **extra):  # extra: overrides of the request body
    body = {"mode": "top", "top_number": "1", "top_title": "Genehmigung der Niederschrift",
            "lines": LINES, "input_fingerprint": "fp-1", **extra}
    r = client.post(f"/api/sessions/{sid}/summaries/{top_id}/generate", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def summary(client, sid, top_id="t1"):
    return client.get(f"/api/sessions/{sid}/summaries").json()["summaries"].get(top_id)


def wait_status(client, sid, status, top_id="t1"):
    return wait_for(lambda: (s := summary(client, sid, top_id)) and s["status"] == status and s)


@pytest.fixture
def sid(client, audio_bytes):
    sid = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, sid)
    return sid


def test_generate_uses_current_prompt_and_keeps_previous(client, sid, fake_llm):
    calls, gate = fake_llm
    started = generate(client, sid)
    assert started["status"] == "generating" and started["text"] == ""
    done = wait_status(client, sid, "done")
    assert done["text"] == "Die Niederschrift wurde genehmigt."
    assert done["input_fingerprint"] == "fp-1"
    assert calls[0]["label"] == "TOP 1: Genehmigung der Niederschrift"
    settings = client.get(gurl("/settings")).json()
    assert done["prompt_hash"] == settings["prompt_hashes"]["top"]

    # change the prompt right before regenerating: the new job must use it (requirement 4)
    client.put(gurl("/settings"), json={"prompt_top": "Neuer Prompt."})
    gate["text"] = "Zweite Fassung."
    regenerating = generate(client, sid)
    assert regenerating["text"] == ""  # old text is gone immediately
    assert regenerating["previous"]["text"] == "Die Niederschrift wurde genehmigt."
    done2 = wait_status(client, sid, "done")
    assert calls[-1]["system_prompt"] == "Neuer Prompt."
    assert done2["text"] == "Zweite Fassung."
    assert done2["prompt_hash"] == client.get(gurl("/settings")).json()["prompt_hashes"]["top"]

    restored = client.post(f"/api/sessions/{sid}/summaries/t1/restore").json()
    assert restored["text"] == "Die Niederschrift wurde genehmigt."
    assert restored["previous"]["text"] == "Zweite Fassung."  # restore can be undone


def test_generic_mode_uses_generic_prompt(client, sid, fake_llm):
    calls, _ = fake_llm
    client.put(gurl("/settings"), json={"prompt_generic": "Gesamt-Prompt."})
    generate(client, sid, mode="generic", top_number=None, top_title="Gesamtes Gespräch")
    wait_status(client, sid, "done")
    assert calls[0]["system_prompt"] == "Gesamt-Prompt."
    assert calls[0]["label"] == "TOP: Gesamtes Gespräch"


def test_failure_keeps_previous_for_restore(client, sid, fake_llm):
    _, gate = fake_llm
    generate(client, sid)
    wait_status(client, sid, "done")
    gate["fail"] = "LLM nicht erreichbar"
    generate(client, sid)
    failed = wait_status(client, sid, "failed")
    assert failed["error"] == "LLM nicht erreichbar"
    assert failed["previous"]["text"] == "Die Niederschrift wurde genehmigt."


def test_live_text_and_status_while_generating(client, sid, fake_llm):
    _, gate = fake_llm
    gate["event"] = threading.Event()
    generate(client, sid)
    running = wait_for(lambda: (s := summary(client, sid)) and s["job"] and s["job"]["status"] == "running" and s)
    assert running["status"] == "generating"
    assert "überlegt" in running["job"]["message"]
    gate["event"].set()
    wait_status(client, sid, "done")


def test_regenerate_while_running_supersedes(client, sid, fake_llm):
    _, gate = fake_llm
    gate["event"] = threading.Event()
    first = generate(client, sid)
    gate["text"] = "Neu."
    second = generate(client, sid)
    gate["event"].set()
    done = wait_status(client, sid, "done")
    assert done["job_id"] == second["job_id"] != first["job_id"]
    assert done["text"] == "Neu."


def test_manual_edit_marks_edited(client, sid, fake_llm):
    generate(client, sid)
    wait_status(client, sid, "done")
    r = client.put(f"/api/sessions/{sid}/summaries/t1", json={"text": "Von Hand."})
    assert r.json()["edited"] is True and r.json()["text"] == "Von Hand."


def test_generate_requires_lines(client, sid, fake_llm):
    r = client.post(f"/api/sessions/{sid}/summaries/t1/generate",
                    json={"mode": "top", "top_title": "x", "lines": []})
    assert r.status_code == 400
