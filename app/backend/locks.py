"""
Session lock with expiry (ADR-0006, requirement 18).

One browser tab ("client") at a time may edit a session. The lock lives in memory:
the holder sends a heartbeat every few seconds; without one for LOCK_TTL_SECONDS the
lock is free again. Another client may request a takeover: the holder sees the
request with its next heartbeat, saves and hands over; if it does not answer within
TAKEOVER_WAIT_SECONDS (tab asleep, computer off) the lock is handed over by force.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

LOCK_TTL_SECONDS = 60
TAKEOVER_WAIT_SECONDS = 20


class SessionLocked(Exception):
    def __init__(self, holder: dict):
        super().__init__("Sitzung wird gerade an einem anderen Gerät bearbeitet")
        self.holder = holder


@dataclass
class Client:
    client_id: str
    browser_id: str
    device: str
    ip: str
    user: str = ""  # display name of the signed-in person (ADR-0010)
    username: str = ""

    def view(self) -> dict:
        return {"client_id": self.client_id, "browser_id": self.browser_id, "device": self.device, "ip": self.ip,
                "user": self.user, "username": self.username}


@dataclass
class Lock:
    holder: Client
    since: float
    last_seen: float
    takeover: Optional[Client] = None
    takeover_requested_at: Optional[float] = None
    # clients that lost the lock to someone else: client_id -> new holder
    displaced: dict[str, Client] = field(default_factory=dict)
    # False: nobody holds the lock, the entry only keeps the "displaced" notes
    active: bool = True


def describe_device(user_agent: str) -> str:
    """'Windows, Chrome' style description from a User-Agent header."""
    ua = user_agent or ""
    if "Windows" in ua:
        os_name = "Windows"
    elif "iPhone" in ua or "iPad" in ua:
        os_name = "iOS"
    elif "Mac OS X" in ua or "Macintosh" in ua:
        os_name = "macOS"
    elif "Android" in ua:
        os_name = "Android"
    elif "Linux" in ua:
        os_name = "Linux"
    else:
        os_name = "unbekanntes System"
    if re.search(r"Edg/", ua):
        browser = "Edge"
    elif re.search(r"(OPR|Opera)/", ua):
        browser = "Opera"
    elif re.search(r"Firefox/", ua):
        browser = "Firefox"
    elif re.search(r"Chrome/|Chromium/|CriOS/", ua):
        browser = "Chrome"
    elif re.search(r"Safari/", ua):
        browser = "Safari"
    else:
        browser = "unbekannter Browser"
    return f"{os_name}, {browser}"


def client_ip(forwarded_for: Optional[str], peer: Optional[str]) -> str:
    """First address of X-Forwarded-For (the original client behind proxies), else the peer."""
    if forwarded_for:
        first = forwarded_for.split(",")[0].strip()
        if first:
            return first
    return peer or "unbekannt"


class LockManager:
    def __init__(self, ttl: float = LOCK_TTL_SECONDS, takeover_wait: float = TAKEOVER_WAIT_SECONDS):
        self.ttl = ttl
        self.takeover_wait = takeover_wait
        self._locks: dict[str, Lock] = {}
        self._mutex = threading.Lock()

    def _current(self, session_id: str, now: float) -> Optional[Lock]:
        lock = self._locks.get(session_id)
        if lock and lock.active and now - lock.last_seen > self.ttl:
            # expired: keep only the "displaced" notes so former holders learn what happened
            if lock.displaced:
                self._locks[session_id] = Lock(lock.holder, 0, 0, displaced=lock.displaced, active=False)
            else:
                self._locks.pop(session_id, None)
            return None
        return lock if lock and lock.active else None

    def _view(self, lock: Lock) -> dict:
        return {**lock.holder.view(), "since": lock.since, "last_seen": lock.last_seen}

    def status(self, session_id: str, now: Optional[float] = None) -> Optional[dict]:
        now = now if now is not None else time.time()
        with self._mutex:
            lock = self._current(session_id, now)
            return self._view(lock) if lock else None

    def acquire(self, session_id: str, client: Client, takeover: bool = False, now: Optional[float] = None) -> dict:
        """
        Acquire or refresh (heartbeat). Result:
          granted              this client holds the lock now
          holder               current holder (incl. since)
          takeover_requested   (only for the holder) someone asks to take over: save and release
          pending_takeover     (only for a requester) waiting for the holder to hand over
          displaced_by         this client lost the lock to that client earlier
        """
        now = now if now is not None else time.time()
        with self._mutex:
            lock = self._current(session_id, now)
            previous = self._locks.get(session_id)
            displaced_by = previous.displaced.pop(client.client_id, None) if previous else None
            if lock is None:
                notes = previous.displaced if previous else {}
                lock = Lock(holder=client, since=now, last_seen=now, displaced=notes)
                self._locks[session_id] = lock
                return {"granted": True, "holder": self._view(lock),
                        "displaced_by": displaced_by.view() if displaced_by else None}
            if lock.holder.client_id == client.client_id:
                lock.last_seen = now
                lock.holder = client
                return {"granted": True, "holder": self._view(lock),
                        "takeover_requested": lock.takeover.view() if lock.takeover else None}
            if not takeover:
                return {"granted": False, "holder": self._view(lock),
                        "displaced_by": displaced_by.view() if displaced_by else None}
            if lock.takeover is None or lock.takeover.client_id != client.client_id:
                lock.takeover = client
                lock.takeover_requested_at = now
            if now - (lock.takeover_requested_at or now) >= self.takeover_wait:
                self._hand_over(session_id, lock, now)
                return {"granted": True, "holder": self._view(self._locks[session_id])}
            return {"granted": False, "holder": self._view(lock), "pending_takeover": True}

    def _hand_over(self, session_id: str, lock: Lock, now: float) -> None:
        new = lock.takeover
        assert new is not None
        displaced = dict(lock.displaced)
        displaced[lock.holder.client_id] = new
        self._locks[session_id] = Lock(holder=new, since=now, last_seen=now, displaced=displaced)

    def release(self, session_id: str, client_id: str, now: Optional[float] = None) -> None:
        """Give up the lock; a pending takeover request gets it directly."""
        now = now if now is not None else time.time()
        with self._mutex:
            lock = self._current(session_id, now)
            if lock is None or lock.holder.client_id != client_id:
                return
            if lock.takeover is not None:
                self._hand_over(session_id, lock, now)
            elif lock.displaced:
                self._locks[session_id] = Lock(lock.holder, 0, 0, displaced=lock.displaced, active=False)
            else:
                self._locks.pop(session_id, None)

    def check_write(self, session_id: str, client_id: Optional[str], now: Optional[float] = None) -> None:
        """Raise SessionLocked if another client holds the lock (no lock: writes are allowed)."""
        now = now if now is not None else time.time()
        with self._mutex:
            lock = self._current(session_id, now)
            if lock is not None and lock.holder.client_id != client_id:
                raise SessionLocked(self._view(lock))

    def forget(self, session_id: str) -> None:
        with self._mutex:
            self._locks.pop(session_id, None)
