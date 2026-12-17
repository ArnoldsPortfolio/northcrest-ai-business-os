"""QuickBooks Online OAuth and a push of invoices and their payments.

Needs QUICKBOOKS_CLIENT_ID and QUICKBOOKS_CLIENT_SECRET (QUICKBOOKS_ENV=sandbox for tests).

Your books stay yours: this only adds a customer, an invoice and, once paid, a payment. It never edits or deletes anything in QuickBooks.
"""

import os
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from northcrest_adapters.oauth_http import ConnectorError, get_json, post_form, post_json

NAME = "QuickBooks"
AUTHORIZE = "https://appcenter.intuit.com/connect/oauth2"
TOKEN = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
MINOR = "70"


@dataclass(frozen=True)
class Config:
    client_id: str
    client_secret: str
    redirect_uri: str
    sandbox: bool

    @classmethod
    def from_env(cls, base_url: str) -> "Config | None":
        client_id, secret = os.environ.get("QUICKBOOKS_CLIENT_ID", "").strip(), os.environ.get("QUICKBOOKS_CLIENT_SECRET", "").strip()
        if not (client_id and secret and base_url):
            return None
        sandbox = os.environ.get("QUICKBOOKS_ENV", "production").strip().lower() == "sandbox"
        return cls(client_id, secret, f"{base_url.rstrip('/')}/v1/connections/quickbooks/callback", sandbox)

    @property
    def api(self) -> str:
        return "https://sandbox-quickbooks.api.intuit.com" if self.sandbox else "https://quickbooks.api.intuit.com"


def authorize_url(config: Config, state: str) -> str:
    query = {
        "client_id": config.client_id,
        "response_type": "code",
        "scope": "com.intuit.quickbooks.accounting",
        "redirect_uri": config.redirect_uri,
        "state": state,
    }
    return f"{AUTHORIZE}?{urlencode(query)}"


def _tokens(body: dict, realm: str) -> dict:
    return {
        "access_token": body["access_token"],
        "refresh_token": body.get("refresh_token", ""),
        "expires_in": int(body.get("expires_in", 3600)),
        "meta": {"realm_id": realm},
    }


def exchange_code(config: Config, code: str, extra: dict) -> dict:
    realm = str(extra.get("realmId") or "")
    if not realm:
        raise ConnectorError("QuickBooks did not say which company to use. Connect again.")
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": config.redirect_uri}
    return _tokens(post_form(TOKEN, form, NAME, auth=(config.client_id, config.client_secret)), realm)


def refresh(config: Config, refresh_token: str, realm: str = "") -> dict:
    form = {"grant_type": "refresh_token", "refresh_token": refresh_token}
    return _tokens(post_form(TOKEN, form, NAME, auth=(config.client_id, config.client_secret)), realm)


def _quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _find_customer(config: Config, token: str, realm: str, name: str) -> str:
    query = f"select Id from Customer where DisplayName = '{_quote(name)}'"
    body = get_json(f"{config.api}/v3/company/{realm}/query", NAME, token, {"query": query, "minorversion": MINOR})
    found = (body.get("QueryResponse") or {}).get("Customer") or []
    return str(found[0]["Id"]) if found else ""


def ensure_customer(config: Config, token: str, realm: str, name: str, email: str, phone: str) -> str:
    name = (name or "Customer").strip()[:100]
    existing = _find_customer(config, token, realm, name)
    if existing:
        return existing
    body = {"DisplayName": name}
    if email:
        body["PrimaryEmailAddr"] = {"Address": email}
    if phone:
        body["PrimaryPhone"] = {"FreeFormNumber": phone}
    made = post_json(f"{config.api}/v3/company/{realm}/customer?minorversion={MINOR}", NAME, token, body)
    return str((made.get("Customer") or {}).get("Id") or "")


def create_invoice(config: Config, token: str, realm: str, customer_id: str, invoice: dict) -> str:
    body = {
        "CustomerRef": {"value": customer_id},
        "DocNumber": str(invoice.get("number") or "")[:21],
        "TxnDate": str(invoice.get("issued_on") or ""),
        "DueDate": str(invoice.get("due_on") or ""),
        "Line": [
            {
                "Amount": float(invoice["total_amount"]),
                "DetailType": "SalesItemLineDetail",
                "Description": str(invoice.get("title") or "Services")[:900],
                "SalesItemLineDetail": {"ItemRef": {"value": "1", "name": "Services"}},
            }
        ],
    }
    made = post_json(f"{config.api}/v3/company/{realm}/invoice?minorversion={MINOR}", NAME, token, body)
    return str((made.get("Invoice") or {}).get("Id") or "")


def create_payment(config: Config, token: str, realm: str, customer_id: str, invoice_id: str, amount: float) -> str:
    body = {
        "CustomerRef": {"value": customer_id},
        "TotalAmt": float(amount),
        "Line": [{"Amount": float(amount), "LinkedTxn": [{"TxnId": invoice_id, "TxnType": "Invoice"}]}],
    }
    made = post_json(f"{config.api}/v3/company/{realm}/payment?minorversion={MINOR}", NAME, token, body)
    return str((made.get("Payment") or {}).get("Id") or "")


def reachable(config: Config) -> bool:
    try:
        return httpx.get(config.api, timeout=5).status_code < 500
    except httpx.HTTPError:
        return False
