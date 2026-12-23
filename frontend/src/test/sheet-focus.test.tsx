import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { Sheet } from "@/components/ui/sheet";
import { I18nProvider } from "@/i18n/i18n";

/** A list of review buttons that open one sheet, like the review list and drawer. */
function Harness({ ids = ["R-1", "R-2", "R-3"], removeOnClose = false, closeLabel = "Close" }) {
  const [items, setItems] = useState(ids);
  const [open, setOpen] = useState<string | undefined>();
  return (
    <I18nProvider locale="en">
      <main id="main" tabIndex={-1}>
        <div data-review-list>
          {items.map((id) => (
            <button key={id} type="button" data-focus-key={id} onClick={() => setOpen(id)}>
              open {id}
            </button>
          ))}
        </div>
      </main>
      <Sheet
        open={!!open}
        onOpenChange={(next) => {
          if (!next) {
            if (removeOnClose) setItems((prev) => prev.filter((x) => x !== open));
            setOpen(undefined);
          }
        }}
        title={`Review ${open ?? ""}`}
        closeLabel={closeLabel}
        returnFocusKey={open}
        fallbackFocus={() => document.querySelector<HTMLElement>("[data-review-list] [data-focus-key]")}
      >
        <button type="button">first action</button>
        <button type="button">second action</button>
      </Sheet>
    </I18nProvider>
  );
}

const closed = () => vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

describe("Sheet focus management", () => {
  it("moves focus into the drawer when opened with the keyboard (Enter and Space)", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const trigger = screen.getByRole("button", { name: "open R-2" });
    trigger.focus();
    await user.keyboard("{Enter}");
    const dialog = await screen.findByRole("dialog", { name: "Review R-2" });
    await vi.waitFor(() => expect(dialog.contains(document.activeElement)).toBe(true));
    await user.keyboard("{Escape}");
    await closed();
    await vi.waitFor(() => expect(trigger).toHaveFocus());

    await user.keyboard(" ");
    await screen.findByRole("dialog", { name: "Review R-2" });
  });

  it("keeps Tab and Shift+Tab inside the open drawer", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "open R-1" }));
    const dialog = await screen.findByRole("dialog");
    for (let i = 0; i < 6; i += 1) {
      await user.tab();
      expect(dialog.contains(document.activeElement)).toBe(true);
    }
    for (let i = 0; i < 6; i += 1) {
      await user.tab({ shift: true });
      expect(dialog.contains(document.activeElement)).toBe(true);
    }
  });

  it("restores focus after the explicit close button", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const trigger = screen.getByRole("button", { name: "open R-3" });
    await user.click(trigger);
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Close" }));
    await closed();
    await vi.waitFor(() => expect(trigger).toHaveFocus());
  });

  it("restores focus after an outside click on the overlay", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const trigger = screen.getByRole("button", { name: "open R-1" });
    await user.click(trigger);
    await screen.findByRole("dialog");
    const overlay = document.querySelector<HTMLElement>(".fixed.inset-0");
    expect(overlay).not.toBeNull();
    await user.click(overlay!);
    await closed();
    await vi.waitFor(() => expect(trigger).toHaveFocus());
  });

  it("returns to the right trigger across repeated opens from different controls", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    for (const id of ["R-1", "R-3", "R-2", "R-1"]) {
      const trigger = screen.getByRole("button", { name: `open ${id}` });
      await user.click(trigger);
      await screen.findByRole("dialog", { name: `Review ${id}` });
      await user.keyboard("{Escape}");
      await closed();
      await vi.waitFor(() => expect(trigger).toHaveFocus());
    }
  });

  it("falls back to the next available control when the trigger was removed", async () => {
    const user = userEvent.setup();
    render(<Harness removeOnClose />);
    await user.click(screen.getByRole("button", { name: "open R-1" }));
    await screen.findByRole("dialog");
    await user.keyboard("{Escape}");
    await closed();
    expect(screen.queryByRole("button", { name: "open R-1" })).not.toBeInTheDocument();
    await vi.waitFor(() => expect(screen.getByRole("button", { name: "open R-2" })).toHaveFocus());
  });

  it("falls back to the main landmark when no review control remains", async () => {
    const user = userEvent.setup();
    render(<Harness ids={["R-9"]} removeOnClose />);
    await user.click(screen.getByRole("button", { name: "open R-9" }));
    await screen.findByRole("dialog");
    await user.keyboard("{Escape}");
    await closed();
    await vi.waitFor(() => expect(document.getElementById("main")).toHaveFocus());
  });

  it("finds a re-rendered control with the same key when the original element was replaced", async () => {
    function Remount() {
      const [open, setOpen] = useState(false);
      const [generation, setGeneration] = useState(0);
      return (
        <I18nProvider locale="en">
          {/* key change => React replaces the DOM element while the sheet is open */}
          <button key={generation} type="button" data-focus-key="R-7" onClick={() => setOpen(true)}>
            open R-7 ({generation})
          </button>
          <Sheet open={open} onOpenChange={setOpen} title="Review R-7" closeLabel="Close" returnFocusKey="R-7">
            <button type="button" onClick={() => setGeneration((g) => g + 1)}>
              refresh list
            </button>
          </Sheet>
        </I18nProvider>
      );
    }
    const user = userEvent.setup();
    render(<Remount />);
    const original = screen.getByRole("button", { name: "open R-7 (0)" });
    await user.click(original);
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "refresh list" }));
    expect(original.isConnected).toBe(false);
    await user.keyboard("{Escape}");
    await closed();
    await vi.waitFor(() => expect(screen.getByRole("button", { name: "open R-7 (1)" })).toHaveFocus());
  });

  it("keeps the dialog and close button named in Tamil", async () => {
    const user = userEvent.setup();
    render(<Harness closeLabel="மூடு" />);
    await user.click(screen.getByRole("button", { name: "open R-1" }));
    const dialog = await screen.findByRole("dialog", { name: "Review R-1" });
    expect(within(dialog).getByRole("button", { name: "மூடு" })).toBeInTheDocument();
  });
});
