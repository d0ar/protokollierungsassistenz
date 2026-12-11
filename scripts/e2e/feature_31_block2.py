"""
Browser test for requirement 31, block 2 (groups as workspaces, ADR-0010).

    ADMIN_OTP=... python3 feature_31_block2.py /data/short.mp3
Creates the groups "E2E Bauamt" and "E2E Jugendamt" with the accounts e2euser and
e2euser2, and dissolves both groups (with their sessions) at the end.
"""
import os
import re
import sys

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "https://localhost:3443")
OUT = os.environ.get("OUT_DIR", "/out")
AUDIO = sys.argv[1]
ADMIN_OTP = os.environ["ADMIN_OTP"]
ADMIN_PW, USER_PW = "Kiefer-Grün7", "Spreewald-Aal3"


def step(msg):
    print("STEP", msg, flush=True)


def sign_in(page, user, password):
    page.goto(BASE)
    page.get_by_placeholder("Windows-Anmeldename").fill(user)
    page.get_by_label("Passwort", exact=True).fill(password)
    page.get_by_role("button", name="Anmelden", exact=True).click()


def first_password(page, current, new):
    page.get_by_label(re.compile("Einmalpasswort")).fill(current)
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
        return page

    step("administrator, groups and accounts")
    admin = context()
    sign_in(admin, "e2eadmin", ADMIN_OTP)
    first_password(admin, ADMIN_OTP, ADMIN_PW)
    expect(admin.get_by_role("button", name=re.compile("E2E Admin"))).to_be_visible()
    api = admin.request
    for g in api.get(BASE + "/api/admin/groups").json()["groups"]:
        if g["name"].startswith("E2E "):
            api.post(BASE + f"/api/admin/groups/{g['id']}/delete", data={"confirm_name": g["name"]})
    bau = api.post(BASE + "/api/admin/groups", data={"name": "E2E Bauamt"}).json()["id"]
    jugend = api.post(BASE + "/api/admin/groups", data={"name": "E2E Jugendamt", "retention_days": 3}).json()["id"]
    otp = {}
    accounts = {a["username"] for a in api.get(BASE + "/api/admin/accounts").json()["accounts"]}
    for user, name in (("e2euser", "E2E Nutzerin"), ("e2euser2", "E2E Zweiter")):
        if user in accounts:
            api.patch(BASE + f"/api/admin/accounts/{user}", data={"disabled": False, "display_name": name})
            otp[user] = api.post(BASE + f"/api/admin/accounts/{user}/reset").json()["one_time_password"]
        else:
            otp[user] = api.post(BASE + "/api/admin/accounts", data={"username": user, "display_name": name}).json()["one_time_password"]
    assert api.put(BASE + f"/api/admin/groups/{bau}/members", data={"usernames": ["e2euser", "e2euser2"]}).ok
    assert api.put(BASE + f"/api/admin/groups/{jugend}/members", data={"usernames": ["e2euser2"]}).ok

    step("one group: no choice, the session lands there")
    one = context()
    sign_in(one, "e2euser", otp["e2euser"])
    first_password(one, otp["e2euser"], USER_PW)
    expect(one.get_by_role("heading", name="Letzte Sitzungen")).to_be_visible()
    expect(one.get_by_label("Gruppe der neuen Sitzung")).to_have_count(0)
    expect(one.get_by_text("Noch keine Sitzungen.")).to_be_visible()  # "Allgemein" is not hers
    one.locator("input[type=file]").first.set_input_files(AUDIO)
    one.get_by_role("button", name=re.compile("Hochladen und transkribieren")).click()
    expect(one.get_by_title("Gruppe")).to_have_text("E2E Bauamt", timeout=20000)
    sid_bau = re.search(r"s=([0-9a-f]{32})", one.url).group(1)
    one.screenshot(path=f"{OUT}/b31-g1-session.png")

    step("two groups: choose, filter, retention text")
    two = context()
    sign_in(two, "e2euser2", otp["e2euser2"])
    first_password(two, otp["e2euser2"], USER_PW)
    expect(two.get_by_label("Gruppe der neuen Sitzung")).to_be_visible()
    two.locator("input[type=file]").first.set_input_files(AUDIO)
    upload = two.get_by_role("button", name=re.compile("Hochladen und transkribieren"))
    expect(upload).to_be_disabled()
    two.get_by_label("Gruppe der neuen Sitzung").select_option(label="E2E Jugendamt")
    expect(upload).to_be_enabled()
    two.screenshot(path=f"{OUT}/b31-g2-choose.png")
    upload.click()
    expect(two.get_by_title("Gruppe")).to_have_text("E2E Jugendamt", timeout=20000)
    sid_jugend = re.search(r"s=([0-9a-f]{32})", two.url).group(1)
    two.goto(BASE)
    expect(two.get_by_text("werden je nach Gruppe 3–7 Tage nach der letzten Änderung gelöscht")).to_be_visible()
    rows = two.locator("ul li")
    expect(rows).to_have_count(2)
    two.get_by_label("Nach Gruppe filtern").select_option(label="E2E Jugendamt")
    expect(rows).to_have_count(1)
    expect(two.get_by_text("werden 3 Tage nach der letzten Änderung gelöscht")).to_be_visible()
    two.screenshot(path=f"{OUT}/b31-g3-filter.png")
    two.get_by_label("Nach Gruppe filtern").select_option(label="Alle Gruppen")

    step("no access to the other group's session")
    one.goto(BASE)
    expect(one.locator("ul li")).to_have_count(1)
    one.goto(f"{BASE}/?s={sid_jugend}")
    expect(one.get_by_text("Sitzung nicht gefunden")).to_be_visible()
    assert one.request.get(BASE + f"/api/sessions/{sid_jugend}/audio").status == 404
    one.screenshot(path=f"{OUT}/b31-g4-foreign.png")

    step("administrator sees all, moves a session, access is logged")
    admin.goto(BASE)
    expect(admin.locator("select[aria-label^='Gruppe von']").first).to_be_visible()
    titles = admin.locator("ul li .font-medium")
    assert titles.count() >= 8, titles.count()  # 6 of "Allgemein" + 2 new
    admin.screenshot(path=f"{OUT}/b31-g5-admin.png")
    admin.goto(f"{BASE}/?s={sid_bau}")
    expect(admin.get_by_title("Gruppe")).to_have_text("E2E Bauamt")
    moved = api.post(BASE + f"/api/sessions/{sid_bau}/group", data={"group_id": jugend})
    assert moved.ok and moved.json()["group_name"] == "E2E Jugendamt"
    one.goto(BASE)
    expect(one.get_by_text("Noch keine Sitzungen.")).to_be_visible()
    events = api.get(BASE + "/api/admin/audit?limit=100").json()["entries"]
    names = [e["event"] for e in events]
    for needed in ("admin_session_access", "session_moved", "group_member_added", "group_created", "session_created"):
        assert needed in names, (needed, names)
    access = next(e for e in events if e["event"] == "admin_session_access")
    assert access["session"] == sid_bau and access["group_name"] == "E2E Bauamt", access

    step("dissolve the test groups")
    for gid, name in ((bau, "E2E Bauamt"), (jugend, "E2E Jugendamt")):
        r = api.post(BASE + f"/api/admin/groups/{gid}/delete", data={"confirm_name": name})
        assert r.ok, r.text()
    assert api.get(BASE + f"/api/sessions/{sid_jugend}").status == 404
    for user in ("e2euser", "e2euser2"):
        api.patch(BASE + f"/api/admin/accounts/{user}", data={"disabled": True})
    assert not errors, errors
    browser.close()
    print("OK feature_31_block2")
