"""
Browser test for requirement 31, block 1 (accounts and sign-in, ADR-0010).

    ADMIN_OTP=... python3 feature_31_block1.py
Runs against the https test proxy (BASE_URL) and the plain http port (HTTP_URL).
Creates the account "e2euser" through the admin API and locks it again at the end.
"""
import os
import re
import time

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "https://localhost:3443")
HTTP = os.environ.get("HTTP_URL", "http://localhost:3300")
OUT = os.environ.get("OUT_DIR", "/out")
ADMIN, ADMIN_OTP = "e2eadmin", os.environ["ADMIN_OTP"]
ADMIN_PW, USER_PW = "Kiefer-Grün7", "Spreewald-Aal3"


def step(msg):
    print("STEP", msg, flush=True)


def sign_in(page, user, password, remember=False):
    page.get_by_placeholder("Windows-Anmeldename").fill(user)
    page.get_by_label("Passwort", exact=True).fill(password)
    if remember:
        page.get_by_label(re.compile("Angemeldet bleiben")).check()
    page.get_by_role("button", name="Anmelden", exact=True).click()


def set_password(page, current, new):
    page.get_by_label(re.compile("Einmalpasswort|Bisheriges Passwort")).fill(current)
    page.get_by_label("Neues Passwort", exact=True).fill(new)
    page.get_by_label("Neues Passwort wiederholen").fill(new)
    page.get_by_role("button", name="Passwort speichern").click()


