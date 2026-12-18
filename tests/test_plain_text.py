from northcrest_assistant.live_turn import LiveTurn, ScriptedTokens
from northcrest_assistant.plain_text import STYLE_RULE, undash, undash_stream


def joined(parts):
    return "".join(undash_stream(iter(parts)))


def test_whole_text():
    assert undash("Call him \u2014 he is hot") == "Call him, he is hot"
    assert undash("9\u201311 am") == "9, 11 am"
    assert undash("one -- two") == "one, two"
    assert undash("| --- | --- |\n---") == "| --- | --- |\n---"
    assert undash("well-known") == "well-known"


def test_stream_split_across_pieces():
    assert joined(["Call him", " \u2014", " he is", " hot"]) == "Call him, he is hot"
    assert joined(["a ", "\u2014", " b"]) == "a, b"
    assert joined(["a -", "- b"]) == "a, b"
    assert joined(["plain text only"]) == "plain text only"
    assert joined(["- bullet", "\n- bullet"]) == "- bullet\n- bullet"


def test_prompt_carries_style_rule():
    seen = []

    class Spy(ScriptedTokens):
        def stream(self, messages):
            seen.append(messages[0]["content"])
            yield from super().stream(messages)

    turn = LiveTurn(None, Spy(("ok",)), lambda _t: [])
    list(turn._deltas([], "hi"))
    assert STYLE_RULE in seen[0]
