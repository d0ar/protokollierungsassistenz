"""Sign-in, accounts, passwords, roles and the audit log (ADR-0010, requirement 31)."""

import time

import pytest

from conftest import TEST_PASSWORD, add_account, new_client, sign_in
from conftest import gurl


def _detail(r):
    return r.json()["detail"]


# ----- passwords and helpers (no app) -----


def test_password_rules_of_the_it_department():
    from auth import password_problems

    assert password_problems("Kiefer-Grün7") == []
    assert password_problems("Elbe7Oder") == []
    assert "mindestens 8 Zeichen" in password_problems("Ab1")
    assert "ein Großbuchstabe" in password_problems("kiefergruen7")
    assert "ein Kleinbuchstabe" in password_problems("KIEFERGRUEN7")
    assert "eine Ziffer" in password_problems("KieferGruen")
    # block list, also with digits/punctuation at the end and in any case
    for common in ("Sommer2026!", "Passwort1", "Landkreis2026", "KREISTAG2027", "Qwertz123"):
        assert any("häufig" in p for p in password_problems(common)), common


def test_local_words_extend_the_block_list(monkeypatch):
    from auth import password_problems

    assert not any("häufig" in p for p in password_problems("Musterstadt2026"))
    monkeypatch.setenv("PASSWORD_EXTRA_WORDS", "musterstadt, Musterkreis")
    for local in ("Musterstadt2026", "MUSTERKREIS1!"):
        assert any("häufig" in p for p in password_problems(local)), local


def test_one_time_passwords_are_random_and_valid():
    from auth import generate_one_time_password, password_problems

    seen = {generate_one_time_password() for _ in range(50)}
    assert len(seen) == 50
    for pw in seen:
        assert len(pw) == 12 and not set(pw) & set("0O1lI")
        assert not [p for p in password_problems(pw) if "häufig" not in p]


def test_usernames_follow_the_windows_logon():
    from auth import AccountError, normalize_username, validate_username

    assert normalize_username("LANDKREIS\\MMustermann") == "mmustermann"
    assert normalize_username("m.mustermann@landkreis.de") == "m.mustermann"
    with pytest.raises(AccountError):
        validate_username("Max Mustermann")


def test_proxy_headers_are_only_trusted_from_the_trusted_proxy(monkeypatch):
    from proxy import client_info

    monkeypatch.setenv("TRUSTED_PROXY", "10.0.0.5, 192.168.10.0/24")
    via_proxy = {"x-real-ip": "10.0.0.5", "x-forwarded-for": "172.16.3.7, 10.0.0.5", "x-forwarded-proto": "https"}
    assert client_info(via_proxy, "172.18.0.3", "http") == ("172.16.3.7", "https")
    # someone talking to port 3000 directly cannot claim https or another address
    direct = {"x-real-ip": "172.16.9.9", "x-forwarded-for": "1.2.3.4, 172.16.9.9", "x-forwarded-proto": "https"}
    assert client_info(direct, "172.18.0.3", "http") == ("172.16.9.9", "http")
    # straight to the backend (tests, debugging on 127.0.0.1)
    assert client_info({}, "127.0.0.1", "http") == ("127.0.0.1", "http")


def test_loopback_counts_as_secure():
    from proxy import loopback_direct

    assert loopback_direct({}, "127.0.0.1") and loopback_direct({}, "::1")
    assert not loopback_direct({"x-real-ip": "127.0.0.1"}, "127.0.0.1")  # came through nginx
    assert not loopback_direct({}, "172.18.0.1")  # published debug port: docker gateway


def test_wait_grows_and_is_capped():
    from auth import _wait_seconds

    assert [_wait_seconds(n) for n in range(1, 11)] == [0, 0, 0, 0, 60, 120, 240, 480, 900, 900]


# ----- signing in -----


def test_everything_needs_a_sign_in(client):
    anon = new_client()
    r = anon.get("/api/sessions")
    assert r.status_code == 401 and _detail(r)["code"] == "signed_out"
    assert anon.get(gurl("/settings")).status_code == 401
    assert anon.get("/api/sessions/x/audio").status_code == 401
    assert anon.get("/api/sessions/x/events").status_code == 401
    assert anon.get("/api/sessions/x/export/protocol.docx").status_code == 401
    assert anon.get("/health").status_code == 200
    status = anon.get("/api/auth/status").json()
    assert status["signed_in"] is False and status["setup_required"] is False and status["https_ok"] is True


