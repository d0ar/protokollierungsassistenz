"""
Screenshots of all views for the icon review (requirement 42), before and after.

Works with the old (emoji) and the new (Tabler) frontend: buttons are found by their
text without the symbol. Needs a disposable session with agenda and summaries (a copy in
the test group) and a fresh one-time password of the test account:
    ADMIN_OTP=… python3 icons_screens.py <session-id> <prefix>
Creates and deletes one live-recording session of its own. Screenshots: OUT_DIR/<prefix>-*.png
"""
import os
import re
import sys

from playwright.sync_api import expect, sync_playwright

import e2e_signin
from e2e_signin import BASE, PASSWORD, USER, delete_session, new_context

OUT = os.environ.get("OUT_DIR", "/out")
SID, PREFIX = sys.argv[1], sys.argv[2]
shot_no = [0]


def shot(page, name, full=False):
    shot_no[0] += 1
    page.wait_for_timeout(400)
    page.screenshot(path=f"{OUT}/{PREFIX}-{shot_no[0]:02d}-{name}.png", full_page=full)
    print("SHOT", name, flush=True)


def button(page, text):
    return page.get_by_role("button", name=re.compile(re.escape(text)))


with sync_playwright() as p:
    browser = p.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"])
    context = new_context(browser, viewport={"width": 1440, "height": 900}, permissions=["microphone"])
    page = context.new_page()

    # ----- sign-in with the password rules (first sign-in replaces the one-time password) -----
    otp = os.environ["ADMIN_OTP"]
    page.goto(BASE)
    page.get_by_placeholder("Windows-Anmeldename").fill(USER)
    page.get_by_label("Passwort", exact=True).fill(otp)
    page.get_by_role("button", name="Anmelden", exact=True).click()
    page.get_by_label("Einmalpasswort").fill(otp)
    page.get_by_label("Neues Passwort", exact=True).fill("Kiefer")
    shot(page, "passwortregeln")
    page.get_by_label("Neues Passwort", exact=True).fill(PASSWORD)
    page.get_by_label("Neues Passwort wiederholen").fill(PASSWORD)
    page.get_by_role("button", name="Passwort speichern").click()
    menu = page.locator("button[aria-haspopup=menu]")
    expect(menu).to_be_visible(timeout=15_000)
    e2e_signin._cookie = next(c["value"] for c in context.cookies() if c["name"] == "pa_signin")

    # ----- start page: upload and live, user menu -----
    shot(page, "start-upload")
    menu.click()
    shot(page, "benutzermenue")
    menu.click()
    page.get_by_role("tab", name=re.compile("Live aufnehmen")).click()
    shot(page, "start-live")

    # ----- recording view (own disposable session) -----
    select = page.get_by_label("Gruppe der neuen Sitzung")
    if select.count():
        select.select_option(value=e2e_signin.group_id())
    page.get_by_label("Titel").fill("E2E Icons Aufnahme")
    button(page, "Weiter zur Aufnahme").click()
    page.wait_for_url(re.compile(r"\?s="))
    rec_sid = re.search(r"s=([0-9a-f]+)", page.url).group(1)
    expect(page.get_by_test_id("recording-view")).to_be_visible()
    shot(page, "aufnahme")
    page.goto(BASE)
    delete_session(rec_sid, step=lambda m: None)

    # ----- assignment page of the copy -----
    page.goto(f"{BASE}/?s={SID}")
    expect(page.get_by_placeholder("Im Transkript suchen")).to_be_visible(timeout=20_000)
    shot(page, "zuordnung")
    page.get_by_placeholder("Im Transkript suchen").fill("Haushalt")
    page.keyboard.press("Enter")
    shot(page, "suche")
    page.get_by_placeholder("Im Transkript suchen").fill("")
    # delete the last TOP into the trash (the copy is disposable) and open the trash
    page.get_by_role("button", name="TOP löschen").last.click()
    trash = button(page, "Gelöschte TOPs")
    trash.click()
    shot(page, "papierkorb")
    button(page, "Wiederherstellen").first.click()
    # edit mode with a selected sentence
    page.locator('button[title="Text, Sprecher und Sätze im Transkript korrigieren"]').click()
    page.locator('[data-testid="transcript"] [data-sid]').nth(3).click()
    shot(page, "bearbeitungsmodus")
    page.get_by_role("button", name=re.compile("Fertig")).first.click()
    # speaker drawer
    button(page, "Sprecher (").click()
    shot(page, "sprecher")
    page.keyboard.press("Escape")
    # settings drawer
    button(page, "Einstellungen").click()
    shot(page, "einstellungen")
    page.keyboard.press("Escape")

    # ----- second tab: read-only banner -----
    other = context.new_page()
    other.goto(f"{BASE}/?s={SID}")
    other.wait_for_timeout(4000)
    other.screenshot(path=f"{OUT}/{PREFIX}-{shot_no[0] + 1:02d}-nur-ansicht.png")
    shot_no[0] += 1
    print("SHOT nur-ansicht", flush=True)
    other.close()

    # ----- protocol page -----
    page.goto(f"{BASE}/?s={SID}&v=protocol")
    expect(page.get_by_role("button", name=re.compile(r"^\W*Neu generieren$"))).to_be_visible(timeout=20_000)
    button(page, "Prompt-Ergänzung für diesen TOP").click()
    shot(page, "protokoll")
    page.get_by_role("region", name="Export").scroll_into_view_if_needed()
    shot(page, "export")

    # ----- administration -----
    page.goto(BASE)
    menu.click()
    page.get_by_role("menuitem", name="Verwaltung").click()
    for tab in page.get_by_role("tab").all():
        name = tab.inner_text().strip().lower()
        tab.click()
        shot(page, f"verwaltung-{re.sub(r'[^a-zäöü]+', '-', name)}")

    browser.close()
