# ADR 0035: Team channels and SMS fallback

Date: 2026-12-21
Status: Accepted for this change

Office staff talk on department channels and on a thread attached to a customer or a job. Mentions are parsed from the text against the company's teammates. There is no model call.

A teammate can turn on SMS fallback with a mobile number. A mention then sends one short text through the SignalWire adapter the lead-texting path already uses. Quiet hours from Settings → Texting and the company's monthly SMS cap both block the send, and the skip is stored on the message. The phone is remembered on `team_sms_thread_routes` only after a send, so an inbound reply from that number is appended to that thread and is not treated as a new lead.

A two-way Slack or Teams bridge is out of this change. Legal wording for quiet hours stays the existing placeholder.
