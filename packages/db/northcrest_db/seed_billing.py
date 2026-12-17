"""Fictional invoice work for the Summit Peak demo company: customers, suppliers, purchase orders, and one recurring plan."""

from decimal import Decimal

from northcrest_db.repositories import ContactRepository

_CUSTOMERS = (
    ("Dana Whitfield", "7025550211", "dana.whitfield@example.com", "ext-dana"),
    ("Elena Marsh", "7025550222", "elena.marsh@example.com", "ext-elena"),
    ("Greg Lindqvist", "7025550233", "greg.lindqvist@example.com", "ext-greg"),
)

# (supplier, number, amount, due offset, received offset, status, po_number, block_reason, approved, scheduled offset, paid offset)
_SUPPLIER_INVOICES = (
    ("Cascade Supply Co.", "INV-8841", "1284.50", 4, -2, "awaiting_approval", "PO-2041", "", False, None, None),
    ("Cascade Supply Co.", "INV-8855", "2310.00", 20, -1, "scheduled", "", "", True, 20, None),
    ("Redline Parts Wholesale", "RP-5521", "742.10", -3, -12, "awaiting_approval", "", "", False, None, None),
    ("Redline Parts Wholesale", "RP-5521", "742.10", -3, -1, "received", "", "", False, None, None),
    ("Northwind Fuel & Fleet", "NF-3310", "389.00", 6, -3, "awaiting_approval", "PO-2050", "", False, None, None),
    ("Cascade Supply Co.", "INV-8860", "150.00", 9, -4, "blocked", "", "Wrong ship-to address. Waiting on a credit memo.", False, None, None),
    ("Northwind Fuel & Fleet", "NF-3301", "356.00", -6, -20, "paid", "", "", True, None, -5),
    ("Harbor Tool Rental", "", "220.00", None, 0, "received", "", "", False, None, None),
    ("Redline Parts Wholesale", "RP-5190", "298.00", -70, -88, "paid", "", "", True, None, -72),
    ("Redline Parts Wholesale", "RP-5302", "315.40", -41, -58, "paid", "", "", True, None, -43),
    ("Cascade Supply Co.", "INV-8702", "1190.00", -52, -75, "paid", "", "", True, None, -50),
    ("Northwind Fuel & Fleet", "NF-3188", "342.00", -33, -50, "paid", "", "", True, None, -30),
)  # fmt: skip

_SPEND = (
    ("purchase_order", "Cascade Supply Co.", "PO-2041", "1284.50"),
    ("purchase_order", "Northwind Fuel & Fleet", "PO-2050", "412.00"),
    ("expense", "Redline Parts Wholesale", "EXP-118", "742.10"),
)


def seed_billing(conn, owner_id: str) -> None:
    contacts = ContactRepository(conn)
    ids = [contacts.insert(name, phone, email, ext)["id"] for name, phone, email, ext in _CUSTOMERS]
    dana, elena, greg = ids
    _customer_invoices(conn, owner_id, dana, elena, greg)
    spend = {number: _spend(conn, kind, supplier, number, amount) for kind, supplier, number, amount in _SPEND}
    for row in _SUPPLIER_INVOICES:
        _supplier_invoice(conn, owner_id, spend, row)
    conn.execute(
        """
        INSERT INTO recurring_invoices (tenant_id, contact_id, title, amount, cadence, next_on, net_days, created_by)
        VALUES (app_tenant(), %s, 'Maintenance plan', 59.00, 'monthly', CURRENT_DATE + 12, 14, %s)
        """,
        (dana, owner_id),
    )
    _finance(conn, owner_id)


