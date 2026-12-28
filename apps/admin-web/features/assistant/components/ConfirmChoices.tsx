"use client";

/** Yes saves or continues, No declines, Other puts the cursor in the chat box. */
export function ConfirmChoices({
  disabled,
  onYes,
  onNo,
  onOther,
}: {
  disabled: boolean;
  onYes: () => void;
  onNo: () => void;
  onOther: () => void;
}) {
  return (
    <fieldset aria-label="Confirm" className="m-0 flex flex-wrap gap-2 border-0 p-0">
      <button
        type="button"
        disabled={disabled}
        onClick={onYes}
        className="rounded-full bg-accent-strong px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
      >
        Yes
      </button>
      <button
        type="button"
        disabled={disabled}
        onClick={onNo}
        className="rounded-full border border-ink/15 px-4 py-2 text-sm text-ink disabled:opacity-50"
      >
        No
      </button>
      <button
        type="button"
        disabled={disabled}
        onClick={onOther}
        className="rounded-full border border-ink/15 px-4 py-2 text-sm text-ink disabled:opacity-50"
      >
        Other
      </button>
    </fieldset>
  );
}