def test_setup_required_without_accounts(data_dir):
    import main

    with new_client() as anon:
        assert anon.get("/api/auth/status").json()["setup_required"] is True
        assert main.app.state.accounts.is_empty()


def test_sign_in_sets_a_strict_cookie_and_sign_out_ends_it(client):
    add_account("hmeier")
    c = new_client()
    r = c.post("/api/auth/login", json={"username": "HMeier", "password": TEST_PASSWORD})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    assert "pa_signin=" in cookie and "HttpOnly" in cookie and "Secure" in cookie and "SameSite=strict" in cookie
    assert "Max-Age" not in cookie  # gone when the browser closes
    assert r.json()["account"]["username"] == "hmeier" and r.json()["account"]["role"] == "user"
    assert c.get("/api/sessions").status_code == 200

    token = c.cookies.get("pa_signin")
    c.post("/api/auth/logout")
    assert c.get("/api/sessions").status_code == 401
    replay = new_client()
    replay.cookies.set("pa_signin", token)
    assert replay.get("/api/sessions").status_code == 401


def test_remember_me_keeps_the_cookie(client, monkeypatch):
    add_account("hmeier")
    c = new_client()
    r = c.post("/api/auth/login", json={"username": "hmeier", "password": TEST_PASSWORD, "remember": True})
    assert "Max-Age=2592000" in r.headers["set-cookie"]  # 30 days
    monkeypatch.setenv("AUTH_REMEMBER_DAYS", "7")
    c2 = new_client()
    r = c2.post("/api/auth/login", json={"username": "hmeier", "password": TEST_PASSWORD, "remember": True})
    assert "Max-Age=604800" in r.headers["set-cookie"]
    monkeypatch.setenv("AUTH_REMEMBER_DAYS", "90")  # never more than 30
    c3 = new_client()
    r = c3.post("/api/auth/login", json={"username": "hmeier", "password": TEST_PASSWORD, "remember": True})
    assert "Max-Age=2592000" in r.headers["set-cookie"]


def test_sign_ins_expire(client):
    import main

    from auth import SIGNIN_IDLE_SECONDS

    signins = main.app.state.signins
    now = time.time()
    _, short = signins.create("tester", False, "Linux, Firefox", "10.0.0.1", now=now)
    assert signins.resolve(_, now=now + SIGNIN_IDLE_SECONDS - 60) is not None
    assert signins.resolve(_, now=now + 2 * SIGNIN_IDLE_SECONDS) is None  # 12 h without a request
    token, _long = signins.create("tester", True, "Linux, Firefox", "10.0.0.1", now=now)
    assert signins.resolve(token, now=now + 29 * 86400) is not None
    assert signins.resolve(token, now=now + 31 * 86400) is None


def test_wrong_password_and_unknown_user_look_the_same(client):
    c = new_client()
    wrong = c.post("/api/auth/login", json={"username": "tester", "password": "Falsch12345"})
    unknown = c.post("/api/auth/login", json={"username": "niemand", "password": "Falsch12345"})
    assert wrong.status_code == unknown.status_code == 401
    assert _detail(wrong)["message"] == _detail(unknown)["message"] == "Benutzername oder Passwort ist falsch."


@pytest.mark.parametrize("username", ["tester", "niemand"])
def test_growing_wait_from_the_fifth_attempt(client, username):
    import main

    c = new_client()
    for _ in range(4):
        assert c.post("/api/auth/login", json={"username": username, "password": "Falsch12345"}).status_code == 401
    r = c.post("/api/auth/login", json={"username": username, "password": "Falsch12345"})
    assert r.status_code == 429 and _detail(r)["code"] == "throttled" and int(r.headers["retry-after"]) >= 60
    # even the right password waits; no lock-out by an administrator needed
    r = c.post("/api/auth/login", json={"username": username, "password": TEST_PASSWORD})
    assert r.status_code == 429
    if username == "tester":
        main.app.state.accounts._modify("tester", lambda a: a.update(wait_until=0))
        assert c.post("/api/auth/login", json={"username": "tester", "password": TEST_PASSWORD}).status_code == 200
        assert main.app.state.accounts.get("tester")["failures"] == 0
    events = [e["event"] for e in main.app.state.audit.entries()]
    assert events.count("login_failed") >= 4 and "login_throttled" in events


