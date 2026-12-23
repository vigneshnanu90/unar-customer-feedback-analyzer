import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("motion/react", async (orig) => {
  const actual = await orig<typeof import("motion/react")>();
  return { ...actual, useReducedMotion: vi.fn(() => true) };
});

import { drawerTransition, FadeIn, PageTransition } from "@/creative/motion";

describe("motion presets", () => {
  it("are instant when reduced motion is requested", () => {
    expect(drawerTransition(true)).toEqual({ duration: 0 });
    expect(drawerTransition(false).duration).toBeGreaterThan(0);
  });

  it("render content statically (no inline transform/opacity) under reduced motion", () => {
    render(
      <PageTransition routeKey="/dashboard">
        <FadeIn>
          <p>content</p>
        </FadeIn>
      </PageTransition>,
    );
    const el = screen.getByText("content");
    expect(el).toBeVisible();
    expect(el.parentElement?.getAttribute("style")).toBeNull();
  });
});
