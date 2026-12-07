"""
Browser test for requirements 25 (add speakers), 27 (jump to the played sample) and
29 (edit the transcript).

Creates its own session from the given recording + invitation and deletes it at the
end (with it the recomputed voice fingerprints). No speaker profile is created.
    python3 features_25_29.py /data/recording.mp3 /data/invitation.pdf
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "http://localhost:3000")
OUT = os.environ.get("OUT_DIR", "/out")
AUDIO, PDF = sys.argv[1], sys.argv[2]
NEW_NAME = "E2E Neue Stimme"


def step(msg):
    print("STEP", msg, flush=True)


def api(path, method="GET"):
    return json.load(urllib.request.urlopen(urllib.request.Request(BASE + path, method=method)))


def spans(page):
    return page.locator('[data-testid="transcript"] span[data-sid]')


sid = None
with sync_playwright() as p:
  try:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1600, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE)
    page.locator('input[type=file][accept*="audio"]').set_input_files(AUDIO)
    page.locator('input[type=file][accept*="pdf"]').set_input_files(PDF)
    page.get_by_role("button", name=re.compile("Hochladen und transkribieren")).click()
    page.wait_for_url(re.compile(r"\?s="))
    sid = re.search(r"s=([0-9a-f]+)", page.url).group(1)
    expect(page.get_by_test_id("transcript")).to_be_visible(timeout=900_000)
    step("session transcribed")

    # ----- 27: the drawer makes room and jumps to the sample -----
    drawer = page.get_by_role("complementary", name="Sprecher zuordnen")
    if not drawer.get_by_text("Sprecher zuordnen", exact=True).is_visible():
        page.get_by_role("button", name=re.compile("👥 Sprecher")).click()
    page.wait_for_timeout(600)
    box = page.get_by_test_id("transcript").bounding_box()
    dbox = drawer.bounding_box()
    step(f"transcript right edge {box['x'] + box['width']:.0f}, drawer left edge {dbox['x']:.0f}")
    assert box["x"] + box["width"] <= dbox["x"] + 1, "drawer covers the transcript"
    page.get_by_test_id("transcript").evaluate("el => el.scrollTo(0, el.scrollHeight)")  # away from the start
    rows = drawer.locator("[data-speaker]")
    target = rows.nth(rows.count() - 1)  # a speaker with little talk time: sample somewhere in the middle
    target.get_by_role("button", name=re.compile("Ausschnitt anhören")).click()
    framed = page.locator('[data-testid="transcript"] .ring-primary-500')
    expect(framed).to_have_count(1)
    page.wait_for_timeout(1200)
    fbox = framed.bounding_box()
    assert fbox and box["y"] <= fbox["y"] <= box["y"] + box["height"], "sample row not scrolled into view"
    page.screenshot(path=f"{OUT}/e1-drawer-jump.png")
    step(f"sample of {target.get_attribute('data-speaker')} framed in the transcript at y={fbox['y']:.0f}")
    drawer.get_by_role("button", name="Schließen").click()
    page.wait_for_timeout(400)

    # ----- 29/25: edit mode -----
    page.get_by_role("button", name="✎ Bearbeiten").click()
    expect(page.get_by_role("toolbar", name="Transkript bearbeiten")).to_be_visible()
    count0 = spans(page).count()
    # a paragraph with at least two sentences: give its second sentence a new speaker
    rows_multi = page.locator('[data-testid="transcript"] > div').filter(has=page.locator("span[data-sid] ~ span[data-sid]"))
    row = rows_multi.first
    second = row.locator("span[data-sid]").nth(1)
    moved_id = second.get_attribute("data-sid")
    second.click()
    expect(page.get_by_text("1 Satz markiert")).to_be_visible()
    page.get_by_role("button", name=re.compile("Sprecher ändern")).click()
    page.get_by_role("menuitem", name="+ Neuer Sprecher …").click()
    page.get_by_label("Name des neuen Sprechers").fill(NEW_NAME)
    page.get_by_role("button", name="Anlegen").click()
    expect(page.get_by_role("button", name=f"{NEW_NAME}:")).to_be_visible()
    step(f"sentence {moved_id} -> new speaker {NEW_NAME}")

    # text correction by double click
    edit_span = spans(page).nth(0)
    edit_id = edit_span.get_attribute("data-sid")
    edit_span.dblclick()
    area = page.get_by_label("Satz bearbeiten")
    area.fill(area.input_value() + " [korrigiert]")
    area.press("Enter")
    corrected = page.locator(f'[data-testid="transcript"] span[data-sid="{edit_id}"]')
    expect(corrected).to_contain_text("[korrigiert]")
    expect(corrected.locator('[aria-label^="Von Hand bearbeitet"]')).to_have_count(1)
    step(f"text of {edit_id} corrected, ✎ marker shown")

    # split the longest sentence in the middle
    lengths = spans(page).evaluate_all("els => els.map(e => [e.dataset.sid, e.textContent.length])")
    split_id = max(lengths, key=lambda x: x[1])[0]
    page.locator(f'[data-testid="transcript"] span[data-sid="{split_id}"]').dblclick()
    area = page.get_by_label("Satz bearbeiten")
    area.evaluate("el => { const i = el.value.indexOf(' ', Math.floor(el.value.length / 2)); el.focus(); el.setSelectionRange(i, i); }")
    page.get_by_role("button", name="✂ Hier teilen").click()
    expect(page.locator(f'[data-testid="transcript"] span[data-sid^="{split_id}~"]')).to_have_count(1)
    assert spans(page).count() == count0 + 1
    step(f"sentence {split_id} split in two")

    # delete a sentence, then undo and redo
    del_span = spans(page).nth(spans(page).count() - 1)
    del_id = del_span.get_attribute("data-sid")
    del_text = del_span.inner_text().strip()
    del_span.click()
    expect(page.get_by_text("1 Satz markiert")).to_be_visible()
    page.get_by_role("toolbar", name="Transkript bearbeiten").get_by_role("button", name="Löschen").click()
    expect(page.locator(f'[data-testid="transcript"] span[data-sid="{del_id}"]')).to_have_class(re.compile("line-through"))
    page.screenshot(path=f"{OUT}/e2-edit-mode.png")
    page.get_by_role("button", name="Rückgängig").click()
    expect(page.locator(f'[data-testid="transcript"] span[data-sid="{del_id}"]')).not_to_have_class(re.compile("line-through"))
    page.get_by_role("button", name="Wiederholen").click()
    step(f"sentence {del_id} deleted, undo/redo work")

    page.get_by_role("button", name="✓ Fertig").click()
    expect(page.locator(f'[data-testid="transcript"] span[data-sid="{del_id}"]')).to_have_count(0)
    step(f"edit mode left; deleted sentence hidden ({del_text[:40]!r})")

    # ----- 25: voice fingerprint of the new speaker is recomputed -----
    page.get_by_role("button", name=re.compile("👥 Sprecher")).click()
    new_row = drawer.locator('[data-speaker="MANUELL_01"]')
    expect(new_row).to_be_visible()
    expect(new_row.get_by_role("button", name="Als Profil speichern")).to_be_visible(timeout=180_000)
    speakers = api(f"/api/sessions/{sid}/speakers")["speakers"]
    step(f"speakers after recompute: { {k: (v['has_embedding'], v['pending']) for k, v in speakers.items()} }")
    assert speakers["MANUELL_01"]["has_embedding"] and not any(v["pending"] for v in speakers.values())
    page.screenshot(path=f"{OUT}/e3-drawer-new-speaker.png")
    drawer.get_by_role("button", name="Schließen").click()

    state = api(f"/api/sessions/{sid}/state")["state"]
    edits = state["transcriptEdits"]
    step(f"stored corrections: {len(edits)} sentences, names: {state['speakerNames']}")
    assert state["speakerNames"]["MANUELL_01"] == NEW_NAME
    assert edits[moved_id][0]["speaker"] == "MANUELL_01" and edits[del_id][0]["deleted"]
    assert len(edits[split_id]) == 2

    # ----- 29 on the protocol page -----
    page.get_by_role("button", name="Weiter zum Protokoll →").click()
    page.get_by_role("button", name=re.compile(r"2\. Bestätigung der Tagesordnung")).first.click()
    expect(spans(page).first).to_be_visible(timeout=30_000)
    page.get_by_role("button", name="✎ Bearbeiten").click()
    expect(page.get_by_role("toolbar", name="Transkript bearbeiten")).to_be_visible()
    first = spans(page).first
    fid = first.get_attribute("data-sid")
    first.dblclick()
    area = page.get_by_label("Satz bearbeiten")
    area.fill(area.input_value() + " (Protokollseite)")
    area.press("Enter")
    expect(page.locator(f'[data-testid="transcript"] span[data-sid="{fid}"]')).to_contain_text("(Protokollseite)")
    step(f"text edited on the protocol page ({fid})")
    page.get_by_role("button", name="↶").click()
    expect(page.locator(f'[data-testid="transcript"] span[data-sid="{fid}"]')).not_to_contain_text("(Protokollseite)")
    step("undone with ↶ in the protocol page toolbar")
    page.get_by_role("button", name="✓ Fertig").click()
    page.screenshot(path=f"{OUT}/e4-protocol.png")
    step(f"page errors: {errors[:3]}")
    assert not errors
    page.goto("about:blank")
    browser.close()
  except Exception:
    try:
        page.screenshot(path=f"{OUT}/e-failure.png")
    except Exception:
        pass
    raise
  finally:
    # a still open page keeps the session lock alive with its heartbeat -> DELETE would be 423
    try:
        browser.close()
    except Exception:
        pass
    if sid:
        for _ in range(15):
            try:
                urllib.request.urlopen(urllib.request.Request(f"{BASE}/api/sessions/{sid}", method="DELETE"))
                step("test session deleted")
                break
            except urllib.error.HTTPError as e:
                if e.code != 423:
                    raise
                time.sleep(5)
        else:
            raise RuntimeError(f"test session {sid} could not be deleted (still locked)")
