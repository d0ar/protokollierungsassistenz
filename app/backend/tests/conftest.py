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


def fake_transcribe(path, models, progress):
    progress(15, "Transkription läuft...")
    assert Path(path).exists()
    return FakeResult(
        sentences=[dict(s) for s in FAKE_SENTENCES],
        speaker_embeddings={"SPEAKER_00": [1.0, 0.0], "SPEAKER_01": [0.0, 1.0]},
        audio_duration_seconds=6.0,
    )


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def client(data_dir):
    from fastapi.testclient import TestClient

    import main

    main.app.state.transcribe_fn = fake_transcribe
    with TestClient(main.app) as c:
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
