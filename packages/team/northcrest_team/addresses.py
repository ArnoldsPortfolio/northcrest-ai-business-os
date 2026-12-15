"""Email and password checks for an invitation. No delivery here."""


class EmailAddress:
    def parse(self, value: str) -> str:
        text = value.strip().lower()
        if not self._ok(text):
            return ""
        return text

    def _ok(self, text: str) -> bool:
        if len(text) < 6 or len(text) > 160 or text.count("@") != 1:
            return False
        local, domain = text.split("@")
        if not local or " " in text:
            return False
        return "." in domain and not domain.startswith(".") and not domain.endswith(".")


class PasswordChoice:
    def refusal(self, password: str) -> str | None:
        if len(password) < 10:
            return "Use at least 10 characters."
        if password != password.strip() or any(character.isspace() for character in password):
            return "Passwords cannot include spaces."
        return None
