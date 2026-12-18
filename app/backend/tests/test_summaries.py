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

    def fake_stream(system_prompt, label, lines, on_text, on_thinking=None, addition=None):
        calls.append({"system_prompt": system_prompt, "label": label, "lines": list(lines),
                      "addition": addition})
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


def test_prompt_addition_is_passed_and_kept_per_version(client, sid, fake_llm):
    """Requirement 41: the addition reaches the LLM call and is stored with the version."""
    calls, gate = fake_llm
    generate(client, sid)
    first = wait_status(client, sid, "done")
    assert calls[0]["addition"] is None
    assert first["prompt_addition"] is None
    prompt_hash_before = first["prompt_hash"]

    gate["text"] = "Kurz."
    generate(client, sid, prompt_addition="  Fasse kürzer zusammen.  ")
    second = wait_status(client, sid, "done")
    assert calls[-1]["addition"] == "Fasse kürzer zusammen."
    assert second["prompt_addition"] == "Fasse kürzer zusammen."
    assert second["prompt_hash"] == prompt_hash_before  # the type's prompt is unchanged
    assert second["previous"]["prompt_addition"] is None

    restored = client.post(f"/api/sessions/{sid}/summaries/t1/restore").json()
    assert restored["prompt_addition"] is None
    assert restored["previous"]["prompt_addition"] == "Fasse kürzer zusammen."


def test_blank_prompt_addition_counts_as_none(client, sid, fake_llm):
    calls, _ = fake_llm
    generate(client, sid, prompt_addition="   \n ")
    done = wait_status(client, sid, "done")
    assert calls[0]["addition"] is None
    assert done["prompt_addition"] is None


def test_prompt_addition_length_is_limited(client, sid, fake_llm):
    calls, _ = fake_llm
    body = {"mode": "top", "top_number": "1", "top_title": "X", "lines": LINES,
            "prompt_addition": "x" * 2001}
    r = client.post(f"/api/sessions/{sid}/summaries/t1/generate", json=body)
    assert r.status_code == 422
    assert "2000 Zeichen" in r.json()["detail"]
    assert summary(client, sid) is None and calls == []
    generate(client, sid, prompt_addition="x" * 2000)  # exactly at the limit is fine
    assert wait_status(client, sid, "done")["prompt_addition"] == "x" * 2000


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
    try:
        # the job reports "Wartet auf das Sprachmodell" first, then the model's thinking
        running = wait_for(lambda: (s := summary(client, sid)) and s["job"] and s["job"]["status"] == "running"
                           and "überlegt" in s["job"]["message"] and s)
        assert running["status"] == "generating"
    finally:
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


def test_build_messages_puts_addition_before_the_answer_cue():
    from summarize import ADDITION_HEADING, build_messages

    plain = build_messages("System.", "TOP 1: X", "A: Hallo")
    assert plain[0] == {"role": "system", "content": "System."}
    assert ADDITION_HEADING not in plain[1]["content"]
    assert plain[1]["content"].endswith("A: Hallo\n\nZusammenfassung:")

    with_hint = build_messages("System.", "TOP 1: X", "A: Hallo", "  Nur Beschlüsse.\n")
    assert with_hint[0]["content"] == "System."  # the type's system prompt stays untouched
    assert with_hint[1]["content"].endswith(
        f"A: Hallo\n\n{ADDITION_HEADING}\nNur Beschlüsse.\n\nZusammenfassung:")
    assert build_messages("S", "L", "T", "  ")[1]["content"] == build_messages("S", "L", "T")[1]["content"]
