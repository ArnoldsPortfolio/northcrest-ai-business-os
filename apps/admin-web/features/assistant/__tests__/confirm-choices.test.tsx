/** @vitest-environment happy-dom */

import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { asksConfirm } from "../chat/confirm-ask";
import { ConfirmChoices } from "../components/ConfirmChoices";

describe("confirm choices", () => {
  it("sends Yes, No, and Other to the matching handlers", () => {
    const onYes = vi.fn();
    const onNo = vi.fn();
    const onOther = vi.fn();
    render(<ConfirmChoices disabled={false} onYes={onYes} onNo={onNo} onOther={onOther} />);
    fireEvent.click(screen.getByRole("button", { name: "Yes" }));
    fireEvent.click(screen.getByRole("button", { name: "No" }));
    fireEvent.click(screen.getByRole("button", { name: "Other" }));
    expect(onYes).toHaveBeenCalledTimes(1);
    expect(onNo).toHaveBeenCalledTimes(1);
    expect(onOther).toHaveBeenCalledTimes(1);
  });

  it("treats a confirm question as a gated ask", () => {
    expect(asksConfirm("The draft invoice is ready. Save it now? Yes or no.")).toBe(true);
    expect(asksConfirm("Confirm to proceed?")).toBe(true);
    expect(asksConfirm("Create a $1,500 draft invoice for Elena Brooks (elena@desertairhvac.com) for AC unit maintenance?")).toBe(true);
    expect(asksConfirm("Jordan Hale is on the Sales page.")).toBe(false);
    expect(asksConfirm("Who is Elena Brooks's customer name exactly, and what is the amount?")).toBe(false);
    expect(asksConfirm("Want me to look up the existing record, or leave this as-is?")).toBe(false);
  });
});
