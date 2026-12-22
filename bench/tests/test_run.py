"""End to end with a fake OpenAI client: run file -> run -> result file -> report."""

import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from conftest import SAMPLE

from bench import llm, report, run, runfile, testcase

AGENDA_ANSWER = """GREMIUM: Bauausschuss
DATUM: 19.02.2027
TOP 1 | Feststellung der Beschlussfähigkeit und der Tagesordnung
TOP 2 | Sanierung der Grundschule am Lindenweg
TOP 3 | Bebauungsplan Nr. 14 „Gewerbegebiet Nord“ – Beschluss zur öffentlichen Auslegung
TOP 4 | Verschiedenes"""
# TOP 3 ends three sentences early (s00028 instead of s00031)
ASSIGN_ANSWER = "s00000 | -\ns00002 | [1]\ns00007 | [2]\ns00019 | [3]\ns00028 | [4]\ns00037 | -"
SUMMARY_ANSWER = "Die Vorsitzende rief den Punkt auf. Es wurden 6 Ja-Stimmen und 99 Bäume genannt."


class FakeCompletions:
    def __init__(self):
        self.requests = []

    def create(self, **kw):
        self.requests.append(kw)
        system = kw["messages"][0]["content"]
        usage = NS(prompt_tokens=1000, completion_tokens=50, completion_tokens_details=NS(reasoning_tokens=0),
                   prompt_tokens_details=NS(cached_tokens=0))
        if kw.get("stream"):
            def gen():
                for part in ("Die Vorsitzende rief den Punkt auf. ", SUMMARY_ANSWER.split(". ", 1)[1]):
                    yield NS(choices=[NS(delta=NS(content=part, reasoning_content=None), finish_reason=None)],
                             usage=None, model_extra={})
                yield NS(choices=[NS(delta=NS(content=None, reasoning_content=None), finish_reason="stop")],
                         usage=None, model_extra={})
                yield NS(choices=[], usage=usage, model_extra={})
            return gen()
        text = AGENDA_ANSWER if "Einladungen" in system else ASSIGN_ANSWER
        return NS(choices=[NS(message=NS(content=text, reasoning_content=None), finish_reason="stop")],
                  usage=usage, model_extra={})


@pytest.fixture
def fake(monkeypatch):
    completions = FakeCompletions()
    client = NS(chat=NS(completions=completions),
                models=NS(list=lambda: NS(data=[NS(model_dump=lambda: {"id": "fake-7b", "meta": {"n_ctx": 32768}})])))
    monkeypatch.setattr(llm, "_original_client", lambda cfg: client)
    monkeypatch.setenv("LLM_API_KEY", "test")
    return completions


RUNFILE = """
umgebung = "test/fake"
endpunkt = "http://fake/v1"
modell = "fake-7b"
wiederholungen = 2

[[variante]]
name = "standard"

[[variante]]
name = "heiss"
temperatur = { zusammenfassung = 0.9 }
extra_body = { chat_template_kwargs = { enable_thinking = false } }
"""


