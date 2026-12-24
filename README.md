# Production Tracker

<p>
  <a href="https://github.com/AliAminiCode/production-tracker/actions/workflows/ci.yml?query=branch%3Amain"><img align="right" src="https://github.com/AliAminiCode/production-tracker/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  🇬🇧 English · <a href="README.fa.md">🇮🇷 فارسی</a>
</p>

A desktop app for tracking the production of machine parts, from order to completion. Every part has a fixed process plan (OPC) made of steps arranged as a tree. A production order creates one job per step, each operator records the quantities and times of the job at their workstation, and finishing a step unlocks the next one. Built with Python, [Flet](https://flet.dev) and SQLite, with a Persian (RTL) interface.

## Features

- **Tree-shaped process plan**: each step has at most one parent and may lead to several parallel branches. A step can only start after its parent is done.
- **Production orders**: choosing a part and a quantity creates one job per plan step. Only the root step starts active, all others start locked.
- **Operator form**: pick a workstation, see its active jobs, open the part's PDF drawing, and record output quantity, start time, end time and operator. The input quantity is not typed: it is the output of the parent step (the order quantity for the root step).
- **Scrap tracking**: scrap of a step is `input - output`, stored implicitly and shown per step.
- **Three reports**: completed orders (with the step-by-step trace, a visual step tree and delivered quantity), frequently ordered parts and orders in progress.
- **Definition data**: add and edit workstations, operators and parts. A new part is saved together with its process plan, built as an interactive draft tree, and its PDF drawing is copied into `drawings/`. Editing a part can replace its drawing with another PDF. Nothing can be deleted, and a saved plan cannot be edited.
- **Users and access (HTTP API)**: login with session tokens, an admin role and operator roles; an operator works only at the workstations the admin allowed.
- **Drawings folder cleanup**: `drawings/` is managed by the app. At start, PDFs in it that no part uses are removed.
- **Transactional logic**: finishing a step, unlocking its children and closing the order happen in one database transaction.
- **HTTP API**: the same core served with FastAPI, with interactive Swagger docs.
- **Small footprint**: standard-library `sqlite3` with no ORM, and `flet` for the UI.

## Screenshots

<table>
  <tr>
    <td width="33%"><img src="images/operator.png" alt="Operator page"></td>
    <td width="33%"><img src="images/new-order.png" alt="Order registration"></td>
    <td width="34%" rowspan="2"><img src="images/order-trace.png" alt="Order trace with step tree"></td>
  </tr>
  <tr>
    <td width="33%"><img src="images/completed-orders.png" alt="Completed orders"></td>
    <td width="33%"><img src="images/multi-ordered-parts.png" alt="Frequently ordered parts"></td>
  </tr>
</table>

Want to see more (editing a part, workstations, operators and the step dialogs)? [Browse all screenshots](https://github.com/AliAminiCode/production-tracker/tree/main/images).

## Installation

Requires **Windows**, **Python 3.12+** and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/AliAminiCode/production-tracker.git
cd production-tracker
uv sync
```

## Quick Start

```bash
uv run python -m production_tracker.seed
uv run production-tracker
```

The seed command creates `production_tracker.db` from `schema.sql` and fills it with sample data: five workstations, three operators, two parts (a linear chain and a tree with two parallel branches), and three sample orders. If the database file already exists, the script asks before deleting it.

Run the commands from the project folder with `uv run`. With the default `config.toml`, paths are relative to the project root, and the database file is not stored in git, so the seed step is required on a fresh clone.

The "show drawing" button opens the part's PDF from `drawings/` with the default Windows viewer (`os.startfile`), which is why the app is Windows-only.

### Configuration

`config.toml` holds four paths: `db_path`, `drawings_dir`, `assets_dir` and `log_file`. Each must be a non-empty text.

- A relative path starts at the folder of the settings file itself (not at the current folder). An absolute path is used as it is.
- To use another settings file, set the environment variable `PRODUCTION_TRACKER_CONFIG` to its path. An empty value counts as not set, and a relative value starts at the current folder. The app and the seed command read the same file.
- The app does not create the database folder: it must already exist, so a wrong path cannot silently create an empty database. The log folder is created on start, and the drawings folder when the first drawing is copied.

For example, in PowerShell:

```powershell
$env:PRODUCTION_TRACKER_CONFIG = "D:\tracker\config.toml"
uv run python -m production_tracker.seed
uv run production-tracker
```

### Local API

```bash
uv run production-tracker-api
```

Interactive docs (Swagger) are at `http://127.0.0.1:8000/docs`. The server listens on this machine only, and requests write to the same database as the app.

Create the single admin once, on the machine that holds the database:

```bash
uv run python -m production_tracker.admin
```

`POST /login` returns a token, sent as `Authorization: Bearer <token>`; a session lasts 12 hours and `POST /logout` ends it.

| Who | May |
|---|---|
| Admin | Everything: definition data, operator logins and allowed workstations, orders, reports, and recording a job for any operator |
| Operator | Read the definition data; see, open the drawing of and finish jobs only at allowed workstations, only in their own name |

The desktop app calls the core directly and has no login yet.

### The drawings folder

`drawings/` is flat: the database stores only a file name, never a path. A PDF you pick in the app is copied into `drawings/` under its own name (a file picked from a subfolder is copied to the top level), and an existing file with the same name is never overwritten. Added PDFs are not tracked by git (only the two sample drawings are).

The folder is managed by the app: every time the app starts, PDFs directly inside `drawings/` that no part uses are deleted. Do not keep other PDFs there, and do not point `drawings_dir` at a shared folder. Subfolders and files of other types are never touched, a database with no parts never causes any deletion, and a folder that holds none of the registered drawings is treated as the wrong folder and is not cleaned.

## Architecture

The core has two layers, `services` and `db`. The desktop app reaches it through a client, and the HTTP API is a thin layer over the same `services`. Only `db.py` contains SQL.

```mermaid
flowchart LR
    ui["ui/ (Flet pages)"] --> client["client.py<br/>LocalClient"]
    client --> services["services/<br/>rules and transactions"]
    http["http_client.py<br/>HttpClient"] --> api["api.py<br/>FastAPI"]
    api --> services
    services --> db["db.py<br/>all SQL"]
    db --> sqlite[("SQLite")]
```

- **`ui/`** handles display and input only. It talks to a client object and never imports `services` or `db`.
- **`client.py`** is the one door between the UI and the core. `LocalClient` calls `services` in the same process and holds the database connection and the drawings folder, so pages never see them. Each method has the name and parameters of its `services` function.
- **`api.py`** exposes the core over HTTP. Each request gets its own database connection, and a `ValidationError` becomes HTTP 400. It holds no business rule and no SQL.
- **`http_client.py`** has the methods of `LocalClient` over HTTP, plus `login`, `logout` and `close`, so the pages can later switch to it. HTTP 400, 401 and 403 become `ValidationError`, `SessionError` and `PermissionDeniedError`. The desktop app does not use it yet.
- **`services/`** validates input, raises `ValidationError` with a Persian message, and owns the transactions (`with conn:`), including the drawing copy of `create_part_with_plan` and `update_part`. It also finds and removes unused drawing files, and holds password hashing, the login check, sessions and the access rules used by the API. It returns plain `dict` rows declared as `TypedDict`s, so callers never depend on `sqlite3.Row`.
- **`db.py`** holds every query. Queries are parameterized and `PRAGMA foreign_keys = ON` is set on every connection.

### Data model

Eight tables. `opc_steps` is the fixed plan of a part; `order_steps` is the execution of that plan for one order. `users` holds the people, `sessions` their logins and `user_workstations` the workstations each operator is allowed to use.

```mermaid
erDiagram
    parts ||--o{ opc_steps : "has plan"
    workstations ||--o{ opc_steps : "runs at"
    opc_steps ||--o{ opc_steps : "parent of"
    parts ||--o{ production_orders : "ordered as"
    production_orders ||--o{ order_steps : "creates"
    opc_steps ||--o{ order_steps : "instance of"
    users ||--o{ order_steps : "performs"
    users ||--o{ sessions : "logs in"
    users ||--o{ user_workstations : "allowed at"
    workstations ||--o{ user_workstations : "allows"

    production_orders {
        int order_id PK
        int quantity
        text ordered_at
        text completed_at "NULL until the last step is done"
    }
    order_steps {
        int order_step_id PK
        text status "locked, active or done"
        int input_qty
        int output_qty "scrap = input_qty - output_qty"
        text started_at
        text finished_at
    }
```

Key constraints: one root step per part (partial unique index), a `done` step must carry all its recorded values, and `0 <= output_qty <= input_qty`.

## Key design decisions

- **Tree without merging.** The plan is a tree, so parallel branches are modeled as different components of the same final unit. The order quantity is the number of final units, and the output of a parent is not split between its children.
- **Delivered quantity is an upper bound.** It is `MIN(output_qty)` over the leaf steps (steps with no children). Individual pieces are not tracked, so the number is not claimed to be exact.
- **`completed_at` is stored on purpose.** It is a deliberate copy of the last `finished_at`, written in the same transaction that finishes the last step. This keeps the completed-orders report a simple `WHERE completed_at IS NOT NULL`.
- **The active check lives inside the `UPDATE`.** `WHERE status = 'active'` plus a `rowcount` check makes double submits impossible.
- **A part and its plan are saved together.** One transaction writes the part and all its steps, then copies the PDF last; a failed copy rolls everything back, so a part without a plan cannot appear.
- **The app owns the drawings folder.** It is flat and every PDF in it belongs to a part, so unused files are cleaned at start. The old file of a replaced drawing becomes unused and is removed at the next start; nothing is ever renamed or overwritten.
- **No delete, no plan editing.** Definition data is referenced by orders (`ON DELETE RESTRICT`), so deleting would break history. Editing a saved plan would break existing orders; plan versioning is the proper fix and is out of scope. The one row delete replaces an operator's allowed workstations: those rows are current permissions, not history.
- **The UI talks to a client, not to the core.** Pages call `LocalClient` methods that mirror the `services` functions, so the core can later be reached over a network without rewriting the pages.
- **No ORM.** There are few tables and the SQL and transactions stay explicit and easy to explain.

## Jalali dates

Times are picked with a Persian (Jalali) date picker plus a typed `HH:MM`. Times shown in the report tables are converted to Jalali too, with Persian digits. The database always stores Gregorian `YYYY-MM-DD HH:MM:SS`, so conversion happens only at the edge, in the UI.

## Project structure

```
production-tracker/
├─ src/production_tracker/
│  ├─ __init__.py      # entry point, logging setup and drawings cleanup at start
│  ├─ config.py        # reads config.toml and builds paths
│  ├─ db.py            # connection and all SQL
│  ├─ services/        # business rules, transactions, drawings, accounts, sessions, access
│  ├─ admin.py         # command line: creates the admin
│  ├─ client.py        # the one door between the UI and the core (LocalClient)
│  ├─ api.py           # HTTP API (FastAPI), a thin layer over services
│  ├─ server.py        # runs the API with uvicorn on 127.0.0.1
│  ├─ http_client.py   # HttpClient: the LocalClient methods over HTTP
│  ├─ schema.sql       # tables, constraints, indexes
│  ├─ seed.py          # creates the database with sample data
│  └─ ui/              # Flet pages
│     ├─ app.py               # window shell and sidebar
│     ├─ operator_page.py     # pick a job and record its result
│     ├─ orders_page.py       # create a production order
│     ├─ reports_page.py      # completed orders, trace, frequent parts, in progress
│     ├─ workstations_page.py # list, add and rename workstations
│     ├─ operators_page.py    # list, add and edit operators
│     ├─ parts_page.py        # list parts, add one with its plan, edit its details
│     ├─ tree_layout.py       # pure layout of the step tree (no Flet)
│     ├─ tree_view.py         # draws the tree with Flet
│     ├─ widgets.py           # shared controls and display helpers
│     ├─ theme.py             # colors, sizes, fonts
│     └─ trace.py             # tagged log helpers
├─ tests/              # pytest, in-memory database built from schema.sql
├─ drawings/           # PDF drawings, managed by the app (unused PDFs are removed at start)
├─ assets/             # app icon and Vazirmatn fonts
├─ config.toml         # database path, drawings and assets folders, log file
└─ pyproject.toml
```

## Testing

`pytest` runs against an in-memory database created from `schema.sql`. It covers the schema constraints, order creation, finishing a step (validation, unlocking children, filling `completed_at`, rollback on failure), both reports, the in-progress orders, the step trace, password hashing, login, sessions and access rules, the HTTP API, its server runner and `HttpClient`, adding and editing workstations, operators and parts, the process plan rules, saving a part with its plan and drawing and replacing a drawing (including rollback), the cleanup of unused drawing files, the seed data, the client layer, the configuration paths, the tree layout and rendering, and the UI display helpers (digits, typed input, list search, Jalali time display, plan draft).

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

For the shape of the test suite, its fixtures and conventions, see the [test guide](tests/README.md).

## Roadmap

- Desktop app on top of the HTTP API, with login
- Docker image and a launcher for server and app
- Admin and user CLI, with Persian and English error messages
- An assistant agent that works through the same business rules