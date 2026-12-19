import { api } from "@/lib/api";
import type { BillingPort } from "../ports";
import type {
  AuditItem,
  Automations,
  BankBoard,
  BankKind,
  BankResult,
  Budget,
  Cash,
  ComplianceInput,
  ComplianceItem,
  Dashboard,
  ExpenseBoard,
  ExpenseDetail,
  ExpenseEdit,
  ExpenseInput,
  ExpenseResult,
  Payable,
  PayableDetail,
  PayableResult,
  Receivable,
  ReceivableDetail,
  ReceivableResult,
  Recurring,
  ReviewItem,
  Sources,
} from "../types";

type RequestFn = <T>(path: string, init?: RequestInit) => Promise<T>;

const camelKey = (key: string) => key.replace(/_([a-z])/g, (_, letter: string) => letter.toUpperCase());
const snakeKey = (key: string) => key.replace(/[A-Z]/g, (letter) => `_${letter.toLowerCase()}`);

// Reason counts are keyed by flag name. Those names stay as the server sends them.
const KEEP_KEYS = new Set(["reasons"]);

export function camel(value: unknown, parent = ""): unknown {
  if (Array.isArray(value)) return value.map((item) => camel(item, parent));
  if (value && typeof value === "object") {
    if (KEEP_KEYS.has(parent)) return value;
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [camelKey(key), camel(item, key)]));
  }
  return value;
}

export function snake(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(snake);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [snakeKey(key), snake(item)]));
  }
  return value;
}

export class ApiBillingAdapter implements BillingPort {
  constructor(private readonly request: RequestFn = api) {}

  private async get<T>(path: string): Promise<T> {
    return camel(await this.request<unknown>(`v1/billing/${path}`)) as T;
  }

  private async send<T>(path: string, body?: unknown, method = "POST"): Promise<T> {
    const init: RequestInit = { method };
    if (body !== undefined) init.body = JSON.stringify(snake(body));
    return camel(await this.request<unknown>(`v1/billing/${path}`, init)) as T;
  }

  dashboard = () => this.get<Dashboard>("dashboard");
  async receivables() {
    return (await this.get<{ items: Receivable[] }>("receivables")).items;
  }
  async audit() {
    return (await this.get<{ items: AuditItem[] }>("audit")).items;
  }
  expenses = () => this.get<ExpenseBoard>("expenses");
  expense = (id: string) => this.get<ExpenseDetail>(`expenses/${id}`);
  async budgets() {
    return (await this.get<{ items: Budget[] }>("budgets")).items;
  }
  async compliance() {
    return (await this.get<{ items: ComplianceItem[] }>("compliance")).items;
  }
  bank = () => this.get<BankBoard>("bank");
  importBank = (text: string) => this.send<BankResult>("bank/import", { text });
  matchBank = (id: string, kind: BankKind, recordId: string) => this.send<BankResult>(`bank/${id}/match`, { kind, recordId });
  unmatchBank = (id: string) => this.send<BankResult>(`bank/${id}/unmatch`);
  ignoreBank = (id: string, note: string) => this.send<BankResult>(`bank/${id}/ignore`, { note });
  createExpense = (input: ExpenseInput) => this.send<ExpenseResult>("expenses", input);
  updateExpense = (id: string, edit: ExpenseEdit) => this.send<ExpenseResult>(`expenses/${id}`, edit, "PATCH");
  approveExpense = (id: string) => this.send<ExpenseResult>(`expenses/${id}/approve`);
  rejectExpense = (id: string, note: string) => this.send<ExpenseResult>(`expenses/${id}/reject`, { note });
  saveBudgets = (items: Budget[]) => this.send<{ message: string; items: Budget[] }>("budgets", { items }, "PUT");
  addCompliance = (input: ComplianceInput) => this.send<{ message: string; items: ComplianceItem[] }>("compliance", input);
  completeCompliance = (id: string, done: boolean) =>
    this.send<{ message: string; items: ComplianceItem[] }>(`compliance/${id}/done`, { done });
  receivable = (id: string) => this.get<ReceivableDetail>(`receivables/${id}`);
  async payables() {
    return (await this.get<{ items: Payable[] }>("payables")).items;
  }
  payable = (id: string) => this.get<PayableDetail>(`payables/${id}`);
  cash = (days: number) => this.get<Cash>(`cash?days=${days}`);
  async review() {
    return (await this.get<{ items: ReviewItem[] }>("review")).items;
  }
  sources = () => this.get<Sources>("sources");
  automations = () => this.get<Automations>("automations");

  createInvoice: BillingPort["createInvoice"] = (input) => this.send<ReceivableResult>("receivables", input);
  updateInvoice: BillingPort["updateInvoice"] = (id, edit) => this.send<ReceivableResult>(`receivables/${id}`, edit, "PATCH");
  sendInvoice: BillingPort["sendInvoice"] = (id, onlinePayment) => this.send<ReceivableResult>(`receivables/${id}/send`, { onlinePayment });
  remind: BillingPort["remind"] = (id) => this.send<ReceivableResult>(`receivables/${id}/remind`);
  recordPayment: BillingPort["recordPayment"] = (id, input) => this.send<ReceivableResult>(`receivables/${id}/payments`, input);
  dispute: BillingPort["dispute"] = (id, reason) => this.send<ReceivableResult>(`receivables/${id}/dispute`, { reason });
  resolveDispute: BillingPort["resolveDispute"] = (id, input) => this.send<ReceivableResult>(`receivables/${id}/resolve`, input);
  setReminders: BillingPort["setReminders"] = (id, on) => this.send<ReceivableResult>(`receivables/${id}/reminders`, { on });
  reconcile: BillingPort["reconcile"] = (paymentId, invoiceId) =>
    this.send<ReceivableResult>(`payments/${paymentId}/reconcile`, { invoiceId });

  capture: BillingPort["capture"] = (input) => this.send<PayableResult>("payables", input);
  updatePayable: BillingPort["updatePayable"] = (id, edit) => this.send<PayableResult>(`payables/${id}`, edit, "PATCH");
  submit: BillingPort["submit"] = (id) => this.send<PayableResult>(`payables/${id}/submit`);
  approve: BillingPort["approve"] = (id) => this.send<PayableResult>(`payables/${id}/approve`);
  schedule: BillingPort["schedule"] = (id, scheduledFor) => this.send<PayableResult>(`payables/${id}/schedule`, { scheduledFor });
  markPaid: BillingPort["markPaid"] = (id, paidOn) => this.send<PayableResult>(`payables/${id}/paid`, paidOn ? { paidOn } : {});
  block: BillingPort["block"] = (id, reason) => this.send<PayableResult>(`payables/${id}/block`, { reason });
  unblock: BillingPort["unblock"] = (id, note) => this.send<PayableResult>(`payables/${id}/unblock`, { note });
  match: BillingPort["match"] = (id, spendRecordId) => this.send<PayableResult>(`payables/${id}/match`, { spendRecordId });
  reviewFlag: BillingPort["reviewFlag"] = (id, flag, note) => this.send<PayableResult>(`payables/${id}/review`, { flag, note });

  createRecurring: BillingPort["createRecurring"] = (input) => this.send<{ message: string; recurring: Recurring[] }>("recurring", input);
  setRecurring: BillingPort["setRecurring"] = (id, active) =>
    this.send<{ message: string; recurring: Recurring[] }>(`recurring/${id}/active`, { active });
  saveAutomations: BillingPort["saveAutomations"] = (patch) => this.send<Automations>("automations", patch, "PUT");
  runAutomations: BillingPort["runAutomations"] = () => this.send("automations/run");
}
