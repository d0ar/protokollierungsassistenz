"""
Konten, Passwörter und Anmeldungen (ADR-0010).

- Accounts live in the table accounts (ADR-0013). The user name is the Windows logon name,
  so that the password check can later move to the Active Directory (LDAP) without
  touching accounts, memberships or the audit log: only `PasswordChecker` changes.
- Passwords: IT rule (8+ characters, upper and lower case, digit), a block list of common
  passwords, not the previous one, expiry after 365 days; stored as Argon2id hashes.
- First and replacement passwords are one-time passwords created for the administrator
  (valid 7 days, must be replaced at the first sign-in).
- From the 5th failed attempt per account a growing wait (1 min, doubling, max. 15 min);
  never a lock-out. Unknown user names behave exactly like known ones.
- A sign-in ("Anmeldung") is kept on the server; the browser only holds a random cookie.
  Without "angemeldet bleiben" it ends 12 h after the last request (the cookie itself is a
  browser-session cookie); with it after AUTH_REMEMBER_DAYS (max. 30).

Command line (first administrator / emergency access):
    python -m auth admin <name> [--name "Anzeigename"]
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import string
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from sqlalchemy import delete, insert, select, update

from db import accounts as accounts_table, database, signins as signins_table

ROLE_ADMIN = "admin"
ROLE_USER = "user"
ROLES = (ROLE_ADMIN, ROLE_USER)

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 256
PASSWORD_MAX_AGE_DAYS = float(os.environ.get("PASSWORD_MAX_AGE_DAYS", "365"))
ONE_TIME_VALID_DAYS = 7
FREE_ATTEMPTS = 4  # the 5th failed attempt starts the wait
WAIT_BASE_SECONDS = 60
WAIT_MAX_SECONDS = 900
SIGNIN_IDLE_SECONDS = 12 * 3600
REMEMBER_MAX_DAYS = 30
COOKIE_NAME = "pa_signin"
TOUCH_SAVE_SECONDS = 60

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")

# Common passwords and patterns; compared case-insensitively, also with trailing digits
# and punctuation removed ("Sommer2026!" -> "sommer").
COMMON_PASSWORDS = frozenset("""
passwort password passw0rt passwort1 kennwort geheim secret letmein welcome willkommen hallo hello
admin administrator root test test123 testtest user benutzer gast guest start startstart changeme
qwertz qwerty asdfgh yxcvbn abc abcd abcdef abcdefg abc123 123456 1234567 12345678 123456789 1234567890
111111 000000 654321 iloveyou ichliebedich schatz sonne sonnenschein blume hase maus fussball football
sommer winter herbst fruehling frühling januar februar maerz märz april mai juni juli august september
oktober november dezember montag dienstag mittwoch donnerstag freitag samstag sonntag
landkreis kreis kreistag kreisverwaltung verwaltung rathaus gemeinde stadt amt buergermeister bürgermeister
landrat landraetin landrätin ausschuss sitzung protokoll protokolle protokollierung niederschrift gremium
brandenburg berlin deutschland germany
""".split())


def _local_words() -> frozenset[str]:
    """Words of the operator's region (district, towns, rivers) from PASSWORD_EXTRA_WORDS,
    separated by spaces or commas; kept out of the code so the code names no operator."""
    return frozenset(w for w in re.split(r"[\s,;]+", os.environ.get("PASSWORD_EXTRA_WORDS", "").lower()) if w)

_hasher = PasswordHasher()  # argon2id with the library's current defaults
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


class AuthError(Exception):
    """Base class; `message` is shown to the user (German)."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class InvalidCredentials(AuthError):
    def __init__(self):
        super().__init__("Benutzername oder Passwort ist falsch.")


