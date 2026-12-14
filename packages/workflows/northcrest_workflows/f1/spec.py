"""F1 steps and edges, copied from the diagram spec. Node ids are the LangGraph names."""

from northcrest_workflows.graph_build import Step

# s->n1, n1->n2, n2->d1, d1 Yes->d2 No->x1, x1->e1,
# d2 Yes->n3 No->n4, n3->f4a, n4->d3,
# d3 Yes->f3 No->d4, d4 Yes->f2 No->n5, n5->f2b
F1_STEPS: tuple[Step, ...] = (
    Step("s", "start", "Lead signal: ad, web form, call, referral, walk-in", next_id="n1"),
    Step("n1", "action", "Normalize payload, tag source, campaign, referral code", "Intake Agent", "LeadSourcePort", next_id="n2"),
    Step("n2", "action", "Resolve tenant from number, form key or webhook secret", "Supervisor", "TenancyPort", next_id="d1"),
    Step("d1", "decision", "tenant found?", branches=(("No", "x1"), ("Yes", "d2"))),
    Step("x1", "action", "Reject, log, alert platform", "Escalation Agent", "NotifyPort", next_id="e1"),
    Step("e1", "end", "End: rejected", terminal_status="rejected"),
    Step("d2", "decision", "duplicate of open lead?", branches=(("Yes", "n3"), ("No", "n4"))),
    Step("n3", "action", "Merge into existing contact, add note", "CRM Sync Agent", "CrmPort", next_id="f4a"),
    Step("f4a", "handoff", "F4 Qualification (re-score)", handoff_target="F4", handoff_reason="re_score", channel="rescore"),
    Step("n4", "action", "Create contact and lead, idempotent on external_id", "CRM Sync Agent", "CrmPort", next_id="d3"),
    Step("d3", "decision", "live call in progress?", branches=(("Yes", "f3"), ("No", "d4"))),
    Step("f3", "handoff", "F3 Inbound call handling", handoff_target="F3", handoff_reason="live_call", channel="voice"),
    Step("d4", "decision", "SMS consent on file?", branches=(("Yes", "f2"), ("No", "n5"))),
    Step("f2", "handoff", "F2 Speed-to-lead (SMS)", handoff_target="F2", handoff_reason="sms", channel="sms"),
    Step("n5", "action", "Email-only path, flag no SMS consent", "Follow-up Agent", "ConsentPort", next_id="f2b"),
    Step("f2b", "handoff", "F2 Speed-to-lead (email)", handoff_target="F2", handoff_reason="email", channel="email"),
)

F1_NODE_IDS = tuple(step.id for step in F1_STEPS)
