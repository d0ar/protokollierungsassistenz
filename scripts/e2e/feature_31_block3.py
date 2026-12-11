"""
Browser test for requirement 31, block 3 (settings and speaker profiles per group, ADR-0010).

    ADMIN_OTP=... python3 feature_31_block3.py
Creates "E2E Bauamt" (e2euser, e2euser2) and "E2E Jugendamt" (e2euser2), dissolves them at the end.
"""
import os
import re

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "https://localhost:3443")
OUT = os.environ.get("OUT_DIR", "/out")
ADMIN_OTP = os.environ["ADMIN_OTP"]
ADMIN_PW, USER_PW = "Kiefer-Grün7", "Spreewald-Aal3"


def step(msg):
    print("STEP", msg, flush=True)


def sign_in(page, user, password, new_password=None):
    page.goto(BASE)
    page.get_by_placeholder("Windows-Anmeldename").fill(user)
    page.get_by_label("Passwort", exact=True).fill(password)
    page.get_by_role("button", name="Anmelden", exact=True).click()
    if new_password:
        page.get_by_label(re.compile("Einmalpasswort")).fill(password)
        page.get_by_label("Neues Passwort", exact=True).fill(new_password)
        page.get_by_label("Neues Passwort wiederholen").fill(new_password)
        page.get_by_role("button", name="Passwort speichern").click()
    expect(page.get_by_role("heading", name="Letzte Sitzungen")).to_be_visible()


with sync_playwright() as p:
    browser = p.chromium.launch()
    errors = []

    def context():
        ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 1400, "height": 900})
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        return page

    step("administrator prepares groups and accounts")
    admin = context()
    sign_in(admin, "e2eadmin", ADMIN_OTP, ADMIN_PW)
    api = admin.request
    for g in api.get(BASE + "/api/admin/groups").json()["groups"]:
        if g["name"].startswith("E2E "):
            api.post(BASE + f"/api/admin/groups/{g['id']}/delete", data={"confirm_name": g["name"]})
    groups = {g["name"]: g["id"] for g in api.get(BASE + "/api/admin/groups").json()["groups"]}
    allgemein = groups["Allgemein"]
    bau = api.post(BASE + "/api/admin/groups", data={"name": "E2E Bauamt"}).json()["id"]
    jugend = api.post(BASE + "/api/admin/groups", data={"name": "E2E Jugendamt"}).json()["id"]
    otp = {}
    for user, name in (("e2euser", "E2E Nutzerin"), ("e2euser2", "E2E Zweiter")):
        api.patch(BASE + f"/api/admin/accounts/{user}", data={"disabled": False, "display_name": name})
        otp[user] = api.post(BASE + f"/api/admin/accounts/{user}/reset").json()["one_time_password"]
    api.put(BASE + f"/api/admin/groups/{bau}/members", data={"usernames": ["e2euser", "e2euser2"]})
    api.put(BASE + f"/api/admin/groups/{jugend}/members", data={"usernames": ["e2euser2"]})

    step("two groups: settings of the Jugendamt")
    two = context()
    sign_in(two, "e2euser2", otp["e2euser2"], USER_PW)
    two.get_by_role("button", name=re.compile("Einstellungen")).click()
    drawer = two.get_by_role("complementary", name="Einstellungen")
    drawer.get_by_label("Gruppe der Einstellungen").select_option(label="E2E Jugendamt")
    expect(drawer.get_by_text("alle Mitglieder der Gruppe „E2E Jugendamt“")).to_be_visible()
    terms = drawer.get_by_label("Hervorhebungsbegriffe")
    expect(terms).to_have_value("")
    terms.fill("Kindeswohl\nHilfeplan")
    expect(drawer.get_by_text("2 Begriffe")).to_be_visible()
    two.wait_for_timeout(1500)  # the draft is saved with a short delay
    created = two.request.post(BASE + f"/api/groups/{jugend}/protocol-types", data={"name": "Hilfeplanprotokoll"})
    assert created.ok, created.text()
    expect(drawer.get_by_text("Noch keine Profile.")).to_be_visible()
    two.screenshot(path=f"{OUT}/b31-s1-settings.png")
    two.keyboard.press("Escape")

    step("protocol types follow the chosen group")
    two.goto(BASE)
    two.get_by_label("Gruppe der neuen Sitzung").select_option(label="E2E Jugendamt")
    types = two.get_by_label("Protokolltyp")
    expect(types.locator("option", has_text="Hilfeplanprotokoll")).to_have_count(1)
    two.screenshot(path=f"{OUT}/b31-s2-types.png")
    two.get_by_label("Gruppe der neuen Sitzung").select_option(label="E2E Bauamt")
    expect(types.locator("option", has_text="Hilfeplanprotokoll")).to_have_count(0)
    expect(types.locator("option", has_text="Diktat")).to_have_count(1)  # shipped types in every group

    step("one group: only its own settings")
    one = context()
    sign_in(one, "e2euser", otp["e2euser"], USER_PW)
    one.get_by_role("button", name=re.compile("Einstellungen")).click()
    drawer1 = one.get_by_role("complementary", name="Einstellungen")
    expect(drawer1.get_by_text("alle Mitglieder der Gruppe „E2E Bauamt“")).to_be_visible()
    expect(drawer1.get_by_label("Gruppe der Einstellungen")).to_have_count(0)
    expect(drawer1.get_by_label("Hervorhebungsbegriffe")).to_have_value("")
    assert one.request.get(BASE + f"/api/groups/{jugend}/settings").status == 404
    assert one.request.get(BASE + f"/api/groups/{allgemein}/speaker-profiles").status == 404
    one.screenshot(path=f"{OUT}/b31-s3-one.png")

    step("speaker profiles stay in their group")
    assert len(api.get(BASE + f"/api/groups/{allgemein}/speaker-profiles").json()["profiles"]) == 16
    assert two.request.get(BASE + f"/api/groups/{jugend}/speaker-profiles").json()["profiles"] == []
    assert two.request.get(BASE + f"/api/groups/{jugend}/settings").json()["settings"]["highlight_terms"] == ["Kindeswohl", "Hilfeplan"]
    events = [e["event"] for e in api.get(BASE + "/api/admin/audit?limit=60").json()["entries"]]
    assert "protocol_type_created" in events, events

    step("dissolve the test groups")
    for gid, name in ((bau, "E2E Bauamt"), (jugend, "E2E Jugendamt")):
        assert api.post(BASE + f"/api/admin/groups/{gid}/delete", data={"confirm_name": name}).ok
    for user in ("e2euser", "e2euser2"):
        api.patch(BASE + f"/api/admin/accounts/{user}", data={"disabled": True})
    assert not errors, errors
    browser.close()
    print("OK feature_31_block3")
