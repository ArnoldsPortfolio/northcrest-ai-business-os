export function inviteNotice(created: { accept_url?: string; emailed?: boolean }): string {
  const link = created.accept_url ? ` Join link: ${created.accept_url}` : "";
  if (created.emailed) return `Invitation sent.${link}`;
  return `Invitation created. Email is not set up, so share the join link.${link}`;
}
