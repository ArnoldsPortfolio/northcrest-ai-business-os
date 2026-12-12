# ADR 0014: Safe defaults for the open settings

Date: 2026-12-12
Status: Accepted until Arnold changes the config

Arnold told the build to use the safe defaults already written in the design. Each one is tenant config, not a hard-coded law.

| Setting | Default | Where |
|---|---|---|
| Recording | Off until a disclosure exists that is not the placeholder | `config.recording_enabled` |
| Quiet hours | 21:00–08:00 in the tenant timezone | `config.quiet_hours` |
| Telephony and SMS | Mock adapter, vendor spend zero | `config.telephony`, `config.vendor_spend_cents` |
| Technician money | Invoice totals and margins hidden | `technicians_see_invoice_totals: false` and the API redaction |
| Legal sentences | The placeholder marker. Not shown to customers as policy | `config.disclosure` and the settings screen |

Changing any of these is a settings edit or a later ADR. It is not a schema rewrite.
