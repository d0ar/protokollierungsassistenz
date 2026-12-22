"""
A test case: frozen input plus the correct answers.

Folder layout:
    testfall.json       sentences (with corrections), speaker names, correct agenda,
                        correct assignment, meeting date
    einladung.txt       invitation text, read once from the PDF when freezing
    pflichtfakten.toml  required facts per TOP (optional)
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class TestCase:
    name: str
    folder: Path
    invitation_text: str
    sentences: list[dict]
    speaker_names: dict[str, str]
    tops: list[dict]  # [{"id", "number", "title"}]
    committee: str | None
    date: str | None
    assignment: dict[str, str]  # sentence id -> TOP id
    required_facts: list[dict] = field(default_factory=list)  # [{"top", "beschreibung", "muss"}]

    def correct_agenda(self) -> dict:
        return {"tops": [{"number": t["number"], "title": t["title"]} for t in self.tops],
                "committee": self.committee, "date": self.date}

    def sentences_of(self, top_id: str) -> list[dict]:
        return [s for s in self.sentences if self.assignment.get(s["id"]) == top_id]

    def facts_of(self, top: dict) -> list[dict]:
        return [f for f in self.required_facts if str(f.get("top", "")).strip() == top["number"].strip()]


def load(folder: str | Path) -> TestCase:
    folder = Path(folder)
    data = json.loads((folder / "testfall.json").read_text(encoding="utf-8"))
    facts_file = folder / "pflichtfakten.toml"
    facts = tomllib.loads(facts_file.read_text(encoding="utf-8")).get("fakt", []) if facts_file.exists() else []
    for f in facts:
        if not isinstance(f.get("muss"), list) or not f["muss"]:
            raise ValueError(f"{facts_file}: Pflichtfakt ohne 'muss'-Liste: {f}")
    tops = data["tagesordnung"]
    top_ids = {t["id"] for t in tops}
    unknown = {v for v in data["zuordnung"].values() if v not in top_ids}
    if unknown:
        raise ValueError(f"{folder}: Zuordnung verweist auf unbekannte TOP-IDs {sorted(unknown)}")
    numbers = {t["number"] for t in tops}
    stray = [f for f in facts if str(f.get("top", "")) not in numbers]
    if stray:
        raise ValueError(f"{facts_file}: Pflichtfakten zu unbekannten TOPs: {[f.get('top') for f in stray]}")
    return TestCase(
        name=data.get("name") or folder.name,
        folder=folder,
        invitation_text=(folder / "einladung.txt").read_text(encoding="utf-8"),
        sentences=data["saetze"],
        speaker_names=data.get("sprechernamen", {}),
        tops=tops,
        committee=data.get("gremium"),
        date=data.get("datum"),
        assignment=data["zuordnung"],
        required_facts=facts,
    )


def save(folder: str | Path, *, name: str, invitation_text: str, sentences: list[dict],
         speaker_names: dict[str, str], tops: list[dict], committee: str | None, date: str | None,
         assignment: dict[str, str], source: dict | None = None) -> None:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    data = {
        "name": name,
        "quelle": source or {},
        "gremium": committee,
        "datum": date,
        "tagesordnung": [{"id": t["id"], "number": t["number"], "title": t["title"]} for t in tops],
        "sprechernamen": speaker_names,
        "zuordnung": assignment,
        "saetze": [{k: s[k] for k in ("id", "speaker", "text", "start", "end")} for s in sentences],
    }
    (folder / "testfall.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / "einladung.txt").write_text(invitation_text, encoding="utf-8")
