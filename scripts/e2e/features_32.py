"""
Browser test for requirement 32: live recording with the computer's sound (ADR-0011).

Chromium gets a fake microphone (mic.wav: 12 s of one voice, then silence, 60 s in a loop).
The voices take turns as in a conference (Whisper writes only the louder of two voices
talking at once): microphone first, then the computer's sound. The browser's sharing dialog cannot
be driven in the test container (tab and screen capture deliver no sound there, also not
with PulseAudio/Xvfb; --use-fake-device-for-media-stream replaces it by a silent fake), so
getDisplayMedia is stood in for: it returns a video track plus the sound of a.mp3 (another
voice), like a shared conference tab. Midway the sharing ends (as with the browser's
"Freigabe beenden"; the recording goes on with the microphone), then c.mp3 is chosen again.
The transcript must contain words of all three clips; reference transcripts come from
uploading the clips themselves. Signs in as e2eadmin (requirement 31), works in the group
"Smoke-Test" and deletes everything it created. The real dialog (tab/screen with "Audio
teilen") needs a check by hand in Chrome or Edge.

    ADMIN_OTP=... python3 features_32.py /data        # folder with mic.wav, a.mp3, c.mp3
Runs in mcr.microsoft.com/playwright/python with --network host against the https proxy.
"""
import os
import re
import sys
import time

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "https://localhost:3443")
OUT = os.environ.get("OUT_DIR", "/out")
ADMIN_OTP = os.environ["ADMIN_OTP"]
ADMIN_PW = "Kiefer-Grün7"
DATA = sys.argv[1]
TITLE = "E2E Konferenz"
CLIPS = "/__e2e32/"  # served by the test itself, same origin as the app (captureStream needs that)
GROUP = os.environ.get("GROUP", "Smoke-Test")  # a test group with short retention


def step(msg):
    print("STEP", msg, flush=True)


def words(text):
    return {w for w in re.findall(r"[a-zäöüß]{5,}", text.lower())}


def transcript_text(api, sid):
    t = api.get(f"{BASE}/api/sessions/{sid}/transcript").json()
    sentences = t.get("sentences") or t.get("segments") or []
    return " ".join(s.get("text", "") for s in sentences)


def wait_transcribed(api, sid, timeout=900):
    end = time.time() + timeout
    while time.time() < end:
        status = ((api.get(f"{BASE}/api/sessions/{sid}").json().get("transcription")) or {}).get("status")
        if status == "completed":
            return
        assert status not in ("failed", "cancelled"), status
        time.sleep(3)
    raise TimeoutError(sid)


# stand-in for the browser's sharing: a video track plus the sound of the clip in window.__clip;
# window.__endSharing() does what the browser does on "Freigabe beenden"
FAKE_SHARING = """(() => {
    const md = navigator.mediaDevices;
    if (!md || !md.getDisplayMedia) return;
    md.getDisplayMedia = async (options) => {
        window.__displayOptions = options;
        const audio = new Audio(window.__clip);
        audio.loop = true;
        await audio.play();
        const canvas = document.createElement('canvas');
        const video = canvas.captureStream(1).getVideoTracks()[0];
        const stream = new MediaStream([video, ...audio.captureStream().getAudioTracks()]);
        window.__sharing = { stream, audio, video };
        return stream;
    };
    window.__endSharing = () => {
        const { stream, audio } = window.__sharing;
        audio.pause();
        stream.getAudioTracks().forEach((t) => { t.stop(); t.dispatchEvent(new Event('ended')); });
    };
})()"""


created = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chromium", args=[
        "--use-fake-ui-for-media-stream",
        "--use-fake-device-for-media-stream",
        f"--use-file-for-fake-audio-capture={DATA}/mic.wav",
        "--autoplay-policy=no-user-gesture-required",
    ])
    context = browser.new_context(ignore_https_errors=True, viewport={"width": 1400, "height": 950}, permissions=["microphone"])
    context.add_init_script(FAKE_SHARING)
    context.route(f"{BASE}{CLIPS}*", lambda r: r.fulfill(path=f"{DATA}/{r.request.url.rsplit('/', 1)[1]}", content_type="audio/mpeg"))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    api = page.request
    try:
        # ----- sign in -----
        page.goto(BASE)
        page.get_by_placeholder("Windows-Anmeldename").fill("e2eadmin")
        page.get_by_label("Passwort", exact=True).fill(ADMIN_OTP)
        page.get_by_role("button", name="Anmelden", exact=True).click()
        page.get_by_label(re.compile("Einmalpasswort")).fill(ADMIN_OTP)
        page.get_by_label("Neues Passwort", exact=True).fill(ADMIN_PW)
        page.get_by_label("Neues Passwort wiederholen").fill(ADMIN_PW)
        page.get_by_role("button", name="Passwort speichern").click()
        expect(page.get_by_role("heading", name="Letzte Sitzungen")).to_be_visible()
        groups = api.get(f"{BASE}/api/groups").json()
        groups = groups["groups"] if isinstance(groups, dict) else groups
        group = next((g["id"] for g in groups if g["name"] == GROUP), None)
        assert group, f"no group {GROUP} in {groups}"

        # ----- reference transcripts of the clips -----
        refs = {}
        for clip in ("mic.wav", "a.mp3", "c.mp3"):
            with open(f"{DATA}/{clip}", "rb") as f:
                r = api.post(f"{BASE}/api/sessions", multipart={
                    "audio": {"name": clip, "mimeType": "audio/wav" if clip.endswith("wav") else "audio/mpeg", "buffer": f.read()},
                    "title": f"E2E Referenz {clip}", "single_speaker": "true", "group_id": group,
                })
            assert r.ok, r.text()
            created.append(r.json()["id"])
            refs[clip] = r.json()["id"]
        for clip, sid in refs.items():
            wait_transcribed(api, sid)
            refs[clip] = words(transcript_text(api, sid))
            step(f"reference {clip}: {len(refs[clip])} words, e.g. {sorted(refs[clip])[:6]}")
        # words that only one clip has, so a hit tells which source was recorded
        only = {c: refs[c] - set().union(*(refs[o] for o in refs if o != c)) for c in refs}

        # ----- start page: live recording, several speakers -----
        page.goto(BASE)
        page.get_by_role("tab", name="Live aufnehmen").click()
        page.get_by_label("Titel").fill(TITLE)
        page.get_by_label("Gruppe der neuen Sitzung").select_option(group)
        page.get_by_role("checkbox", name=re.compile("Nur eine Person spricht")).uncheck()
        page.get_by_role("button", name="Weiter zur Aufnahme").click()
        page.wait_for_url(re.compile(r"\?s="))
        mic_opened = time.time()  # the fake microphone starts its file when the view opens it
        sid = re.search(r"s=([0-9a-f]+)", page.url).group(1)
        created.append(sid)

        # ----- choose the computer's sound -----
        page.get_by_role("radio", name="Mikrofon + Computer-Ton").check()
        expect(page.get_by_role("button", name="Start", exact=True)).to_be_disabled()
        expect(page.get_by_text("Kopfhörer verwenden")).to_be_visible()
        page.evaluate(f"() => {{ window.__clip = '{CLIPS}a.mp3'; }}")
        page.get_by_role("button", name=re.compile("Computer-Ton auswählen")).click()
        meter = page.get_by_role("meter", name="Pegel Computer-Ton")
        expect(meter).to_be_visible()
        page.wait_for_function(
            "() => Number(document.querySelector('[aria-label=\"Pegel Computer-Ton\"]').getAttribute('aria-valuenow')) > 5",
            timeout=15_000)
        shared = page.evaluate("() => [window.__sharing.video.readyState, window.__sharing.stream.getTracks().length, window.__displayOptions]")
        assert shared[0] == "ended" and shared[1] == 1, shared
        page.evaluate("() => window.__sharing.audio.pause()")  # the conference is quiet while the microphone speaks
        step(f"computer sound shared, video dropped, level {meter.get_attribute('aria-valuenow')} %, options {shared[2]}")
        page.screenshot(path=f"{OUT}/c1-chosen.png")

        # ----- record; sharing ends midway; chosen again -----
        page.get_by_role("button", name="Start", exact=True).click()
        expect(page.get_by_text("Aufnahme läuft", exact=True)).to_be_visible()
        page.wait_for_timeout(max(0, mic_opened + 13 - time.time()) * 1000)  # microphone has spoken
        page.evaluate("() => { const a = window.__sharing.audio; a.currentTime = 0; return a.play(); }")
        page.wait_for_timeout(20_000)
        page.evaluate("() => window.__endSharing()")
        alert = page.get_by_role("alert")
        expect(alert).to_contain_text("nur noch das Mikrofon", timeout=10_000)
        expect(page.get_by_text("Aufnahme läuft", exact=True)).to_be_visible()
        page.screenshot(path=f"{OUT}/c2-sharing-ended.png")
        step("sharing ended: recording goes on with the microphone")
        page.wait_for_timeout(4_000)
        page.evaluate(f"() => {{ window.__clip = '{CLIPS}c.mp3'; }}")
        page.get_by_role("button", name=re.compile("Computer-Ton wieder auswählen")).click()
        expect(meter).to_be_visible()
        expect(alert).to_have_count(0)
        page.wait_for_timeout(15_000)
        parts = api.get(f"{BASE}/api/sessions/{sid}").json()["recording"]["parts"]
        assert len(parts) == 1, parts
        step(f"chosen again within the same part ({parts[0]['bytes']} bytes so far)")
        page.get_by_role("button", name="Stopp und transkribieren").click()

        # ----- transcript contains microphone and both computer sources -----
        wait_transcribed(api, sid)
        got = words(transcript_text(api, sid))
        hits = {c: sorted(got & only[c]) for c in only}
        meta = api.get(f"{BASE}/api/sessions/{sid}").json()
        step(f"recording: {meta['duration_seconds']:.0f} s, {meta['speaker_count']} speakers; "
             + "; ".join(f"{c}: {len(h)}/{len(only[c])} {h[:5]}" for c, h in hits.items()))
        for c in only:
            assert len(hits[c]) >= max(2, len(only[c]) // 4), f"{c} missing in the recording"
        assert 40 < meta["duration_seconds"] < 70
        page.screenshot(path=f"{OUT}/c3-done.png")
        step(f"page errors: {errors[:3]}")
        assert not errors
        print("OK features_32", flush=True)
    except Exception:
        page.screenshot(path=f"{OUT}/c-failure.png")
        raise
    finally:
        # close the page first: an open page holds the session lock and the delete answers 423
        page.close()
        for s in created:
            for _ in range(20):
                r = api.delete(f"{BASE}/api/sessions/{s}")
                if r.status != 423:
                    break
                time.sleep(5)
            step(f"test session {s} deleted: HTTP {r.status}")
        browser.close()
