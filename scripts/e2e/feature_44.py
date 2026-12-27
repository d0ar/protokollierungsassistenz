"""
Browser test for requirement 44: "Nur eine Person spricht" follows the protocol type.

Without an invitation the start page suggests "Diktat" with the box checked; choosing
"Standard" clears it, a hand-set choice survives a type change. An upload without
invitation as "Standard" is created with single_speaker false. The test session is
deleted at the end.
    python3 feature_44.py <audio-file>
Sign-in: e2e_signin.py. Screenshots go to OUT_DIR.
"""
import os
import re
import sys

from playwright.sync_api import expect, sync_playwright

from e2e_signin import api, choose_group, delete_session, new_context, sign_in

OUT = os.environ.get("OUT_DIR", "/out")
AUDIO = sys.argv[1]


def step(msg):
    print("STEP", msg, flush=True)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = new_context(browser, viewport={"width": 1400, "height": 950}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    sid = None
    try:
        sign_in(page)
        choose_group(page)
        page.get_by_role("tab", name="Datei hochladen").click()
        page.locator('input[accept*="audio"]').set_input_files(AUDIO)
        box = page.get_by_role("checkbox", name=re.compile("Nur eine Person spricht"))
        kind = page.get_by_label("Protokolltyp")
        expect(kind).to_have_value("diktat")
        expect(box).to_be_checked()
        step("without invitation: Diktat suggested, box checked")

        kind.select_option("standard")
        expect(box).not_to_be_checked()
        kind.select_option("diktat")
        expect(box).to_be_checked()
        step("box follows the type: Standard clears it, Diktat sets it")

        box.uncheck()
        kind.select_option("standard")
        kind.select_option("diktat")
        expect(box).not_to_be_checked()
        step("hand-set choice stays when the type changes")

        kind.select_option("standard")
        expect(box).not_to_be_checked()
        page.screenshot(path=f"{OUT}/f44-start.png")
        page.get_by_role("button", name=re.compile("Hochladen und transkribieren")).click()
        page.wait_for_url(re.compile(r"\?s="), timeout=120_000)
        sid = re.search(r"s=([0-9a-f]+)", page.url).group(1)
        options = api(f"/api/sessions/{sid}")["options"]
        assert options["protocol_type_id"] == "standard", options
        assert options["single_speaker"] is False, options
        step(f"uploaded as Standard without invitation: single_speaker {options['single_speaker']}")
        assert not errors, errors
        step("no page errors")
    finally:
        if sid:
            page.close()  # an open page holds the session lock
            delete_session(sid, step)
        browser.close()
print("OK requirement 44")
