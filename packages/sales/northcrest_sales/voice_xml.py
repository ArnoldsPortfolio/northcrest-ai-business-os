"""TwiML for the phone receptionist. Spoken markup comes from VoiceService._line."""

from northcrest_sales.receptionist_speech import say_markup

BASE = "/v1/webhooks/signalwire/voice"


def response(*parts: str) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(parts) + "</Response>"


def gather(spoken: str, action: str = f"{BASE}/turn") -> str:
    return f'<Gather input="speech" action="{action}" method="POST" speechTimeout="auto" timeout="6" language="en-US">{spoken}</Gather>'


def no_input() -> str:
    return f'<Redirect method="POST">{BASE}/turn</Redirect>'


def hangup(spoken: str) -> str:
    return response(spoken, "<Hangup/>")


def lost() -> str:
    return hangup(say_markup("Sorry, we lost the connection. Call again."))
