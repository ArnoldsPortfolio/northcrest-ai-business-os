"""Suite logins. The platform admin password comes from the environment."""

import os

from northcrest_db.platform_admin import PlatformAdminAccount


class StaffLogin:
    def password_for(self, email: str) -> str:
        if email == PlatformAdminAccount.EMAIL:
            return PlatformAdminAccount.from_environ().password
        demo = os.environ.get("DEMO_PASSWORD", "").strip()
        if demo:
            return demo
        return "summit-peak-demo"
