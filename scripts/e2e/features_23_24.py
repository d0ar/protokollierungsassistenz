"""
Browser test for requirements 23 (corporate design) and 24 (protocol types).

Checks the active design (BRANDING on the server, e.g. "standard") against its
theme.json. Creates its own session from the given recording + invitation, a protocol
type "E2E Ergebnisprotokoll", and removes both at the end. Sign-in and group:
e2e_signin.py.
    python3 features_23_24.py /data/recording.mp3 /data/invitation.pdf
"""
import io
import os
import re
import sys
import zipfile

from playwright.sync_api import expect, sync_playwright

from e2e_signin import api, choose_group, delete_session, group_id, new_context, sign_in

OUT = os.environ.get("OUT_DIR", "/out")
AUDIO, PDF = sys.argv[1], sys.argv[2]
TYPE_NAME = "E2E Ergebnisprotokoll"


def step(msg):
    print("STEP", msg, flush=True)


sid = None
with sync_playwright() as p:
  try:
    browser = p.chromium.launch()
    page = new_context(browser, viewport={"width": 1600, "height": 1000}, accept_downloads=True).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ----- 23: corporate design (the active one, from /branding/theme.json) -----
    sign_in(page)
    choose_group(page)
    page.wait_for_function("document.fonts.status === 'loaded'")
    theme = page.evaluate("""async () => {
      const r = await fetch('/branding/theme.json', { cache: 'no-cache' });
      return r.ok ? r.json() : {};
    }""")
    fonts = [f["family"] for f in (theme.get("fonts") or {}).values() if f.get("files")]
    info = page.evaluate("""(fonts) => {
      const img = document.querySelector('header img');
      return {
        logo: img && img.getAttribute('src'), logoLoaded: !!img && img.naturalWidth > 0,
        favicon: document.querySelector('link[rel=icon]').getAttribute('href'),
        title: document.title,
        primary: getComputedStyle(document.documentElement).getPropertyValue('--brand-primary').trim(),
        bodyFont: getComputedStyle(document.body).fontFamily,
        fontsLoaded: fonts.map(f => document.fonts.check(`16px "${f}"`)),
        footerLogos: document.querySelectorAll('footer img').length,
      };
    }""", fonts)
    step(f"design: {info}")
    resolve = lambda src: src if src.startswith("/") else "/branding/" + src
    primary = (theme.get("colors") or {}).get("primary")
    assert not primary or info["primary"].lower() == primary.lower(), (primary, info["primary"])
    assert all(info["fontsLoaded"]), fonts
    assert info["favicon"] == resolve(theme.get("favicon") or "/logos/HPI_logo.svg")
    assert not theme.get("logo") or info["logoLoaded"]
    footer = theme["footer"] if "footer" in theme else {"logos": [{}, {}]}  # built-in footer: two logos
    assert info["footerLogos"] == len((footer or {}).get("logos") or [])
    page.screenshot(path=f"{OUT}/d1-start.png", full_page=True)

    # ----- 24: create a protocol type in the settings -----
    page.get_by_role("button", name="Einstellungen", exact=True).click()
    settings_group = page.get_by_label("Gruppe der Einstellungen")
    if settings_group.count():
        settings_group.select_option(value=group_id())
    page.get_by_role("button", name="＋ Neuer Typ").click()
    page.get_by_label("Name des neuen Protokolltyps").fill(TYPE_NAME)
    page.get_by_role("button", name=re.compile("Anlegen")).click()
    expect(page.get_by_role("tab", name=TYPE_NAME)).to_have_attribute("aria-selected", "true")
    prompt = page.get_by_label("Prompt pro TOP")
    prompt.fill("Fasse den Tagesordnungspunkt in genau einem Satz zusammen. Beginne mit 'ERGEBNIS:'.")
    expect(page.get_by_text("gespeichert", exact=True).first).to_be_visible(timeout=10_000)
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
    page.get_by_role("button", name="Weiter zum Protokoll").click()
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
    page.get_by_role("button", name="Neu generieren", exact=True).click()
    expect(page.get_by_role("button", name="Vorherige Version", exact=True)).to_be_visible(timeout=300_000)
    new_text = page.locator(".whitespace-pre-wrap").first.inner_text()
    step(f"regenerated as {TYPE_NAME}: {new_text[:90]!r}")
    assert new_text.startswith("ERGEBNIS:")
    page.screenshot(path=f"{OUT}/d4-protocol.png")

    # Word export in the design of the active theme.json
    with page.expect_download(timeout=120_000) as dl:
        page.get_by_role("link", name="Word (.docx)", exact=True).first.click()  # protocol (the second is the transcript)
    data = open(dl.value.path(), "rb").read()
    z = zipfile.ZipFile(io.BytesIO(data))
    doc = z.read("word/document.xml").decode()
    styles = z.read("word/styles.xml").decode()
    header = "".join(z.read(n).decode() for n in z.namelist() if n.startswith("word/header"))
    media = [n for n in z.namelist() if n.startswith("word/media/")]
    heading = re.search(r"<w:t[^>]*>([^<]*Kreistag[^<]*|[^<]*Ausschuss[^<]*)</w:t>", doc)
    step(f"docx {dl.value.suggested_filename}: heading={heading.group(1) if heading else None!r}, "
         f"logo images={len(media)}, "
         f"page field={'PAGE' in ''.join(z.read(n).decode() for n in z.namelist() if n.startswith('word/footer'))}")
    export = theme.get("export") or {}
    color = (export.get("heading_color") or "").lstrip("#").upper()
    assert heading and heading.group(1).startswith(TYPE_NAME)
    assert not color or color in styles.upper(), color
    assert not export.get("logo") or media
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
    gid = group_id()
    for t in api(f"/api/groups/{gid}/settings")["protocol_types"]:
        if t["name"] == TYPE_NAME:
            api(f"/api/groups/{gid}/protocol-types/{t['id']}", "DELETE")
            step("test protocol type deleted")
    if sid:
        delete_session(sid, step)
