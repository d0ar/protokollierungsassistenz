from extract_tops import parse_tops_response


def test_parses_preferred_format_with_meta():
    text = """GREMIUM: Ausschuss für Soziales, Gesundheit und Migration
DATUM: 03.11.2026
TOP 1 | Feststellung der ordnungsgemäßen Einladung und Beschlussfähigkeit
TOP 2.1 | Bestätigung der Tagesordnung
TOP Ö 5 | Bürgernahe Verwaltung stärken
TOP 3a | Haushaltssatzung 2027"""
    result = parse_tops_response(text)
    assert result["committee"] == "Ausschuss für Soziales, Gesundheit und Migration"
    assert result["date"] == "03.11.2026"
    assert result["tops"] == [
        {"number": "1", "title": "Feststellung der ordnungsgemäßen Einladung und Beschlussfähigkeit"},
        {"number": "2.1", "title": "Bestätigung der Tagesordnung"},
        {"number": "Ö 5", "title": "Bürgernahe Verwaltung stärken"},
        {"number": "3a", "title": "Haushaltssatzung 2027"},
    ]


def test_falls_back_to_numbered_lists():
    result = parse_tops_response("1. Eröffnung\n2.1. Bericht\n3a) Verschiedenes\n- Unterpunkt")
    assert result["tops"] == [{"number": "1", "title": "Eröffnung"},
                              {"number": "2.1", "title": "Bericht"},
                              {"number": "3a", "title": "Verschiedenes"}]
    assert result["committee"] is None


def test_empty_meta_values_become_none():
    result = parse_tops_response("GREMIUM:\nDATUM: <>\nTOP 1 | A")
    assert (result["committee"], result["date"]) == (None, None)
