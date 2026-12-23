/* Motion presets (project design.motion = "motion", reduced_motion = "static").
 * Subtle only: page fade, drawer slide, list fade-in. No 3D, no GPU-dependent effects.
 * When the user prefers reduced motion every preset becomes instant (duration 0, no transforms). */
import { motion, useReducedMotion, type Transition } from "motion/react";
import type { ReactNode } from "react";

export const DURATION = { fast: 0.15, base: 0.2 } as const;
export const EASE: [number, number, number, number] = [0.2, 0.8, 0.2, 1];

export function useMotionPrefs(): { reduced: boolean } {
  return { reduced: useReducedMotion() ?? false };
}

export function drawerTransition(reduced: boolean): Transition {
  return reduced ? { duration: 0 } : { duration: DURATION.base, ease: EASE };
}

/** Route-level fade + 4px rise. Static when reduced motion is requested. */
export function PageTransition({ children, routeKey }: { children: ReactNode; routeKey: string }) {
  const { reduced } = useMotionPrefs();
  if (reduced) return <div key={routeKey}>{children}</div>;
  return (
    <motion.div
      key={routeKey}
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: DURATION.base, ease: EASE }}
    >
      {children}
    </motion.div>
  );
}

/** Fade for content that replaces a skeleton (no layout shift: the skeleton reserves the space). */
export function FadeIn({ children, className, delay = 0 }: { children: ReactNode; className?: string; delay?: number }) {
  const { reduced } = useMotionPrefs();
  if (reduced) return <div className={className}>{children}</div>;
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: DURATION.base, ease: EASE, delay }}
    >
      {children}
    </motion.div>
  );
}
