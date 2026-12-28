import type { TeamChannel } from "./types";

export function ChannelSwitcher({
  channels,
  selectedId,
  onSelect,
}: {
  channels: TeamChannel[];
  selectedId: string;
  onSelect: (channelId: string) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2" data-team-channels>
      {channels.map((channel) => {
        const selected = channel.id === selectedId;
        return (
          <button
            key={channel.id}
            type="button"
            aria-pressed={selected}
            className={
              selected
                ? "min-h-10 rounded-full bg-accent-strong px-3 py-1 text-sm text-white"
                : "min-h-10 rounded-full border border-line px-3 py-1 text-sm"
            }
            onClick={() => onSelect(channel.id)}
          >
            #{channel.slug}
          </button>
        );
      })}
    </div>
  );
}
