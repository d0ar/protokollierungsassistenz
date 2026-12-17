"""
Browser test for requirement 30: live recording (with pause, interruption and resume),
single speaker without diarization, dictation flow with the "Diktat" protocol type.

Chromium gets a fake microphone that plays the given WAV file (one speaker). Runs against
the https address (a secure context, so the microphone is allowed; sign-in and group:
e2e_signin.py). Creates its own session and deletes it at the end.
    python3 features_30.py /data/dictation.wav
"""
import os
import re
import sys
import time

from playwright.sync_api import expect, sync_playwright

from e2e_signin import api, choose_group, delete_session, new_context, sign_in

OUT = os.environ.get("OUT_DIR", "/out")
WAV = sys.argv[1]
TITLE = "E2E Diktat"
NAME = "E2E Sprecherin"


def wait_level(page, timeout=15):
    """Level meter moves (polled: wait_for_function needs eval, which the CSP forbids)."""
    end = time.time() + timeout
    while time.time() < end:
        if page.evaluate("() => Number(document.querySelector('[role=meter]')?.getAttribute('aria-valuenow'))") > 5:
            return
        page.wait_for_timeout(250)
    raise TimeoutError("level meter does not move")


def step(msg):
    print("STEP", msg, flush=True)


sid = None
with sync_playwright() as p:
  try:
    browser = p.chromium.launch(args=[
        "--use-fake-ui-for-media-stream",
        "--use-fake-device-for-media-stream",
        f"--use-file-for-fake-audio-capture={WAV}",
    ])
    context = new_context(browser, viewport={"width": 1400, "height": 950}, permissions=["microphone"])
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ----- start page: live recording, one speaker, "Diktat" suggested -----
    sign_in(page)
    choose_group(page)
    page.get_by_role("tab", name="Live aufnehmen").click()
    page.get_by_label("Titel").fill(TITLE)
    expect(page.get_by_role("checkbox", name=re.compile("Nur eine Person spricht"))).to_be_checked()
    expect(page.get_by_label("Protokolltyp")).to_have_value("diktat")
    page.get_by_label("Name der sprechenden Person").fill(NAME)
    page.screenshot(path=f"{OUT}/r1-start.png")
    page.get_by_role("button", name="Weiter zur Aufnahme").click()
    page.wait_for_url(re.compile(r"\?s="))
    sid = re.search(r"s=([0-9a-f]+)", page.url).group(1)
    view = page.get_by_test_id("recording-view")
    expect(view).to_be_visible()
    meter = page.get_by_role("meter", name="Pegel")
    wait_level(page)
    step(f"recording view open, level meter moves ({meter.get_attribute('aria-valuenow')} %)")

    # ----- record, pause, continue -----
    page.get_by_role("button", name="Start", exact=True).click()
    expect(page.get_by_text("Aufnahme läuft", exact=True)).to_be_visible()
    page.wait_for_timeout(12_000)
    page.get_by_role("button", name="Pause", exact=True).click()
    expect(page.get_by_text("Pausiert", exact=True)).to_be_visible()
    paused_at = page.locator(".tabular-nums").first.inner_text()
    page.wait_for_timeout(3_000)
    assert page.locator(".tabular-nums").first.inner_text() == paused_at, "timer runs during pause"
    page.get_by_role("button", name="Weiter", exact=True).click()
    page.wait_for_timeout(8_000)
    saved = page.get_by_text(re.compile("Auf dem Server gesichert")).inner_text()
    step(f"recorded with a pause at {paused_at}; {saved}")
    page.screenshot(path=f"{OUT}/r2-recording.png")

    # ----- interruption: leave the page while recording, then continue -----
    page.get_by_title("Zur Sitzungsliste").click()
    row = page.locator("li").filter(has_text=TITLE)
    expect(row.get_by_text("Aufnahme unterbrochen")).to_be_visible(timeout=15_000)
    stored = api(f"/api/sessions/{sid}")["recording"]
    step(f"interrupted: {row.inner_text()!r}; parts {[(x['bytes'], x['next_seq']) for x in stored['parts']]}")
    assert stored["parts"][0]["bytes"] > 0
    row.get_by_role("button", name="Öffnen").click()
    resume = page.get_by_role("button", name=re.compile("Fort.?setzen"))
    expect(resume).to_be_visible()
    wait_level(page)
    resume.click()
    expect(page.get_by_text("Aufnahme läuft", exact=True)).to_be_visible()
    page.wait_for_timeout(8_000)
    page.get_by_role("button", name="Stopp und transkribieren").click()

    # ----- dictation flow: transcribed, summarized with "Diktat", protocol page -----
    page.wait_for_url(re.compile(r"v=protocol"), timeout=600_000)
    expect(page.get_by_label("Protokolltyp")).to_have_value("diktat")
    expect(page.get_by_role("button", name=re.compile(r"Gesamtes Gespräch.*· fertig"))).to_be_visible(timeout=600_000)
    summary = page.locator(".whitespace-pre-wrap").first.inner_text()
    transcript = page.get_by_test_id("transcript").inner_text()
    step(f"summary ({len(summary)} chars): {summary[:300]!r}")
    assert summary.strip() and f"{NAME}:" in transcript and "SPEAKER_01" not in transcript
    page.screenshot(path=f"{OUT}/r3-protocol.png")

    meta = api(f"/api/sessions/{sid}")
    step(f"session: duration {meta['duration_seconds']}s, parts {len(meta['recording']['parts'])}, "
         f"speakers {meta['speaker_count']}, options {meta['options']}")
    assert meta["recording"]["state"] == "done" and len(meta["recording"]["parts"]) == 2
    assert meta["speaker_count"] == 1 and 20 < meta["duration_seconds"] < 45
    speakers = api(f"/api/sessions/{sid}/speakers")["speakers"]
    assert all(not v["has_embedding"] and not v["pending"] for v in speakers.values())
    step(f"page errors: {errors[:3]}")
    assert not errors
    page.goto("about:blank")
    browser.close()
  except Exception:
    try:
        page.screenshot(path=f"{OUT}/r-failure.png")
    except Exception:
        pass
    raise
  finally:
    try:
        browser.close()
    except Exception:
        pass
    if sid:
        delete_session(sid, step)
