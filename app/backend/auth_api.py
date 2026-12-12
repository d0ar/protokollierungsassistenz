"""
Anmeldung im Backend (ADR-0010): the middleware that guards every endpoint, the sign-in
endpoints for everyone and the account endpoints for administrators.

Checked here, not in nginx: every request except PUBLIC_PATHS needs a valid sign-in
cookie. While a password change is due only /api/auth/* is open; /api/admin/* needs
the administrator role. State-changing requests from a browser must come from the
same host (Origin header), on top of SameSite=Strict.
"""

from __future__ import annotations

import json
import time
from typing import Any, Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from starlette.requests import Request as StarletteRequest

from auth import (
    COOKIE_NAME,
    ROLE_ADMIN,
    ROLE_USER,
    AccountError,
    AccountNotFound,
    AccountStore,
    InvalidCredentials,
    OneTimeExpired,
    PasswordRejected,
    SignInStore,
    Throttled,
    normalize_username,
    password_change_required,
    public_account,
    remember_days,
    signin_valid_for,
)
from audit import AuditLog
from locks import describe_device
from proxy import client_info, insecure_http_allowed, loopback_direct

PUBLIC_PATHS = frozenset({"/", "/health", "/api/auth/status", "/api/auth/login", "/api/auth/logout"})
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

router = APIRouter()


# ----- helpers -----


def request_client(request: StarletteRequest) -> tuple[str, str]:
    """(client IP, scheme), see proxy.client_info."""
    peer = request.client.host if request.client else None
    return client_info(request.headers, peer, request.url.scheme)


def _accounts(request: Request) -> AccountStore:
    return request.app.state.accounts


def _signins(request: Request) -> SignInStore:
    return request.app.state.signins


def _audit(request: Request) -> AuditLog:
    return request.app.state.audit


def current_account(request: Request) -> dict[str, Any]:
    return request.state.account


def actor(request: Request) -> Optional[str]:
    account = getattr(request.state, "account", None)
    return account["username"] if account else None


def audit(request: Request, event: str, **details: Any) -> None:
    """Record a security event with the signed-in person and the client's address."""
    ip, _ = request_client(request)
    _audit(request).record(event, actor=actor(request), ip=ip, **details)


def resolve_signin(app_state, token: Optional[str], touch: bool = True) -> tuple[Optional[dict], Optional[dict]]:
    """(sign-in, account) for a cookie value, or (None, None)."""
    signin = app_state.signins.resolve(token, touch=touch)
    if signin is None:
        return None, None
    account = app_state.accounts.get(signin["username"])
    if not signin_valid_for(signin, account):
        app_state.signins.revoke(signin["id"])
        return None, None
    return signin, account


