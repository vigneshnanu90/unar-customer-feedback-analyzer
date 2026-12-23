---
name: motion-3d
description: Implement optional motion graphics and 3D scenes with device and accessibility fallbacks.
---

# Motion 3d

## Select by behavior

| Choice | Purpose | Required alternative |
|---|---|---|
| none or CSS | Subtle state feedback | Instant final state |
| [Motion](https://motion.dev/docs/react) | React layout and transitions | Reduced-motion branch |
| [GSAP](https://gsap.com/docs/v3/Plugins/ScrollTrigger/) | Timeline or scroll sequence | Normal reading order |
| [Rive](https://rive.app/docs/editor/state-machine/state-machine) | Stateful illustrations | Static illustration and semantic controls |
| [Remotion](https://www.remotion.dev/) | Pre-rendered explainers | Accessible player, captions and poster |
| [Spline](https://docs.spline.design/exporting-your-scene/web/exporting-as-code) | Art-directed scene | Local poster or equivalent DOM controls |
| [React Three Fiber](https://r3f.docs.pmnd.rs/getting-started/introduction) | Interactive Three.js scenes | HTML alternative and static visual |

## Produce the effect

Storyboard trigger, purpose, timing, easing, cancel behavior and reduced state. Use one owner for each animated property. Keep content visible on initialization failure. Scope and clean up animations, observers and GPU resources on route changes. Never block input behind a decorative sequence.

For 3D record asset source, commercial rights and payload size. Optimize glTF/GLB geometry, textures and lighting for target devices. Establish camera framing, interaction targets, shadows and explicit poster dimensions. Feature-test [WebGPU](https://threejs.org/docs/pages/WebGPURenderer.html) where appropriate, support WebGL 2 and handle unavailable rendering. Load only on the chosen surface. Cap pixel ratio, pause offscreen, prefer on-demand rendering and provide a static reduced-motion branch.

## Acceptance

Measure transfer size, frame time and memory on target hardware. Test failed assets, keyboard-only access, low power, reduced motion, resize and context loss. Verify that a marketing scene adds no workspace dependency and no interaction depends on hover or a GPU.

## Development tools

Select Figma for timing, Blender for scene inspection and Higgsfield for image or video estimates. Require review of executable code or a bounded quote before any protected call. Follow [MCP routing](../mcp-routing/SKILL.md) within the current task's scope.