class Throttled(AuthError):
    def __init__(self, retry_after: float):
        minutes = max(1, int(-(-retry_after // 60)))
        super().__init__(
            f"Zu viele Fehlversuche. Bitte in {minutes} Minute{'n' if minutes != 1 else ''} erneut versuchen."
        )
        self.retry_after = retry_after


class OneTimeExpired(AuthError):
    def __init__(self):
        super().__init__("Das Einmalpasswort ist abgelaufen. Bitte beim Administrator ein neues anfordern.")


class PasswordRejected(AuthError):
    pass


class AccountError(AuthError):
    pass


class AccountNotFound(AuthError):
    def __init__(self):
        super().__init__("Konto nicht gefunden")


# ----- Passwords -----


def normalize_username(name: str) -> str:
    """Windows logon names are case-insensitive; a DOMAIN\\ prefix or @domain suffix is dropped."""
    name = (name or "").strip()
    name = name.split("\\")[-1].split("@")[0]
    return name.lower()


def validate_username(name: str) -> str:
    name = normalize_username(name)
    if not USERNAME_RE.match(name):
        raise AccountError("Benutzername: nur Kleinbuchstaben, Ziffern, Punkt, Binde- und Unterstrich (wie die Windows-Anmeldung)")
    return name


def _base_word(password: str) -> str:
    return re.sub(r"[\W\d_]+$", "", password.lower()).strip()


def password_problems(password: str) -> list[str]:
    """Rules of the IT department plus the block list. Empty list = acceptable."""
    problems = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(f"mindestens {PASSWORD_MIN_LENGTH} Zeichen")
    if len(password) > PASSWORD_MAX_LENGTH:
        problems.append(f"höchstens {PASSWORD_MAX_LENGTH} Zeichen")
    if not re.search(r"[A-ZÄÖÜ]", password):
        problems.append("ein Großbuchstabe")
    if not re.search(r"[a-zäöüß]", password):
        problems.append("ein Kleinbuchstabe")
    if not re.search(r"\d", password):
        problems.append("eine Ziffer")
    lowered = password.lower()
    blocked = COMMON_PASSWORDS | _local_words()
    if lowered in blocked or _base_word(password) in blocked or re.fullmatch(r"(.)\1+", lowered):
        problems.append("kein häufig verwendetes Passwort (z. B. „Sommer2026“, „Passwort1“)")
    return problems


def check_password(password: str) -> None:
    problems = password_problems(password)
    if problems:
        raise PasswordRejected("Das Passwort braucht: " + ", ".join(problems) + ".")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_hash(stored: Optional[str], password: str) -> bool:
    try:
        return _hasher.verify(stored or _DUMMY_HASH, password) and stored is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_one_time_password(length: int = 12) -> str:
    """Random, without look-alikes (0/O, 1/l/I), always with upper, lower case and a digit."""
    upper = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    lower = "abcdefghijkmnopqrstuvwxyz"
    digits = "23456789"
    alphabet = upper + lower + digits
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c in upper for c in pw) and any(c in lower for c in pw) and any(c in digits for c in pw):
            return pw


class PasswordChecker:
    """Where the password is checked. Today: the hash in the accounts table. Later: LDAP bind against the AD."""

    def verify(self, account: Optional[dict[str, Any]], password: str) -> bool:
        return verify_hash(account.get("password_hash") if account else None, password)


# ----- Accounts -----


def _wait_seconds(failures: int) -> float:
    if failures <= FREE_ATTEMPTS:
        return 0.0
    return float(min(WAIT_BASE_SECONDS * 2 ** (failures - FREE_ATTEMPTS - 1), WAIT_MAX_SECONDS))


def password_change_required(account: dict[str, Any], now: Optional[float] = None) -> Optional[str]:
    """'one_time' (first sign-in / reset), 'expired' (older than 365 days) or None."""
    now = now if now is not None else time.time()
    if account.get("must_change"):
        return "one_time"
    changed = account.get("password_changed_at") or 0
    if PASSWORD_MAX_AGE_DAYS > 0 and now - changed > PASSWORD_MAX_AGE_DAYS * 86400:
        return "expired"
    return None


def public_account(account: dict[str, Any], now: Optional[float] = None) -> dict[str, Any]:
    now = now if now is not None else time.time()
    return {
        "username": account["username"],
        "display_name": account.get("display_name") or account["username"],
        "role": account.get("role", ROLE_USER),
        "disabled": bool(account.get("disabled")),
        "created_at": account.get("created_at"),
        "password_changed_at": account.get("password_changed_at"),
        "password_change": password_change_required(account, now),
        "one_time_expires_at": account.get("one_time_expires_at") if account.get("must_change") else None,
        "wait_until": account.get("wait_until") if (account.get("wait_until") or 0) > now else None,
        "last_sign_in_at": account.get("last_sign_in_at"),
    }


ACCOUNT_FIELDS = tuple(c.name for c in accounts_table.columns)


class AccountStore:
    """The table accounts (the command line python -m auth writes it, too)."""

    def __init__(self, root: Path, checker: Optional[PasswordChecker] = None):
        self.db = database(root)
        self.checker = checker or PasswordChecker()
        self._mutex = threading.RLock()
        # failed attempts for user names without an account: same behaviour as for real ones
        self._unknown: dict[str, dict[str, float]] = {}

    # -- table --

    @staticmethod
    def _row(row) -> dict[str, Any]:
        account = dict(row._mapping)
        account["disabled"] = bool(account["disabled"])
        account["must_change"] = bool(account["must_change"])
        return account

    def _load_one(self, username: str) -> Optional[dict[str, Any]]:
        with self.db.read() as conn:
            row = conn.execute(select(accounts_table).where(accounts_table.c.username == username)).first()
            return self._row(row) if row else None

    @staticmethod
    def insert(conn, account: dict[str, Any]) -> None:
        """Store a complete account (also used when taking over accounts.json)."""
        conn.execute(insert(accounts_table).values(**{k: account.get(k) for k in ACCOUNT_FIELDS}))

    # -- reading --

    def list(self) -> list[dict[str, Any]]:
        with self.db.read() as conn:
            rows = conn.execute(select(accounts_table).order_by(accounts_table.c.username)).all()
        return [self._row(r) for r in rows]

    def get(self, username: str) -> Optional[dict[str, Any]]:
        return self._load_one(normalize_username(username))

    def is_empty(self) -> bool:
        with self.db.read() as conn:
            return conn.execute(select(accounts_table.c.username).limit(1)).first() is None

    def active_admins(self) -> list[str]:
        with self.db.read() as conn:
            return [r[0] for r in conn.execute(
                select(accounts_table.c.username)
                .where(accounts_table.c.role == ROLE_ADMIN, accounts_table.c.disabled == False)  # noqa: E712
                .order_by(accounts_table.c.username))]

    # -- administration --

    def create(self, username: str, display_name: str = "", role: str = ROLE_USER,
               now: Optional[float] = None) -> tuple[dict[str, Any], str]:
        """New account with a one-time password (returned once, never stored in clear)."""
        now = now if now is not None else time.time()
        username = validate_username(username)
        if role not in ROLES:
            raise AccountError("Unbekannte Rolle")
        with self._mutex, self.db.write() as conn:
            if self._load_one(username) is not None:
                raise AccountError("Ein Konto mit diesem Benutzernamen gibt es bereits")
            one_time = generate_one_time_password()
            account = {
                "username": username,
                "display_name": (display_name or "").strip()[:120] or username,
                "role": role,
                "disabled": False,
                "created_at": now,
                "password_hash": hash_password(one_time),
                "password_changed_at": now,
                "must_change": True,
                "one_time_expires_at": now + ONE_TIME_VALID_DAYS * 86400,
                "signins_valid_after": now,
                "failures": 0,
                "wait_until": 0,
                "last_sign_in_at": None,
            }
            self.insert(conn, account)
            return dict(account), one_time

    def reset_password(self, username: str, now: Optional[float] = None) -> str:
        """New one-time password; ends all sign-ins of the account."""
        now = now if now is not None else time.time()
        one_time = generate_one_time_password()
        self._modify(username, lambda a: a.update(
            password_hash=hash_password(one_time), password_changed_at=now, must_change=True,
            one_time_expires_at=now + ONE_TIME_VALID_DAYS * 86400, signins_valid_after=now,
            failures=0, wait_until=0,
        ))
        return one_time

    def update(self, username: str, display_name: Optional[str] = None, role: Optional[str] = None,
               disabled: Optional[bool] = None, now: Optional[float] = None) -> dict[str, Any]:
        now = now if now is not None else time.time()
        if role is not None and role not in ROLES:
            raise AccountError("Unbekannte Rolle")

        def change(a: dict[str, Any]) -> None:
            losing_admin = a.get("role") == ROLE_ADMIN and not a.get("disabled") and (
                (role is not None and role != ROLE_ADMIN) or disabled is True)
            if losing_admin and self.active_admins() == [a["username"]]:
                raise AccountError("Das letzte aktive Administratorkonto kann nicht gesperrt oder herabgestuft werden")
            if display_name is not None:
                a["display_name"] = display_name.strip()[:120] or a["username"]
            if role is not None:
                a["role"] = role
            if disabled is not None:
                if disabled and not a.get("disabled"):
                    a["signins_valid_after"] = now  # a locked account is signed out everywhere at once
                a["disabled"] = disabled

        return self._modify(username, change)

    def delete(self, username: str) -> None:
        username = normalize_username(username)
        with self._mutex, self.db.write() as conn:
            if self._load_one(username) is None:
                raise AccountNotFound()
            if self.active_admins() == [username]:
                raise AccountError("Das letzte aktive Administratorkonto kann nicht gelöscht werden")
            # sign-ins and group memberships go with it (foreign keys)
            conn.execute(delete(accounts_table).where(accounts_table.c.username == username))

    def _modify(self, username: str, fn) -> dict[str, Any]:
        username = normalize_username(username)
        with self._mutex, self.db.write() as conn:
            account = self._load_one(username)
            if account is None:
                raise AccountNotFound()
            fn(account)
            conn.execute(update(accounts_table).where(accounts_table.c.username == username)
                         .values(**{k: account.get(k) for k in ACCOUNT_FIELDS if k != "username"}))
            return dict(account)

    # -- signing in --

    def authenticate(self, username: str, password: str, now: Optional[float] = None) -> dict[str, Any]:
        """The account for a correct password; raises Throttled / InvalidCredentials / OneTimeExpired."""
        now = now if now is not None else time.time()
        username = normalize_username(username)
        with self._mutex:
            account = self._load_one(username)
            counter = account if account is not None else self._unknown.setdefault(username, {"failures": 0, "wait_until": 0})
            if (counter.get("wait_until") or 0) > now:
                raise Throttled(counter["wait_until"] - now)
            ok = self.checker.verify(account, password) and account is not None and not account.get("disabled")
            if not ok:
                failures = int(counter.get("failures") or 0) + 1
                wait = _wait_seconds(failures)
                if account is not None:
                    self._modify(username, lambda a: a.update(failures=failures, wait_until=now + wait if wait else 0))
                else:
                    counter.update(failures=failures, wait_until=now + wait if wait else 0)
                    if len(self._unknown) > 10_000:  # bounded memory
                        self._unknown.clear()
                if wait:
                    raise Throttled(wait)
                raise InvalidCredentials()
            if account.get("must_change") and (account.get("one_time_expires_at") or 0) < now:
                raise OneTimeExpired()
            updated = self._modify(username, lambda a: a.update(failures=0, wait_until=0, last_sign_in_at=now))
            return updated

    def change_password(self, username: str, current: str, new: str, now: Optional[float] = None) -> dict[str, Any]:
        """Own password change. Ends all other sign-ins (signins_valid_after)."""
        now = now if now is not None else time.time()
        username = normalize_username(username)
        with self._mutex:
            account = self._load_one(username)
            if account is None:
                raise AccountNotFound()
            if (account.get("wait_until") or 0) > now:
                raise Throttled(account["wait_until"] - now)
            if not self.checker.verify(account, current):
                failures = int(account.get("failures") or 0) + 1
                wait = _wait_seconds(failures)
                self._modify(username, lambda a: a.update(failures=failures, wait_until=now + wait if wait else 0))
                raise PasswordRejected("Das bisherige Passwort ist falsch.")
            check_password(new)
            if self.checker.verify(account, new):
                raise PasswordRejected("Das neue Passwort muss sich vom bisherigen unterscheiden.")
            return self._modify(username, lambda a: a.update(
                password_hash=hash_password(new), password_changed_at=now, must_change=False,
                one_time_expires_at=None, signins_valid_after=now, failures=0, wait_until=0,
            ))


# ----- Sign-ins -----


def _token_key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def remember_days() -> float:
    try:
        days = float(os.environ.get("AUTH_REMEMBER_DAYS", str(REMEMBER_MAX_DAYS)))
    except ValueError:
        days = REMEMBER_MAX_DAYS
    return max(0.0, min(days, REMEMBER_MAX_DAYS))


SIGNIN_FIELDS = tuple(c.name for c in signins_table.columns if c.name != "token_key")


class SignInStore:
    """Server-side sign-ins (table signins). Only the SHA-256 of the cookie value is stored."""

    def __init__(self, root: Path):
        self.db = database(root)

    @staticmethod
    def _row(row) -> dict[str, Any]:
        signin = {k: getattr(row, k) for k in SIGNIN_FIELDS}
        signin["remember"] = bool(signin["remember"])
        return signin

    @staticmethod
    def insert(conn, token_key: str, signin: dict[str, Any]) -> None:
        """Store a sign-in (also used when taking over signins.json)."""
        conn.execute(insert(signins_table).values(token_key=token_key, **{k: signin.get(k) for k in SIGNIN_FIELDS}))

    @staticmethod
    def expired(signin: dict[str, Any], now: float) -> bool:
        if signin.get("expires_at"):
            return now > signin["expires_at"]
        return now - signin.get("last_seen", 0) > SIGNIN_IDLE_SECONDS

    def create(self, username: str, remember: bool, device: str, ip: str,
               now: Optional[float] = None) -> tuple[str, dict[str, Any]]:
        now = now if now is not None else time.time()
        token = secrets.token_urlsafe(32)
        days = remember_days() if remember else 0
        signin = {
            "id": secrets.token_hex(8),
            "username": username,
            "created_at": now,
            "last_seen": now,
            "remember": bool(days),
            "expires_at": now + days * 86400 if days else None,
            "device": device,
            "ip": ip,
        }
        with self.db.write() as conn:
            self.insert(conn, _token_key(token), signin)
        return token, dict(signin)

    def resolve(self, token: Optional[str], now: Optional[float] = None, touch: bool = True) -> Optional[dict[str, Any]]:
        """
        The sign-in for a cookie value, or None if unknown / expired. Records the request
        (last_seen is written at most every TOUCH_SAVE_SECONDS).
        """
        if not token:
            return None
        now = now if now is not None else time.time()
        key = _token_key(token)
        with self.db.read() as conn:
            row = conn.execute(select(signins_table).where(signins_table.c.token_key == key)).first()
        if row is None:
            return None
        signin = self._row(row)
        if self.expired(signin, now):
            with self.db.write() as conn:
                conn.execute(delete(signins_table).where(signins_table.c.token_key == key))
            return None
        if touch:
            if now - signin["last_seen"] > TOUCH_SAVE_SECONDS:
                with self.db.write() as conn:
                    conn.execute(update(signins_table).where(signins_table.c.token_key == key).values(last_seen=now))
            signin["last_seen"] = now
        return signin

    def list_for(self, username: str, now: Optional[float] = None) -> list[dict[str, Any]]:
        now = now if now is not None else time.time()
        with self.db.read() as conn:
            rows = conn.execute(select(signins_table).where(signins_table.c.username == username)).all()
        return sorted((s for s in map(self._row, rows) if not self.expired(s, now)), key=lambda s: -s["last_seen"])

    def all(self) -> dict[str, dict[str, Any]]:
        """token key -> sign-in (migration check)."""
        with self.db.read() as conn:
            return {row.token_key: self._row(row) for row in conn.execute(select(signins_table))}

    def revoke(self, signin_id: str, username: Optional[str] = None) -> bool:
        """End one sign-in (only the owner's if username is given)."""
        query = delete(signins_table).where(signins_table.c.id == signin_id)
        if username is not None:
            query = query.where(signins_table.c.username == username)
        with self.db.write() as conn:
            return conn.execute(query).rowcount > 0

    def revoke_all(self, username: str, keep_id: Optional[str] = None) -> int:
        query = delete(signins_table).where(signins_table.c.username == username)
        if keep_id is not None:
            query = query.where(signins_table.c.id != keep_id)
        with self.db.write() as conn:
            return conn.execute(query).rowcount

    def purge_expired(self, now: Optional[float] = None) -> int:
        now = now if now is not None else time.time()
        with self.db.write() as conn:
            rows = conn.execute(select(signins_table)).all()
            keys = [row.token_key for row in rows if self.expired(self._row(row), now)]
            if keys:
                conn.execute(delete(signins_table).where(signins_table.c.token_key.in_(keys)))
            return len(keys)

    def flush(self) -> None:
        """Nothing to do: every change is written at once (kept for the shutdown path)."""


def signin_valid_for(signin: dict[str, Any], account: Optional[dict[str, Any]]) -> bool:
    """A sign-in ends with a locked account, a password change or reset (signins_valid_after)."""
    if account is None or account.get("disabled"):
        return False
    return signin["created_at"] >= (account.get("signins_valid_after") or 0)


# ----- Command line -----


def _cli(argv: list[str]) -> int:
    import argparse

    from audit import AuditLog
    from storage import data_dir

    parser = argparse.ArgumentParser(prog="python -m auth", description="Konten der Protokollierungsassistenz")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("admin", help="Administratorkonto anlegen oder Passwort zurücksetzen (Notfallzugang)")
    admin.add_argument("username", help="Windows-Anmeldename, z. B. mmustermann")
    admin.add_argument("--name", default="", help="Anzeigename, z. B. \"Max Mustermann\"")
    args = parser.parse_args(argv)

    root = data_dir()
    accounts = AccountStore(root)
    audit = AuditLog(root)
    try:
        username = validate_username(args.username)
    except AuthError as e:
        print(e.message, file=sys.stderr)
        return 2
    existing = accounts.get(username)
    if existing is None:
        _, one_time = accounts.create(username, args.name, ROLE_ADMIN)
        audit.record("account_created", actor="kommandozeile", account=username, role=ROLE_ADMIN)
        print(f"Administratorkonto „{username}“ angelegt.")
    else:
        accounts.update(username, display_name=args.name or None, role=ROLE_ADMIN, disabled=False)
        one_time = accounts.reset_password(username)
        audit.record("account_reset", actor="kommandozeile", account=username, role=ROLE_ADMIN)
        print(f"Konto „{username}“ ist Administrator, das Passwort wurde zurückgesetzt; alle Anmeldungen sind beendet.")
    print(f"Einmalpasswort: {one_time}")
    print(f"Gültig {ONE_TIME_VALID_DAYS} Tage. Bei der ersten Anmeldung muss ein eigenes Passwort gesetzt werden.")
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
