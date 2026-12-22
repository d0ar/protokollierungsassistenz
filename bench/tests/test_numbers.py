import pytest

from bench import numbers


@pytest.mark.parametrize("word, value", [
    ("zwölf", 12), ("dreiundzwanzig", 23), ("einundzwanzig", 21), ("zweihundert", 200),
    ("hundertfünf", 105), ("dreitausend", 3000), ("eins", 1), ("sieben", 7),
])
def test_number_words(word, value):
    assert numbers.number_word_value(word) == value


@pytest.mark.parametrize("word", ["ein", "eine", "einstimmig", "Achtung", "und", "Siebzehntel"])
def test_not_number_words(word):
    assert numbers.number_word_value(word) is None


@pytest.mark.parametrize("word, value", [("dritten", 3), ("dreißigsten", 30), ("ersten", 1), ("zwanzigste", 20),
                                         ("siebten", 7)])
def test_ordinals(word, value):
    assert numbers.ordinal_value(word) == value


def values(text):
    return sorted(v for s in numbers.statements(text) for v in s.values)


def test_digits_thousands_decimals_and_multipliers():
    assert values("Kosten von 1.500 Euro") == [1500]
    assert values("1500 Euro") == [1500]
    assert values("1,2 Millionen Euro") == [1_200_000]
    assert values("2 Mio. Euro") == [2_000_000]
    assert values("40 Prozent") == [40]
    assert values("mit 5:2 Stimmen") == [2, 5]


def test_dates_in_all_spellings():
    assert values("am 30.11.2026") == [11, 30, 2026]
    assert values("am 12. März") == [3, 12]
    assert values("am dritten Dezember") == [3, 12]
    assert values("im Januar") == [1]


def test_names_after_titles_but_not_roles():
    names = [s.name for s in numbers.statements("Herr Schmidt und Frau Dr. Meyer-Lüdenscheid, Frau Vorsitzende")
             if s.kind == "name"]
    assert names == ["Schmidt", "Meyer-Lüdenscheid"]


def test_check_marks_unsupported_numbers_and_names():
    source = numbers.source_of("Frau Becker: Die Kosten liegen bei einer Komma zwei Millionen. "
                               "Herr Schmidt: Sechs Ja-Stimmen, eine Enthaltung. Termin am zwölften März.")
    result = {s.text: s.supported for s in numbers.check(
        "Frau Becker nannte Kosten. Mit 6 Ja-Stimmen angenommen. Herr Wagner widersprach. "
        "Nächster Termin am 12. März, Kosten 3 Mio. Euro.", source)}
    assert result["6"] is True
    assert result["12. März"] is True
    assert result["Frau Becker"] is True
    assert result["Herr Wagner"] is False
    assert result["3 Mio"] is False


def test_two_digit_years_in_the_source_support_full_years():
    # speech recognition writes years as spoken: "für 24 und 25", "im Jahr 26", "Haushalt 27/28"
    source = numbers.source_of("Er hat zweimal 500.000 Euro benannt für 24 und 25.000 Euro. "
                               "Im Jahr 26 kommt die Prüfung, der Haushalt 27/28 folgt. Es kamen 30 Leute.")
    result = {s.text: s.supported for s in numbers.check(
        "Je 500.000 Euro für die Jahre 2024 und 2025. Prüfung 2026, Doppelhaushalt 2027/2028. "
        "Termin im Jahr 2030.", source)}
    assert result["2024"] and result["2025"] and result["2026"]
    assert result["2027"] and result["2028"]
    # a plain number without year context does not count as a year
    assert result["2030"] is False


def test_short_year_does_not_cover_a_different_year_in_a_date():
    source = numbers.source_of("Die nächste Sitzung ist am 10.11.26.")
    result = {s.text: s.supported for s in numbers.check("Nächste Sitzung am 10.11.2024.", source)}
    assert result["10.11.2024"] is False


def test_required_facts_with_alternatives():
    summary = "Die Empfehlung wurde mit sechs Ja-Stimmen bei einer Enthaltung angenommen; Kosten 1.200.000 Euro."
    assert numbers.fact_matches(["6", "Enthaltung"], summary)
    assert numbers.fact_matches(["1,2 Millionen"], summary)
    assert numbers.fact_matches(["einstimmig | 6"], summary)
    assert not numbers.fact_matches(["7 | sieben"], summary)
    assert not numbers.fact_matches(["6", "Gegenstimme"], summary)
    assert numbers.has_number(["6", "Enthaltung"])
    assert not numbers.has_number(["Kreisverkehr"])
