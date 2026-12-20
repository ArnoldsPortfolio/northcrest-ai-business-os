export type ReceivableState = "draft" | "sent" | "viewed" | "partially_paid" | "paid" | "overdue" | "disputed";
export type PayableState = "received" | "awaiting_approval" | "scheduled" | "paid" | "overdue" | "blocked";

export type FlagKey = "dispute" | "failed_payment" | "missing_info" | "approval_hold" | "duplicate" | "mismatch" | "blocked";
export type Flag = { key: FlagKey; label: string; detail: string };
export type NextAction = { key: string; label: string };

export type InvoiceEvent = { event: string; detail: string; automated: boolean; createdAt: string; actor: string | null };
export type PaymentKind = "deposit" | "partial" | "final" | "payment";
export type PaymentMethod = "card" | "bank" | "cash" | "check" | "other";
export type Payment = {
  id: string;
  amount: number;
  status: string;
  kind: string;
  method: string;
  note: string;
  receivedOn: string | null;
  createdAt: string;
};

export type Receivable = {
  id: string;
  number: string;
  title: string;
  customer: string;
  contactId: string | null;
  state: ReceivableState;
  total: number;
  balance: number;
  paid: number;
  dueOn: string | null;
  daysOverdue: number;
  dueSoon: boolean;
  owner: string;
  nextAction: NextAction;
  flags: Flag[];
  remindersOn: boolean;
  lastReminderAt: string | null;
  payLink: string | null;
  sentAt: string | null;
  issuedOn: string | null;
  paidOn: string | null;
};

export type ReceivableDetail = Receivable & { contactEmail: string; payments: Payment[]; events: InvoiceEvent[] };

export type Payable = {
  id: string;
  supplier: string;
  number: string;
  amount: number;
  dueOn: string | null;
  receivedOn: string | null;
  scheduledFor: string | null;
  paidOn: string | null;
  state: PayableState;
  status: string;
  approver: string;
  approved: boolean;
  approval: "approved" | "waiting" | "not requested";
  poNumber: string;
  matchedTo: string;
  blockReason: string;
  source: string;
  category: string;
  discountPct: number;
  discountDays: number;
  nextAction: NextAction;
  flags: Flag[];
  dueSoon: boolean;
  daysOverdue: number;
};

export type SpendRecord = {
  id: string;
  kind: "purchase_order" | "expense";
  supplierName: string;
  number: string;
  amount: number;
  spentOn: string;
};
export type PayableDetail = Payable & { notes: string; events: InvoiceEvent[]; matchOptions: SpendRecord[] };

export type CardTotal = { amount: number; count: number };
export type Cards = {
  outstanding: CardTotal & { invoiced: number; paid: number };
  overdue: CardTotal & { oldestDays: number };
  dueSoon: CardTotal & { from: string; to: string };
  payablesDue: CardTotal & { overdueAmount: number; to: string };
  needsAttention: { count: number; reasons: Record<string, number>; toReview: number };
};

export type FocusItem = {
  kind: "customer" | "supplier";
  id: string;
  number: string;
  who: string;
  amount: number;
  why: string;
  dueOn: string | null;
  owner: string;
  nextAction: NextAction;
  urgency: number;
};

export type CashItem = {
  kind: "customer" | "supplier";
  id: string;
  label: string;
  number: string;
  amount: number;
  on: string;
  held: boolean;
};
export type CashSide = { invoiced: number; paid: number; expected: number; items: CashItem[] };
export type CashDay = { date: string; incoming: CashSide; outgoing: CashSide };
export type Cash = {
  today: string;
  from: string;
  to: string;
  overdue: { incoming: CashSide; outgoing: CashSide };
  days: CashDay[];
  totals: { incomingExpected: number; outgoingExpected: number; incomingPaid: number; outgoingPaid: number; netExpected: number };
};

export type Dashboard = { today: string; cards: Cards; focus: FocusItem[]; reviewCount: number; cash: Cash };

export type MatchOption = { invoiceId: string; customer: string; number: string; balance: number };
export type ReviewItem = {
  kind: "customer" | "supplier" | "payment";
  id: string;
  number: string;
  who: string;
  amount: number;
  reason: string;
  label: string;
  detail: string;
  owner: string;
  suggestion: { verdict: "confident" | "ambiguous" | "none"; matches: MatchOption[]; receivedOn: string; open: MatchOption[] } | null;
};

export type Contact = { id: string; fullName: string; email: string };
export type BillableQuote = { id: string; title: string; totalAmount: number; contactId: string; contactName: string };
export type Person = { id: string; fullName: string; role: string };
export type Recurring = {
  id: string;
  contactId: string;
  contactName: string;
  title: string;
  amount: number;
  cadence: string;
  nextOn: string;
  netDays: number;
  active: boolean;
};
export type Sources = { contacts: Contact[]; quotes: BillableQuote[]; people: Person[]; recurring: Recurring[] };

