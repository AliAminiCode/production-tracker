# Changelog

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