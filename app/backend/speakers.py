"""
Persistent speaker profiles (ADR-0004), per group (ADR-0010), in the tables
speaker_profiles and speaker_samples (ADR-0013).

A profile is a name plus up to MAX_SAMPLES voice embeddings (from the PyAnnote
diarization of earlier sessions). Profiles are only created explicitly. Embeddings
never leave the backend; the API exposes names, sample counts and similarities.

Matching: cosine similarity between a session speaker's embedding and the normalized
mean of a profile's samples.
    >= SPEAKER_AUTO_THRESHOLD    name is filled in automatically (marked, overridable)
    >= SPEAKER_SUGGEST_THRESHOLD suggestion only
"""

from __future__ import annotations

import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Optional

import numpy as np

from sqlalchemy import delete, insert, select

from db import database, speaker_profiles, speaker_samples

MAX_SAMPLES = 10


def thresholds() -> tuple[float, float]:
    return (
        float(os.environ.get("SPEAKER_AUTO_THRESHOLD", "0.80")),
        float(os.environ.get("SPEAKER_SUGGEST_THRESHOLD", "0.60")),
    )


def _unit(vec: Any) -> np.ndarray:
    v = np.asarray(vec, dtype=np.float64)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def centroid(samples: list[list[float]]) -> np.ndarray:
    return _unit(np.mean([_unit(s) for s in samples], axis=0))


class ProfileNotFound(Exception):
    pass


_PROFILE_FIELDS = ("id", "name", "created_at", "updated_at", "last_used_at")