export type AutomationKey = "reminders" | "recurring" | "capture" | "routing" | "matching" | "flagging" | "reconcile";
export type AutomationSettings = {
  reminders: { on: boolean; beforeDays: number[]; afterDays: number[] };
  recurring: { on: boolean };
  capture: { on: boolean };
  routing: { on: boolean; approverUserId: string | null; largeAmount: number; largeApproverUserId: string | null };
  matching: { on: boolean };
  flagging: { on: boolean };
  reconcile: { on: boolean };
};
export type AutomationItem = { key: AutomationKey; label: string; description: string; on: boolean; status: string };
export type RunResult = { reminders: number; recurringCreated: number; routed: number; matched: number; reconciled: number; ranAt: string };
export type Automations = { settings: AutomationSettings; people: Person[]; lastRun: RunResult | null; items: AutomationItem[] };

export type ReceivableResult = { message: string; invoice: ReceivableDetail };
export type PayableResult = { message: string; invoice: PayableDetail };

export type NewInvoiceInput = {
  quoteId?: string;
  contactId?: string;
  title?: string;
  amount?: number;
  netDays: number;
  sendNow: boolean;
  onlinePayment: boolean;
};
export type PaymentInput = { amount: number; kind: PaymentKind; method: PaymentMethod; receivedOn?: string; note?: string };
export type ResolveInput = { outcome: "keep" | "credit"; creditAmount?: number; note: string };
export type CaptureInput = {
  text?: string;
  supplierName?: string;
  number?: string;
  amount?: number;
  dueOn?: string;
  poNumber?: string;
  discountPct?: number;
  discountDays?: number;
};
export type RecurringInput = {
  contactId: string;
  title: string;
  amount: number;
  cadence: "weekly" | "monthly" | "quarterly";
  startOn: string;
  netDays: number;
};
export type ReceivableEdit = { dueOn?: string; contactId?: string; title?: string; amount?: number };
export type PayableEdit = {
  supplierName?: string;
  number?: string;
  amount?: number;
  dueOn?: string;
  poNumber?: string;
  category?: string;
  discountPct?: number;
  discountDays?: number;
};

export type ExpenseStatus = "submitted" | "approved" | "rejected";
export type Expense = {
  id: string;
  spentOn: string;
  vendor: string;
  description: string;
  amount: number;
  category: string;
  status: ExpenseStatus;
  source: "manual" | "receipt";
  contactId: string | null;
  contactName: string;
  invoiceId: string | null;
  invoiceNumber: string;
  submittedBy: string;
  decidedBy: string;
  decidedAt: string | null;
  rejectReason: string;
  ownerOnly: boolean;
};
export type ExpenseDetail = Expense & { receiptText: string; events: InvoiceEvent[] };
export type ExpenseBoard = { items: Expense[]; categories: string[]; ownerOnlyOver: number };
export type ExpenseInput = {
  text?: string;
  vendor?: string;
  amount?: number;
  spentOn?: string;
  category?: string;
  description?: string;
  invoiceId?: string | null;
  contactId?: string | null;
};
export type ExpenseEdit = Partial<Omit<ExpenseInput, "text">>;
export type ExpenseResult = { message: string; expense: ExpenseDetail };

export type Budget = { category: string; monthlyAmount: number; alertAtPct: number };
export type ComplianceKind = "tax" | "license" | "insurance" | "other";
export type ComplianceItem = {
  id: string;
  title: string;
  kind: ComplianceKind;
  dueOn: string;
  note: string;
  done: boolean;
  doneAt: string | null;
};
export type ComplianceInput = { title: string; kind: ComplianceKind; dueOn: string; note?: string };

export type BankStatus = "unmatched" | "matched" | "ignored";
export type BankKind = "invoice" | "bill" | "expense";
export type BankOption = { kind: BankKind; id: string; label: string; amount: number };
export type BankLine = {
  id: string;
  postedOn: string;
  description: string;
  amount: number;
  status: BankStatus;
  matchKind: BankKind | null;
  matchId: string | null;
  matchLabel: string;
  reason: string;
  byPerson: boolean;
  options: BankOption[];
};
export type BankSummary = { matched: number; unmatched: number; ignored: number; unmatchedIn: number; unmatchedOut: number };
export type BankBoard = { items: BankLine[]; summary: BankSummary };
export type BankImport = { added: number; matched: number; duplicates: number; skipped: { line: string; reason: string }[] };
export type BankResult = BankBoard & { message: string; result?: BankImport };

export type AuditItem = {
  event: string;
  detail: string;
  automated: boolean;
  createdAt: string;
  actor: string | null;
  kind: "customer" | "supplier" | "expense" | "budget" | "compliance" | "bank";
  subjectId: string;
  number: string;
  who: string;
};

export type Section =
  | "overview"
  | "customers"
  | "suppliers"
  | "cash"
  | "insights"
  | "forecast"
  | "expenses"
  | "profit"
  | "bank"
  | "tax"
  | "close"
  | "review"
  | "automations"
  | "controls"
  | "vendors";
export type ReceivableFilter = "all" | "open" | ReceivableState | "due_soon" | "attention";
export type PayableFilter = "all" | "open" | PayableState | "due_soon" | "attention";
