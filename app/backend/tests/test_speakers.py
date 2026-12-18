import numpy as np
import pytest

from speakers import MAX_SAMPLES, ProfileNotFound, ProfileStore
from test_api import create_session, wait_transcribed
from conftest import a_group, gurl


def vec(*xs):
    return [float(x) for x in xs]


def test_profiles_only_created_explicitly_and_matched(tmp_path, monkeypatch):
    monkeypatch.setenv("SPEAKER_AUTO_THRESHOLD", "0.9")
    monkeypatch.setenv("SPEAKER_SUGGEST_THRESHOLD", "0.6")
    store = ProfileStore(tmp_path, a_group(tmp_path))
    assert store.match({"S0": vec(1, 0)}) == {"S0": None}

    p = store.add_sample(vec(1, 0, 0), "sess1", "SPEAKER_00", name="Frau Müller")
    assert p["sample_count"] == 1 and p["name"] == "Frau Müller"

    result = store.match({"A": vec(1, 0.1, 0), "B": vec(1, 1, 0), "C": vec(0, 0, 1)}, session_id="sess2")
    assert result["A"]["decision"] == "auto" and result["A"]["name"] == "Frau Müller"
    assert result["B"]["decision"] == "suggest"
    assert result["C"] is None


def test_own_session_samples_do_not_match_themselves(tmp_path):
    store = ProfileStore(tmp_path, a_group(tmp_path))
    store.add_sample(vec(1, 0), "sess1", "SPEAKER_00", name="X")
    assert store.match({"SPEAKER_00": vec(1, 0)}, session_id="sess1") == {"SPEAKER_00": None}


def test_sample_limit_relink_merge_delete(tmp_path):
    store = ProfileStore(tmp_path, a_group(tmp_path))
    p = store.add_sample(vec(1, 0), "s0", "A", name="Herr Schulz")
    for i in range(1, MAX_SAMPLES + 3):
        p = store.add_sample(vec(1, 0), f"s{i}", "A", profile_id=p["id"])
    assert p["sample_count"] == MAX_SAMPLES

    # adding to an existing profile with a typed name does not rename the profile
    assert store.add_sample(vec(1, 0), "z", "A", name="Tippfehler", profile_id=p["id"])["name"] == "Herr Schulz"

    q = store.add_sample(vec(0, 1), "x", "B", name="Frau Lange")
    # re-assign the same session speaker to another profile: it moves
    store.add_sample(vec(0, 1), "x", "B", profile_id=p["id"])
    assert store.linked_profiles("x") == {"B": p["id"]}
    assert all(pr["id"] != q["id"] for pr in store.list())  # emptied profile removed

    r = store.add_sample(vec(0, 1), "y", "C", name="Duplikat Schulz")
    merged = store.merge(p["id"], r["id"])
    assert merged["sample_count"] == MAX_SAMPLES
    assert [pr["name"] for pr in store.list()] == ["Herr Schulz"]
    store.delete(p["id"])
    assert store.list() == []
    with pytest.raises(ProfileNotFound):
        store.delete(p["id"])


def test_speaker_endpoints(client, audio_bytes):
    s1 = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, s1)
    speakers = client.get(f"/api/sessions/{s1}/speakers").json()["speakers"]
    assert set(speakers) == {"SPEAKER_00", "SPEAKER_01"}
    assert speakers["SPEAKER_00"]["match"] is None

    r = client.post(f"/api/sessions/{s1}/speakers/SPEAKER_00/profile", json={"name": "Vorsitzender"})
    assert r.status_code == 200
    pid = r.json()["id"]
    linked = client.get(f"/api/sessions/{s1}/speakers").json()["speakers"]["SPEAKER_00"]["linked_profile"]
    assert linked["id"] == pid

    # a second session with the same fake voices: SPEAKER_00 is recognized automatically
    s2 = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, s2)
    match = client.get(f"/api/sessions/{s2}/speakers").json()["speakers"]["SPEAKER_00"]["match"]
    assert match["name"] == "Vorsitzender" and match["decision"] == "auto"
    assert "embedding" not in str(client.get(gurl("/speaker-profiles")).json())

    assert client.patch(gurl(f"/speaker-profiles/{pid}"), json={"name": "Herr Becker"}).json()["name"] == "Herr Becker"
    client.delete(f"/api/sessions/{s1}/speakers/SPEAKER_00/profile")
    assert client.get(gurl("/speaker-profiles")).json()["profiles"] == []