def _customer_invoices(conn, owner_id: str, dana: str, elena: str, greg: str) -> None:
    _invoice(conn, owner_id, "INV-1101", dana, "Furnace tune-up, two units", "sent", "640.00", "640.00", -9, viewed=True)
    partial = _invoice(conn, owner_id, "INV-1102", elena, "Mini-split install", "partially_paid", "4200.00", "2700.00", 5)
    _payment(conn, partial, "1500.00", "succeeded", "deposit", "card")
    failed = _invoice(conn, owner_id, "INV-1103", greg, "Water heater flush", "sent", "185.00", "185.00", 3)
    _payment(conn, failed, "185.00", "failed", "payment", "card")
    _invoice(
        conn, owner_id, "INV-1104", dana, "Emergency call-out", "disputed", "350.00", "350.00", -2, dispute="The customer says the visit was under an hour."
    )
    _invoice(conn, owner_id, "INV-1105", elena, "Duct cleaning", "sent", "380.00", "380.00", None)
    _invoice(conn, owner_id, "INV-1106", greg, "Spring AC check", "draft", "129.00", "129.00", 14)
    history = (
        # number, customer, title, total, issued days ago, net days, days after the due date it was paid
        ("INV-1081", dana, "Boiler service", "980.00", 88, 14, 22),
        ("INV-1089", dana, "Thermostat swap", "540.00", 61, 14, 17),
        ("INV-1092", elena, "Filter plan, annual", "620.00", 75, 14, -1),
        ("INV-1095", elena, "Duct repair", "1450.00", 49, 14, 2),
        ("INV-1097", greg, "Drain clearing", "260.00", 38, 14, 6),
        ("INV-1099", greg, "Water softener", "780.00", 24, 14, 4),
    )
    for number, contact, title, total, ago, net, late in history:
        _past_invoice(conn, owner_id, (number, contact, title, total), ago, net, late)


def _past_invoice(conn, owner_id: str, fields: tuple, ago: int, net: int, late: int) -> None:
    number, contact, title, total = fields
    conn.execute(
        """
        INSERT INTO invoices (tenant_id, contact_id, number, title, status, total_amount, balance_amount, due_on, issued_on, sent_at, paid_at, owner_user_id)
        VALUES (app_tenant(), %s, %s, %s, 'paid', %s, 0, CURRENT_DATE - %s::int + %s::int, CURRENT_DATE - %s::int,
                now() - make_interval(days => %s::int), now() - make_interval(days => %s::int) + make_interval(days => %s::int + %s::int), %s)
        """,
        (contact, number, title, Decimal(total), ago, net, ago, ago, ago, net, late, owner_id),
    )


def _invoice(conn, owner_id: str, number: str, contact: str, title: str, status: str, total: str, balance: str, due: int | None, **extra) -> str:
    row = conn.execute(
        """
        INSERT INTO invoices (
          tenant_id, contact_id, number, title, status, total_amount, balance_amount, due_on, issued_on, sent_at, viewed_at,
          dispute_reason, owner_user_id)
        VALUES (app_tenant(), %s, %s, %s, %s, %s, %s, CASE WHEN %s::int IS NULL THEN NULL ELSE CURRENT_DATE + %s::int END, CURRENT_DATE - 10,
                CASE WHEN %s = 'draft' THEN NULL ELSE now() - interval '10 days' END, CASE WHEN %s THEN now() - interval '8 days' ELSE NULL END, %s, %s)
        RETURNING id
        """,
        (contact, number, title, status, Decimal(total), Decimal(balance), due, due, status, bool(extra.get("viewed")), extra.get("dispute"), owner_id),
    ).fetchone()
    return str(row["id"])


def _payment(conn, invoice_id: str, amount: str, status: str, kind: str, method: str) -> None:
    conn.execute(
        """
        INSERT INTO payments (tenant_id, invoice_id, amount, status, kind, method, received_on)
        VALUES (app_tenant(), %s, %s, %s, %s, %s, CURRENT_DATE - 6)
        """,
        (invoice_id, Decimal(amount), status, kind, method),
    )


def _spend(conn, kind: str, supplier: str, number: str, amount: str) -> str:
    row = conn.execute(
        "INSERT INTO spend_records (tenant_id, kind, supplier_name, number, amount) VALUES (app_tenant(), %s, %s, %s, %s) RETURNING id",
        (kind, supplier, number, Decimal(amount)),
    ).fetchone()
    return str(row["id"])


