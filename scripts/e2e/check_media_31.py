"""Audio, SSE and downloads carry the sign-in cookie (requirement 31)."""
import os, re
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "https://localhost:3443")
with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 1400, "height": 900}, accept_downloads=True)
    page = ctx.new_page()
    page.goto(BASE)
    page.get_by_placeholder("Windows-Anmeldename").fill("e2eadmin")
    page.get_by_label("Passwort", exact=True).fill("Kiefer-Grün7")
    page.get_by_role("button", name="Anmelden", exact=True).click()
    expect(page.get_by_role("button", name=re.compile("E2E Admin"))).to_be_visible()
    sid = next(s["id"] for s in page.request.get(BASE + "/api/sessions").json()["sessions"]
               if (s.get("transcription") or {}).get("status") == "completed" and s.get("audio_filename", "").lower().endswith(".mp3"))
    page.on("response", lambda r: "/audio" in r.url and print("audio response", r.status, r.request.headers.get("cookie", "")[:20], r.headers.get("content-type")))
    page.on("console", lambda m: print("console", m.text))
    page.goto(f"{BASE}/?s={sid}&v=protocol")
    page.wait_for_timeout(5000)
    print(page.evaluate("() => [...document.querySelectorAll('audio')].map(a => [a.src, a.readyState, a.networkState, a.error && a.error.code, a.duration])"))
    page.wait_for_function("() => [...document.querySelectorAll('audio')].some(a => a.duration > 0)", timeout=20000)
    print("audio duration", page.evaluate("() => Math.max(...[...document.querySelectorAll('audio')].map(a => a.duration || 0))"))
    with page.expect_download() as dl:
        page.evaluate(f"() => {{ const a = document.createElement('a'); a.href = '/api/sessions/{sid}/export/protocol.md'; a.download=''; document.body.appendChild(a); a.click(); }}")
    path = dl.value.path()
    print("download", dl.value.suggested_filename, os.path.getsize(path), "bytes")
    sse = page.evaluate(f"""() => new Promise(res => {{
        const s = new EventSource('/api/sessions/{sid}/events');
        s.addEventListener('ping', () => {{ s.close(); res('ping'); }});
        s.onerror = () => {{ s.close(); res('error'); }};
    }})""")
    print("sse", sse)
    assert sse == "ping"
    browser.close()
    print("OK media")
