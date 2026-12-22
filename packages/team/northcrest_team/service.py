"""Invite, role change, and removal. The company id comes from the open database session."""

from northcrest_db.passwords import hash_password

from northcrest_team.addresses import EmailAddress, PasswordChoice
from northcrest_team.avatars import member_avatar_url
from northcrest_team.errors import TeamConflict, TeamNotFound, TeamRejected
from northcrest_team.permissions import Action, StaffPolicy
from northcrest_team.ports import InviteClaim, InviteLetter, InviteMail, TeamRecords
from northcrest_team.roles import RoleChoice
from northcrest_team.tokens import InviteTokens

_OUTCOMES = {
    "missing": "This invitation is not valid.",
    "revoked": "This invitation was revoked.",
    "used": "This invitation was already used.",
    "expired": "This invitation has expired.",
    "already_member": "That person is already on the team.",
}


class TeamDesk:
    """Owner actions on the people in one company."""

    def __init__(self, policy: StaffPolicy | None = None) -> None:
        self._policy = policy or StaffPolicy()
        self._roles = RoleChoice()
        self._emails = EmailAddress()
        self._passwords = PasswordChoice()
        self._tokens = InviteTokens()

    def directory(self, role: str, store: TeamRecords) -> dict:
        self._policy.require(role, Action.LIST_TEAM)
        owners = store.owner_count()
        return {
            "members": [self._member(row, owners) for row in store.members()],
            "invites": [self._invite(row) for row in store.pending_invites()],
        }

    def invite(self, role: str, user_id: str, email: str, invite_role: str, full_name: str, store: TeamRecords, mail: InviteMail) -> dict:
        self._policy.require(role, Action.INVITE)
        address = self._checked_email(email)
        self._checked_role(invite_role)
        if store.find_member_by_email(address):
            raise TeamConflict("That person is already on the team.")
        token = self._tokens.issue()
        created = store.insert_invite(address, full_name.strip()[:120], invite_role, self._tokens.digest(token), user_id)
        if created is None:
            raise TeamConflict("An invitation is already waiting for that email.")
        letter = self._letter(created, token, store.company_name())
        mail.send_invite(letter)
        return {**self._invite(created), "accept_path": letter.accept_path}

    def revoke(self, role: str, invite_id: str, store: TeamRecords) -> dict:
        self._policy.require(role, Action.REVOKE_INVITE)
        if not store.revoke_invite(invite_id):
            raise TeamNotFound("That invitation is not waiting.")
        return {"ok": True}

    def change_role(self, role: str, actor_id: str, user_id: str, new_role: str, store: TeamRecords) -> dict:
        self._policy.require(role, Action.CHANGE_ROLE)
        self._checked_role(new_role)
        member = self._live_member(user_id, store)
        if member["role"] == "owner" and new_role != "owner":
            self._keep_an_owner(member, store)
        if actor_id == user_id and member["role"] != new_role:
            raise TeamRejected("Ask another owner to change your role.")
        if member["role"] != new_role:
            store.set_role(user_id, new_role)
        if new_role == "technician":
            store.ensure_technician(user_id, str(member["full_name"]))
        updated = self._live_member(user_id, store)
        return self._member(updated, store.owner_count())

    def remove(self, role: str, actor_id: str, user_id: str, store: TeamRecords) -> dict:
        self._policy.require(role, Action.REMOVE_MEMBER)
        member = self._live_member(user_id, store)
        self._keep_an_owner(member, store)
        if actor_id == user_id:
            raise TeamRejected("Ask another owner to remove you.")
        if not store.remove_member(user_id):
            raise TeamNotFound("That person is not on the team.")
        return {"ok": True}

    def accept(self, token: str, password: str, full_name: str, claim: InviteClaim) -> dict:
        refusal = self._passwords.refusal(password)
        if refusal or not token.strip():
            raise TeamRejected(refusal or "This invitation is not valid.")
        row = claim.claim(self._tokens.digest(token), hash_password(password), full_name.strip()[:120])
        outcome = str(row.get("outcome") or "missing")
        if outcome != "accepted":
            raise TeamRejected(_OUTCOMES.get(outcome, "This invitation is not valid."))
        return {
            "user_id": str(row["user_id"]),
            "tenant_id": str(row["tenant_id"]),
            "role": str(row["role"]),
            "full_name": str(row["full_name"]),
        }

    def _checked_email(self, email: str) -> str:
        address = self._emails.parse(email)
        if address:
            return address
        raise TeamRejected("Enter an email address.")

    def _checked_role(self, role: str) -> None:
        refusal = self._roles.refusal(role)
        if refusal:
            raise TeamRejected(refusal)

    def _live_member(self, user_id: str, store: TeamRecords) -> dict:
        member = store.member(user_id)
        if member is None:
            raise TeamNotFound("That person is not on the team.")
        return member

    def _keep_an_owner(self, member: dict, store: TeamRecords) -> None:
        if member["role"] != "owner":
            return
        if store.owner_count() > 1:
            return
        raise TeamConflict("This company needs at least one owner.")

    def _letter(self, created: dict, token: str, company_name: str) -> InviteLetter:
        expires = created["expires_at"]
        return InviteLetter(
            invite_id=str(created["id"]),
            email=str(created["email"]),
            role_label=self._roles.label(str(created["role"])),
            company_name=company_name or "your company",
            accept_path=f"/join?token={token}",
            expires_at=expires.isoformat() if hasattr(expires, "isoformat") else str(expires),
        )

    def _member(self, row: dict, owners: int) -> dict:
        role = str(row["role"])
        return {
            "id": str(row["id"]),
            "email": row["email"],
            "full_name": row["full_name"],
            "role": role,
            "role_label": self._roles.label(role),
            "last_owner": role == "owner" and owners <= 1,
            "avatar_url": member_avatar_url(str(row["id"]), row.get("avatar_updated_at")),
        }

    def _invite(self, row: dict) -> dict:
        role = str(row["role"])
        return {
            "id": str(row["id"]),
            "email": row["email"],
            "full_name": row.get("full_name") or "",
            "role": role,
            "role_label": self._roles.label(role),
            "expires_at": row["expires_at"],
        }