with sync_playwright() as p:
    browser = p.chromium.launch()
    errors = []

    def context():
        ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 1400, "height": 900})
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        return ctx, page

    # ----- plain http: no password over the wire -----
    step("http: sign-in refused")
    ctx_http, page = context()
    page.goto(HTTP)
    expect(page.get_by_text("nur über eine verschlüsselte Verbindung")).to_be_visible()
    expect(page.get_by_role("button", name="Anmelden", exact=True)).to_be_disabled()
    r = ctx_http.request.post(HTTP + "/api/auth/login", data={"username": ADMIN, "password": ADMIN_OTP})
    assert r.status == 403 and r.json()["detail"]["code"] == "https_required", r.text()
    assert ctx_http.request.get(HTTP + "/api/sessions").status == 401
    page.screenshot(path=f"{OUT}/b31-1-http.png")
    ctx_http.close()

    # ----- first sign-in of the administrator with the one-time password -----
    step("https: wrong password, then one-time password")
    ctx_a, a = context()
    a.goto(BASE)
    expect(a.get_by_text("Bitte anmelden")).to_be_visible()
    a.screenshot(path=f"{OUT}/b31-2-signin.png")
    sign_in(a, ADMIN, "Falsch12345")
    expect(a.get_by_role("alert")).to_have_text("Benutzername oder Passwort ist falsch.")
    sign_in(a, ADMIN, ADMIN_OTP)
    expect(a.get_by_text("Einmalpasswort durch ein eigenes")).to_be_visible()
    a.get_by_label("Einmalpasswort").fill(ADMIN_OTP)
    a.get_by_label("Neues Passwort", exact=True).fill("Sommer2026")
    a.get_by_label("Neues Passwort wiederholen").fill("Sommer2026")
    a.get_by_role("button", name="Passwort speichern").click()
    expect(a.get_by_role("alert")).to_contain_text("häufig verwendetes Passwort")
    a.screenshot(path=f"{OUT}/b31-3-password.png")
    set_password(a, ADMIN_OTP, ADMIN_PW)
    expect(a.get_by_role("button", name=re.compile("E2E Admin"))).to_be_visible()
    step("app visible, user menu")
    a.get_by_role("button", name=re.compile("E2E Admin")).click()
    expect(a.get_by_text("e2eadmin · Administrator")).to_be_visible()
    a.screenshot(path=f"{OUT}/b31-4-menu.png")
    a.get_by_role("menuitem", name="Meine Anmeldungen").click()
    expect(a.get_by_text("(dieses Gerät)")).to_be_visible()
    a.screenshot(path=f"{OUT}/b31-5-signins.png")
    a.get_by_role("button", name="Schließen").click()

    # ----- administrator creates a user -----
    step("admin creates e2euser")
    existing = a.request.get(BASE + "/api/admin/accounts").json()["accounts"]
    if any(acc["username"] == "e2euser" for acc in existing):
        a.request.patch(BASE + "/api/admin/accounts/e2euser", data={"disabled": False})
        user_otp = a.request.post(BASE + "/api/admin/accounts/e2euser/reset").json()["one_time_password"]
    else:
        created = a.request.post(BASE + "/api/admin/accounts", data={"username": "e2euser", "display_name": "E2E Nutzerin"})
        assert created.status == 200, created.text()
        user_otp = created.json()["one_time_password"]
    ctx_b, b = context()
    b.goto(BASE)
    sign_in(b, "E2EUSER", user_otp, remember=True)
    set_password(b, user_otp, USER_PW)
    expect(b.get_by_role("button", name=re.compile("E2E Nutzerin"))).to_be_visible()
    assert b.request.get(BASE + "/api/admin/accounts").status == 403
    cookie = next(c for c in ctx_b.cookies() if c["name"] == "pa_signin")
    assert cookie["httpOnly"] and cookie["secure"] and cookie["sameSite"] == "Strict" and cookie["expires"] > time.time() + 29 * 86400

    # ----- session lock shows the person -----
    sessions = a.request.get(BASE + "/api/sessions").json()["sessions"]
    done = [s for s in sessions if (s.get("transcription") or {}).get("status") == "completed"]
    if done:
        step(f"lock banner with name (session {done[0]['id']})")
        # since block 2 the user must be a member of the session's group: add her for this step
        gid = done[0]["group_id"]
        group = next(g for g in a.request.get(BASE + "/api/admin/groups").json()["groups"] if g["id"] == gid)
        a.request.put(BASE + f"/api/admin/groups/{gid}/members", data={"usernames": group["members"] + ["e2euser"]})
        a.goto(f"{BASE}/?s={done[0]['id']}")
        a.wait_for_timeout(2500)
        b.goto(f"{BASE}/?s={done[0]['id']}")
        expect(b.get_by_text(re.compile(r"Wird gerade an einem anderen Gerät bearbeitet \(E2E Admin · "))).to_be_visible(timeout=15000)
        b.screenshot(path=f"{OUT}/b31-6-lock.png")
        lock = b.request.get(BASE + f"/api/sessions/{done[0]['id']}").json()["lock"]
        assert lock["user"] == "E2E Admin" and not lock["ip"].startswith("172.23."), lock
        b.goto(BASE)
        a.request.put(BASE + f"/api/admin/groups/{gid}/members", data={"usernames": group["members"]})
    else:
        step("no completed session on the host: lock banner skipped")

    # ----- expired sign-in: dialog over the page, work goes on -----
    step("expired sign-in")
    a.goto(BASE)
    expect(a.get_by_role("button", name=re.compile("E2E Admin"))).to_be_visible()
    ctx_c, c = context()  # second sign-in of the administrator ends the first one
    c.goto(BASE)
    sign_in(c, ADMIN, ADMIN_PW)
    expect(c.get_by_role("button", name=re.compile("E2E Admin"))).to_be_visible()
    mine = c.request.get(BASE + "/api/auth/signins").json()["signins"]
    other = next(s for s in mine if not s["current"])
    assert c.request.delete(BASE + f"/api/auth/signins/{other['id']}").status == 200
    a.get_by_role("button", name=re.compile("Einstellungen")).click()
    dialog = a.get_by_role("dialog", name="Anmeldung abgelaufen")
    expect(dialog).to_be_visible()
    a.screenshot(path=f"{OUT}/b31-7-expired.png")
    dialog.get_by_label("Passwort", exact=True).fill(ADMIN_PW)
    dialog.get_by_role("button", name="Anmelden", exact=True).click()
    expect(dialog).to_be_hidden()
    expect(a.get_by_text("Hervorhebungen im Transkript")).to_be_visible()  # the waiting request went through
    a.keyboard.press("Escape")

    # ----- audit log -----
    events = [e["event"] for e in a.request.get(BASE + "/api/admin/audit?limit=50").json()["entries"]]
    for needed in ("login", "login_failed", "password_changed", "signin_revoked"):
        assert needed in events, (needed, events)

    # ----- growing wait, sign-out -----
    step("growing wait from the 5th attempt")
    ctx_d, d = context()
    d.goto(BASE)
    for _ in range(5):
        sign_in(d, "e2euser", "Falsch12345")
        d.wait_for_timeout(300)
    expect(d.get_by_role("alert")).to_contain_text("Zu viele Fehlversuche")
    d.screenshot(path=f"{OUT}/b31-8-wait.png")

    step("sign out")
    a.get_by_role("button", name=re.compile("E2E Admin")).click()
    a.get_by_role("menuitem", name="Abmelden").click()
    expect(a.get_by_text("Bitte anmelden")).to_be_visible()

    # lock the test user again
    c.request.patch(BASE + "/api/admin/accounts/e2euser", data={"disabled": True})
    expect_401 = b.request.get(BASE + "/api/sessions").status
    assert expect_401 == 401, expect_401
    assert not errors, errors
    browser.close()
    print("OK feature_31_block1")
