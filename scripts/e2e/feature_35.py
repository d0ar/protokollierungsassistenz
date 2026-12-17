"""
Browser test for requirement 35: security headers (IT-Sicherheitskonzept B3, S2).

Goes through the main views with the strict Content-Security-Policy and fails on any
violation the browser reports: start page with the corporate design (fonts of the
active theme.json are loaded via the FontFace API), a transcribed MP3 session (assignment
page, speaker drawer, settings, audio playback and seeking, protocol page), and the
Verwaltung with the Änderungsprotokoll. API answers must carry "Cache-Control: no-store",
pages the security headers. Changes nothing except the sign-in of e2eadmin.

    ADMIN_OTP=... python3 feature_35.py
Runs in mcr.microsoft.com/playwright/python with --network host against the https proxy.
"""
import os
import re
import sys
import time

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, os.path.dirname(__file__))
from e2e_signin import BASE, api, new_context, sign_in  # noqa: E402

OUT = os.environ.get("OUT_DIR", "/out")
HEADERS = ("content-security-policy", "x-content-type-options", "x-frame-options", "referrer-policy",
           "permissions-policy", "cross-origin-opener-policy")

violations: list[str] = []
api_without_no_store: list[str] = []


def step(msg):
    print("STEP", msg, flush=True)


def wait_js(page, expression, timeout=20.0):
    """Poll with evaluate: Playwright's wait_for_function needs eval, which the CSP forbids."""
    deadline = time.time() + timeout
    while not page.evaluate(expression):
        if time.time() > deadline:
            raise TimeoutError(expression)
        page.wait_for_timeout(250)


def on_console(msg):
    if "Content Security Policy" in msg.text or "Refused to" in msg.text:
        violations.append(msg.text)


def on_response(response):
    if "/api/" in response.url and "/events" not in response.url:
        if response.headers.get("cache-control") != "no-store":
            api_without_no_store.append(f"{response.status} {response.url}")


with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = new_context(browser, viewport={"width": 1400, "height": 900})
    ctx.add_init_script("""
        window.__csp = [];
        document.addEventListener('securitypolicyviolation',
            (e) => window.__csp.push(`${e.violatedDirective} ${e.blockedURI} ${e.sourceFile}:${e.lineNumber}`));
    """)
    page = ctx.new_page()
    page.on("console", on_console)
    page.on("response", on_response)

    def collect():
        violations.extend(page.evaluate("() => window.__csp || []"))

    step("page headers")
    r = page.goto(BASE)
    missing = [h for h in HEADERS if h not in r.headers]
    assert not missing, f"missing security headers: {missing}"
    print("CSP:", r.headers["content-security-policy"])

    step("sign in, start page with the corporate design")
    sign_in(page)
    theme = page.request.get(BASE + "/branding/theme.json")
    fonts = theme.json().get("fonts", {}) if theme.ok else {}
    families = [f["family"] for f in fonts.values() if f and f.get("files")]
    if families:
        page.evaluate("fams => Promise.all(fams.map(f => document.fonts.load(`16px \"${f}\"`)))", families)
        loaded = page.evaluate("() => [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family)")
        print("fonts loaded:", sorted(set(loaded)))
        for fam in families:
            assert any(fam in f for f in loaded), f"font {fam} not loaded"
        assert page.evaluate("() => document.querySelectorAll('style').length") == 0, "inline <style> present"
    else:
        print("active design has no fonts of its own: font check skipped")
    page.screenshot(path=f"{OUT}/r35-start.png")
    collect()

    step("a transcribed MP3 session")
    sessions = api("/api/sessions")["sessions"]
    done = [s for s in sessions if (s.get("transcription") or {}).get("status") == "completed"
            and s.get("audio_filename", "").lower().endswith(".mp3")]
    assert done, "no transcribed MP3 session on the host"
    sid = done[0]["id"]
    page.goto(f"{BASE}/?s={sid}")
    expect(page.get_by_role("button", name=re.compile(r"^Sprecher \("))).to_be_visible(timeout=20_000)
    collect()

    step("speaker drawer and settings")
    page.get_by_role("button", name=re.compile(r"^Sprecher \(")).click()
    expect(page.get_by_role("complementary", name="Sprecher zuordnen")).to_be_visible()
    page.keyboard.press("Escape")
    page.get_by_role("button", name=re.compile("Einstellungen")).first.click()
    expect(page.get_by_role("complementary", name="Einstellungen")).to_be_visible()
    page.screenshot(path=f"{OUT}/r35-settings.png")
    page.keyboard.press("Escape")
    collect()

    step("audio plays and seeks (Range requests with no-store)")
    wait_js(page, "() => [...document.querySelectorAll('audio')].some(a => a.duration > 0)")
    seeked = page.evaluate("""() => new Promise((res, rej) => {
        const a = [...document.querySelectorAll('audio')].find(x => x.duration > 0);
        a.addEventListener('seeked', () => res(a.currentTime), { once: true });
        a.currentTime = a.duration / 2;
        setTimeout(() => rej(new Error('no seek')), 15000);
    })""")
    print("seeked to", round(seeked, 1), "s")
    collect()

    step("protocol page")
    page.goto(f"{BASE}/?s={sid}&v=protocol")
    wait_js(page, "() => [...document.querySelectorAll('audio')].some(a => a.duration > 0)")
    page.screenshot(path=f"{OUT}/r35-protocol.png")
    collect()

    step("Verwaltung and Änderungsprotokoll")
    page.get_by_role("button", name=re.compile("E2E Admin")).click()
    page.get_by_role("menuitem", name="Verwaltung").click()
    expect(page.get_by_role("heading", name="Verwaltung")).to_be_visible()
    page.get_by_role("tab", name="Änderungsprotokoll").click()
    expect(page.get_by_role("table")).to_be_visible()
    page.screenshot(path=f"{OUT}/r35-audit.png")
    collect()

    browser.close()

print("API answers without no-store:", api_without_no_store or "none")
print("CSP violations:", violations or "none")
assert not api_without_no_store
assert not violations
print("OK requirement 35")
