"""Self-serve signup: check the form, then open a new company and owner."""

from dataclasses import dataclass

from northcrest_db.passwords import hash_password
from northcrest_db.signup_store import CompanySignupStore
from northcrest_db.signup_store import EmailTaken as StoreEmailTaken
from northcrest_team.addresses import EmailAddress, PasswordChoice

_EMAILS = EmailAddress()
_PASSWORDS = PasswordChoice()
_NAME_LIMIT = 120


class SignupRejected(ValueError):
    """The form is incomplete or the password is too weak. The message is plain enough to show."""


class EmailTaken(Exception):
    """A live account already uses this email."""


@dataclass(frozen=True)
class SignupFields:
    email: str
    password: str
    full_name: str
    company_name: str

    @classmethod
    def parse(cls, email: str, password: str, full_name: str, company_name: str) -> "SignupFields":
        name = " ".join((full_name or "").split())[:_NAME_LIMIT]
        company = " ".join((company_name or "").split())[:_NAME_LIMIT]
        parsed = _EMAILS.parse(email or "")
        _require(company, "Add your company name.")
        _require(name, "Add your name.")
        _require(parsed, "Add an email address we can reach you at.")
        refusal = _PASSWORDS.refusal(password or "")
        if refusal:
            raise SignupRejected(refusal)
        return cls(email=parsed, password=password, full_name=name, company_name=company)


class CompanySignup:
    def __init__(self, database_url: str) -> None:
        self._store = CompanySignupStore(database_url)

    def open(self, fields: SignupFields) -> dict:
        try:
            return self._store.provision(fields.email, hash_password(fields.password), fields.full_name, fields.company_name)
        except StoreEmailTaken:
            raise EmailTaken from None


def _require(value: str, message: str) -> None:
    if not value:
        raise SignupRejected(message)
