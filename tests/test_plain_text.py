from northcrest_assistant.live_turn import LiveTurn, ScriptedTokens
from northcrest_assistant.plain_text import STYLE_RULE, is_divider, strip_dividers, strip_dividers_stream


def streamed(parts):
    return "".join(strip_dividers_stream(iter(parts)))


def test_divider_lines_are_found():
    for line in ("---", "- - -", "-----\n", "***", "___", "\u2014\u2014\u2014", "\u2e3b", "  ---  "):
        assert is_divider(line), line
    for line in ("- bullet", "well-known", "a \u2014 b", "| --- | --- |", "--flag", "2 - 1"):
        assert not is_divider(line), line


def test_dashes_inside_sentences_stay():
    text = "Call him \u2014 he is hot.\n\n- one\n- two\n\nPay 9\u201311 am, well-known"
    assert strip_dividers(text) == text
    assert streamed([text]) == text


def test_dividers_between_paragraphs_go():
    assert strip_dividers("First.\n\n---\n\nSecond.") == "First.\n\n\nSecond."
    assert strip_dividers("A\n\u2e3b\nB") == "A\nB"


def test_stream_split_anywhere():
    full = "First.\n\n---\n\nSecond \u2014 ok.\n- item\n"
    want = "First.\n\n\nSecond \u2014 ok.\n- item\n"
    for size in (1, 2, 3, 5, 7):
        pieces = [full[i : i + size] for i in range(0, len(full), size)]
        assert streamed(pieces) == want, size
    assert streamed(["-", "--\nHi"]) == "Hi"
    assert streamed(["- ", "item"]) == "- item"
    assert streamed(["done\n", "---"]) == "done\n"


def test_prompt_carries_style_rule():
    seen = []

    class Spy(ScriptedTokens):
        def stream(self, messages):
            seen.append(messages[0]["content"])
            yield from super().stream(messages)

    turn = LiveTurn(None, Spy(("ok",)), lambda _t: [])
    list(turn._deltas([], "hi"))
    assert STYLE_RULE in seen[0]
    assert "casually professional" in seen[0]


def test_every_model_prompt_bans_the_word_please() -> None:
    from northcrest_assistant import actions
    from northcrest_assistant.plain_text import NO_PLEASE_RULE, TONE_RULE
    from northcrest_assistant.suggestions import followups

    assert "please" in NO_PLEASE_RULE.lower() and NO_PLEASE_RULE in TONE_RULE and NO_PLEASE_RULE in STYLE_RULE
    assert NO_PLEASE_RULE in actions._ASK and NO_PLEASE_RULE in followups._ASK


def test_the_phone_receptionist_never_says_please() -> None:
    import inspect

    from northcrest_sales import voice

    assert "please" not in inspect.getsource(voice).lower()
