"""
Voice fingerprints of speakers whose sentences were changed by hand (requirement 25).

The diarization yields one embedding per speaker label. After corrections (sentences
moved to another or a new speaker, deleted sentences) that embedding no longer matches
the speaker: it may mix two voices. Such speakers are "pending" until the
speaker_embeddings job has computed a new embedding from the audio of their current
sentences. A recomputed embedding is stored with the signature of the time ranges it
was computed from; when the ranges change again, the speaker is pending again.

    speaker_embeddings.json         diarization, untouched
    speaker_embeddings_edited.json  {speaker: {"signature": str, "embedding": [...] | null}}
"""

from __future__ import annotations

from typing import Any, Optional

from transcript import segments_signature, speaker_segments

EDITED_EMBEDDINGS = "speaker_embeddings_edited"


def current_fingerprints(
    raw_sentences: list[dict[str, Any]],
    sentences: list[dict[str, Any]],
    diarized: dict[str, list[float]],
    recomputed: Optional[dict[str, dict[str, Any]]],
) -> dict[str, dict[str, Any]]:
    """
    Per speaker of the corrected transcript: {"embedding": list | None, "pending": bool,
    "signature": str, "segments": [(start, end), ...]}.
    """
    raw = speaker_segments(raw_sentences)
    current = speaker_segments(sentences)
    recomputed = recomputed or {}
    out: dict[str, dict[str, Any]] = {}
    for speaker, segments in current.items():
        signature = segments_signature(segments)
        entry: dict[str, Any] = {"signature": signature, "segments": segments}
        if speaker in diarized and raw.get(speaker) == segments:
            entry.update(embedding=diarized[speaker], pending=False)
        elif (recomputed.get(speaker) or {}).get("signature") == signature:
            entry.update(embedding=recomputed[speaker].get("embedding"), pending=False)
        else:
            entry.update(embedding=None, pending=True)
        out[speaker] = entry
    return out


def pending_speakers(fingerprints: dict[str, dict[str, Any]]) -> list[str]:
    return sorted(s for s, v in fingerprints.items() if v["pending"])