def test_one_time_password_must_be_replaced(client):
    created = client.post("/api/admin/accounts", json={"username": "kschulz", "display_name": "Karin Schulz"}).json()
    one_time = created["one_time_password"]
    assert created["account"]["password_change"] == "one_time"

    c = new_client()
    status = sign_in(c, "kschulz", one_time)
    assert status["password_change"] == "one_time"
    r = c.get("/api/sessions")
    assert r.status_code == 403 and _detail(r)["code"] == "password_change_required"

    weak = c.post("/api/auth/password", json={"current": one_time, "new": "Sommer2026"})
    assert weak.status_code == 422 and "häufig" in _detail(weak)["message"]
    same = c.post("/api/auth/password", json={"current": one_time, "new": one_time})
    assert same.status_code == 422
    wrong = c.post("/api/auth/password", json={"current": "Falsch12345", "new": "Kiefer-Grün7"})
    assert wrong.status_code == 422

    ok = c.post("/api/auth/password", json={"current": one_time, "new": "Kiefer-Grün7"})
    assert ok.status_code == 200 and ok.json()["password_change"] is None
    assert c.get("/api/sessions").status_code == 200
    # the one-time password is gone
    assert new_client().post("/api/auth/login", json={"username": "kschulz", "password": one_time}).status_code == 401


def test_one_time_password_expires_after_seven_days(client):
    import main

    from auth import ONE_TIME_VALID_DAYS

    one_time = client.post("/api/admin/accounts", json={"username": "kschulz"}).json()["one_time_password"]
    main.app.state.accounts._modify("kschulz", lambda a: a.update(
        one_time_expires_at=time.time() - 1, created_at=time.time() - ONE_TIME_VALID_DAYS * 86400))
    r = new_client().post("/api/auth/login", json={"username": "kschulz", "password": one_time})
    assert r.status_code == 401 and _detail(r)["code"] == "one_time_expired"


def test_password_expires_after_365_days(client):
    import main

    add_account("hmeier")
    main.app.state.accounts._modify("hmeier", lambda a: a.update(password_changed_at=time.time() - 366 * 86400))
    c = new_client()
    assert sign_in(c, "hmeier")["password_change"] == "expired"
    assert c.get("/api/sessions").status_code == 403
    assert c.post("/api/auth/password", json={"current": TEST_PASSWORD, "new": "Kiefer-Grün7"}).status_code == 200
    assert c.get("/api/sessions").status_code == 200


def test_password_change_ends_the_other_sign_ins(client):
    add_account("hmeier")
    laptop, office = new_client(), new_client()
    sign_in(laptop, "hmeier")
    sign_in(office, "hmeier", remember=True)
    assert len(office.get("/api/auth/signins").json()["signins"]) == 2
    r = office.post("/api/auth/password", json={"current": TEST_PASSWORD, "new": "Kiefer-Grün7"})
    assert r.status_code == 200 and "Max-Age" in r.headers["set-cookie"]  # still "angemeldet bleiben"
    assert office.get("/api/sessions").status_code == 200
    assert laptop.get("/api/sessions").status_code == 401


def test_my_sign_ins_can_be_ended(client):
    add_account("hmeier")
    laptop, office = new_client(), new_client()
    sign_in(laptop, "hmeier")
    sign_in(office, "hmeier")
    mine = office.get("/api/auth/signins").json()["signins"]
    assert [s["current"] for s in mine].count(True) == 1
    other = next(s for s in mine if not s["current"])
    assert office.delete(f"/api/auth/signins/{other['id']}").status_code == 200
    assert laptop.get("/api/sessions").status_code == 401
    # only one's own
    admin_signin = client.get("/api/auth/signins").json()["signins"][0]["id"]
    assert office.delete(f"/api/auth/signins/{admin_signin}").status_code == 404


def test_sign_in_only_over_https(client, monkeypatch):
    from fastapi.testclient import TestClient

    import main

    plain = TestClient(main.app, base_url="http://testserver")
    assert plain.get("/api/auth/status").json()["https_ok"] is False
    r = plain.post("/api/auth/login", json={"username": "tester", "password": TEST_PASSWORD})
    assert r.status_code == 403 and _detail(r)["code"] == "https_required"
    monkeypatch.setenv("AUTH_INSECURE_HTTP", "1")  # development on localhost
    r = plain.post("/api/auth/login", json={"username": "tester", "password": TEST_PASSWORD})
    assert r.status_code == 200 and "Secure" not in r.headers["set-cookie"]


