from bench import numbers, scoring

GOLD = {
    "tops": [{"number": "1", "title": "Eröffnung"}, {"number": "2", "title": "Haushaltssatzung 2027"},
             {"number": "3a", "title": "Bebauungsplan Nord"}, {"number": "4", "title": "Verschiedenes"}],
    "committee": "Bauausschuss", "date": "19.02.2027",
}


def test_agenda_perfect_with_spelling_variants():
    pred = {"tops": [{"number": "1.", "title": "Eröffnung"}, {"number": "TOP 2", "title": "Haushaltssatzung 2027"},
                     {"number": "3 a", "title": "Bebauungsplan  Nord."}, {"number": "4", "title": "verschiedenes"}],
            "committee": "Bauausschuss", "date": "19.2.27"}
    s = scoring.score_agenda(pred, GOLD)
    assert s["f1"] == 1.0
    assert s["reihenfolge_richtig"] and s["gremium_richtig"] and s["datum_richtig"]


def test_committee_with_full_name_counts_as_correct():
    def committee_ok(predicted, correct="Präsidium"):
        return scoring.score_agenda({"tops": GOLD["tops"], "committee": predicted, "date": None},
                                    {**GOLD, "committee": correct})["gremium_richtig"]
    assert committee_ok("Präsidium des Landkreises Musterland")
    assert committee_ok("Präsidium")
    assert not committee_ok("Finanzausschuss")
    assert not committee_ok(None)
    # the correct name must appear as whole words, not inside another word
    assert not committee_ok("Bauausschuss", correct="Ausschuss")
    assert not committee_ok("Landrat", correct="Präsidium des Landkreises")


def test_agenda_missing_extra_and_wrong_title():
    pred = {"tops": [{"number": "1", "title": "Eröffnung"}, {"number": "2", "title": "Haushalt"},
                     {"number": "2.1", "title": "Beschlussvorlage 2027/12"}, {"number": "4", "title": "Verschiedenes"}],
            "committee": None, "date": None}
    s = scoring.score_agenda(pred, GOLD)
    assert (s["gefunden"], s["fehlend"], s["zu_viel"], s["richtig"]) == (3, 1, 1, 2)
    assert s["titel_richtig"] == 2 and s["nummer_richtig"] == 3
    assert s["f1"] == round(2 * 0.5 * 0.5 / 1.0, 4)
    assert not s["reihenfolge_richtig"]


def sentences(n):
    return [{"id": f"s{i:05d}", "start": float(i), "end": float(i) + 1.0} for i in range(n)]


def labels(spec):
    """'--AAABB' -> assignment dict."""
    return {f"s{i:05d}": c for i, c in enumerate(spec) if c != "-"}


def test_assignment_perfect():
    gold = labels("--AAAAABBBBBCCCC-")
    s = scoring.score_assignment(sentences(17), gold, dict(gold))
    assert s["satz_genauigkeit"] == 1.0 and s["zeit_genauigkeit"] == 1.0
    assert s["grenze_abstand_saetze_mittel"] == 0 and s["falsche_wechsel"] == 0 and s["tops_verfehlt"] == 0


def test_assignment_shifted_boundary_and_wrong_change():
    gold = labels("AAAAAAAAAAAAAAAABBBBBBBBBBBBBBBB")
    pred = labels("AAAAAAAAAAAAAABBBBBBBBBBBBBBBBBB")  # boundary two sentences early
    s = scoring.score_assignment(sentences(32), gold, pred)
    assert s["saetze_falsch"] == 2
    assert s["grenze_abstand_saetze_mittel"] == 2 and s["grenze_abstand_saetze_max"] == 2
    assert s["falsche_wechsel"] == 0

    pred2 = labels("AAAAAAACCAAAAAAABBBBBBBBBBBBBBBB")  # spurious switch far from the real one
    s2 = scoring.score_assignment(sentences(32), {**gold}, pred2)
    assert s2["falsche_wechsel"] == 2  # into C and back to A
    assert s2["wechsel_ohne_gegenstueck"] == 0


def test_assignment_model_starting_a_top_early_is_one_sentence_off_not_missed():
    gold = labels("-AAAABBBB")
    pred = labels("AAAAABBBB")
    s = scoring.score_assignment(sentences(9), gold, pred)
    assert s["wechsel_ohne_gegenstueck"] == 0 and s["grenze_abstand_saetze_max"] == 1


def test_assignment_missed_top_and_window_edges():
    gold = labels("AAAAAAAAAABBBBBBBBBBCCCCCCCCCC")
    pred = labels("AAAAAAAAAAAAAAAAAAAACCCCCCCCCC")  # B never recognised
    s = scoring.score_assignment(sentences(30), gold, pred, window_starts=[0, 12])
    assert s["tops_verfehlt"] == 1 and s["tops_verfehlt_ids"] == ["B"]
    assert s["wechsel_ohne_gegenstueck"] == 1
    assert s["fehler_an_abschnittsgrenzen"] == 8  # sentences 12..19 are wrong and at the edge


def test_summary_format_rules():
    src = numbers.source_of("TOP 2: Haushalt\nHerr Schmidt: Es gab 6 Ja-Stimmen.")
    good = scoring.score_summary("Herr Schmidt erläuterte den Haushalt.\n\nDer Ausschuss stimmte mit 6 Ja-Stimmen zu.",
                                 "stop", "Herr Schmidt: Es gab 6 Ja-Stimmen.", 12, src, [])
    assert good["absaetze"] == 2 and good["vorgaben_ok"] and good["angaben_unbelegt"] == 0
    bad = scoring.score_summary("**Zusammenfassung:** Mit 7 Stimmen angenommen.", "length",
                                "Herr Schmidt: Es gab 6 Ja-Stimmen.", 3, src,
                                [{"beschreibung": "6 Ja", "muss": ["6"]}])
    assert bad["markdown"] and bad["einleitung"] and not bad["vorgaben_ok"] and bad["abgeschnitten"]
    assert bad["unbelegt"] == [{"art": "zahl", "text": "7"}]
    assert bad["pflichtfakten"] == [{"beschreibung": "6 Ja", "zahl": True, "gefunden": False}]


def test_expected_paragraphs_follow_prompt():
    assert scoring.expected_paragraphs(5) == (1, 2)
    assert scoring.expected_paragraphs(30) == (2, 3)
    assert scoring.expected_paragraphs(51) == (3, 5)
