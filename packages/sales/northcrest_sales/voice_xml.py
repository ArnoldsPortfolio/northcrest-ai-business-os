"""TwiML for the phone receptionist. SignalWire speaks it. This module does not decide policy."""

from xml.sax.saxutils import escape

BASE = "/v1/webhooks/signalwire/voice"
VOICE = "Polly.Joanna"


def say(text: str) -> str:
    return f'<Say voice="{VOICE}">{escape(text)}</Say>'


def response(*parts: str) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(parts) + "</Response>"


def gather(prompt: str, action: str = f"{BASE}/turn") -> str:
    spoken = say(prompt)
    return f'<Gather input="speech" action="{action}" method="POST" speechTimeout="auto" timeout="6" language="en-US">{spoken}</Gather>'


def no_input() -> str:
    return f'<Redirect method="POST">{BASE}/turn</Redirect>'


def hangup(prompt: str) -> str:
    return response(say(prompt), "<Hangup/>")


def lost() -> str:
    return hangup("Sorry, we lost the connection. Call again.")
