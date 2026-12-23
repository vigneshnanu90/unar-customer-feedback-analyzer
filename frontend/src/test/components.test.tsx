import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { Loading } from "@/components/States";
import { Skeleton } from "@/components/ui/skeleton";
import { ModeBadge, SentimentBadge, TriageBadge, UrgencyBadge } from "@/components/StatusBadges";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Sheet } from "@/components/ui/sheet";
import { I18nProvider } from "@/i18n/i18n";

const wrap = (ui: React.ReactNode, locale: "en" | "ta" = "en") => render(<I18nProvider locale={locale}>{ui}</I18nProvider>);

describe("status badges", () => {
  it("show a word for every status, not only a colour", () => {
    wrap(
      <>
        <SentimentBadge value="negative" />
        <UrgencyBadge value="high" />
        <TriageBadge value="needs_review" />
      </>,
    );
    expect(screen.getByText("Negative")).toBeInTheDocument();
    expect(screen.getByText("High")).toBeInTheDocument();
    expect(screen.getByText("Needs review")).toBeInTheDocument();
  });

  it("label demo results as demo, never as live AI", () => {
    wrap(<ModeBadge mode="demo" />);
    expect(screen.getByText("Demo · sample analysis, not live AI")).toBeInTheDocument();
    expect(screen.queryByText("Live AI")).not.toBeInTheDocument();
  });

  it("render Tamil labels when the locale is Tamil", () => {
    wrap(<SentimentBadge value="positive" />, "ta");
    expect(screen.getByText(/[\u0B80-\u0BFF]/)).toBeInTheDocument();
  });
});

describe("loading placeholders", () => {
  it("are announced as a status with a text label, and the skeletons inside are hidden", () => {
    const { container } = wrap(
      <Loading>
        <Skeleton className="h-8" />
      </Loading>,
    );
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Loading…");
    expect(status).not.toHaveAttribute("aria-label"); // a name comes from the text, not an aria-label on a div
    expect(container.querySelector(".skeleton")).toHaveAttribute("aria-hidden", "true");
  });

  it("speak Tamil in the Tamil interface", () => {
    wrap(<Loading />, "ta");
    expect(screen.getByRole("status")).toHaveTextContent("ஏற்றுகிறது…");
  });
});

function SheetHarness() {
  const [open, setOpen] = useState(false);
  return (
    <I18nProvider locale="en">
      <button onClick={() => setOpen(true)}>open review</button>
      <Sheet open={open} onOpenChange={setOpen} title="Zomato · R-001" closeLabel="Close">
        <p>drawer body</p>
      </Sheet>
    </I18nProvider>
  );
}

describe("review drawer (Sheet)", () => {
  it("opens as a labelled dialog, closes on Escape and returns focus to the trigger", async () => {
    const user = userEvent.setup();
    render(<SheetHarness />);
    const trigger = screen.getByRole("button", { name: "open review" });
    await user.click(trigger);
    const dialog = await screen.findByRole("dialog", { name: "Zomato · R-001" });
    expect(dialog).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    // Radix restores focus in onCloseAutoFocus, which runs in the task after the dialog unmounts.
    await vi.waitFor(() => expect(trigger).toHaveFocus());
  });
});

describe("confirm dialog", () => {
  it("focuses Cancel first so Enter never deletes by accident", async () => {
    const onConfirm = vi.fn();
    render(
      <ConfirmDialog open onOpenChange={() => undefined} title="Delete batch?" body="Gone for good" confirmLabel="Delete" cancelLabel="Cancel" onConfirm={onConfirm} />,
    );
    expect(await screen.findByRole("button", { name: "Cancel" })).toHaveFocus();
    expect(onConfirm).not.toHaveBeenCalled();
  });
});