def _host_name(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    return (urlsplit(f"//{value.strip()}").hostname or "").lower() or None


def origin_allowed(headers, cors_origins: list[str]) -> bool:
    """No Origin (non-browser clients, old browsers on GET): allowed. Otherwise the host must match."""
    origin = headers.get("origin")
    if not origin:
        return True
    if origin in cors_origins:
        return True
    origin_host = urlsplit(origin).hostname
    if not origin_host:
        return False
    hosts = {_host_name(headers.get("host")), _host_name(headers.get("x-forwarded-host"))}
    return origin_host.lower() in hosts


def _cookie_secure() -> bool:
    return not insecure_http_allowed()


def set_signin_cookie(response: Response, token: str, signin: dict[str, Any]) -> None:
    max_age = None
    if signin.get("expires_at"):
        max_age = max(0, round(signin["expires_at"] - time.time()))
    response.set_cookie(COOKIE_NAME, token, max_age=max_age, path="/", secure=_cookie_secure(),
                        httponly=True, samesite="strict")


def clear_signin_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", secure=_cookie_secure(), httponly=True, samesite="strict")


# ----- middleware -----


class AuthMiddleware:
    """Pure ASGI (keeps Server-Sent Events and file streaming untouched)."""

    def __init__(self, app, cors_origins: list[str]):
        self.app = app
        self.cors_origins = cors_origins

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = StarletteRequest(scope)
        if request.method in UNSAFE_METHODS and not origin_allowed(request.headers, self.cors_origins):
            return await self._deny(send, 403, "Anfrage von fremder Herkunft abgelehnt.", "foreign_origin")
        path = scope["path"]
        if request.method == "OPTIONS" or path in PUBLIC_PATHS:
            return await self.app(scope, receive, send)

        state = scope["app"].state
        signin, account = resolve_signin(state, request.cookies.get(COOKIE_NAME))
        if signin is None:
            return await self._deny(send, 401, "Bitte anmelden.", "signed_out")
        if password_change_required(account) and not path.startswith("/api/auth/"):
            return await self._deny(send, 403, "Bitte zuerst ein neues Passwort festlegen.", "password_change_required")
        if path.startswith("/api/admin/") and account.get("role") != ROLE_ADMIN:
            return await self._deny(send, 403, "Nur für Administratoren.", "admin_only")
        scope.setdefault("state", {})
        scope["state"]["account"] = account
        scope["state"]["signin"] = signin
        guard = getattr(state, "access_guard", None)  # sessions of other groups (main._access_guard)
        if guard is not None:
            denied = guard(StarletteRequest(scope), account, signin)
            if denied is not None:
                return await self._deny(send, denied[0], denied[1], "no_access")
        return await self.app(scope, receive, send)

    @staticmethod
    async def _deny(send, status: int, message: str, code: str) -> None:
        body = json.dumps({"detail": {"message": message, "code": code}}, ensure_ascii=False).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json; charset=utf-8"),
                                (b"content-length", str(len(body)).encode()),
                                (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": body})


class NoStoreMiddleware:
    """
    Answers under /api/ must not stay in the browser cache of a workstation (audio,
    transcripts, exports; IT-Sicherheitskonzept S2): "Cache-Control: no-store" unless
    the endpoint sets its own (the event stream sends "no-cache, no-transform").
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)

        async def send_no_store(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                if not any(name.lower() == b"cache-control" for name, _ in headers):
                    headers.append((b"cache-control", b"no-store"))
                    message = {**message, "headers": headers}
            await send(message)

        return await self.app(scope, receive, send_no_store)


# ----- sign-in endpoints -----


class LoginRequest(BaseModel):
    username: str
    password: str
    remember: bool = False


class PasswordChangeRequest(BaseModel):
    current: str
    new: str


def _https_ok(request: Request) -> bool:
    _, scheme = request_client(request)
    peer = request.client.host if request.client else None
    return scheme == "https" or loopback_direct(request.headers, peer) or insecure_http_allowed()


def _status_view(request: Request, signin: Optional[dict], account: Optional[dict]) -> dict[str, Any]:
    days = remember_days()
    if signin is None or account is None:
        return {"signed_in": False, "setup_required": _accounts(request).is_empty(),
                "remember_days": days, "https_ok": _https_ok(request)}
    return {
        "signed_in": True,
        "account": public_account(account),
        "password_change": password_change_required(account),
        "signin": {"id": signin["id"], "remember": signin["remember"], "expires_at": signin.get("expires_at")},
        "remember_days": days,
        "https_ok": True,
    }


@router.get("/api/auth/status")
def auth_status(request: Request):
    signin, account = resolve_signin(request.app.state, request.cookies.get(COOKIE_NAME), touch=False)
    return _status_view(request, signin, account)


@router.post("/api/auth/login")
def login(body: LoginRequest, request: Request, response: Response):
    if not _https_ok(request):
        raise HTTPException(status_code=403, detail={
            "message": "Anmelden ist nur über https möglich. Bitte die https-Adresse der Anwendung verwenden.",
            "code": "https_required"})
    ip, _ = request_client(request)
    attempted = normalize_username(body.username)[:64]
    log = _audit(request)
    try:
        account = _accounts(request).authenticate(body.username, body.password)
    except Throttled as e:
        log.record("login_throttled", actor=None, ip=ip, account=attempted, wait_seconds=int(e.retry_after))
        raise HTTPException(status_code=429, headers={"Retry-After": str(int(e.retry_after) + 1)},
                            detail={"message": e.message, "code": "throttled", "retry_after": int(e.retry_after) + 1})
    except OneTimeExpired as e:
        log.record("login_failed", actor=None, ip=ip, account=attempted, reason="one_time_expired")
        raise HTTPException(status_code=401, detail={"message": e.message, "code": "one_time_expired"})
    except InvalidCredentials as e:
        log.record("login_failed", actor=None, ip=ip, account=attempted)
        raise HTTPException(status_code=401, detail={"message": e.message, "code": "invalid_credentials"})
    previous, _ = resolve_signin(request.app.state, request.cookies.get(COOKIE_NAME), touch=False)
    if previous is not None:  # signing in again in the same browser replaces its sign-in
        _signins(request).revoke(previous["id"])
    remember = body.remember and remember_days() > 0
    device = describe_device(request.headers.get("user-agent", ""))
    token, signin = _signins(request).create(account["username"], remember, device, ip)
    set_signin_cookie(response, token, signin)
    log.record("login", actor=account["username"], ip=ip, signin=signin["id"], remember=remember, device=device)
    return _status_view(request, signin, account)


@router.post("/api/auth/logout")
def logout(request: Request, response: Response):
    signin, account = resolve_signin(request.app.state, request.cookies.get(COOKIE_NAME), touch=False)
    if signin is not None:
        _signins(request).revoke(signin["id"])
        ip, _ = request_client(request)
        _audit(request).record("logout", actor=signin["username"], ip=ip, signin=signin["id"])
    clear_signin_cookie(response)
    return _status_view(request, None, None)


@router.post("/api/auth/password")
def change_password(body: PasswordChangeRequest, request: Request, response: Response):
    account = current_account(request)
    signin = request.state.signin
    try:
        updated = _accounts(request).change_password(account["username"], body.current, body.new)
    except Throttled as e:
        raise HTTPException(status_code=429, headers={"Retry-After": str(int(e.retry_after) + 1)},
                            detail={"message": e.message, "code": "throttled"})
    except PasswordRejected as e:
        raise HTTPException(status_code=422, detail={"message": e.message, "code": "password_rejected"})
    # every sign-in of the person ends; this browser gets a fresh one
    ended = _signins(request).revoke_all(account["username"])
    ip, _ = request_client(request)
    token, new_signin = _signins(request).create(account["username"], signin["remember"], signin["device"], ip)
    set_signin_cookie(response, token, new_signin)
    audit(request, "password_changed", account=account["username"], ended_signins=max(0, ended - 1),
          reason=password_change_required(account) or "voluntary")
    return _status_view(request, new_signin, updated)


def _signin_view(signin: dict[str, Any], current_id: Optional[str]) -> dict[str, Any]:
    return {k: signin.get(k) for k in ("id", "device", "ip", "created_at", "last_seen", "remember", "expires_at")} | {
        "current": signin["id"] == current_id}


@router.get("/api/auth/signins")
def my_signins(request: Request):
    account = current_account(request)
    current = request.state.signin["id"]
    return {"signins": [_signin_view(s, current) for s in _signins(request).list_for(account["username"])]}


@router.delete("/api/auth/signins/{signin_id}")
def end_my_signin(signin_id: str, request: Request, response: Response):
    account = current_account(request)
    if not _signins(request).revoke(signin_id, username=account["username"]):
        raise HTTPException(status_code=404, detail="Anmeldung nicht gefunden")
    audit(request, "signin_revoked", account=account["username"], signin=signin_id)
    if signin_id == request.state.signin["id"]:
        clear_signin_cookie(response)
    return {"ended": signin_id}


# ----- administration of accounts -----


class AccountCreate(BaseModel):
    username: str
    display_name: str = ""
    role: str = ROLE_USER


class AccountUpdate(BaseModel):
    display_name: Optional[str] = None
    role: Optional[str] = None
    disabled: Optional[bool] = None


def _account_call(fn):
    try:
        return fn()
    except AccountNotFound as e:
        raise HTTPException(status_code=404, detail=e.message)
    except AccountError as e:
        raise HTTPException(status_code=422, detail=e.message)


def _admin_account_view(request: Request, account: dict[str, Any]) -> dict[str, Any]:
    groups = getattr(request.app.state, "groups", None)
    return public_account(account) | {
        "signins": len(_signins(request).list_for(account["username"])),
        "groups": groups.groups_of(account["username"]) if groups else [],
    }


@router.get("/api/admin/accounts")
def list_accounts(request: Request):
    return {"accounts": [_admin_account_view(request, a) for a in _accounts(request).list()]}


@router.post("/api/admin/accounts")
def create_account(body: AccountCreate, request: Request):
    account, one_time = _account_call(lambda: _accounts(request).create(body.username, body.display_name, body.role))
    audit(request, "account_created", account=account["username"], role=account["role"])
    return {"account": _admin_account_view(request, account), "one_time_password": one_time}


@router.patch("/api/admin/accounts/{username}")
def update_account(username: str, body: AccountUpdate, request: Request):
    before = _accounts(request).get(username)
    if before is None:
        raise HTTPException(status_code=404, detail="Konto nicht gefunden")
    account = _account_call(lambda: _accounts(request).update(
        username, display_name=body.display_name, role=body.role, disabled=body.disabled))
    if body.disabled:
        _signins(request).revoke_all(account["username"])
    changes = {k: v for k, v in body.model_dump().items() if v is not None and before.get(k) != v}
    if changes:
        audit(request, "account_updated", account=account["username"], **changes)
    return {"account": _admin_account_view(request, account)}


@router.post("/api/admin/accounts/{username}/reset")
def reset_account(username: str, request: Request):
    one_time = _account_call(lambda: _accounts(request).reset_password(username))
    name = normalize_username(username)
    _signins(request).revoke_all(name)
    audit(request, "account_reset", account=name)
    return {"account": _admin_account_view(request, _accounts(request).get(name)), "one_time_password": one_time}


@router.delete("/api/admin/accounts/{username}")
def delete_account(username: str, request: Request):
    name = normalize_username(username)
    account = _accounts(request).get(name)
    if account is None:
        raise HTTPException(status_code=404, detail="Konto nicht gefunden")
    if not account.get("disabled"):
        raise HTTPException(status_code=409, detail="Nur gesperrte Konten können gelöscht werden")
    if _audit(request).has_entries_for(name):
        raise HTTPException(status_code=409, detail="Das Änderungsprotokoll verweist noch auf dieses Konto "
                                                    "(Einträge werden nach 12 Monaten gelöscht)")
    _account_call(lambda: _accounts(request).delete(name))
    _signins(request).revoke_all(name)
    if getattr(request.app.state, "groups", None):
        request.app.state.groups.remove_member_everywhere(name)
    audit(request, "account_deleted", account=name, display_name=account.get("display_name"))
    return {"deleted": name}


@router.get("/api/admin/accounts/{username}/signins")
def account_signins(username: str, request: Request):
    name = normalize_username(username)
    if _accounts(request).get(name) is None:
        raise HTTPException(status_code=404, detail="Konto nicht gefunden")
    return {"signins": [_signin_view(s, request.state.signin["id"]) for s in _signins(request).list_for(name)]}


@router.delete("/api/admin/signins/{signin_id}")
def end_signin(signin_id: str, request: Request):
    if not _signins(request).revoke(signin_id):
        raise HTTPException(status_code=404, detail="Anmeldung nicht gefunden")
    audit(request, "signin_revoked", signin=signin_id)
    return {"ended": signin_id}


@router.get("/api/admin/audit")
def audit_entries(request: Request, actor: Optional[str] = None, event: Optional[str] = None,
                  since: float = 0.0, until: Optional[float] = None, group: Optional[str] = None, limit: int = 500):
    """Audit log, newest first; filter by person (actor or concerned account), event, group and time."""
    limit = max(1, min(limit, 5000))
    entries = _audit(request).entries(since=since, until=until, actor=normalize_username(actor) if actor else None,
                                      event=event, group=group or None, limit=limit + 1)
    return {"entries": entries[:limit], "more": len(entries) > limit}


def signin_purge_loop_step(app_state) -> None:
    """Called by the hourly housekeeping in main."""
    app_state.signins.purge_expired()
    removed = app_state.audit.purge()
    if removed:
        app_state.audit.record("audit_purged", actor="system", files=sorted(removed))

