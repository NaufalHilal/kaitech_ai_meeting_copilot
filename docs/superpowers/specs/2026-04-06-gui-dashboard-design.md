# GUI Dashboard Redesign Spec

Date: 2026-04-06  
Project: `audio_to_text`  
Scope: Upgrade PyQt5 GUI (`gui.py`) to a modern dashboard style with user-selectable theme and small UX improvements.

## Goals

- Improve visual quality and information hierarchy.
- Keep existing app behavior and callbacks compatible.
- Add user-selectable theme (`Light` / `Dark`).
- Add practical UX improvements:
  - Clear button for transcript and AI panes
  - Timestamp on appended transcript lines
  - Colored status indicator for app state

## Non-Goals

- No backend/audio pipeline refactor.
- No provider integration changes.
- No new persistence/storage layer.

## Current State Summary

- Single-column `QVBoxLayout`.
- Basic controls: status label, provider dropdown, start/stop button.
- Two text areas: transcript and AI suggestions.
- Minimal styling, no theme switcher, no clear action, no timestamp formatting.

## Proposed Architecture

### Layout Structure

- Root container with dashboard spacing and consistent paddings.
- Header section:
  - Title: `AI Interview Copilot`
  - Subtitle: brief context/help text
- Control bar section:
  - Provider selector
  - Theme selector
  - Start/Stop primary action button
  - Clear secondary action button
- Content section:
  - Two side-by-side panels (responsive to window width)
  - Left panel: Transcript log
  - Right panel: AI suggestions (read-only)
- Footer section:
  - Status chip (color + text)

### Component Boundaries

- Keep current signal bridge and callback interfaces.
- Add internal helper methods in `App`:
  - `build_ui()` for widget tree creation
  - `apply_theme(theme_name)` for stylesheet assignment
  - `set_status(state, detail)` for status text + chip color
  - `append_transcript(text)` and `append_ai(text)` for formatting rules
  - `clear_logs()` for clear action

## Theme System

### Theme Options

- Dropdown values: `Light`, `Dark`.
- Default: `Light`.

### Theme Tokens

Each theme defines:

- `bg_app`
- `bg_card`
- `border`
- `text_primary`
- `text_muted`
- `accent`
- `accent_hover`
- `status_idle`
- `status_listening`
- `status_stopped`
- `status_error`

### Styling Direction

- Modern dashboard visuals:
  - Card panels with rounded corners
  - Clear border contrast
  - Comfortable spacing
  - Readable UI font stack
- AI pane remains monospaced/readability-focused.

## UX Behavior

### Start/Stop

- Existing callback behavior remains unchanged.
- Button label toggles `Start` / `Stop`.
- Status chip and status text reflect current state.

### Provider Switching

- Existing provider callback remains unchanged.
- If idle, status updates with selected provider context.

### Theme Switching

- Applying a new theme immediately updates all controls and panels.
- Functional behavior must not change during theme switch.

### Clear Action

- Clears transcript and AI text panes.
- Keeps current run state unchanged.

### Timestamp Rules

- Transcript appends with local time prefix: `[HH:mm:ss] message`.
- AI pane keeps streaming behavior; timestamp optional and not required.

## Error Handling

- If invalid/unknown theme value appears, fallback to `Light`.
- Status method should handle unknown states gracefully using neutral styling.

## Testing Plan

- Launch UI and verify no startup regressions.
- Verify theme dropdown switches visual theme correctly.
- Verify start/stop toggles state and status chip color.
- Verify provider change still triggers callback and status update.
- Verify transcript appends with timestamp.
- Verify clear button empties both panes.
- Manual resize check on smaller and larger window sizes.

## Risks and Mitigations

- Risk: style rules unintentionally reduce text contrast.
  - Mitigation: test both themes with long sample text.
- Risk: refactor accidentally breaks existing callback flow.
  - Mitigation: preserve callback method signatures and signal wiring.

## Implementation Notes

- Primary file: `gui.py`.
- Optional minor update in `main.py` only if needed for app-wide defaults.
- Keep changes localized to avoid backend impact.