def test_foreign_origin_is_rejected(client):
    evil = client.post(gurl("/protocol-types"), json={"name": "X"}, headers={"origin": "https://evil.example"})
    assert evil.status_code == 403 and _detail(evil)["code"] == "foreign_origin"
    own = client.post(gurl("/protocol-types"), json={"name": "X"}, headers={"origin": "https://testserver"})
    assert own.status_code == 200
    # nginx passes Host without the port, the browser's Origin has it
    own_port = client.post(gurl("/protocol-types"), json={"name": "Y"},
                           headers={"origin": "http://testserver:3000", "host": "testserver"})
    assert own_port.status_code == 200


# ----- administration -----


def test_only_administrators_manage_accounts(client):
    add_account("hmeier")
    user = new_client()
    sign_in(user, "hmeier")
    r = user.get("/api/admin/accounts")
    assert r.status_code == 403 and _detail(r)["code"] == "admin_only"
    assert user.post("/api/admin/accounts", json={"username": "x"}).status_code == 403
    names = [a["username"] for a in client.get("/api/admin/accounts").json()["accounts"]]
    assert names == ["hmeier", "tester"]


def test_locking_an_account_ends_its_sign_ins(client):
    add_account("hmeier")
    user = new_client()
    sign_in(user, "hmeier")
    r = client.patch("/api/admin/accounts/hmeier", json={"disabled": True})
    assert r.status_code == 200 and r.json()["account"]["disabled"] is True
    assert user.get("/api/sessions").status_code == 401
    assert new_client().post("/api/auth/login", json={"username": "hmeier", "password": TEST_PASSWORD}).status_code == 401
    client.patch("/api/admin/accounts/hmeier", json={"disabled": False})
    sign_in(new_client(), "hmeier")


def test_reset_gives_a_new_one_time_password_and_ends_sign_ins(client):
    add_account("hmeier")
    user = new_client()
    sign_in(user, "hmeier")
    one_time = client.post("/api/admin/accounts/hmeier/reset").json()["one_time_password"]
    assert user.get("/api/sessions").status_code == 401
    assert new_client().post("/api/auth/login", json={"username": "hmeier", "password": TEST_PASSWORD}).status_code == 401
    assert sign_in(new_client(), "hmeier", one_time)["password_change"] == "one_time"


def test_the_last_administrator_stays(client):
    r = client.patch("/api/admin/accounts/tester", json={"role": "user"})
    assert r.status_code == 422
    assert client.patch("/api/admin/accounts/tester", json={"disabled": True}).status_code == 422
    add_account("chefin", role="admin")
    assert client.patch("/api/admin/accounts/tester", json={"display_name": "Tess Ter"}).status_code == 200


def test_accounts_are_deleted_only_when_locked_and_out_of_the_log(client):
    import main

    add_account("hmeier")
    assert client.delete("/api/admin/accounts/hmeier").status_code == 409  # not locked
    client.patch("/api/admin/accounts/hmeier", json={"disabled": True})
    assert client.delete("/api/admin/accounts/hmeier").status_code == 409  # still in the audit log
    for path in main.app.state.audit.dir.glob("*.jsonl"):
        path.unlink()
    assert client.delete("/api/admin/accounts/hmeier").status_code == 200
    assert main.app.state.accounts.get("hmeier") is None
    deleted = main.app.state.audit.entries(event="account_deleted")
    assert len(deleted) == 1 and deleted[0]["account"] == "hmeier" and deleted[0]["actor"] == "tester"


def test_audit_log(client, audio_bytes):
    from test_api import create_session

    sid = create_session(client, audio_bytes)["id"]
    client.post("/api/admin/accounts", json={"username": "kschulz"})
    entries = client.get("/api/admin/audit").json()["entries"]
    events = [e["event"] for e in entries]
    assert events[:3] == ["account_created", "session_created", "login"]
    assert entries[1]["session"] == sid and entries[1]["actor"] == "tester"
    assert client.get("/api/admin/audit", params={"event": "login"}).json()["entries"][0]["actor"] == "tester"


def test_audit_months_older_than_a_year_are_deleted(tmp_path):
    from audit import AuditLog

    log = AuditLog(tmp_path)
    (log.dir / "2025-10.jsonl").write_text('{"ts": 1, "event": "login"}\n')
    (log.dir / "2026-11.jsonl").write_text('{"ts": 2, "event": "login"}\n')
    now = time.mktime((2026, 12, 8, 12, 0, 0, 0, 0, -1))
    assert log.purge(365, now=now) == ["2025-10.jsonl"]
    assert [p.name for p in log.dir.glob("*.jsonl")] == ["2026-11.jsonl"]


