"""
Browser test for requirements 17-21: automatic assignment after upload, boundary
marks, undo/redo, copy menu, unnamed speakers, session lock with takeover.

Creates its own session from the given recording + invitation and deletes it at the
end. Run like browser_flow.py:
    python3 features_17_21.py /data/recording.mp3 /data/invitation.pdf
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


def step(msg):
    print("STEP", msg, flush=True)


def api(path, method="GET"):
    req = urllib.request.Request(BASE + path, method=method)
    return json.load(urllib.request.urlopen(req))


sid = None
with sync_playwright() as p:
  try:
      browser = p.chromium.launch()
      ctx_a = browser.new_context(viewport={"width": 1600, "height": 1000})
      ctx_a.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE)
      a = ctx_a.new_page()
      errors = []
      a.on("pageerror", lambda e: errors.append(str(e)))

      # upload recording + invitation -> extraction, transcription, automatic assignment
      a.goto(BASE)
      a.locator('input[type=file][accept*="audio"]').set_input_files(AUDIO)
      a.locator('input[type=file][accept*="pdf"]').set_input_files(PDF)
      t0 = time.time()
      a.get_by_role("button", name=re.compile("Hochladen und transkribieren")).click()
      a.wait_for_url(re.compile(r"\?s="))
      sid = re.search(r"s=([0-9a-f]+)", a.url).group(1)
      expect(a.get_by_role("button", name=re.compile("Weiter zum Protokoll"))).to_be_visible(timeout=900_000)
      step(f"transcribed after {time.time() - t0:.0f}s")
      drawer = a.get_by_role("complementary", name="Sprecher zuordnen")
      if drawer.get_by_text("Sprecher zuordnen", exact=True).is_visible():
          drawer.get_by_role("button", name="Schließen").click()
      banner = a.get_by_text(re.compile(r"Automatisch zugeordnet \(\d+ Sätze"))
      expect(banner).to_be_visible(timeout=300_000)
      step(f"automatic assignment applied after {time.time() - t0:.0f}s: {banner.inner_text()[:80]}")
      counter = a.get_by_text(re.compile(r"\d+ / \d+ Sätze zugeordnet")).inner_text()
      marks = a.locator("text=/^(🤖|⚠) Beginn TOP/").count()
      step(f"{counter}; {marks} boundary marks visible in the transcript")
      a.screenshot(path=f"{OUT}/f1-auto-assigned.png")

      # jump through the boundaries
      a.get_by_role("button", name="Nächste Grenze").click()
      a.get_by_role("button", name="Nächste Grenze").click()
      step("boundary navigation: " + re.search(r"\d+/\d+: TOP [^ ]+", banner.locator("xpath=..").inner_text()).group(0))

      # undo / redo of the automatic assignment (requirement 21)
      a.keyboard.press("Control+z")
      a.wait_for_timeout(500)
      after_undo = a.get_by_text(re.compile(r"\d+ / \d+ Sätze zugeordnet")).inner_text()
      a.keyboard.press("Control+y")
      a.wait_for_timeout(500)
      after_redo = a.get_by_text(re.compile(r"\d+ / \d+ Sätze zugeordnet")).inner_text()
      step(f"undo -> '{after_undo}', redo -> '{after_redo}'")
      assert after_undo.startswith("0 /") and after_redo == counter

      # a manual click is undoable, too
      rows = a.get_by_test_id("transcript").locator(":scope > div")
      a.get_by_role("button", name=re.compile(r"^2\. ")).first.click()
      rows.nth(0).click()
      toolbar_undo = a.get_by_role("group", name="Rückgängig und Wiederholen").get_by_role("button", name="Rückgängig")
      undo_title = toolbar_undo.get_attribute("title")
      toolbar_undo.click()
      step(f"manual step undone via button: {undo_title}")

      # copy menu (requirement 20)
      a.get_by_role("button", name="Kopieren ▾").click()
      a.get_by_role("menuitem", name="Gesamtes Transkript").click()
      text = a.evaluate("navigator.clipboard.readText()")
      step(f"copied full transcript: {len(text)} chars, starts {text[:60]!r}")
      headings = set(re.findall(r"^TOP [\w.]+:", text, re.M))
      step(f"TOP headings in the copy: {sorted(headings)}")
      assert len(headings) >= 2 and not re.search(r"\[\d+:\d\d\]", text)  # no time stamps

      # unnamed speaker opens the drawer at that speaker (requirement 19)
      unnamed = a.get_by_test_id("transcript").get_by_role("button", name=re.compile(r"^SPEAKER_\d+:$")).first
      spk = unnamed.inner_text().rstrip(":")
      unnamed.click()
      a.wait_for_timeout(800)
      focused = a.evaluate("document.activeElement && document.activeElement.getAttribute('aria-label')")
      step(f"click on {spk} focused the name field: {focused}")
      assert focused == f"Name für {spk}"
      a.screenshot(path=f"{OUT}/f2-speaker-focus.png")
      drawer.get_by_role("button", name="Schließen").click()

      # session lock (requirement 18): a second browser is read-only, then takes over
      ctx_b = browser.new_context(viewport={"width": 1400, "height": 900})
      b = ctx_b.new_page()
      b.goto(f"{BASE}/?s={sid}")
      lock_banner = b.get_by_text(re.compile("Wird gerade an einem anderen Gerät bearbeitet"))
      expect(lock_banner).to_be_visible(timeout=30_000)
      step("second browser: " + lock_banner.inner_text()[:110])
      disabled = b.get_by_role("button", name=re.compile("Automatisch zuordnen")).is_disabled()
      step(f"second browser read-only: auto-assign disabled={disabled}")
      b.screenshot(path=f"{OUT}/f3-readonly.png")
      b.on("dialog", lambda d: d.accept())
      t1 = time.time()
      b.get_by_role("button", name="Bearbeitung übernehmen").click()
      expect(b.get_by_role("button", name=re.compile("Automatisch zuordnen"))).to_be_enabled(timeout=40_000)
      step(f"takeover granted after {time.time() - t1:.1f}s (holder hands over with its next heartbeat)")
      expect(a.get_by_text(re.compile("Die Bearbeitung wurde von einem anderen Gerät übernommen"))).to_be_visible(timeout=30_000)
      step("first browser now read-only with notice")
      a.screenshot(path=f"{OUT}/f4-displaced.png")

      step(f"page errors: {errors[:3]}")
      b.goto("about:blank")  # pagehide releases the lock
      a.goto("about:blank")
      ctx_b.close()
      ctx_a.close()
      browser.close()
  finally:
    # a still open page keeps the session lock alive with its heartbeat -> DELETE would be 423
    try:
      browser.close()
    except Exception:
      pass
    if sid:
      # a lock of a crashed page expires after 60 s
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
