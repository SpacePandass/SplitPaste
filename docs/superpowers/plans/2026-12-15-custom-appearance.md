# Custom Appearance Implementation Plan

> Implement this plan in the existing Panda-Theme working copy, following executing-plans. Keep changes local as requested.

## Goal

Add image backgrounds, crop controls, image opacity, blur and font color, shared by default and independently configurable for both windows.

## Architecture and stack

Use PySide6. Keep appearance validation separate from image rendering and editor widgets. Extend existing configuration and settings transaction behavior.

## Spec

../specs/2026-12-15-custom-appearance-design.md

## Constraints

Preserve existing clipboard behavior and default light/dark colors. Apply image effects only to backgrounds. Do not push changes. Keep imported images out of Git.

## Review focus

Missing image files fall back safely. Invalid crop and nonfinite numbers normalize. Switching shared/independent mode retains edits. Cancel leaves saved settings unchanged. Repeated resize does not decode large images on each paint.

## Task 1 — Configuration

- [x] Add failing tests for shared defaults, independent persistence and invalid appearance values.
- [x] Add Appearance model and AppConfig window-specific fields and effective appearance selection.
- [x] Run configuration tests with a writable temporary directory.

## Task 2 — Rendering and image management

- [x] Test image opacity, crop, blur and missing image fallback with generated local images.
- [x] Add cached background rendering, managed image import and custom stylesheet colors.
- [x] Verify the image changes while text layers remain separate.

## Task 3 — Editing and integration

- [x] Test editor mode switching, crop interactions, cancel and save.
- [x] Add crop dialog, appearance editor, two previews and shared/independent selection.
- [x] Integrate main window background and settings background. Update documentation.
- [x] Run full applicable suite, review diff and reopen the updated application.

## Execution record

Use PowerShell equivalents for verification because bundled sh.exe is unavailable. Keep this work uncommitted and local, preserving the user's existing theme removal changes. Skip only the previously demonstrated single-instance pipe test in this restricted environment.

## Verification record

49 tests passed, with the existing named-pipe single-instance test excluded in this restricted environment. Source compilation and git diff whitespace checks passed. A separate reviewer identified five issues, all corrected with regression tests. The updated native settings window was opened and visually checked.

Independent appearance initialization is persisted explicitly. Source rectangles are cropped before painting to avoid large intermediate images. Settings editor surfaces remain transparent to the intended themed parent. Previews render using target window dimensions. Images are imported on save even if a built-in theme is active.

Implementation choices use percentage-based crop dimensions and a 0–40 px blur range. Control surfaces follow the chosen font color for readable contrast. Work remains local and uncommitted. The existing single-instance pipe limitation is unchanged, so native inspection used the temporary preview launcher.
