"""The per-company engine switch and its fallback. A failing or silent new receptionist never leaves a caller with silence."""

from northcrest_sales.voice import VoiceService


class _Runtime:
    def __init__(self, reply="<Response><Say>new</Say></Response>", boom=False):
        self.reply, self.boom, self.calls = reply, boom, 0

    def answer(self, sid, caller, to):
        self.calls += 1
        if self.boom:
            raise RuntimeError("stream failed")
        return self.reply


def _service(runtime):
    return VoiceService(store=None, intake=None, cascade=runtime)


def test_gather_engine_never_touches_the_runtime():
    runtime = _Runtime()
    assert _service(runtime)._try_cascade({"engine": "gather"}, "CA1", "+1", "+2") is None
    assert runtime.calls == 0


def test_cascade_engine_uses_the_runtime_answer():
    runtime = _Runtime()
    assert _service(runtime)._try_cascade({"engine": "cascade"}, "CA1", "+1", "+2") == runtime.reply


def test_a_runtime_error_falls_back_to_gather():
    assert _service(_Runtime(boom=True))._try_cascade({"engine": "cascade"}, "CA1", "+1", "+2") is None


def test_an_empty_runtime_answer_falls_back_to_gather():
    assert _service(_Runtime(reply="  "))._try_cascade({"engine": "cascade"}, "CA1", "+1", "+2") is None


def test_no_runtime_connected_falls_back_to_gather():
    assert _service(None)._try_cascade({"engine": "cascade"}, "CA1", "+1", "+2") is None
