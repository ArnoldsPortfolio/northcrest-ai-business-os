import type {
  Automations,
  AuditItem,
  CaptureInput,
  Cash,
  Dashboard,
  NewInvoiceInput,
  Payable,
  PayableEdit,
  PayableResult,
  PaymentInput,
  ReceivableEdit,
  ReceivableResult,
  Receivable,
  RecurringInput,
  Recurring,
  ResolveInput,
  ReviewItem,
  Sources,
  PayableDetail,
  ReceivableDetail,
} from "./types";

export interface BillingPort {
  dashboard(): Promise<Dashboard>;
  receivables(): Promise<Receivable[]>;
  receivable(id: string): Promise<ReceivableDetail>;
  payables(): Promise<Payable[]>;
  payable(id: string): Promise<PayableDetail>;
  cash(days: number): Promise<Cash>;
  review(): Promise<ReviewItem[]>;
  sources(): Promise<Sources>;
  automations(): Promise<Automations>;
  audit(): Promise<AuditItem[]>;

  createInvoice(input: NewInvoiceInput): Promise<ReceivableResult>;
  updateInvoice(id: string, edit: ReceivableEdit): Promise<ReceivableResult>;
  sendInvoice(id: string, onlinePayment: boolean): Promise<ReceivableResult>;
  remind(id: string): Promise<ReceivableResult>;
  recordPayment(id: string, input: PaymentInput): Promise<ReceivableResult>;
  dispute(id: string, reason: string): Promise<ReceivableResult>;
  resolveDispute(id: string, input: ResolveInput): Promise<ReceivableResult>;
  setReminders(id: string, on: boolean): Promise<ReceivableResult>;
  reconcile(paymentId: string, invoiceId: string): Promise<ReceivableResult>;

  capture(input: CaptureInput): Promise<PayableResult>;
  updatePayable(id: string, edit: PayableEdit): Promise<PayableResult>;
  submit(id: string): Promise<PayableResult>;
  approve(id: string): Promise<PayableResult>;
  schedule(id: string, scheduledFor: string): Promise<PayableResult>;
  markPaid(id: string, paidOn?: string): Promise<PayableResult>;
  block(id: string, reason: string): Promise<PayableResult>;
  unblock(id: string, note: string): Promise<PayableResult>;
  match(id: string, spendRecordId: string | null): Promise<PayableResult>;
  reviewFlag(id: string, flag: "duplicate" | "mismatch", note: string): Promise<PayableResult>;

  createRecurring(input: RecurringInput): Promise<{ message: string; recurring: Recurring[] }>;
  setRecurring(id: string, active: boolean): Promise<{ message: string; recurring: Recurring[] }>;
  saveAutomations(patch: Record<string, unknown>): Promise<Automations>;
  runAutomations(): Promise<Automations & { message: string; result: Automations["lastRun"] }>;
}
