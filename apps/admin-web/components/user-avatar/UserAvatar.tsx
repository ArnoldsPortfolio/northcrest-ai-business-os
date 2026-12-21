"use client";

import { useState } from "react";
import { deskAvatarSrc, initialsFromName } from "./avatar";

/** The person's photo, or their initials when none is saved or the image cannot load. */
export function UserAvatar({ name, avatarUrl, alt = "" }: { name: string; avatarUrl?: string | null; alt?: string }) {
  const [failedUrl, setFailedUrl] = useState("");
  const src = failedUrl === (avatarUrl ?? "") ? "" : deskAvatarSrc(avatarUrl);
  if (!src) {
    return <span data-avatar="initials">{initialsFromName(name)}</span>;
  }
  return (
    <img data-avatar="photo" src={src} alt={alt} className="h-full w-full object-cover" onError={() => setFailedUrl(avatarUrl ?? "")} />
  );
}
