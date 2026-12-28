"""
Browser test for requirement 46: a session folder of the recording software.

Chooses the folder with "Ordner wählen", checks the blocks (single minutes left out, the
title is the folder name), uploads the chosen minutes and checks the joined MP3 of the new
session (length, folder note, no silent minutes) and that its transcription starts. The
test session is deleted at the end.
    python3 feature_46.py <session-folder>
The folder holds real meeting recordings: run it only against the test group (E2E_GROUP,
default Smoke-Test) and keep the screenshots local. Sign-in: e2e_signin.py.
"""
import os
import re
import sys
import time

from playwright.sync_api import expect, sync_playwright

from e2e_signin import api, choose_group, delete_session, group_id, new_context, sign_in

OUT = os.environ.get("OUT_DIR", "/out")
FOLDER = sys.argv[1].rstrip("/")
BLOCK = re.compile(r"\d\d\.\d\d\.\d{4} \d\d:\d\d(–\d\d:\d\d)?, (\d+) Min")


def step(msg):
    print("STEP", msg, flush=True)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = new_context(browser, viewport={"width": 1400, "height": 1000}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    sid = None
    try:
        sign_in(page)
        choose_group(page)
        page.get_by_role("tab", name="Datei hochladen").click()
        page.locator("input[webkitdirectory]").set_input_files(FOLDER)
        panel = page.get_by_role("group", name="Sitzungsordner")
        expect(panel).to_be_visible(timeout=60_000)
        name = os.path.basename(FOLDER)
        expect(page.get_by_text(f"Sitzungsordner „{name}“")).to_be_visible()
        expect(panel.get_by_label("Titel")).to_have_value(name)
        step("folder read, title is the folder name")
        kind = page.get_by_label("Protokolltyp")
        default_type = api(f"/api/groups/{group_id()}/settings")["default_type_id"]
        expect(kind).to_have_value(default_type)
        expect(page.get_by_role("checkbox", name=re.compile("Nur eine Person spricht"))).not_to_be_checked()
        step(f"without invitation: default type {default_type!r}, speaker recognition on")

        boxes = panel.get_by_role("checkbox")
        chosen = 0
        labels = []
        for i in range(boxes.count()):
            box = boxes.nth(i)
            label = box.locator("xpath=..").inner_text().strip()
            minutes = int(BLOCK.search(label).group(2))
            labels.append(label)
            if minutes <= 1:
                expect(box).not_to_be_checked()
            else:
                expect(box).to_be_checked()
                chosen += minutes
        assert chosen > 0, labels
        step(f"blocks: {'; '.join(labels)} -> {chosen} minutes chosen, single minutes left out")
        page.screenshot(path=f"{OUT}/f46-start.png")

        page.get_by_role("button", name=re.compile("Hochladen und transkribieren")).click()
        page.wait_for_url(re.compile(r"\?s="), timeout=600_000)
        sid = re.search(r"s=([0-9a-f]+)", page.url).group(1)
        session = api(f"/api/sessions/{sid}")
        report = session["folder_import"]
        assert session["title"] == name, session["title"]
        assert session["audio_filename"].endswith(".mp3"), session["audio_filename"]
        assert report["minutes"] == chosen, report
        assert report["silent_minutes"] == [], report
        assert session["options"]["single_speaker"] is False, session["options"]
        assert abs(session["duration_seconds"] - chosen * 60) < 5, session["duration_seconds"]
        step(f"uploaded: {session['duration_seconds']:.0f} s MP3, {len(report['blocks'])} block(s), "
             f"{report['channels']} channel(s), no silent minutes")

        expect(page.get_by_text(re.compile(f"Aus dem Sitzungsordner .* {chosen} Minuten"))).to_be_visible(timeout=15_000)
        page.screenshot(path=f"{OUT}/f46-processing.png")
        step("processing view names the folder")

        for _ in range(60):
            status = api(f"/api/sessions/{sid}")["transcription"]["status"]
            if status in ("running", "completed"):
                break
            assert status == "queued", status
            time.sleep(5)
        step(f"transcription {status}")
        assert not errors, errors
        step("no page errors")
    finally:
        if sid:
            page.close()  # an open page holds the session lock
            delete_session(sid, step)
        browser.close()
print("OK requirement 46")
