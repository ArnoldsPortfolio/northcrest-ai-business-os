import { JobStatusChoices } from "@/features/jobs/components/JobStatusChoices";
import { navForRole } from "@/features/shell/nav";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { canManageTeam, roleChoices } from "../access";
import { AcceptInviteForm } from "../components/AcceptInviteForm";
import { TeamScreen } from "../components/TeamScreen";
import { inviteNotice } from "../invite-notice";
import { toDirectory } from "../types";

const noop = () => undefined;

describe("team screen", () => {
  it("shows invite, roles, people, and pending invitations in plain language", () => {
    const html = renderToStaticMarkup(
      createElement(TeamScreen, {
        members: [
          {
            id: "u1",
            fullName: "Jordan Hale",
            email: "jordan.hale@summitpeak.example",
            role: "owner",
            roleLabel: "Owner",
            lastOwner: true,
          },
          {
            id: "u2",
            fullName: "Casey Nguyen",
            email: "casey.nguyen@summitpeak.example",
            role: "dispatcher",
            roleLabel: "Dispatcher",
            lastOwner: false,
          },
        ],
        invites: [{ id: "i1", email: "new.tech@summitpeak.example", roleLabel: "Technician", expiresAt: "2026-12-22" }],
        notice: "Invitation queued.",
        error: "",
        onInvite: noop,
        onRole: noop,
        onRemove: noop,
        onRevoke: noop,
      }),
    );
    expect(html).toContain("Send invitation");
    expect(html).toContain("Pending invitations");
    expect(html).toContain("Revoke");
    expect(html).toContain("Remove from company");
    expect(html).toContain("A company needs one owner.");
    expect(html).toContain("Technician");
    expect(html).toContain("Admin");
    expect(html).not.toContain("tenant");
    expect(html).not.toContain("RBAC");
    expect(html).not.toContain("scope");
  });

  it("shows a teammate photo when one is saved and initials when it is not", () => {
    const html = renderToStaticMarkup(
      createElement(TeamScreen, {
        members: [
          {
            id: "11111111-1111-1111-1111-111111111111",
            fullName: "Jordan Hale",
            email: "jordan.hale@summitpeak.example",
            role: "owner",
            roleLabel: "Owner",
            lastOwner: true,
            avatarUrl: "/v1/team/members/11111111-1111-1111-1111-111111111111/avatar?v=3",
          },
          {
            id: "u2",
            fullName: "Casey Nguyen",
            email: "casey.nguyen@summitpeak.example",
            role: "dispatcher",
            roleLabel: "Dispatcher",
            lastOwner: false,
            avatarUrl: null,
          },
        ],
        invites: [],
        notice: "",
        error: "",
        onInvite: noop,
        onRole: noop,
        onRemove: noop,
        onRevoke: noop,
      }),
    );
    expect(html).toContain('data-avatar="photo"');
    expect(html).toContain("/api/backend/v1/team/members/11111111-1111-1111-1111-111111111111/avatar?v=3");
    expect(html).toContain('data-avatar="initials"');
    expect(html).toContain("CN");
  });

  it("asks the invited person to choose a password", () => {
    const html = renderToStaticMarkup(createElement(AcceptInviteForm, { token: "abc", error: "", onAccept: noop }));
    expect(html).toContain("Join the company");
    expect(html).toContain("Choose password and enter");
    const missing = renderToStaticMarkup(createElement(AcceptInviteForm, { token: "", error: "", onAccept: noop }));
    expect(missing).toContain("invitation link is missing");
  });

  it("keeps team management on the owner and hides money for admin and technician", () => {
    expect(canManageTeam("owner")).toBe(true);
    expect(canManageTeam("admin")).toBe(false);
    expect(canManageTeam("technician")).toBe(false);
    expect(roleChoices("dispatcher", "Dispatcher").map((item) => item.label)).toContain("Dispatcher");
    expect(navForRole("admin").work.some((item) => item.href === "/invoices")).toBe(false);
    expect(navForRole("technician").work.some((item) => item.href === "/invoices")).toBe(false);
    expect(navForRole("owner").work.some((item) => item.href === "/applications")).toBe(false);
    expect(navForRole("platform_admin").work.some((item) => item.href === "/applications")).toBe(true);
    expect(navForRole("owner").work.some((item) => item.href === "/quotas")).toBe(false);
    expect(navForRole("platform_admin").work.some((item) => item.href === "/quotas")).toBe(true);
    expect(navForRole("owner").work.some((item) => item.href === "/observability")).toBe(false);
    expect(navForRole("platform_admin").work.some((item) => item.href === "/observability")).toBe(true);
    expect(navForRole("owner").work.some((item) => item.href === "/invoices")).toBe(true);
  });

  it("shows the join link after an invitation is created", () => {
    expect(inviteNotice({ accept_url: "https://desk.example.test/join?token=abc", emailed: false })).toContain(
      "https://desk.example.test/join?token=abc",
    );
    expect(inviteNotice({ accept_url: "/join?token=abc", emailed: true })).toContain("Invitation sent.");
  });

  it("maps the team list without exposing a token", () => {
    const view = toDirectory({
      members: [{ id: "u1", full_name: "A", email: "a@example.com", role: "admin", role_label: "Admin", last_owner: false }],
      invites: [{ id: "i1", email: "b@example.com", role_label: "Technician", expires_at: "2026-12-22" }],
    });
    expect(view.members[0].fullName).toBe("A");
    expect(view.members[0].avatarUrl).toBeNull();
    expect(view.invites[0].roleLabel).toBe("Technician");
    expect(JSON.stringify(view)).not.toContain("token");
  });

  it("offers on the way, arrived, and finished for a job", () => {
    const html = renderToStaticMarkup(createElement(JobStatusChoices, { jobId: "job-1", onChoose: noop }));
    expect(html).toContain("On the way");
    expect(html).toContain("Arrived");
    expect(html).toContain("Finished");
    expect(html).toContain('data-job-status="job-1"');
  });
});
