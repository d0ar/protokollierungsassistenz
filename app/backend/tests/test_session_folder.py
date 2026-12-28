"""Requirement 46: session folders of the recording software (WMA minutes) and single WMA files."""

import shutil
import subprocess
from datetime import datetime

import pytest
from conftest import wait_for

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")

PREFIX = "638700000000000000_01_12345678"


def wma(path, seconds=60, freq=440):
    """A WMA file as the recording software writes it (wmav2, mono)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={freq}:d={seconds}",
                    "-ac", "1", "-c:a", "wmav2", "-b:a", "48k", str(path)], check=True)
    return path


def minute_name(hhmm, day="2026_12_14"):
    return f"{PREFIX}_{day}_{hhmm}_d.wma"


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True)
    return float(out.stdout)


def test_minute_names_and_blocks():
    from session_folder import Minute, blocks, minute_start

    assert minute_start(f"Sitzung/2026_12_14/18/C001/{minute_name('1800')}") == datetime(2026, 12, 14, 18, 0)
    assert minute_start(f"Sitzung\\2026_12_14\\18\\C001\\{minute_name('1859')}") == datetime(2026, 12, 14, 18, 59)
    assert minute_start(f"{PREFIX}_2026_12_14_1800.lev") is None  # level file
    assert minute_start(f"{PREFIX}_2026_13_14_1800_d.wma") is None  # no month 13
    minutes = [Minute(datetime(2026, 12, 14, 17, 26)), Minute(datetime(2026, 12, 14, 18, 0)),
               Minute(datetime(2026, 12, 14, 18, 1)), Minute(datetime(2026, 12, 14, 18, 2))]
    assert blocks(minutes) == [{"start": "2026-12-14T17:26", "minutes": 1}, {"start": "2026-12-14T18:00", "minutes": 3}]


def test_minutes_are_joined_mixed_and_an_unreadable_one_becomes_silence(tmp_path):
    from session_folder import assemble, group_minutes, minute_start

    files = [
        wma(tmp_path / "C001" / minute_name("1800")),
        wma(tmp_path / "C002" / minute_name("1800"), freq=660),  # second channel of the same minute
        tmp_path / "C001" / minute_name("1801"),
        wma(tmp_path / "C001" / minute_name("1803")),  # after a gap: closed without silence
    ]
    files[2].write_bytes(b"\x00" * 4096)  # unreadable
    minutes = group_minutes([(minute_start(f.name), f) for f in files])
    target = tmp_path / "audio.mp3"
    report = assemble(minutes, target, "Ausschuss 20261214")
    assert report == {
        "folder": "Ausschuss 20261214",
        "minutes": 3,
        "blocks": [{"start": "2026-12-14T18:00", "minutes": 2}, {"start": "2026-12-14T18:03", "minutes": 1}],
        "channels": 2,
        "silent_minutes": ["2026-12-14T18:01"],
    }
    assert duration(target) == pytest.approx(180, abs=0.5)


def test_folder_without_readable_minutes_is_refused(tmp_path):
    from session_folder import FolderError, assemble, group_minutes, minute_start

    broken = tmp_path / minute_name("1800")
    broken.write_bytes(b"x" * 100)
    with pytest.raises(FolderError, match="lesbar"):
        assemble(group_minutes([(minute_start(broken.name), broken)]), tmp_path / "a.mp3", "Ordner")
    with pytest.raises(FolderError, match="keine Minuten"):
        assemble([], tmp_path / "a.mp3", "Ordner")


def _upload(client, files, folder="Ausschuss 20261214", **form):
    return client.post("/api/sessions/folder", data={"folder_name": folder, **form},
                       files=[("minutes", (name, path.read_bytes(), "audio/x-ms-wma")) for name, path in files])


def test_upload_a_session_folder(client, data_dir):
    import main

    src = data_dir.parent / "ordner"
    files = [(f"Ausschuss 20261214/2026_12_14/18/C001/{minute_name(m)}", wma(src / minute_name(m), seconds=60))
             for m in ("1800", "1801")]
    r = _upload(client, files)
    assert r.status_code == 200, r.text
    session = r.json()
    assert session["title"] == "Ausschuss 20261214"
    assert session["audio_filename"] == "Ausschuss 20261214.mp3"
    assert session["duration_seconds"] == pytest.approx(120, abs=0.5)
    assert session["folder_import"]["minutes"] == 2
    assert session["folder_import"]["silent_minutes"] == []
    stored = main.app.state.sessions.get(session["id"])
    assert stored["audio_file"] == "audio.mp3"
    # only the MP3 is kept: no WMA minutes in the session or the temporary folder
    assert not list(data_dir.glob("sessions/*/*.wma"))
    assert not list((data_dir / "tmp").glob("ordner-*"))
    wait_for(lambda: client.get(f"/api/sessions/{session['id']}").json()["transcription"]["status"] == "completed")
    entry = next(e for e in client.get("/api/admin/audit?event=session_created").json()["entries"]
                 if e.get("session") == session["id"])
    assert (entry["folder"], entry["minutes"], entry["blocks"], entry["silent_minutes"]) == ("Ausschuss 20261214", 2, 1, 0)


def test_folder_upload_refuses_other_files(client, data_dir):
    lev = data_dir.parent / "x.lev"
    lev.write_bytes(b"\x00" * 10)
    r = _upload(client, [(f"{PREFIX}_2026_12_14_1800.lev", lev)])
    assert r.status_code == 400
    assert "Keine Minuten-Datei" in r.json()["detail"]
    broken = data_dir.parent / minute_name("1800")
    broken.write_bytes(b"x" * 100)
    r = _upload(client, [(minute_name("1800"), broken)])
    assert r.status_code == 400
    assert "lesbar" in r.json()["detail"]
    assert client.get("/api/sessions").json()["sessions"] == []


def test_single_wma_file_is_stored_as_mp3(client, data_dir):
    import main

    path = wma(data_dir.parent / "diktat.wma", seconds=5)
    r = client.post("/api/sessions", files={"audio": ("diktat.wma", path.read_bytes(), "audio/x-ms-wma")})
    assert r.status_code == 200, r.text
    stored = main.app.state.sessions.get(r.json()["id"])
    assert stored["audio_file"] == "audio.mp3"
    assert stored["duration_seconds"] == pytest.approx(5, abs=0.5)
    assert not list(data_dir.glob("sessions/*/audio.wma"))