def _supplier_invoice(conn, owner_id: str, spend: dict, row: tuple) -> None:
    supplier, number, amount, due, received, status, po, block, approved, scheduled, paid = row
    conn.execute(
        """
        INSERT INTO supplier_invoices (
          tenant_id, supplier_name, number, amount, due_on, received_on, status, source, approver_user_id, approved_at, approved_by,
          scheduled_for, paid_on, po_number, spend_record_id, block_reason)
        VALUES (app_tenant(), %s, %s, %s, CASE WHEN %s::int IS NULL THEN NULL ELSE CURRENT_DATE + %s::int END, CURRENT_DATE + %s::int, %s, %s, %s,
                CASE WHEN %s THEN now() - interval '1 day' ELSE NULL END, CASE WHEN %s THEN %s::uuid ELSE NULL END,
                CASE WHEN %s::int IS NULL THEN NULL ELSE CURRENT_DATE + %s::int END, CASE WHEN %s::int IS NULL THEN NULL ELSE CURRENT_DATE + %s::int END,
                %s, %s, %s)
        """,
        (
            supplier, number, Decimal(amount), due, due, received, status, "email" if not number else "upload", owner_id, approved, approved, owner_id,
            scheduled, scheduled, paid, paid, po, spend.get(po), block,
        ),
    )  # fmt: skip


# vendor, description, amount, category, days ago, status, job (an invoice number, or None)
_EXPENSES = (
    ("Ridgeline Hardware", "Fittings and copper line", "186.40", "Materials", 4, "approved", "INV-1102"),
    ("Ridgeline Hardware", "Furnace igniter and filters", "96.20", "Materials", 12, "approved", "INV-1101"),
    ("Ridgeline Hardware", "Duct and sealant", "410.55", "Materials", 38, "approved", "INV-1095"),
    ("Ridgeline Hardware", "Pipe and fittings", "380.00", "Materials", 68, "approved", "INV-1081"),
    ("Summit Fuel Card", "Van fuel", "212.75", "Fuel & vehicles", 6, "approved", None),
    ("Summit Fuel Card", "Van fuel", "198.30", "Fuel & vehicles", 36, "approved", None),
    ("Summit Fuel Card", "Van fuel", "205.10", "Fuel & vehicles", 66, "approved", None),
    ("Pinecrest Software", "Scheduling software", "79.00", "Software", 9, "approved", None),
    ("Pinecrest Software", "Scheduling software", "79.00", "Software", 40, "approved", None),
    ("Pinecrest Software", "Scheduling software", "79.00", "Software", 70, "approved", None),
    ("Trailhead Tools", "Impact driver set", "640.00", "Tools & equipment", 2, "submitted", None),
    ("Mesa Marketing", "Yard signs", "150.00", "Marketing", 3, "submitted", None),
)  # fmt: skip

_BUDGETS = (
    ("Materials", "800.00", 80),
    ("Fuel & vehicles", "450.00", 80),
    ("Tools & equipment", "400.00", 80),
    ("Software", "100.00", 90),
    ("Marketing", "300.00", 80),
)

# title, kind, days from today, note
_COMPLIANCE = (
    ("Sales tax filing", "tax", -3, "Placeholder date. Confirm the real date with your accountant."),
    ("General liability insurance renewal", "insurance", 9, "Placeholder date. Check your policy."),
    ("Quarterly estimated tax payment", "tax", 20, "Placeholder date. Confirm the amount and date with your accountant."),
    ("Contractor license renewal", "license", 45, "Placeholder date. Check your license."),
)  # fmt: skip


