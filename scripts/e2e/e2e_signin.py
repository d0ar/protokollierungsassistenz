"""
Sign-in and API access for the browser tests (requirement 31, ADR-0010).

Since requirement 31 every page and every API call needs a sign-in over https. The
tests run as the administrator test account and create their sessions in one group:

    BASE_URL     https address of the app (default https://localhost:3443, a test proxy
                 with an internal certificate in front of the frontend)
    E2E_USER     account (default e2eadmin)
    ADMIN_OTP    fresh one-time password of that account, from
                     docker compose exec backend python -m auth admin e2eadmin
                 the first sign-in replaces it with E2E_PASSWORD
    E2E_PASSWORD own password of the account (default as in feature_31_block1.py)
    E2E_GROUP    group for the test sessions (default Smoke-Test)

Reset the account with the command above after the run, so the scripted password does
not stay active.
"""
import json
import os
import re
import ssl
import urllib.error
import urllib.request

from playwright.sync_api import expect

BASE = os.environ.get("BASE_URL", "https://localhost:3443")
USER = os.environ.get("E2E_USER", "e2eadmin")
PASSWORD = os.environ.get("E2E_PASSWORD", "Kiefer-Grün7")
GROUP = os.environ.get("E2E_GROUP", "Smoke-Test")
_one_time = os.environ.get("ADMIN_OTP")
_cookie = None
_TLS = ssl._create_unverified_context()  # internal certificate of the test proxy


def new_context(browser, **kwargs):
    """Browser context that accepts the internal certificate of the test proxy."""
    return browser.new_context(ignore_https_errors=True, **kwargs)


def sign_in(page):
    """Open BASE and sign in; on the first sign-in replace the one-time password."""
    global _one_time, _cookie
    page.goto(BASE)
    page.get_by_placeholder("Windows-Anmeldename").fill(USER)
    page.get_by_label("Passwort", exact=True).fill(_one_time or PASSWORD)
    page.get_by_role("button", name="Anmelden", exact=True).click()
    if _one_time:
        page.get_by_label("Einmalpasswort").fill(_one_time)
        page.get_by_label("Neues Passwort", exact=True).fill(PASSWORD)
        page.get_by_label("Neues Passwort wiederholen").fill(PASSWORD)
        page.get_by_role("button", name="Passwort speichern").click()
        _one_time = None
    expect(page.locator("header button[aria-haspopup=menu]")).to_be_visible(timeout=15_000)
    _cookie = next(c["value"] for c in page.context.cookies() if c["name"] == "pa_signin")


def api(path, method="GET", body=None):
    """JSON API call with the sign-in of the last sign_in(); works after the browser is closed."""
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "Cookie": f"pa_signin={_cookie}"},
                                 method=method)
    with urllib.request.urlopen(req, context=_TLS) as r:
        return json.load(r)


def group_id(name=None):
    """Id of the group the test sessions go into (E2E_GROUP)."""
    name = name or GROUP
    for g in api("/api/groups")["groups"]:
        if g["name"] == name:
            return g["id"]
    raise RuntimeError(f"group {name!r} not found; set E2E_GROUP")


def choose_group(page):
    """On the start page: pick the test group for the new session.

    The page offers the same groups as /api/groups and shows the choice only with several of
    them, but draws it only once its session list has loaded. So decide from the API and then
    wait for the choice: a single check right after sign-in found nothing yet and skipped the
    group silently, which left the upload button disabled.
    """
    groups = api("/api/groups")["groups"]
    if len(groups) < 2:
        return
    gid = group_id()
    select = page.get_by_label("Gruppe der neuen Sitzung")
    expect(select).to_be_visible(timeout=15_000)
    select.select_option(value=gid)
    expect(select).to_have_value(gid)


def delete_session(sid, step=print):
    """Delete a test session; a still held lock (423) expires after 60 s."""
    import time

    for _ in range(15):
        try:
            api(f"/api/sessions/{sid}", "DELETE")
            step("test session deleted")
            return
        except urllib.error.HTTPError as e:
            if e.code != 423:
                raise
            time.sleep(5)
    raise RuntimeError(f"test session {sid} could not be deleted (still locked)")
