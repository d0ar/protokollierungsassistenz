"""
Test setup: no ML models, a temporary DATA_DIR and a fake transcriber.

Run inside any Python 3.10+ environment with the non-ML dependencies, e.g.
    cd app/backend && PA_SKIP_MODELS=1 python -m pytest
"""

import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["PA_SKIP_MODELS"] = "1"


@dataclass
class FakeResult:
    sentences: list
    speaker_embeddings: dict
    audio_duration_seconds: float


FAKE_SENTENCES = [
    {"id": "s00000", "speaker": "SPEAKER_00", "text": "Ich eröffne die Sitzung.", "start": 0.0, "end": 2.0},
    {"id": "s00001", "speaker": "SPEAKER_00", "text": "Wir kommen zu TOP 1.", "start": 2.0, "end": 4.0},
    {"id": "s00002", "speaker": "SPEAKER_01", "text": "Keine Einwände.", "start": 4.5, "end": 6.0},
]


def fake_transcribe(path, models, progress, diarize=True):
    progress(15, "Transkription läuft...")
    assert Path(path).exists()
    if not diarize:  # one speaker, no embeddings (requirement 30)
        return FakeResult(
            sentences=[{**s, "speaker": "SPEAKER_00"} for s in FAKE_SENTENCES],
            speaker_embeddings={},
            audio_duration_seconds=6.0,
        )
    return FakeResult(
        sentences=[dict(s) for s in FAKE_SENTENCES],
        speaker_embeddings={"SPEAKER_00": [1.0, 0.0], "SPEAKER_01": [0.0, 1.0]},
        audio_duration_seconds=6.0,
    )


def fake_extract(path):
    assert Path(path).exists()
    return {"tops": [{"number": "1", "title": "Eröffnung der Sitzung"}, {"number": "2", "title": "Haushalt"}],
            "committee": "Bauausschuss", "date": "03.11.2026"}


def fake_llm_complete(messages):
    """Change map for FAKE_SENTENCES: TOP 1 from s00000, TOP 2 from s00002."""
    return "s00000 | 1\ns00002 | 2\n", "stop"


@pytest.fixture(autouse=True)
def _close_databases():
    """Each test has its own DATA_DIR and so its own database file: close them afterwards."""
    yield
    import db

    db.reset_registry()


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return tmp_path


TEST_PASSWORD = "Prüfstand2027"


def add_account(username, role="user", display_name=""):
    """Account with the password TEST_PASSWORD (one-time password already replaced)."""
    import main

    accounts = main.app.state.accounts
    _, one_time = accounts.create(username, display_name or username.title(), role)
    accounts.change_password(username, one_time, TEST_PASSWORD)
    return username


def add_group(name, members=()):
    """Group with members (ADR-0010); returns its id."""
    import main

    groups = main.app.state.groups
    group = groups.create(name)
    groups.set_members(group["id"], list(members))
    return group["id"]


def a_group(root):
    """A group in the database under root (settings and speaker profiles belong to one)."""
    from groups import GroupStore

    store = GroupStore(root)
    existing = store.by_name("Testgruppe")
    return existing["id"] if existing else store.create("Testgruppe")["id"]


def clear_audit():
    """Empty the audit log (as if its entries had expired)."""
    import main

    with main.app.state.db.write() as conn:
        conn.exec_driver_sql("DELETE FROM audit_log")


def gurl(path, group="Bauamt"):
    """URL of a group's settings / protocol types / speaker profiles (ADR-0010)."""
    import main

    return f"/api/groups/{main.app.state.groups.by_name(group)['id']}{path}"


def new_client():
    """Another browser: same app, own cookies, not signed in (https, so Secure cookies are sent)."""
    from fastapi.testclient import TestClient

    import main

    return TestClient(main.app, base_url="https://testserver")


def sign_in(c, username, password=TEST_PASSWORD, remember=False):
    r = c.post("/api/auth/login", json={"username": username, "password": password, "remember": remember})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def client(data_dir):
    """Signed in as administrator "tester" (ADR-0010: every endpoint needs a sign-in)."""
    from fastapi.testclient import TestClient

    import main

    main.app.state.transcribe_fn = fake_transcribe
    main.app.state.extract_fn = fake_extract
    main.app.state.llm_complete_fn = fake_llm_complete
    main.app.state.context_tokens = 100_000
    with TestClient(main.app, base_url="https://testserver") as c:
        add_account("tester", role="admin", display_name="Test Person")
        add_group("Bauamt", ["tester"])  # the only group: new sessions go there
        sign_in(c, "tester")
        yield c


def wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError("condition not met in time")


@pytest.fixture
def audio_bytes():
    # Content does not matter for the fake transcriber; ffprobe just returns no duration.
    return b"ID3" + b"\x00" * 2048
