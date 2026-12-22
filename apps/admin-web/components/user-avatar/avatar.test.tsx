import { ProfileAvatarCard } from "@/features/account/ProfileAvatar";
import { HomeHeader } from "@/features/assistant/home/HomeHeader";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { UserAvatar } from "./UserAvatar";
import { avatarFileProblem, avatarProblemText, deskAvatarSrc, initialsFromName } from "./avatar";

const session = vi.hoisted(() => ({ avatarUrl: "/v1/account/avatar?v=9" as string | null }));

vi.mock("@/features/shell/session-context", () => ({
  useSession: () => ({
    session: {
      userName: "Jordan Hale",
      role: "owner",
      avatarUrl: session.avatarUrl,
      tenants: [{ id: "t-1", name: "Summit Peak" }],
      activeTenantId: "t-1",
      planTier: "pilot",
      features: {},
    },
    signOut: () => Promise.resolve(),
    switchTenant: () => Promise.resolve(),
    refresh: () => Promise.resolve(),
  }),
}));

describe("profile photo rules", () => {
  it("accepts a small jpeg, png, or webp and refuses the rest", () => {
    expect(avatarFileProblem({ type: "image/jpeg", size: 1200 })).toBe("");
    expect(avatarFileProblem({ type: "image/jpg", size: 1200 })).toBe("");
    expect(avatarFileProblem({ type: "image/png", size: 1200 })).toBe("");
    expect(avatarFileProblem({ type: "image/webp", size: 1200 })).toBe("");
    expect(avatarFileProblem(null)).toMatch(/Choose/);
    expect(avatarFileProblem({ type: "image/gif", size: 1200 })).toMatch(/JPEG, PNG, or WebP/);
    expect(avatarFileProblem({ type: "image/png", size: 5 * 1024 * 1024 + 1 })).toMatch(/5 MB/);
  });

  it("shows the server sentence and hides a raw error page", () => {
    expect(avatarProblemText('{"detail":"Use a JPEG, PNG, or WebP image."}')).toBe("Use a JPEG, PNG, or WebP image.");
    expect(avatarProblemText("<html>nope</html>")).toBe("That photo could not be saved.");
  });

  it("builds a desk path only for this app's photo urls", () => {
    expect(deskAvatarSrc("/v1/account/avatar?v=3")).toBe("/api/backend/v1/account/avatar?v=3");
    expect(deskAvatarSrc("/v1/team/members/11111111-1111-1111-1111-111111111111/avatar?v=2")).toContain("/api/backend/v1/team/members/");
    expect(deskAvatarSrc("https://evil.example/photo.png")).toBe("");
    expect(deskAvatarSrc("/v1/settings")).toBe("");
    expect(initialsFromName("Jordan Hale")).toBe("JH");
    expect(initialsFromName("Riley")).toBe("R");
    expect(initialsFromName("  ")).toBe("?");
  });
});

describe("profile photo rendering", () => {
  it("shows the photo when one is saved and initials when it is not", () => {
    const photo = renderToStaticMarkup(createElement(UserAvatar, { name: "Jordan Hale", avatarUrl: "/v1/account/avatar?v=4" }));
    expect(photo).toContain('data-avatar="photo"');
    expect(photo).toContain("/api/backend/v1/account/avatar?v=4");
    const letters = renderToStaticMarkup(createElement(UserAvatar, { name: "Casey Nguyen", avatarUrl: null }));
    expect(letters).toContain('data-avatar="initials"');
    expect(letters).toContain("CN");
    expect(letters).not.toContain("<img");
  });

  it("offers upload and remove on the personal profile card", () => {
    const empty = renderToStaticMarkup(
      createElement(ProfileAvatarCard, { name: "Jordan Hale", avatarUrl: null, onChanged: () => undefined }),
    );
    expect(empty).toContain("Profile photo");
    expect(empty).toContain("not your company logo");
    expect(empty).toContain('accept="image/jpeg,image/png,image/webp"');
    expect(empty).toContain("JH");
    expect(empty).not.toContain("Remove photo");
    const saved = renderToStaticMarkup(
      createElement(ProfileAvatarCard, { name: "Jordan Hale", avatarUrl: "/v1/account/avatar?v=8", onChanged: () => undefined }),
    );
    expect(saved).toContain("Remove photo");
    expect(saved).toContain('data-avatar="photo"');
  });

  it("renders the account menu photo and falls back to initials", () => {
    session.avatarUrl = "/v1/account/avatar?v=9";
    const withPhoto = renderToStaticMarkup(createElement(HomeHeader, { state: "idle", status: "Ready" }));
    expect(withPhoto).toContain('data-avatar="photo"');
    expect(withPhoto).toContain("/api/backend/v1/account/avatar?v=9");
    session.avatarUrl = null;
    const plain = renderToStaticMarkup(createElement(HomeHeader, { state: "idle", status: "Ready" }));
    expect(plain).toContain('data-avatar="initials"');
    expect(plain).toContain("JH");
  });
});
