# Test guide

All tests run with `pytest` against a **real SQLite database in memory** (`:memory:`), built from the real `schema.sql`. Nothing is faked except in the rollback tests, one locked-file test, one test that changes the current folder, one API test that makes a service fail, two `HttpClient` tests that answer with a fixed server error and the server runner test (see [Fakes](#fakes)).

```bash
uv run pytest                                              # run everything
uv run pytest -v                                           # one line per test
uv run pytest tests/services                               # one folder
uv run pytest tests/services/orders/test_complete_step.py  # one file
uv run pytest -k "parent_finish"                           # tests whose name matches
uv run pytest --collect-only -q                            # list every test without running it
```

## Layout

Test files are grouped by layer, and `services/` is grouped by concern.

```
tests/
├─ conftest.py          # shared fixtures
├─ test_config.py       # settings file and paths
├─ test_seed.py         # sample data
├─ db/                  # schema and db helpers
├─ services/
│  ├─ auth/             # passwords, accounts, sessions, roles
│  ├─ catalog/          # workstations, operators, parts, process plans
│  ├─ orders/           # creating orders, finishing steps, active jobs
│  ├─ drawings/         # drawing paths and cleanup
│  ├─ reports/          # completed orders, trace, multi-ordered parts
│  └─ test_services_boundary.py
├─ api/                 # HTTP API, server runner, LocalClient and HttpClient
└─ ui/                  # widgets and the step tree
```

## What each test checks

There is no per-test table here on purpose: a table that repeats every test name goes stale and is expensive to keep in sync. Instead:

- **Test names are full sentences.** `test_start_exactly_at_parent_finish_is_accepted` says what it proves.
- **Each test file starts with a module docstring** that states the rule or the function it covers.
- **`pytest --collect-only -q`** always gives the current list. The test count is whatever `pytest` reports (CI shows it); it is not written in the docs.

## Shape of the suite

The suite is not a classic test pyramid. Business rules and SQL are tightly coupled here (constraints, transactions, report queries), so mocking the database would prove almost nothing. Most of the weight is therefore in the middle layer: real `services` code on a real database.

| Layer | What it checks | Files (under `tests/`) |
|---|---|---|
| **Schema** | Database constraints directly with SQL, without `services`: foreign keys, `UNIQUE`, `CHECK`, `RESTRICT`, `CASCADE` and their boundaries, including the rules of `users`, `sessions` and `user_workstations` | `db/test_schema.py` |
| **`db` functions** | Insert and read helpers alone | `db/test_db_insert.py`, `db/test_db_read.py` |
| **`services` on a real DB** (largest layer) | Orders, step completion and reports, through `db` and SQLite together, plus the drawing path of a job or part | `services/orders/`, `services/reports/`, `services/drawings/test_get_drawing_path.py` |
| **Login and accounts** | Password hashing with `scrypt`, checking a username and password, creating the admin, operator logins and allowed workstations, session tokens (only the hash is stored, expiry, revoked sessions, inactive users) and the admin role check | `services/auth/` |
| **Definition data** (create and edit) | Workstations, operators and parts (with their process plan), including duplicate and drawing-file rules | `services/catalog/` |
| **Drawings folder cleanup** | Finding and removing PDFs in `drawings/` that no part uses | `services/drawings/test_orphan_drawings.py` |
| **`services` output boundary** | No `sqlite3.Row` reaches the UI: every list and report service returns plain dicts with the declared keys | `services/test_services_boundary.py` |
| **Client** | `LocalClient` mirrors the `services` functions: same names and parameters (without `conn` and `drawings_dir`), results and errors pass through | `api/test_client.py` |
| **API** | `create_app` through FastAPI's `TestClient` on the seeded in-memory database: status codes, JSON, the mapping of `ValidationError` to HTTP 400, and who may call what (401 and 403, including the station access of operators) | `api/test_api.py` |
| **HTTP client** | `HttpClient` mirrors `LocalClient` over HTTP: same method names and parameters, every read equals the `LocalClient` answer on the same database, writes reach the database through the API, HTTP 400, 401 and 403 become `ValidationError` or its subclasses, `logout` forgets the token, drawings are downloaded and uploaded under their original file names | `api/test_http_client.py` |
| **Server runner** | The API server listens on `127.0.0.1` only, without starting a real server | `api/test_server.py` |
| **Config** | Which settings file is read and how its paths resolve, with plain values and no real settings file | `test_config.py` |
| **Seed** | Sample data and sample orders built through `services` | `test_seed.py` |
| **Tree layout and rendering** | The pure layout function, and `build_tree_view` building a Flet control from real trace rows | `ui/test_tree_layout.py`, `ui/test_tree_view.py` |
| **UI helpers** | Digit conversion, typed-input parsing, list search, Jalali time display and plan-draft helpers of `ui.widgets`, without a Flet page | `ui/test_widgets.py` |
| **UI pages** | Not covered by automated tests | — |

Most of these are light integration tests: several real layers working together. The pure unit tests are `test_tree_layout.py`, `test_config.py`, the digit, input, search and time sections of `test_widgets.py`, and the tree-shape section of `test_opc_plan.py` (no Flet page and no SQL).

## Fakes

Rollback tests prove that the real transaction leaves no half-written data and no half-copied file, so the database stays real and only one step fails:

- A function in the `db` module is replaced with `monkeypatch` to fail midway. This works because `services` calls it as `db.<name>`.
- File-copy rollback tests patch `shutil.copy2` instead.
- The locked-file test in `test_orphan_drawings.py` makes `Path.unlink` fail for one file, to simulate a PDF that Windows keeps open.
- One test in `test_config.py` uses `monkeypatch.chdir` to move into a temporary folder, to prove that a relative path in the environment variable starts at the current folder.
- One test in `test_api.py` replaces `services.list_workstations` with a function that raises `ValidationError`, to prove the error handler turns it into HTTP 400 (no read endpoint can fail by itself yet).
- Two tests in `test_http_client.py` give `HttpClient` an `httpx2.MockTransport` that always answers HTTP 500: one proves that an error status without a rule message is raised and not turned into `ValidationError`, the other that `logout` forgets the token even when the server fails. Every other `HttpClient` test talks to the real API through `TestClient`.
- `test_server.py` replaces `uvicorn.run` to record its arguments instead of starting a server, and `setup_logging` so the test does not write to the real log file.

Single-write functions (`create_workstation`, `update_workstation`, `update_operator`) have no rollback test: with one `INSERT` or `UPDATE` nothing can be left half-written. Functions that write several rows or copy a file (`create_order`, `complete_step`, `create_part_with_plan`, `update_part`, `set_operator_login`, `set_operator_workstations`) do have one.

## Shared setup (`conftest.py`)

`tests/conftest.py` sits at the top, so `pytest` gives its fixtures to every subfolder without an import.

| Fixture | What it gives |
|---|---|
| `conn` | A fresh empty in-memory database with the schema applied. Closed after each test. |
| `seeded` | `conn` plus the sample definitions committed (workstations, operators, two parts). **No orders.** |

Sample parts used in many tests:

- `P-001`: a chain of 4 steps (cut, CNC, paint, assembly).
- `P-002`: a tree. Cut, then CNC, then two parallel branches (paint and polish) that are both leaves.

Small helpers such as `_part_id`, `_new_order`, `_order_step_id`, `_station_id` and `_operator_id` are repeated in each file on purpose. They are not fixtures, so each file can be read on its own.

Tests that copy, create or delete files use pytest's `tmp_path`, so the real `drawings/` folder is never changed. The only test that reads it is `test_sample_drawing_files_exist`, which finds the sample drawings from its own file, not from `config.toml`. That is why `test_seed.py` must stay directly in `tests/`.

The API and `HttpClient` tests need one more piece: an in-memory database exists only inside the connection that created it, so they hand the API a `connect` function that returns the seeded connection with `close()` ignored (`_SharedConnection`, repeated in both files). In `test_http_client.py` the server's drawings folder is `tmp_path/"drawings"` and the PDFs a user "picks" are made in `tmp_path/"incoming"`; keeping them apart is what makes `services` copy the file instead of using it where it is.

## Conventions

- Each `services` concept has its own test file. A new test goes into the existing file of its concept, not into a new one.
- A new test file goes into the folder of its layer or concern. The folders have no `__init__.py`, so every file name must be unique across all of them.
- A test builds one valid case and breaks only one value, so it fails on exactly the rule it targets.
- A test that expects a rejection also checks a key part of the Persian message (`match=`) where the rules of the file have distinct messages, so it cannot pass because another rule rejected first.
- Rules with a limit (`<`, `<=`) get a "limit is accepted" test next to the "beyond the limit is rejected" test.
- Tests may write SQL directly to prepare or inspect data. Only `ui/` and `services` are forbidden from containing SQL.
- `services` returns plain dicts (declared as `TypedDict`s), so tests of `services` read rows by key. The `db` helpers still return `sqlite3.Row`.
- Tests that create, copy or delete files use `tmp_path` and compare a snapshot before and after, to prove a rejected call changed nothing.
- Tests of an edit function also check what stayed the same: after a rejected edit the old values are still there, and saving a record with its own values is not a duplicate.
- Tests that finish several steps use times that follow the plan: step N runs from `(8 + N):00` to `(9 + N):00`, so no step starts before its parent has finished.
- A new `services` list or report function needs a `TypedDict` and a case in `services/test_services_boundary.py`.
- A new `LocalClient` method needs a method with the same name and parameters on `HttpClient`, and a case in `test_http_client.py` that checks it against the API. `test_http_client.py` fails if one side has a method the other lacks (only `login`, `logout` and `close` exist on `HttpClient` alone).