def _finance(conn, owner_id: str) -> None:
    jobs = {row["number"]: row for row in conn.execute("SELECT id, number, contact_id FROM invoices WHERE number IS NOT NULL").fetchall()}
    for vendor, description, amount, category, ago, status, number in _EXPENSES:
        job = jobs.get(number or "")
        conn.execute(
            """
            INSERT INTO expenses (
              tenant_id, spent_on, vendor, description, amount, category, status, contact_id, invoice_id, submitted_by, decided_by, decided_at)
            VALUES (app_tenant(), CURRENT_DATE - %s::int, %s, %s, %s, %s, %s, %s, %s, %s,
                    CASE WHEN %s = 'approved' THEN %s::uuid ELSE NULL END, CASE WHEN %s = 'approved' THEN now() ELSE NULL END)
            """,
            (
                ago,
                vendor,
                description,
                Decimal(amount),
                category,
                status,
                job["contact_id"] if job else None,
                job["id"] if job else None,
                owner_id,
                status,
                owner_id,
                status,
            ),
        )
    for category, amount, alert in _BUDGETS:
        conn.execute(
            "INSERT INTO budgets (tenant_id, category, monthly_amount, alert_at_pct) VALUES (app_tenant(), %s, %s, %s)", (category, Decimal(amount), alert)
        )
    for title, kind, offset, note in _COMPLIANCE:
        conn.execute(
            "INSERT INTO compliance_items (tenant_id, title, kind, due_on, note, created_by) VALUES (app_tenant(), %s, %s, CURRENT_DATE + %s::int, %s, %s)",
            (title, kind, offset, note, owner_id),
        )
    conn.execute(
        """
        UPDATE supplier_invoices SET category = CASE supplier_name
          WHEN 'Cascade Supply Co.' THEN 'Materials' WHEN 'Redline Parts Wholesale' THEN 'Materials'
          WHEN 'Northwind Fuel & Fleet' THEN 'Fuel & vehicles' WHEN 'Harbor Tool Rental' THEN 'Tools & equipment' ELSE 'Other' END
        """
    )
    _terms_and_bank(conn)


_TERMS = (("INV-8855", "2.00", 10), ("NF-3310", "1.00", 10), ("INV-8841", "1.50", 15))

# posted days ago, description, amount, record kind, record number or vendor, reason
_BANK = (
    (3, "DEPOSIT ACH Dana Whitfield", "640.00", "invoice", "INV-1101", "Exact amount, and the only open record with it."),
    (3, "CHECK DEPOSIT 4471", "1500.00", "invoice", "INV-1102", "Exact amount, and the only open record with it."),
    (2, "ACH DEBIT Cascade Supply Co", "-2310.00", "bill", "INV-8855", "Exact amount, and the only open record with it."),
    (2, "CARD Ridgeline Hardware", "-96.20", "expense", "Ridgeline Hardware", "Exact amount, and the only open record with it."),
    (1, "ACH DEBIT Redline Parts", "-742.10", None, None, "No open record has exactly this amount."),
    (1, "MONTHLY ACCOUNT FEE", "-45.00", None, None, "No open record has exactly this amount."),
)  # fmt: skip


def _terms_and_bank(conn) -> None:
    for number, pct, days in _TERMS:
        conn.execute("UPDATE supplier_invoices SET discount_pct = %s, discount_days = %s WHERE number = %s", (Decimal(pct), days, number))
    lookups = {
        "invoice": "SELECT id FROM invoices WHERE number = %s AND deleted_at IS NULL LIMIT 1",
        "bill": "SELECT id FROM supplier_invoices WHERE number = %s AND deleted_at IS NULL LIMIT 1",
        "expense": "SELECT id FROM expenses WHERE vendor = %s AND amount = 96.20 AND deleted_at IS NULL LIMIT 1",
    }
    for ago, description, amount, kind, key, reason in _BANK:
        found = conn.execute(lookups[kind], (key,)).fetchone() if kind else None
        matched = found is not None
        conn.execute(
            """
            INSERT INTO bank_lines (tenant_id, posted_on, description, amount, status, match_kind, match_id, match_reason, matched_at)
            VALUES (app_tenant(), CURRENT_DATE - %s::int, %s, %s, %s, %s, %s, %s, CASE WHEN %s THEN now() END)
            """,
            (
                ago,
                description,
                Decimal(amount),
                "matched" if matched else "unmatched",
                kind if matched else None,
                found["id"] if found else None,
                reason,
                matched,
            ),
        )
