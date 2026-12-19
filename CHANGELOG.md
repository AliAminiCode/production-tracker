# Changelog

## 1.4.0 (2026-12-19)

### Features

- Make config paths relative to the settings file and choose it by environment variable (0405b18)

### Bug Fixes

- Skip the drawings cleanup when the folder holds no registered drawing (c868e33)
- Create the log folder with its parents (84b3c40)

### Refactors

- Move more design values to `theme.py` (8b4bb4b)

### Tests

- Find the sample drawings from the test file, not from the config (7f44075)

### Documentation

- Describe the configurable paths in the READMEs (8387838)
- Add the config tests to the test guide (8798873)

## 1.3.0 (2026-12-17)

### Features

- Refresh the sidebar, tables, row buttons and status badges (437df20)
- Polish the operator form submit button, scrap box and date inputs (ae2a992)
- Restyle the part editor (1b431ab)
- Polish pages, dialogs and the plan tree (a969787)

### Documentation

- Update screenshots for the new design (01874f9)

### Chores

- Ignore the local hot reload entry (1c8a104)

## 1.2.0 (2026-12-14)

### Refactors

- Add `LocalClient` and move the workstations page to it (4391bae)
- Move the operators page to the client (08807de)
- Move the parts page to the client (cada065)
- Move the orders page to the client (c4e8b02)
- Move the reports page to the client (19d4bbd)
- Move the operator page to the client (13e404d)
- Remove the migrated pages switch from the app shell (651f3f4)

### Tests

- Add module docstrings to test files (dcea57b)

### Documentation

- Add the MIT license (6e8c464)
- Shrink the test guide to structure and conventions (97ecaa4)
- Add the CI status badge to the READMEs (4ffa795)
- Describe the client layer in the READMEs and test guide (da860e1)

### Chores

- Add the CI workflow for lint, format check and tests (568d0fe)

## 1.1.0 (2026-12-02)

### Features

- Add the `create_workstation` service with name normalization for duplicate checks (ab89111)
- Add the `create_operator` service (5a10f0a)
- Add the `create_part` service with the one-drawing-per-part rule (4043761)
- Add the `create_opc_plan` service with tree validation and a single transaction (f656082)
- Add the `update_workstation` service (816a7e3)
- Add the `update_operator` service (b39f333)
- Add the `update_part` service (6b14f50)
- Add list search helpers to the UI widgets (9feef36)
- Add the workstations page and group the sidebar into production flow and base definitions (dd11e58)
- Add the operators page and the sidebar icons (7a04398)
- Add `create_part_with_plan` to save a part and its plan in one transaction (c80e210)
- Add the status switch to the tree view and the plan draft helpers (d9da6dc)
- Add the parts page with a read-only plan tree (68f4b6a)
- Name the owning part in duplicate messages and accept only `.pdf` drawings (358bbd6)
- Copy the chosen drawing into `drawings/` when creating a part (aef1d89)
- Add the `remove_with_descendants` helper for plan drafts (2df8c73)
- Add part creation with an interactive plan tree (a057740)
- Remove unused drawing files at startup (2872825)

### Bug Fixes

- Scroll wide plan trees sideways and start at the middle (6da2252)
- Copy the chosen drawing into `drawings/` when editing a part (a41bb1d)

### Refactors

- Remove `create_part` and `create_opc_plan`, the UI only uses `create_part_with_plan` (26b2d20)
- Flatten drawings storage: only a file name is stored, never a path (3ac574e)
- Remove the empty-path check, the path now comes from the picked file (4acb42b)

### Tests

- Cover schema constraints and boundaries (a6a8841)
- Check `complete_step` error messages and time boundaries (95c8618)
- Cover order quantity edge cases and default order time (18fb230)

### Documentation

- Add the test guide for the create and edit tests (9f5f16b)
- Update the test guide for part, plan and widget tests (94f384a)
- Describe definition data management in the README (912e0cd)
- Fix the `plan_to_draft` docstring, it only shows a saved plan read-only (c7b87b0)
- Update the test guide for the new and rewritten tests (a746a49)
- Describe the drawings cleanup and the flat drawings folder in the README (3863537)

### Chores

- Ignore drawings added through the app (08190e0)

## 1.0.2 (2026-11-24)

### Features

- Show report dates in Jalali with Persian digits, and add tests for the UI display and input helpers (7e25516)

## 1.0.1 (2026-11-23)

### Features

- Return plain `dict` rows from services instead of `sqlite3.Row` (818511e)

### Refactors

- Move the step start rule (start after the parent finished) from the UI to services (a9043d0)
- Move the order quantity limit from the UI to services (b94211a)

### Documentation

- Describe the services output boundary (080d047)

## 1.0.0 (2026-11-20)

### Features

- Add the database schema with constraints and schema tests (a45c3a5)
- Add the config loader, SQLite connection and logging (730cbe9)
- Add insert and read functions for the definition tables (7f62f39)
- Add the seed for definition data and sample drawings (96ddfc2)
- Add the `create_order` service with transactional order steps (31bd64d)
- Add `complete_step` with validation, child activation and order completion (a8b2d08)
- Add the active step list and list services for the UI (703116f)
- Add the drawing path lookup for the operator form (fe0cc55)
- Add the multi-ordered parts report (c03ca8a)
- Add the completed orders report with the step trace (b579938)
- Add sample orders to the seed (2a2abb2)
- Read the assets folder and log file from config (f8fe0fd)
- Take the step input from the parent step output (3fc6413)
- Add the pure tree layout with tests (8ac5935)
- Add the UI theme, log helpers and shared widgets (5b6f1af)
- Add the tree view renderer with tests (df75613)
- Add the operator page (2ebe8ff)
- Add the order page (26df89a)
- Add the reports page with the step tree (8153bc9)
- Add the app shell, assets and entry point (abd0bbc)
- Reject a child step that starts before its parent finished (f14c5ca)

### Bug Fixes

- Share the SQLite connection across Flet threads (b63ae40)

### Documentation

- Add the README, the test guide and screenshots (d8aaaff, ff6f927, 8c2605d)
- Add the Persian README and the Persian test guide (1d54f6e, 1ba38a5)

### Chores

- Set up the project (ce01629)
- Ignore editor settings, local experiments, the demo services file and the structure dump (46a082d, 1980421)
- Set the pytest test paths (4d17c7c)
- Fix ruff warnings in widgets (3a9fd84)