class ProfileStore:
    def __init__(self, root: Path, group_id: str):
        self.db = database(root)
        self.group_id = group_id
        self._lock = threading.RLock()

    def _load(self) -> dict[str, dict[str, Any]]:
        """profile id -> profile with its samples (oldest first)."""
        with self.db.read() as conn:
            profiles = {
                row.id: {**{k: getattr(row, k) for k in _PROFILE_FIELDS}, "samples": []}
                for row in conn.execute(select(speaker_profiles).where(speaker_profiles.c.group_id == self.group_id))
            }
            if profiles:
                rows = conn.execute(select(speaker_samples)
                                    .where(speaker_samples.c.profile_id.in_(list(profiles)))
                                    .order_by(speaker_samples.c.profile_id, speaker_samples.c.position))
                for row in rows:
                    profiles[row.profile_id]["samples"].append({
                        "embedding": row.embedding, "session_id": row.session_id,
                        "speaker": row.speaker, "added_at": row.added_at})
        return profiles

    def _save(self, data: dict[str, dict[str, Any]]) -> None:
        """Replace the group's profiles (a handful, at most MAX_SAMPLES samples each)."""
        with self.db.write() as conn:
            conn.execute(delete(speaker_profiles).where(speaker_profiles.c.group_id == self.group_id))
            for profile in data.values():
                self.insert(conn, self.group_id, profile)

    @staticmethod
    def insert(conn, group_id: str, profile: dict[str, Any]) -> None:
        """Store a profile with its samples (also used when taking over profiles.json)."""
        conn.execute(insert(speaker_profiles).values(group_id=group_id, **{k: profile.get(k) for k in _PROFILE_FIELDS}))
        for position, sample in enumerate(profile.get("samples", [])):
            conn.execute(insert(speaker_samples).values(
                profile_id=profile["id"], position=position, session_id=sample["session_id"],
                speaker=sample["speaker"], added_at=sample.get("added_at"), embedding=sample["embedding"]))

    def all(self) -> dict[str, dict[str, Any]]:
        """Complete profiles including the embeddings (migration check; never for the API)."""
        return self._load()

    @staticmethod
    def public(profile: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": profile["id"],
            "name": profile["name"],
            "sample_count": len(profile["samples"]),
            "created_at": profile["created_at"],
            "updated_at": profile["updated_at"],
            "last_used_at": profile.get("last_used_at"),
        }

    def list(self) -> list[dict[str, Any]]:
        profiles = [self.public(p) for p in self._load().values()]
        return sorted(profiles, key=lambda p: p["name"].casefold())

    def get(self, profile_id: str) -> dict[str, Any]:
        profile = self._load().get(profile_id)
        if profile is None:
            raise ProfileNotFound(profile_id)
        return self.public(profile)

    def add_sample(self, embedding: list[float], session_id: str, speaker: str,
                   name: Optional[str] = None, profile_id: Optional[str] = None) -> dict[str, Any]:
        """
        Create a new profile (profile_id None, name required) or add the sample to an
        existing one. A sample from the same session speaker replaces the older one.
        Adding to an existing profile never renames it (renaming: rename()).
        """
        now = time.time()
        sample = {"embedding": [float(x) for x in embedding], "session_id": session_id,
                  "speaker": speaker, "added_at": now}
        with self._lock, self.db.write():
            data = self._load()
            # a session speaker belongs to at most one profile
            for other in data.values():
                other["samples"] = [s for s in other["samples"]
                                    if not (s["session_id"] == session_id and s["speaker"] == speaker)]
            if profile_id is None:
                if not name or not name.strip():
                    raise ValueError("Name fehlt")
                profile_id = uuid.uuid4().hex
                data[profile_id] = {"id": profile_id, "name": name.strip(), "samples": [],
                                    "created_at": now, "updated_at": now, "last_used_at": now}
            elif profile_id not in data:
                raise ProfileNotFound(profile_id)
            profile = data[profile_id]
            profile["samples"] = (profile["samples"] + [sample])[-MAX_SAMPLES:]
            profile["updated_at"] = profile["last_used_at"] = now
            data = {k: v for k, v in data.items() if v["samples"] or k == profile_id}
            self._save(data)
            return self.public(profile)

    def remove_session_sample(self, session_id: str, speaker: str) -> None:
        with self._lock, self.db.write():
            data = self._load()
            for profile in data.values():
                profile["samples"] = [s for s in profile["samples"]
                                      if not (s["session_id"] == session_id and s["speaker"] == speaker)]
            self._save({k: v for k, v in data.items() if v["samples"]})

    def rename(self, profile_id: str, name: str) -> dict[str, Any]:
        if not name.strip():
            raise ValueError("Name fehlt")
        with self._lock, self.db.write():
            data = self._load()
            if profile_id not in data:
                raise ProfileNotFound(profile_id)
            data[profile_id]["name"] = name.strip()
            data[profile_id]["updated_at"] = time.time()
            self._save(data)
            return self.public(data[profile_id])

    def delete(self, profile_id: str) -> None:
        with self._lock, self.db.write():
            data = self._load()
            if data.pop(profile_id, None) is None:
                raise ProfileNotFound(profile_id)
            self._save(data)

    def merge(self, target_id: str, source_id: str) -> dict[str, Any]:
        """Move all samples of source into target (newest MAX_SAMPLES kept), delete source."""
        with self._lock, self.db.write():
            data = self._load()
            if target_id not in data or source_id not in data or target_id == source_id:
                raise ProfileNotFound(source_id)
            target, source = data[target_id], data.pop(source_id)
            samples = sorted(target["samples"] + source["samples"], key=lambda s: s["added_at"])
            target["samples"] = samples[-MAX_SAMPLES:]
            target["updated_at"] = time.time()
            self._save(data)
            return self.public(target)

    def linked_profiles(self, session_id: str) -> dict[str, str]:
        """speaker -> profile_id for session speakers already stored in a profile."""
        links = {}
        for profile in self._load().values():
            for s in profile["samples"]:
                if s["session_id"] == session_id:
                    links[s["speaker"]] = profile["id"]
        return links

    def match(self, embeddings: dict[str, list[float]], session_id: Optional[str] = None) -> dict[str, Any]:
        """Best profile per speaker with similarity and decision ("auto" | "suggest" | None)."""
        auto, suggest = thresholds()
        profiles = [p for p in self._load().values() if p["samples"]]
        result: dict[str, Any] = {}
        if not profiles:
            return {speaker: None for speaker in embeddings}
        names = [p["name"] for p in profiles]
        ids = [p["id"] for p in profiles]
        # samples of this very session must not vote for themselves
        centroids = []
        for p in profiles:
            own = [s["embedding"] for s in p["samples"] if s["session_id"] != session_id]
            centroids.append(centroid(own) if own else None)
        for speaker, emb in embeddings.items():
            vec = _unit(emb)
            best = None
            for pid, name, c in zip(ids, names, centroids):
                if c is None:
                    continue
                sim = float(np.dot(vec, c))
                if best is None or sim > best["similarity"]:
                    best = {"profile_id": pid, "name": name, "similarity": round(sim, 4)}
            if best is None or best["similarity"] < suggest:
                result[speaker] = None
            else:
                best["decision"] = "auto" if best["similarity"] >= auto else "suggest"
                result[speaker] = best
        return result
