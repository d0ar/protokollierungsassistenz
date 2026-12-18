import io
import json
import struct
import zlib

import pytest
from docx import Document
from docx.shared import Pt

import exports
from conftest import a_group, wait_for
from settings_store import ProtocolTypes, SettingsError, SettingsStore
from test_api import create_session, wait_transcribed
from test_summaries import fake_llm, generate, summary, wait_status  # noqa: F401 (fixture)
from conftest import gurl


def test_store_standard_custom_default(tmp_path):
    types = ProtocolTypes(SettingsStore(tmp_path, a_group(tmp_path)))
    standard = types.list()[0]
    assert (standard["id"], standard["name"], standard["builtin"]) == ("standard", "Standard", True)

    created = types.create("Ergebnisprotokoll", "Nur Beschlüsse", copy_from="standard")
    assert created["prompt_top"] == standard["prompt_top"]
    types.update(created["id"], {"prompt_top": "Nur Beschlüsse.", "name": "Ergebnisprotokoll (kurz)"})
    assert types.get(created["id"])["prompt_top"] == "Nur Beschlüsse."
    with pytest.raises(SettingsError):
        types.create("ergebnisprotokoll (KURZ)")  # names are unique, case-insensitive
    with pytest.raises(SettingsError):
        types.update("standard", {"name": "Anders"})
    with pytest.raises(SettingsError):
        types.delete("standard")

    types.set_default(created["id"])
    assert types.default_id() == created["id"]
    assert types.get(None)["id"] == created["id"]  # no id: default type
    assert types.get("unknown")["id"] == created["id"]
    types.delete(created["id"])
    assert types.default_id() == "standard"


def test_existing_prompts_become_standard(tmp_path):
    settings = SettingsStore(tmp_path, a_group(tmp_path))
    settings.update({"prompt_top": "Mein alter Prompt."})
    assert ProtocolTypes(settings).get("standard")["prompt_top"] == "Mein alter Prompt."
    ProtocolTypes(settings).reset_standard()
    assert ProtocolTypes(settings).get("standard")["prompt_top"] != "Mein alter Prompt."


def test_api_and_generation_use_the_selected_type(client, audio_bytes, fake_llm):
    calls, _ = fake_llm
    view = client.post(gurl("/protocol-types"), json={"name": "Kurzprotokoll", "copy_from": "standard"}).json()
    tid = view["created_id"]
    view = client.patch(gurl(f"/protocol-types/{tid}"), json={"prompt_top": "Zwei Sätze.", "description": "kurz"}).json()
    assert [t["name"] for t in view["protocol_types"]] == ["Standard", "Diktat", "Kurzprotokoll"]
    assert view["type_prompt_hashes"][tid]["top"] != view["type_prompt_hashes"]["standard"]["top"]
    assert client.patch(gurl("/protocol-types/nope"), json={"name": "x"}).status_code == 404
    assert client.post(gurl("/protocol-types"), json={"name": " "}).status_code == 422

    sid = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, sid)
    started = generate(client, sid, protocol_type_id=tid)
    assert started["protocol_type_name"] == "Kurzprotokoll"
    done = wait_status(client, sid, "done")
    assert calls[-1]["system_prompt"] == "Zwei Sätze."
    assert done["prompt_hash"] == view["type_prompt_hashes"][tid]["top"]

    client.put(gurl("/protocol-types/default"), json={"id": tid})
    assert client.get(gurl("/settings")).json()["default_type_id"] == tid
    assert client.delete(gurl(f"/protocol-types/{tid}")).json()["default_type_id"] == "standard"


def test_export_heading_follows_the_protocol_type(client, audio_bytes):
    tid = client.post(gurl("/protocol-types"), json={"name": "Ergebnisprotokoll"}).json()["created_id"]
    sid = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, sid)
    state = {"tops": [{"id": "t1", "number": "1", "title": "Eröffnung"}], "assignments": {},
             "meta": {"committee": "Bauausschuss"}, "protocolTypeId": tid}
    client.put(f"/api/sessions/{sid}/state", json={"revision": 0, "state": state})
    assert client.get(f"/api/sessions/{sid}/export/protocol.md").text.startswith("# Ergebnisprotokoll: Bauausschuss")
    state["protocolTypeId"] = "standard"
    client.put(f"/api/sessions/{sid}/state", json={"revision": 1, "state": state})
    assert client.get(f"/api/sessions/{sid}/export/protocol.md").text.startswith("# Niederschrift: Bauausschuss")


STATE = {"tops": [{"id": "a", "number": "1", "title": "Eröffnung"}, {"id": "b", "number": "2", "title": "Haushalt"}],
         "meta": {"committee": "Kreistag", "date": "02.12.2026", "location": "Musterstadt"}}
SUMMARIES = {"a": {"status": "done", "text": "Die Sitzung wurde eröffnet."},
             "b": {"status": "done", "text": "- Punkt eins\n- Punkt zwei"}}


def tiny_png(path):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"\x00\xff\x00\x00"
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def test_docx_in_theme_style(tmp_path):
    logo = tmp_path / "logo.png"
    tiny_png(logo)
    target = tmp_path / "out.docx"
    exports.protocol_docx("Aufnahme", STATE, SUMMARIES, target, doc_title="Ergebnisprotokoll",
                          style={"logo_path": logo, "heading_color": "#106B56", "heading_font": "Roboto Slab",
                                 "body_font": "PT Sans"})
    doc = Document(str(target))
    assert doc.paragraphs[0].text == "Ergebnisprotokoll: Kreistag"
    assert doc.styles["Normal"].font.name == "PT Sans"
    assert str(doc.styles["Heading 1"].font.color.rgb) == "106B56"
    assert doc.sections[0].header.paragraphs[0].runs  # logo picture
    assert "PAGE" in doc.sections[0].footer._element.xml
    texts = [p.text for p in doc.paragraphs]
    assert "TOP 2: Haushalt" in texts and "Punkt zwei" in texts


def test_docx_fills_a_template(tmp_path):
    template = tmp_path / "vorlage.docx"
    doc = Document()
    doc.sections[0].header.paragraphs[0].text = "Landkreis – {{gremium}}"
    p = doc.add_paragraph()
    p.add_run("{{titel}} vom ")
    p.add_run("{{datum}}")  # placeholder in its own run
    doc.add_paragraph("Ort: {{ort}} · Typ: {{protokolltyp}}")
    doc.add_paragraph("{{inhalt}}")
    doc.add_paragraph("Unterschrift Vorsitz")
    doc.styles["Normal"].font.size = Pt(12)
    doc.save(str(template))

    target = tmp_path / "out.docx"
    exports.protocol_docx("Aufnahme", STATE, SUMMARIES, target, doc_title="Niederschrift",
                          protocol_type="Standard", style={"template_path": template})
    out = Document(str(target))
    texts = [p.text for p in out.paragraphs]
    assert texts[0] == "Niederschrift vom 02.12.2026"
    assert texts[1] == "Ort: Musterstadt · Typ: Standard"
    assert texts[2:5] == ["TOP 1: Eröffnung", "Die Sitzung wurde eröffnet.", "TOP 2: Haushalt"]
    assert texts[-1] == "Unterschrift Vorsitz"
    assert "{{inhalt}}" not in texts
    assert out.sections[0].header.paragraphs[0].text == "Landkreis – Kreistag"
