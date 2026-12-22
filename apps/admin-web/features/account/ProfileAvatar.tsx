"use client";

import { UserAvatar } from "@/components/user-avatar/UserAvatar";
import { avatarFileProblem, avatarProblemText } from "@/components/user-avatar/avatar";
import { api, apiForm } from "@/lib/api";
import { useEffect, useState } from "react";

type Props = {
  name: string;
  avatarUrl: string | null;
  onChanged: () => Promise<void> | void;
};

/** Upload, replace, or remove the signed-in person's own photo. */
export function ProfileAvatarCard({ name, avatarUrl, onChanged }: Props) {
  const [url, setUrl] = useState(avatarUrl);
  const [problem, setProblem] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => setUrl(avatarUrl), [avatarUrl]);

  async function onFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    event.target.value = "";
    const found = avatarFileProblem(file);
    setProblem(found);
    setNotice("");
    if (!file || found) return;
    setSaving(true);
    try {
      const body = new FormData();
      body.set("file", file);
      const saved = await apiForm<{ avatar_url?: string | null }>("/v1/account/avatar", body);
      setUrl(saved.avatar_url ?? null);
      setNotice("Photo saved.");
      await onChanged();
    } catch (caught) {
      setProblem(avatarProblemText(caught instanceof Error ? caught.message : ""));
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    setSaving(true);
    setProblem("");
    setNotice("");
    try {
      await api("/v1/account/avatar", { method: "DELETE" });
      setUrl(null);
      setNotice("Photo removed.");
      await onChanged();
    } catch (caught) {
      setProblem(avatarProblemText(caught instanceof Error ? caught.message : ""));
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="glass-tile rounded-3xl p-5" data-profile-avatar>
      <h2 className="text-base font-medium text-ink">Profile photo</h2>
      <p className="text-sm text-muted">A picture of you. Teammates see it next to your name. This is not your company logo.</p>
      <div className="mt-3 flex items-center gap-3">
        <span className="grid h-16 w-16 shrink-0 place-items-center overflow-hidden rounded-full border border-ink/20 text-sm font-semibold">
          <UserAvatar name={name} avatarUrl={url} alt="Your profile photo" />
        </span>
        <div className="min-w-0 flex-1 space-y-2">
          <label className="block text-sm">
            JPEG, PNG, or WebP, up to 5 MB
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              aria-label="Choose a profile photo"
              disabled={saving}
              className="mt-1 block w-full text-sm"
              onChange={(event) => void onFile(event)}
            />
          </label>
          {url ? (
            <button
              type="button"
              onClick={() => void remove()}
              disabled={saving}
              className="min-h-10 rounded-full border border-line px-4 text-sm"
            >
              Remove photo
            </button>
          ) : null}
        </div>
      </div>
      {saving ? <p className="mt-2 text-sm text-muted">Saving</p> : null}
      {notice ? <output className="mt-2 block text-sm font-medium">{notice}</output> : null}
      {problem ? (
        <p role="alert" className="mt-2 text-sm font-medium">
          {problem}
        </p>
      ) : null}
    </section>
  );
}
