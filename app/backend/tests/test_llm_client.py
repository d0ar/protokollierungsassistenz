from llm_client import _ThinkFilter, strip_thinking


def run(chunks):
    f = _ThinkFilter()
    out = "".join(f.feed(c)[0] for c in chunks)
    return out + f.flush()


def test_think_blocks_are_removed_across_chunk_boundaries():
    assert run(["<thi", "nk>Ich über", "lege</th", "ink>\n\nDie Sitzung", " wurde eröffnet."]) == \
        "Die Sitzung wurde eröffnet."


def test_text_without_thinking_passes_through_including_lt_signs():
    assert run(["Abstimmung: 5 <", " 7 Stimmen", "."]) == "Abstimmung: 5 < 7 Stimmen."


def test_unterminated_thinking_yields_nothing():
    assert run(["<think>Budget reicht nicht"]) == ""
    assert strip_thinking("<think>a</think> Text") == "Text"
    assert strip_thinking("Text <think>abgebrochen") == "Text"
