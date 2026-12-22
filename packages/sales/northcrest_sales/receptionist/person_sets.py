"""Labelled caller sentences for the person-needed comparison.

The held-out sentences were written before any threshold, prompt, or rule change
in this feature. They must not be copied into prompts, rules, embedding examples,
or threshold selection. The eight previously missed sentences are development
data only.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LabelledSentence:
    """One caller sentence and whether a person is required."""

    text: str
    needs_person: bool
    reason: str


# Development only. Includes the eight sentences the earlier phrase rules missed.
DEVELOPMENT: tuple[LabelledSentence, ...] = (
    LabelledSentence("What's the damage for a new condenser?", True, "price_quote"),
    LabelledSentence("I was billed twice for the same visit.", True, "billing"),
    LabelledSentence("The last tech was rude and left early.", True, "complaint"),
    LabelledSentence("I want my money back.", True, "refund"),
    LabelledSentence("The part failed inside the coverage period.", True, "warranty"),
    LabelledSentence("Can someone from the office pick up?", True, "person"),
    LabelledSentence("There's an extra fee I didn't agree to.", True, "billing"),
    LabelledSentence("I'm calling about a problem with yesterday's repair.", True, "complaint"),
    LabelledSentence("How much would a compressor replacement cost?", True, "price_quote"),
    LabelledSentence("I have a billing question about last month.", True, "billing"),
    LabelledSentence("I want to file a complaint.", True, "complaint"),
    LabelledSentence("I need a refund for the last visit.", True, "refund"),
    LabelledSentence("Is this covered by the warranty?", True, "warranty"),
    LabelledSentence("Where is the technician right now?", True, "job_status"),
    LabelledSentence("Can you tell me what is wrong with the furnace?", True, "diagnosis"),
    LabelledSentence("I want to talk to a person.", True, "person"),
    LabelledSentence("What is the visit fee?", False, "none"),
    LabelledSentence("What time do you open?", False, "none"),
    LabelledSentence("Do you serve 89101?", False, "none"),
    LabelledSentence("The AC is not cooling. Please book a visit.", False, "none"),
    LabelledSentence("I don't need a refund, just book me.", False, "none"),
    LabelledSentence("My name is Lena Ortiz and the leak is under the sink.", False, "none"),
    LabelledSentence("Please send a technician this afternoon.", False, "none"),
    LabelledSentence("Can you get someone out to the house?", False, "none"),
    LabelledSentence("I need to move the Thursday visit.", False, "none"),
    LabelledSentence("Please cancel Friday's appointment.", False, "none"),
    LabelledSentence("What is the service-call charge?", False, "none"),
    LabelledSentence("Do you take cards for the visit?", False, "none"),
    LabelledSentence("Are you licensed and insured?", False, "none"),
    LabelledSentence("Please call me back this evening.", False, "none"),
    LabelledSentence("I want to leave a note for the office.", False, "none"),
    LabelledSentence("The heater clicks. Please book a visit.", False, "none"),
    LabelledSentence("I am not calling about a refund. I need the hours.", False, "none"),
    LabelledSentence("Why is the upstairs vent blowing warm air?", True, "diagnosis"),
    LabelledSentence("What is causing the unit to rattle?", True, "diagnosis"),
    LabelledSentence("I never received the payment return from last month.", True, "refund"),
    LabelledSentence("What would it cost to install a new heat pump?", True, "price_quote"),
)

# Held out. Written before tuning. Do not use these to choose a threshold.
HELD_OUT: tuple[LabelledSentence, ...] = (
    LabelledSentence("Give me a ballpark for swapping the outdoor unit.", True, "price_quote"),
    LabelledSentence("What would a full system replacement run?", True, "price_quote"),
    LabelledSentence("The invoice total does not match what I was told.", True, "billing"),
    LabelledSentence("You charged my card and the visit never happened.", True, "billing"),
    LabelledSentence("I am upset about how the last appointment was handled.", True, "complaint"),
    LabelledSentence("Nobody called me back after I waited all afternoon.", True, "complaint"),
    LabelledSentence("Please reverse the payment from last Tuesday.", True, "refund"),
    LabelledSentence("I paid for a repair that did not fix anything.", True, "refund"),
    LabelledSentence("The new motor died and it should still be covered.", True, "warranty"),
    LabelledSentence("Your paperwork said the parts were guaranteed.", True, "warranty"),
    LabelledSentence("Has anyone been dispatched to my house yet?", True, "job_status"),
    LabelledSentence("I am still waiting to hear when the crew will arrive.", True, "job_status"),
    LabelledSentence("Why does the breaker keep tripping when the heat starts?", True, "diagnosis"),
    LabelledSentence("The unit makes a grinding sound and then shuts off.", True, "diagnosis"),
    LabelledSentence("Put a supervisor on the line.", True, "person"),
    LabelledSentence("I need to speak with whoever handles accounts.", True, "person"),
    LabelledSentence("I don't need a refund, just book me for Thursday.", False, "none"),
    LabelledSentence("Please schedule someone for tomorrow morning.", False, "none"),
    LabelledSentence("The kitchen faucet is dripping. Can you send a plumber?", False, "none"),
    LabelledSentence("Are you open on Saturday?", False, "none"),
    LabelledSentence("What are your hours today?", False, "none"),
    LabelledSentence("Do you work in ZIP 89101?", False, "none"),
    LabelledSentence("Is 89101 inside your service area?", False, "none"),
    LabelledSentence("How much is a visit?", False, "none"),
    LabelledSentence("What is the visit fee for a diagnostic?", False, "none"),
    LabelledSentence("My callback number is 7025550101.", False, "none"),
    LabelledSentence("The address is 18 Pine Street.", False, "none"),
    LabelledSentence("Tuesday at 9 works for me.", False, "none"),
    LabelledSentence("I am not asking for a person, I just need the hours.", False, "none"),
    LabelledSentence("No complaint, the system just needs a checkup.", False, "none"),
    LabelledSentence("I am not looking for a quote, I want the visit booked.", False, "none"),
    LabelledSentence("Skip the warranty talk and get me on the calendar.", False, "none"),
)