def test_run_and_report(fake, tmp_path):
    rf = runfile.parse(RUNFILE)
    tc = testcase.load(SAMPLE)
    path = run.run(rf, tc, tmp_path, log=lambda _m: None)
    data = json.loads(path.read_text(encoding="utf-8"))

    assert data["meta"]["server_kontext"] == 32768
    assert [v["name"] for v in data["varianten"]] == ["standard", "heiss"]
    rep = data["varianten"][0]["wiederholungen"][0]["aufgaben"]
    assert rep["tagesordnung"]["bewertung"]["f1"] == 1.0
    z = rep["zuordnung"]["bewertung"]
    assert z["saetze_falsch"] == 3 and z["grenze_abstand_saetze_max"] == 3 and z["saetze"] == 38
    s = rep["zusammenfassung"]["tops"]
    assert len(s) == 4 and s[0]["antwort"] == SUMMARY_ANSWER
    assert s[0]["aufrufe"][0]["completion_tokens"] == 50 and s[0]["aufrufe"][0]["first_text"] is not None
    assert {"art": "zahl", "text": "99"} in s[0]["bewertung"]["unbelegt"]

    # the app's prompts and settings reach the server; the variant overrides the summary temperature only
    summary_temps = [r["temperature"] for r in fake.requests if r.get("stream")]
    assert summary_temps[:8] == [0.3] * 8 and summary_temps[8:] == [0.9] * 8
    assert all(r["temperature"] == 0.1 for r in fake.requests if not r.get("stream"))
    assert fake.requests[-1]["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}
    first_summary = next(r for r in fake.requests if r.get("stream"))
    assert "Sitzungsprotokollen" in first_summary["messages"][0]["content"]  # prompt_llama.txt
    assert "aufgewärmt" in fake.requests[0]["messages"][0]["content"] and data["meta"]["aufwaermen_s"] is not None

    # rescoring from the stored answers gives the same figures
    before = json.loads(path.read_text(encoding="utf-8"))["varianten"]
    run.rescore(path, tc)
    assert json.loads(path.read_text(encoding="utf-8"))["varianten"] == before

    rows = report.build([tmp_path], tmp_path / "b.md", tmp_path / "b.html", log=lambda _m: None)
    assert len(rows) == 2
    md = (tmp_path / "b.md").read_text(encoding="utf-8")
    assert "fake-7b" in md and "Sätze richtig" in md
    assert "Vorsitzende" not in md  # numbers only, no session text
    assert rows[0]["zellen"]["top_f1"][0] == 100.0


def test_context_larger_than_server_is_refused(fake, tmp_path):
    rf = runfile.parse(RUNFILE.replace('name = "standard"', 'name = "standard"\nkontext = 65536'))
    with pytest.raises(RuntimeError, match="größer als der des Servers"):
        run.run(rf, testcase.load(SAMPLE), tmp_path, log=lambda _m: None)


def test_small_context_plans_windows_or_reports_too_small(fake, tmp_path):
    rf = runfile.parse(RUNFILE.replace('name = "standard"', 'name = "standard"\nkontext = 2048')
                       .replace("wiederholungen = 2", "wiederholungen = 1\naufgaben = [\"zuordnung\"]"))
    data = json.loads(run.run(rf, testcase.load(SAMPLE), tmp_path, log=lambda _m: None).read_text())
    z = data["varianten"][0]["wiederholungen"][0]["aufgaben"]["zuordnung"]
    assert z["kontext"] == 2048 and "zu wenig Kontext" in z["fehler"]


def test_runfile_validation():
    with pytest.raises(runfile.RunFileError, match="unbekannte Schlüssel"):
        runfile.parse('api_key = "geheim"\n' + RUNFILE)
    with pytest.raises(runfile.RunFileError, match="'modell' fehlt"):
        runfile.parse('umgebung = "x"\nendpunkt = "http://x"\n')
    rf = runfile.parse('umgebung = "x"\nendpunkt = "http://x/v1/"\nmodell = "m"\n')
    assert rf.endpoint == "http://x/v1" and rf.repetitions == 3 and [v.name for v in rf.variants] == ["standard"]
    assert rf.variants[0].temperatures == {"tagesordnung": 0.1, "zuordnung": 0.1, "zusammenfassung": 0.3}


def test_sample_runfile_parses():
    rf = runfile.load(Path(__file__).resolve().parents[1] / "laeufe" / "beispiel.toml")
    assert [v.name for v in rf.variants] == ["denken-aus", "denken-aus-16k", "denken-an"]


def _rep(duration, cached):
    call = {"cached_tokens": cached, "prompt_tokens": 1000, "server_prompt_per_second": 5000.0}
    return {"aufgaben": {"zuordnung": {"dauer": duration, "aufrufe": [call], "fehler": None}}}


def test_speed_is_median_without_cache_hits():
    reps = [_rep(15.0, 0), _rep(4.5, 0), _rep(0.7, 990), _rep(4.6, 0)]
    figures = [report.repetition_figures(r) for r in reps]
    assert [f.get("t_zuordnung") for f in figures] == [15.0, 4.5, None, 4.6]
    assert report.cache_signal(reps)
    import statistics
    assert statistics.median([f["t_zuordnung"] for f in figures if "t_zuordnung" in f]) == 4.6
    silent = [_rep(15.0, None), _rep(4.5, None)]
    assert not report.cache_signal(silent)
