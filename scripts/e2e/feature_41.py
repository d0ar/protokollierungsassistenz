"""
Browser test for requirement 41: prompt addition per TOP on the protocol page.

Works on COPIES of existing sessions (never on originals): pass the id of a session with
agenda and summaries and the id of a dictation. Generates with the real LLM.
    python3 feature_41.py <session-id-with-agenda> <dictation-session-id>
Sign-in: e2e_signin.py. Screenshots go to OUT_DIR.
"""
import os
import re
import sys
import time

from playwright.sync_api import expect, sync_playwright

from e2e_signin import BASE, api, new_context, sign_in

OUT = os.environ.get("OUT_DIR", "/out")
SID, DICTATION = sys.argv[1], sys.argv[2]
SHORTER = "Fasse diesen TOP deutlich kürzer zusammen"


def step(msg):
    print("STEP", msg, flush=True)


def wait_summary(sid, top_id, predicate, timeout=600):
    end = time.time() + timeout
    while time.time() < end:
        entry = api(f"/api/sessions/{sid}/summaries")["summaries"].get(top_id)
        if entry and predicate(entry):
            return entry
        time.sleep(3)
    raise TimeoutError(f"summary of {top_id} did not reach the expected state")


def summary_text(page):
    return page.locator(".leading-relaxed").first.inner_text()


with sync_playwright() as p:
    browser = p.chromium.launch()
    context = new_context(browser, viewport={"width": 1600, "height": 1000})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())  # "von Hand bearbeitet – trotzdem neu generieren?"
    sign_in(page)

    # ----- session with agenda: pick a TOP with a finished summary -----
    state = api(f"/api/sessions/{SID}/state")["state"]
    summaries = api(f"/api/sessions/{SID}/summaries")["summaries"]
    assert not state.get("promptAdditions"), "the copy must start without additions"
    top = next(t for t in state["tops"] if (summaries.get(t["id"]) or {}).get("text"))
    old = summaries[top["id"]]["text"]
    step(f"TOP {top['number']} „{top['title'][:40]}“, current summary {len(old)} characters")

    page.goto(f"{BASE}/?s={SID}&v=protocol")
    agenda_entry = page.get_by_role("button", name=re.compile(re.escape(top["title"][:30])))
    agenda_entry.first.click()
    toggle = page.get_by_role("button", name=re.compile("^Prompt-Ergänzung für diesen TOP"))
    expect(toggle).to_have_attribute("aria-expanded", "false")  # collapsed without addition
    toggle.click()
    field = page.get_by_label("Prompt-Ergänzung für diesen TOP")
    page.get_by_role("button", name="Kürzer", exact=True).click()
    page.get_by_role("button", name="Kürzer", exact=True).click()  # a second click adds nothing
    expect(field).to_have_value(re.compile(f"^{SHORTER}"))
    assert field.input_value().count(SHORTER) == 1
    expect(page.get_by_text("Prompt-Ergänzung geändert – noch nicht angewendet")).to_be_visible()
    expect(agenda_entry.first).to_contain_text("mit Ergänzung")
    expect(agenda_entry.first).to_contain_text("fertig")  # a hint only, not "veraltet"
    page.get_by_role("button", name="Prompt des Protokolltyps anzeigen").click()
    expect(page.locator("pre").first).not_to_be_empty()
    page.screenshot(path=f"{OUT}/r41-1-addition.png")
    step("addition entered via preset (once), hint shown, TOP still „fertig“, type prompt visible")

    # ----- regenerate with the addition -----
    page.get_by_role("button", name="Neu generieren", exact=True).click()
    done = wait_summary(SID, top["id"], lambda e: e["status"] == "done" and e.get("prompt_addition"))
    assert done["prompt_addition"].startswith(SHORTER)
    assert done["previous"]["text"] == old
    expect(page.get_by_text("Erzeugt mit Prompt-Ergänzung:")).to_be_visible(timeout=30_000)
    expect(page.get_by_text("Prompt-Ergänzung geändert – noch nicht angewendet")).to_have_count(0)
    new = summary_text(page)
    page.screenshot(path=f"{OUT}/r41-2-regenerated.png")
    step(f"regenerated with addition: {len(old)} → {len(new)} characters ({done['duration_seconds']} s)")

    # ----- the addition is saved with the working state -----
    time.sleep(3)
    page.reload()
    page.get_by_role("button", name=re.compile(re.escape(top["title"][:30]))).first.click()
    expect(page.get_by_label("Prompt-Ergänzung für diesen TOP")).to_have_value(re.compile(f"^{SHORTER}"))
    expect(page.get_by_text("aktiv", exact=True)).to_be_visible()
    stored = api(f"/api/sessions/{SID}/state")["state"]["promptAdditions"]
    assert stored[top["id"]].startswith(SHORTER)
    step("after reload: field open with the addition, marked „aktiv“, stored in the working state")

    # ----- previous version: text swapped, field unchanged -----
    page.get_by_role("button", name="Vorherige Version", exact=True).click()
    expect(page.locator(".leading-relaxed").first).to_have_text(old.strip(), timeout=10_000)
    expect(page.get_by_label("Prompt-Ergänzung für diesen TOP")).to_have_value(re.compile(f"^{SHORTER}"))
    expect(page.get_by_text("Prompt-Ergänzung geändert – noch nicht angewendet")).to_be_visible()
    page.screenshot(path=f"{OUT}/r41-3-previous.png")
    page.get_by_role("button", name="Vorherige Version", exact=True).click()  # back to the shorter one
    expect(page.get_by_text("Erzeugt mit Prompt-Ergänzung:")).to_be_visible()
    step("previous version restores the old text, field kept, hint shown; swapped back")

    # ----- clear the field again: no addition any more -----
    field = page.get_by_label("Prompt-Ergänzung für diesen TOP")
    field.fill("")
    expect(page.get_by_text("aktiv", exact=True)).to_have_count(0)
    page.get_by_role("button", name="Diese Ergänzung übernehmen").click()
    expect(field).to_have_value(re.compile(f"^{SHORTER}"))
    step("„Diese Ergänzung übernehmen“ puts the version's addition back into the cleared field")

    # ----- dictation: same field for the whole conversation -----
    page.goto(f"{BASE}/?s={DICTATION}&v=protocol")
    page.get_by_role("button", name=re.compile("^Prompt-Ergänzung für diesen TOP")).click()
    marker = "Beginne die Zusammenfassung mit der Überschrift „Kurzvermerk“."
    page.get_by_label("Prompt-Ergänzung für diesen TOP").fill(marker)
    dstate = api(f"/api/sessions/{DICTATION}/state")["state"]
    dtop = dstate["tops"][0]["id"]
    page.get_by_role("button", name="Neu generieren", exact=True).click()
    ddone = wait_summary(DICTATION, dtop, lambda e: e["status"] == "done" and e.get("prompt_addition"))
    assert ddone["prompt_addition"] == marker
    page.screenshot(path=f"{OUT}/r41-4-dictation.png")
    step(f"dictation regenerated with addition; text starts with: {ddone['text'][:60]!r}")

    time.sleep(3)  # let the debounced state save finish before closing
    browser.close()
    assert not errors, errors
    step("no page errors")
