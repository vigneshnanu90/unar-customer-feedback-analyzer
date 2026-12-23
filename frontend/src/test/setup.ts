import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Vitest globals are off, so Testing Library cannot register its automatic cleanup. Without this, components (and
// the document listeners they install) from one test stay mounted into the next.
afterEach(() => cleanup());
