import pytest

from locks import Client, LockManager, SessionLocked, client_ip, describe_device

A = Client("tab-a", "browser-1", "Windows, Chrome", "10.0.0.1")
A2 = Client("tab-a2", "browser-1", "Windows, Chrome", "10.0.0.1")  # second tab, same browser
B = Client("tab-b", "browser-2", "macOS, Safari", "10.0.0.2")


def test_first_client_gets_the_lock_others_are_read_only():
    lm = LockManager()
    assert lm.acquire("s", A, now=0)["granted"] is True
    r = lm.acquire("s", B, now=1)
    assert r["granted"] is False and r["holder"]["device"] == "Windows, Chrome"
    lm.check_write("s", "tab-a", now=2)
    with pytest.raises(SessionLocked):
        lm.check_write("s", "tab-b", now=2)
    lm.check_write("other-session", "tab-b", now=2)  # no lock: writes allowed


def test_lock_expires_without_heartbeat():
    lm = LockManager(ttl=60)
    lm.acquire("s", A, now=0)
    lm.acquire("s", A, now=50)  # heartbeat
    assert lm.acquire("s", B, now=100)["granted"] is False
    assert lm.acquire("s", B, now=111)["granted"] is True  # 61 s after the last heartbeat


def test_takeover_with_handover_by_the_holder():
    lm = LockManager(takeover_wait=20)
    lm.acquire("s", A, now=0)
    r = lm.acquire("s", B, takeover=True, now=5)
    assert r["granted"] is False and r["pending_takeover"] is True
    hb = lm.acquire("s", A, now=8)  # holder heartbeat sees the request
    assert hb["takeover_requested"]["device"] == "macOS, Safari"
    lm.release("s", "tab-a", now=9)  # saves, then hands over
    assert lm.acquire("s", B, takeover=True, now=10)["granted"] is True
    r = lm.acquire("s", A, now=12)
    assert r["granted"] is False and r["displaced_by"]["client_id"] == "tab-b"


def test_forced_takeover_if_the_holder_does_not_answer():
    lm = LockManager(takeover_wait=20)
    lm.acquire("s", A, now=0)
    lm.acquire("s", A, now=1)
    assert lm.acquire("s", B, takeover=True, now=5)["granted"] is False
    assert lm.acquire("s", B, takeover=True, now=26)["granted"] is True
    with pytest.raises(SessionLocked):
        lm.check_write("s", "tab-a", now=27)


def test_second_tab_of_the_same_browser_is_recognizable():
    lm = LockManager()
    lm.acquire("s", A, now=0)
    r = lm.acquire("s", A2, now=1)
    assert r["granted"] is False and r["holder"]["browser_id"] == "browser-1"


def test_device_and_ip():
    chrome_win = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    edge = chrome_win + " Edg/158.0.0.0"
    safari = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
    assert describe_device(chrome_win) == "Windows, Chrome"
    assert describe_device(edge) == "Windows, Edge"
    assert describe_device(safari) == "macOS, Safari"
    assert client_ip("80.147.8.196, 10.10.1.39", "172.23.0.3") == "80.147.8.196"
    assert client_ip(None, "172.23.0.3") == "172.23.0.3"
