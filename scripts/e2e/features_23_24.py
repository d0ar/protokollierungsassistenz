"""
Browser test for requirements 23 (corporate design) and 24 (protocol types).

Expects BRANDING=landkreis-oder-spree on the server. Creates its own session from the
given recording + invitation, a protocol type "E2E Ergebnisprotokoll", and removes both
at the end.
    python3 features_23_24.py /data/recording.mp3 /data/invitation.pdf
"""
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "http://localhost:3000")
OUT = os.environ.get("OUT_DIR", "/out")
AUDIO, PDF = sys.argv[1], sys.argv[2]
TYPE_NAME = "E2E Ergebnisprotokoll"


def step(msg):
    print("STEP", msg, flush=True)


def api(path, method="GET", body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"}, method=method)
    return json.load(urllib.request.urlopen(req))


sid = None
with sync_playwright() as p:
  try:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ----- 23: corporate design -----
    page.goto(BASE)
    logo = page.locator("header img").first
    expect(logo).to_be_visible()
    page.wait_for_function("document.fonts.status === 'loaded'")
    info = page.evaluate("""() => {
      const btn = [...document.querySelectorAll('button')].find(b => b.textContent.includes('Hochladen und transkribieren'));
      const img = document.querySelector('header img');
      return {
        logo: img.getAttribute('src'), logoLoaded: img.naturalWidth > 0,
        favicon: document.querySelector('link[rel=icon]').getAttribute('href'),
        title: document.title,
        primary: getComputedStyle(document.documentElement).getPropertyValue('--brand-primary').trim(),
        bodyFont: getComputedStyle(document.body).fontFamily,
        headingFont: getComputedStyle(document.querySelector('h2')).fontFamily,
        ptSans: document.fonts.check('16px "PT Sans"'), robotoSlab: document.fonts.check('bold 16px "Roboto Slab"'),
        surface: getComputedStyle(document.body).backgroundColor,
        button: btn ? getComputedStyle(btn).backgroundColor : null,
        footerLogos: document.querySelectorAll('footer img').length,
      };
    }""")
    step(f"design: {info}")
    assert info["logoLoaded"] and info["primary"] == "#106B56" and info["ptSans"] and info["robotoSlab"]
    assert info["favicon"] == "/branding/favicon.png" and info["footerLogos"] == 2
    page.screenshot(path=f"{OUT}/d1-start.png", full_page=True)

    # ----- 24: create a protocol type in the settings -----
    page.get_by_role("button", name="⚙ Einstellungen").click()
    page.get_by_role("button", name="＋ Neuer Typ").click()
    page.get_by_label("Name des neuen Protokolltyps").fill(TYPE_NAME)
    page.get_by_role("button", name=re.compile("Anlegen")).click()
    expect(page.get_by_role("tab", name=TYPE_NAME)).to_have_attribute("aria-selected", "true")
    prompt = page.get_by_label("Prompt pro TOP")
    prompt.fill("Fasse den Tagesordnungspunkt in genau einem Satz zusammen. Beginne mit 'ERGEBNIS:'.")
    expect(page.get_by_text("✓ gespeichert").first).to_be_visible(timeout=10_000)
    page.get_by_label("Beschreibung (erscheint bei der Auswahl)").fill("Nur ein Satz je TOP")
    prompt.click()  # blur saves the description
    page.wait_for_timeout(800)
    page.screenshot(path=f"{OUT}/d2-settings.png")
    step("protocol type created and edited in the settings")
    page.get_by_role("complementary", name="Einstellungen").get_by_role("button", name="Schließen").click()

    # ----- session: upload -> transcription -> automatic assignment -----
    page.locator('input[type=file][accept*="audio"]').set_input_files(AUDIO)
    page.locator('input[type=file][accept*="pdf"]').set_input_files(PDF)
    page.get_by_role("button", name=re.compile("Hochladen und transkribieren")).click()
    page.wait_for_url(re.compile(r"\?s="))
    sid = re.search(r"s=([0-9a-f]+)", page.url).group(1)
    expect(page.get_by_text(re.compile(r"Automatisch zugeordnet \(\d+ Sätze"))).to_be_visible(timeout=900_000)
    drawer = page.get_by_role("complementary", name="Sprecher zuordnen")
    if drawer.get_by_text("Sprecher zuordnen", exact=True).is_visible():
        drawer.get_by_role("button", name="Schließen").click()
    page.wait_for_timeout(500)
    page.screenshot(path=f"{OUT}/d3-assign.png")
    step("session transcribed and assigned automatically")

    # protocol page: summaries with the default type "Standard"
    page.get_by_role("button", name="Weiter zum Protokoll →").click()
    type_select = page.get_by_label("Protokolltyp")
    expect(type_select).to_have_value("standard")
    # TOP with the most sentences in half1 (the button name starts with its status, so no ^)
    page.get_by_role("button", name=re.compile(r"6\. Vorstellung")).first.click()
    # wait until TOP 6 reports "fertig" in the agenda (summaries are generated one after another)
    expect(page.get_by_role("button", name=re.compile(r"6\. Vorstellung.*· fertig"))).to_be_visible(timeout=600_000)
    standard_text = page.locator(".whitespace-pre-wrap").first.inner_text()
    assert standard_text.strip()
    step(f"Standard summary TOP 6: {len(standard_text)} chars")

    # switch type -> stale hint -> regenerate in the new style
    type_select.select_option(label=TYPE_NAME)
    expect(page.get_by_text(re.compile("Protokolltyp der Sitzung geändert"))).to_be_visible()
    stale = page.get_by_role("button", name=re.compile(r"Alle veralteten neu generieren \(\d+\)")).inner_text()
    step(f"after switching the type: {stale}")
    page.get_by_role("button", name="↻ Neu generieren").click()
    expect(page.get_by_role("button", name="↶ Vorherige Version")).to_be_visible(timeout=300_000)
    new_text = page.locator(".whitespace-pre-wrap").first.inner_text()
    step(f"regenerated as {TYPE_NAME}: {new_text[:90]!r}")
    assert new_text.startswith("ERGEBNIS:")
    page.screenshot(path=f"{OUT}/d4-protocol.png")

    # Word export in the corporate design
    with page.expect_download(timeout=120_000) as dl:
        page.get_by_role("link", name="📄 Word (.docx)").click()
    data = open(dl.value.path(), "rb").read()
    z = zipfile.ZipFile(io.BytesIO(data))
    doc = z.read("word/document.xml").decode()
    styles = z.read("word/styles.xml").decode()
    header = "".join(z.read(n).decode() for n in z.namelist() if n.startswith("word/header"))
    media = [n for n in z.namelist() if n.startswith("word/media/")]
    heading = re.search(r"<w:t[^>]*>([^<]*Kreistag[^<]*|[^<]*Ausschuss[^<]*)</w:t>", doc)
    step(f"docx {dl.value.suggested_filename}: heading={heading.group(1) if heading else None!r}, "
         f"logo images={len(media)}, heading color 106B56={'106B56' in styles}, PT Sans={'PT Sans' in styles}, "
         f"page field={'PAGE' in ''.join(z.read(n).decode() for n in z.namelist() if n.startswith('word/footer'))}")
    assert media and "106B56" in styles and heading and heading.group(1).startswith(TYPE_NAME)
    step(f"page errors: {errors[:3]}")
    page.goto("about:blank")
    browser.close()
  except Exception:
    try:
        page.screenshot(path=f"{OUT}/d-failure.png")
    except Exception:
        pass
    raise
  finally:
    # a still open page keeps the session lock alive with its heartbeat -> DELETE would be 423
    try:
        browser.close()
    except Exception:
        pass
    for t in api("/api/settings")["protocol_types"]:
        if t["name"] == TYPE_NAME:
            api(f"/api/protocol-types/{t['id']}", "DELETE")
            step("test protocol type deleted")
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
