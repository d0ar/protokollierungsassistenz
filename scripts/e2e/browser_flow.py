"""
End-to-end browser test of the main workflow (requirements 2-11, 14-16).

Clicks through a real, already transcribed session in Chromium and writes
screenshots. Use a disposable session: its working state is reset at the start.
The prompt per TOP is changed temporarily and reset to the default at the end, the
highlight terms are cleared.

Run on the machine where the stack is up (frontend at BASE_URL):

    docker run --rm --network host \
      -v "$PWD/scripts/e2e:/e2e" -v /tmp/pa-e2e:/out -v /path/to/testdata:/data:ro \
      mcr.microsoft.com/playwright/python:v1.49.1-noble \
      bash -c "pip install -q playwright==1.49.1 && BASE_URL=http://localhost:3000 \
               python3 /e2e/browser_flow.py <session-id> /data/einladung.pdf"

Every step prints "STEP …"; any failed expectation raises.
"""
import os
import json, sys, urllib.request
from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get("BASE_URL", "http://localhost:3000")
SID = sys.argv[1]
PDF = sys.argv[2]
OUT = os.environ.get("OUT_DIR", "/out")
log = []
def step(msg):
    log.append(msg); print("STEP", msg, flush=True)

def api(path, method="GET", body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"}, method=method)
    return json.load(urllib.request.urlopen(req))

with sync_playwright() as p:
    browser = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
    page = browser.new_page(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    errors = []
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))

    cur = api(f"/api/sessions/{SID}/state")
    api(f"/api/sessions/{SID}/state", "PUT", {"revision": cur["revision"], "state": {}})
    page.goto(BASE)
    expect(page.get_by_text("Letzte Sitzungen")).to_be_visible()
    page.screenshot(path=f"{OUT}/01-start.png")
    step("start page")

    page.goto(f"{BASE}/?s={SID}")
    drawer = page.get_by_role("complementary", name="Sprecher zuordnen")
    expect(drawer.get_by_text("Sprecher zuordnen", exact=True)).to_be_visible(timeout=20000)
    page.wait_for_timeout(800)
    page.screenshot(path=f"{OUT}/02-assign-drawer.png")
    step("speaker drawer opened automatically")

    # requirement 10: sample playback, stop, same sample again, other speaker
    audio = drawer.locator("audio")
    btns = drawer.get_by_role("button", name="▶ Ausschnitt anhören")
    btns.first.click(); page.wait_for_timeout(1200)
    t1 = audio.evaluate("a => [a.paused, a.currentTime]")
    drawer.get_by_role("button", name="⏸ Stopp").click(); page.wait_for_timeout(300)
    t2 = audio.evaluate("a => [a.paused, a.currentTime]")
    btns.first.click(); page.wait_for_timeout(1200)
    t3 = audio.evaluate("a => [a.paused, a.currentTime]")
    btns.nth(1).click(); page.wait_for_timeout(1200)
    t4 = audio.evaluate("a => [a.paused, a.currentTime]")
    step(f"sample playback first={t1} after-stop={t2} again={t3} other-speaker={t4}")
    assert t1[0] is False and t2[0] is True and t3[0] is False and t4[0] is False, "sample playback broken"
    drawer.get_by_label("Name für SPEAKER_00").fill("Frau Vorsitzende")
    drawer.get_by_role("button", name="Schließen").click()

    # requirement 2: upload invitation -> dialog
    page.locator('input[type=file][accept*="pdf"]').set_input_files(PDF)
    dialog = page.get_by_role("dialog", name="Tagesordnung neu einlesen")
    expect(dialog).to_be_visible(timeout=60000)
    page.screenshot(path=f"{OUT}/03-reextract-dialog.png")
    dialog.get_by_role("button", name="Übernehmen").click()
    expect(page.get_by_text("Tagesordnung übernommen")).to_be_visible()
    step("invitation uploaded and agenda applied")

    # select TOP 1 and assign the first paragraphs, shift-click a range
    page.get_by_role("button", name="1. Feststellung").first.click()
    rows = page.get_by_test_id("transcript").locator(":scope > div")
    rows.nth(0).click(); rows.nth(3).click(modifiers=["Shift"])
    page.get_by_role("button", name="2. Bestätigung der Tagesordnung").first.click()
    rows.nth(4).click(); rows.nth(5).click(modifiers=["Shift"])
    page.get_by_role("button", name="5. Bürgernahe").first.click()
    rows.nth(6).click(); rows.nth(20).click(modifiers=["Shift"])
    page.wait_for_timeout(300)
    step("assigned " + page.get_by_text("Sätze zugeordnet").inner_text())

    # requirement 15: sentence view, split a paragraph
    page.get_by_role("button", name="Sätze", exact=True).click()
    page.get_by_role("button", name="3. Bestätigung der Protokollantin").first.click()
    srows = page.get_by_test_id("transcript").locator(":scope > div")
    srows.nth(1).click()
    page.get_by_role("button", name="Absätze", exact=True).click()
    page.wait_for_timeout(300)
    mixed = page.get_by_text("gemischt").count()
    step(f"paragraph view shows {mixed} mixed paragraph(s)")
    page.screenshot(path=f"{OUT}/04-assigned-mixed.png")

    # requirement 5: search
    search = page.get_by_label("Im Transkript suchen")
    search.fill("Haushalt"); search.press("Enter"); search.press("Enter")
    page.wait_for_timeout(700)
    counter = page.get_by_label("Im Transkript suchen").locator("xpath=..").locator("span.tabular-nums").inner_text()
    step(f"search counter {counter}")
    page.screenshot(path=f"{OUT}/05-search.png")

    # requirement 14: jump by clicking the selected TOP again
    page.get_by_role("button", name="1. Feststellung").first.click()
    page.wait_for_timeout(600)
    back = page.get_by_role("button", name="↩ Zurück zur vorherigen Stelle").count()
    step(f"jump: back chip visible={back}")

    # requirement 6: delete + undo
    top2 = page.get_by_role("button", name="2. Bestätigung der Tagesordnung").first
    top2.hover()
    page.get_by_role("button", name="TOP löschen").nth(1).click()
    expect(page.get_by_role("status").filter(has_text="gelöscht")).to_be_visible()
    page.screenshot(path=f"{OUT}/06-deleted-toast.png")
    page.get_by_role("status").filter(has_text="gelöscht").get_by_role("button", name="Rückgängig").click()
    expect(page.get_by_role("button", name="2. Bestätigung der Tagesordnung").first).to_be_visible()
    step("delete + undo ok: " + page.get_by_text("TOP wiederhergestellt").inner_text())

    # requirement 7: move TOP 3 up
    page.get_by_role("button", name="3. Bestätigung der Protokollantin").first.hover()
    page.get_by_role("button", name="Nach oben").nth(2).click()
    page.wait_for_timeout(1500)  # let the delayed save run
    order = [t["number"] for t in api(f"/api/sessions/{SID}/state")["state"]["tops"]][:4]
    step(f"saved order after move: {order}")
    assert order[:3] == ["1", "3", "2"], "move did not keep the numbers with the TOPs"

    # requirement 9: highlight terms via settings
    page.get_by_role("button", name="⚙ Einstellungen").click()
    page.get_by_label("Hervorhebungsbegriffe").fill("Haushalt\nAusschuss")
    page.wait_for_timeout(1500)
    page.screenshot(path=f"{OUT}/07-settings.png")
    page.get_by_role("complementary", name="Einstellungen").get_by_role("button", name="Schließen").click()
    page.wait_for_timeout(300)
    bold = page.locator("span.font-bold").count()
    step(f"highlighted spans in transcript: {bold}")

    # requirement 8: drag the divider
    sep = page.get_by_role("separator").first
    box = sep.bounding_box()
    page.mouse.move(box["x"] + 5, box["y"] + 200); page.mouse.down(); page.mouse.move(box["x"] + 205, box["y"] + 200, steps=5); page.mouse.up()
    page.wait_for_timeout(300)
    nb = page.get_by_role("separator").first.bounding_box()
    step(f"divider moved from x={box['x']:.0f} to x={nb['x']:.0f}")
    page.screenshot(path=f"{OUT}/08-resized.png")

    # protocol: missing summaries are generated and streamed
    page.get_by_role("button", name="Weiter zum Protokoll →").click()
    expect(page.get_by_text("Originaltranskript")).to_be_visible()
    page.get_by_role("button", name="5. Bürgernahe").first.click()
    page.wait_for_timeout(1500)
    page.screenshot(path=f"{OUT}/09-protocol-streaming.png")
    expect(page.get_by_role("button", name="↻ Neu generieren")).to_be_visible(timeout=180000)
    page.screenshot(path=f"{OUT}/10-protocol-done.png")
    first_text = page.locator(".whitespace-pre-wrap").first.inner_text()
    step(f"summary TOP 5: {len(first_text)} chars")

    # requirement 4: change prompt, then regenerate uses it; requirement 3: old text gone at once
    api("/api/settings", "PUT", {"prompt_top": "Fasse den Tagesordnungspunkt in genau zwei Sätzen zusammen. Beginne mit 'KURZ:'."})
    page.reload()
    page.get_by_role("button", name="5. Bürgernahe").first.click()
    expect(page.get_by_text("Prompt seit Erstellung geändert")).to_be_visible(timeout=10000)
    step("stale hint shown after prompt change")
    page.get_by_role("button", name="↻ Neu generieren").click()
    page.wait_for_timeout(400)
    page.screenshot(path=f"{OUT}/11-regenerating.png")
    status_visible = page.get_by_role("status").count()
    expect(page.get_by_role("button", name="↶ Vorherige Version")).to_be_visible(timeout=180000)
    new_text = page.locator(".whitespace-pre-wrap").first.inner_text()
    step(f"regenerated with new prompt: starts with {new_text[:40]!r}, status visible during run={status_visible}")
    page.screenshot(path=f"{OUT}/12-regenerated.png")
    page.get_by_role("button", name="↶ Vorherige Version").click()
    page.wait_for_timeout(800)
    restored = page.locator(".whitespace-pre-wrap").first.inner_text()
    step(f"restore previous: same as first = {restored == first_text}")
    api("/api/settings", "PUT", {"reset": ["prompt_top"], "highlight_terms": []})

    # requirement 11: audio per TOP
    with page.expect_download(timeout=120000) as dl:
        page.get_by_role("link", name="⬇ MP3").first.click()
    path = dl.value.path()
    step(f"downloaded {dl.value.suggested_filename} ({os.path.getsize(path)} bytes)")
    with page.expect_download(timeout=120000) as dl2:
        page.get_by_role("link", name="📄 Word (.docx)").click()
    step(f"downloaded {dl2.value.suggested_filename}")
    page.screenshot(path=f"{OUT}/13-export.png", full_page=True)

    step(f"console errors: {errors[:5]}")
    browser.close()
print("\n".join(log))
