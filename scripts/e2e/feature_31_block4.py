"""
Browser test for requirement 31, block 4 (Verwaltung for administrators, ADR-0010).

    ADMIN_OTP=... python3 feature_31_block4.py
Everything through the user interface: account "e2eneu" (locked at the end), group "E2E Verwaltung" (dissolved).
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


with sync_playwright() as p:
    browser = p.chromium.launch()
    errors = []

    def context():
        ctx = browser.new_context(ignore_https_errors=True, viewport={"width": 1400, "height": 1000})
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        return page

    admin = context()
    sign_in(admin, "e2eadmin", ADMIN_OTP, ADMIN_PW)
    expect(admin.get_by_role("heading", name="Letzte Sitzungen")).to_be_visible()
    # leftovers of an earlier run
    for g in admin.request.get(BASE + "/api/admin/groups").json()["groups"]:
        if g["name"].startswith("E2E "):
            admin.request.post(BASE + f"/api/admin/groups/{g['id']}/delete", data={"confirm_name": g["name"]})
    existing = {a["username"]: a for a in admin.request.get(BASE + "/api/admin/accounts").json()["accounts"]}

    step("open the Verwaltung from the user menu")
    admin.get_by_role("button", name=re.compile("E2E Admin")).click()
    admin.get_by_role("menuitem", name="Verwaltung").click()
    expect(admin).to_have_url(re.compile(r"verwaltung=konten"))
    expect(admin.get_by_role("heading", name="Verwaltung")).to_be_visible()

    step("create an account (one-time password shown once)")
    if "e2eneu" in existing:
        row = admin.get_by_role("row").filter(has_text="e2eneu")
        if existing["e2eneu"]["disabled"]:
            row.get_by_role("button", name="entsperren").click()
        admin.once("dialog", lambda d: d.accept())
        row.get_by_role("button", name="Passwort zurücksetzen").click()
    else:
        admin.get_by_placeholder("mmustermann").fill("e2eneu")
        admin.get_by_placeholder("Max Mustermann").fill("E2E Neue Kollegin")
        admin.get_by_role("button", name="Konto anlegen").click()
    code = admin.get_by_label("Einmalpasswort", exact=True).locator("xpath=self::code")
    expect(code).to_be_visible()
    one_time = code.inner_text().strip()
    assert re.fullmatch(r"[A-Za-z2-9]{12}", one_time), one_time
    admin.screenshot(path=f"{OUT}/b31-v1-otp.png")
    admin.get_by_role("button", name="Notiert, schließen").click()
    expect(admin.get_by_role("row").filter(has_text="e2eneu")).to_contain_text("Einmalpasswort offen")

    step("create a group and add the member")
    admin.get_by_role("tab", name="Gruppen").click()
    expect(admin).to_have_url(re.compile(r"verwaltung=gruppen"))
    admin.get_by_placeholder("z. B. Gremienbüro Kreistag").fill("E2E Verwaltung")
    admin.get_by_role("button", name="Gruppe anlegen").click()
    admin.get_by_label("E2E Neue Kollegin ist Mitglied").check()
    admin.get_by_role("button", name="Mitglieder speichern").click()
    expect(admin.get_by_role("status")).to_have_text("Mitglieder gespeichert")
    admin.screenshot(path=f"{OUT}/b31-v2-group.png")

    step("the new person signs in and works in the group")
    user = context()
    sign_in(user, "e2eneu", one_time, USER_PW)
    expect(user.get_by_role("heading", name="Letzte Sitzungen")).to_be_visible()
    expect(user.get_by_text("noch keiner Gruppe zugeordnet")).to_have_count(0)
    groups = user.request.get(BASE + "/api/groups").json()["groups"]
    assert [g["name"] for g in groups] == ["E2E Verwaltung"], groups
    expect(user.get_by_role("menuitem", name="Verwaltung")).to_have_count(0)
    user.get_by_role("button", name=re.compile("E2E Neue Kollegin")).click()
    expect(user.get_by_role("menuitem", name="Verwaltung")).to_have_count(0)  # only administrators
    user.keyboard.press("Escape")
    user.goto(BASE + "/?verwaltung=konten")
    expect(user.get_by_text("nur Administratoren")).to_be_visible()

    step("retention of the group")
    admin.get_by_label(re.compile(r"Standard \(\d+ Tage\)")).uncheck()
    admin.get_by_label("Aufbewahrung in Tagen").fill("2")
    admin.get_by_role("button", name="Aufbewahrung speichern").click()
    expect(admin.get_by_role("status")).to_have_text("Aufbewahrung gespeichert")
    expect(admin.get_by_role("button", name=re.compile("E2E Verwaltung"))).to_contain_text("2 Tage")

    step("lock the account: the person is signed out")
    admin.get_by_role("tab", name="Konten").click()
    admin.once("dialog", lambda d: d.accept())
    admin.get_by_role("row").filter(has_text="e2eneu").get_by_role("button", name="sperren").click()
    expect(admin.get_by_role("row").filter(has_text="e2eneu")).to_contain_text("gesperrt")
    assert user.request.get(BASE + "/api/sessions").status == 401

    step("audit log with filters")
    admin.get_by_role("tab", name="Änderungsprotokoll").click()
    admin.get_by_label("Nach Person filtern").select_option(value="e2eneu")
    table = admin.get_by_role("table")
    for label in ("Konto geändert", "Mitglied aufgenommen", "Anmeldung", "Passwort geändert"):
        expect(table.get_by_role("cell", name=label, exact=True).first).to_be_visible()
    expect(table).to_contain_text("E2E Neue Kollegin (e2eneu) · gesperrt")
    admin.screenshot(path=f"{OUT}/b31-v3-audit.png")
    admin.get_by_label("Nach Person filtern").select_option(value="")
    admin.get_by_label("Nach Ereignis filtern").select_option(label="Aufbewahrung geändert")
    expect(table.get_by_role("row")).to_have_count(2)  # header + 1
    expect(table).to_contain_text("Gruppe „E2E Verwaltung“")

    step("dissolve the group")
    admin.get_by_role("tab", name="Gruppen").click()
    admin.get_by_role("button", name=re.compile("E2E Verwaltung")).click()
    dissolve = admin.get_by_role("button", name="Endgültig auflösen")
    expect(dissolve).to_be_disabled()
    admin.get_by_label("Name der Gruppe zum Bestätigen").fill("E2E Verwaltung")
    dissolve.click()
    expect(admin.get_by_role("button", name=re.compile("E2E Verwaltung"))).to_have_count(0)
    assert not errors, errors
    browser.close()
    print("OK feature_31_block4")