def test_purging_the_audit_log_is_itself_recorded(data_dir, monkeypatch):
    from types import SimpleNamespace

    import auth_api
    from audit import AuditLog
    from auth import SignInStore

    log = AuditLog(data_dir)
    (log.dir / "2020-01.jsonl").write_text('{"ts": 1, "event": "login"}\n')
    state = SimpleNamespace(audit=log, signins=SignInStore(data_dir))
    auth_api.signin_purge_loop_step(state)
    purged = log.entries(event="audit_purged")
    assert len(purged) == 1 and purged[0]["files"] == ["2020-01.jsonl"] and purged[0]["actor"] == "system"
    auth_api.signin_purge_loop_step(state)  # nothing left to delete: no new entry
    assert len(log.entries(event="audit_purged")) == 1


def test_command_line_creates_and_resets_an_administrator(data_dir, capsys):
    import auth
    from audit import AuditLog

    assert auth._cli(["admin", "MMustermann", "--name", "Max Mustermann"]) == 0
    out = capsys.readouterr().out
    one_time = out.split("Einmalpasswort: ")[1].split()[0]
    accounts = auth.AccountStore(data_dir)
    account = accounts.authenticate("mmustermann", one_time)
    assert account["role"] == "admin" and account["display_name"] == "Max Mustermann" and account["must_change"]

    # emergency: the password is forgotten
    accounts.change_password("mmustermann", one_time, "Kiefer-Grün7")
    assert auth._cli(["admin", "mmustermann"]) == 0
    new_one_time = capsys.readouterr().out.split("Einmalpasswort: ")[1].split()[0]
    assert auth.AccountStore(data_dir).authenticate("mmustermann", new_one_time)["must_change"]
    assert [e["event"] for e in AuditLog(data_dir).entries()] == ["account_reset", "account_created"]


def test_open_event_stream_ends_with_the_sign_in(client, audio_bytes, monkeypatch):
    import main
    from test_api import create_session, wait_transcribed

    sid = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, sid)
    add_account("hmeier")
    groups = main.app.state.groups
    groups.set_members(groups.by_name("Bauamt")["id"], ["tester", "hmeier"])
    user = new_client()
    sign_in(user, "hmeier")
    monkeypatch.setattr(main, "SSE_AUTH_CHECK_SECONDS", 0.1)
    client.patch("/api/admin/accounts/hmeier", json={"disabled": True})
    with user.stream("GET", f"/api/sessions/{sid}/events") as r:
        assert r.status_code == 401  # a new stream is refused right away
    # a stream opened before the lock ends by itself
    client.patch("/api/admin/accounts/hmeier", json={"disabled": False})
    user2 = new_client()
    sign_in(user2, "hmeier")
    import threading

    timer = threading.Timer(0.3, lambda: client.patch("/api/admin/accounts/hmeier", json={"disabled": True}))
    timer.start()
    with user2.stream("GET", f"/api/sessions/{sid}/events") as r:
        text = "".join(r.iter_text())
    assert "event: signed_out" in text


def test_signing_in_again_replaces_the_browsers_sign_in(client):
    before = client.get("/api/auth/signins").json()["signins"]
    sign_in(client, "tester")
    after = client.get("/api/auth/signins").json()["signins"]
    assert len(before) == len(after) == 1 and before[0]["id"] != after[0]["id"]


def test_audit_filters(client, audio_bytes):
    import main
    from test_api import create_session

    bau = main.app.state.groups.by_name("Bauamt")["id"]
    t0 = time.time()
    create_session(client, audio_bytes)
    client.post("/api/admin/accounts", json={"username": "kschulz"})
    by_group = client.get("/api/admin/audit", params={"group": bau}).json()["entries"]
    assert [e["event"] for e in by_group] == ["session_created"]
    about = client.get("/api/admin/audit", params={"actor": "kschulz"}).json()["entries"]
    assert [e["event"] for e in about] == ["account_created"]  # concerning the account, done by tester
    assert client.get("/api/admin/audit", params={"until": t0}).json()["entries"][0]["event"] == "login"
    page = client.get("/api/admin/audit", params={"limit": 1}).json()
    assert len(page["entries"]) == 1 and page["more"] is True
