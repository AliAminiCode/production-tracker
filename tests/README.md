# Test guide

🇬🇧 English · [🇮🇷 فارسی](README.fa.md)

All tests run with `pytest` against a **real SQLite database in memory** (`:memory:`), built from the real `schema.sql`. Nothing is faked except in six rollback tests and one test of a locked file (see below). The suite has 285 tests in 21 files.

```bash
uv run pytest            # run everything
uv run pytest -v         # one line per test
uv run pytest tests/test_complete_step.py   # one file
uv run pytest --collect-only -q             # list tests without running them
```

## Shape of the test suite

The suite is not a classic test pyramid. Business rules and SQL are tightly coupled here (constraints, transactions, report queries), so mocking the database would prove almost nothing. Most of the weight is therefore in the middle layer: real `services` code on a real database.

| Layer | What it checks | Files |
|---|---|---|
| **Schema** | Database constraints directly with SQL, without `services`: foreign keys, `UNIQUE`, `CHECK`, `RESTRICT`, `CASCADE` and their boundaries | `test_schema.py` |
| **`db` functions** | Insert and read helpers alone | `test_db_insert.py`, `test_db_read.py` |
| **`services` on a real DB** (the largest layer) | Rules, transactions and reports, through `db` and SQLite together | `test_create_order.py`, `test_complete_step.py`, `test_list_active_steps.py`, `test_expected_input_qty.py`, `test_get_drawing_path.py`, `test_multi_ordered_parts.py`, `test_completed_orders.py`, `test_order_trace.py` |
| **Definition data** (create and edit) | Adding and editing workstations, operators and parts (with their process plan), with their duplicate and drawing-file rules | `test_workstations.py`, `test_operators.py`, `test_parts.py`, `test_opc_plan.py` |
| **Drawings folder cleanup** | Finding and removing PDFs in `drawings/` that no part uses (run at app start) | `test_orphan_drawings.py` |
| **`services` output boundary** | No `sqlite3.Row` reaches the UI: every list and report service returns plain dicts with the declared keys | `test_services_boundary.py` |
| **Seed** | Sample data and sample orders built through `services` | `test_seed.py` |
| **Tree layout** | The pure layout function, plus its use on real trace rows | `test_tree_layout.py` |
| **Tree rendering** | `build_tree_view` builds a Flet control from real trace rows, and the scroll offset helper | `test_tree_view.py` |
| **UI helpers** | Digit conversion, typed-input parsing, list search, Jalali time display and plan-draft helpers of `ui.widgets`, without a Flet page | `test_widgets.py` |
| **UI pages** | Not covered here | — |

Most of these are light integration tests: several real layers working together. The pure unit tests are in `test_tree_layout.py`, the digit, input, search and time sections of `test_widgets.py`, and the first section of `test_opc_plan.py` (the tree shape check, no Flet page and no SQL). The plan-draft tests in `test_widgets.py` read a seeded database for realistic plans; only the last test of `test_tree_layout.py` feeds real trace rows from `services` to the layout.

The only fakes are six rollback tests and one locked-file test. Four rollback tests use `monkeypatch` to make one `db` function fail halfway: `test_create_order.py`, `test_complete_step.py` (two) and `test_opc_plan.py` (for `create_part_with_plan`). Two more make the file copy (`shutil.copy2`) fail halfway: one in `test_opc_plan.py` (`create_part_with_plan`) and one in `test_parts.py` (`update_part`). The database stays real, because the point is to prove that the real transaction leaves no half-written data, and no half-copied file. The locked-file test in `test_orphan_drawings.py` makes `Path.unlink` fail for one file, to simulate a PDF that Windows keeps open.

The single-write functions (`create_workstation`, `update_workstation` and the like) have no rollback test: with one `INSERT` or `UPDATE` there is nothing that can be left half-written. `create_part_with_plan` writes several rows and copies a file, and `update_part` writes a row and may copy a file, so both have rollback tests.

## Shared setup (`conftest.py`)

| Fixture | What it gives |
|---|---|
| `conn` | A fresh empty in-memory database with the schema applied. Closed after each test. |
| `seeded` | `conn` plus the sample definitions committed (5 workstations, 3 operators, 2 parts). **No orders.** |

Sample parts used in many tests:

- `P-001`: a chain of 4 steps (cut, CNC, paint, assembly).
- `P-002`: a tree. Cut, then CNC, then two parallel branches (paint and polish) that are both leaves.

Small helpers such as `_part_id`, `_new_order`, `_order_step_id`, `_station_id` and `_operator_id` are repeated in each file on purpose. They are not fixtures, so each file can be read on its own.

Tests that copy, create or delete files (`create_part_with_plan`, `update_part`, `get_drawing_path`, the orphan cleanup) use pytest's `tmp_path`, so the real `drawings/` folder is never changed. The only test that reads it is `test_sample_drawing_files_exist`.

## File by file

### `test_schema.py`: database constraints

Inserts raw rows with SQL and checks that the schema itself rejects bad data. `services` is not involved. Because `services` checks duplicates before writing, these are the only tests that prove the database is the safety net behind those checks. Total: 30 tests.

| Test | What it checks |
|---|---|
| `test_foreign_keys_are_enforced` | An order for a part that does not exist is rejected (`PRAGMA foreign_keys` is on). |
| `test_definition_row_used_by_an_order_cannot_be_deleted` (4 cases: workstation, operator, plan step, part) | `ON DELETE RESTRICT`: a row that an order points to cannot be deleted. |
| `test_deleting_an_order_deletes_its_steps` | The only `CASCADE`: deleting an order removes its order steps. |
| `test_duplicate_part_code_is_rejected` | Two parts cannot share a code (`UNIQUE`). |
| `test_duplicate_workstation_name_is_rejected` | Two workstations cannot share a name. |
| `test_duplicate_operator_full_name_is_rejected` | Two operators cannot share the same first and last name together. |
| `test_duplicate_step_number_in_one_part_is_rejected` | A part cannot have two steps with the same `step_no`. |
| `test_same_plan_step_cannot_be_added_twice_to_one_order` | One order cannot hold the same plan step twice. |
| `test_second_root_step_for_same_part_is_rejected` | A part can have only one root step (partial unique index). |
| `test_new_order_has_no_completion_time` | A new order has `completed_at = NULL`. |
| `test_order_quantity_must_be_positive` (2 cases: `0`, `-1`) | An order quantity of zero or less is rejected. |
| `test_step_status_must_be_one_of_the_three_values` | A status other than `locked`, `active` or `done` is rejected. |
| `test_input_qty_must_be_positive` | An `input_qty` of zero is rejected. |
| `test_done_step_with_all_values_is_accepted` | A fully filled `done` step is accepted (the positive control). |
| `test_done_step_must_have_all_recorded_values` | A `done` step with all values empty is rejected. |
| `test_done_step_missing_one_value_is_rejected` (5 cases: input, output, start, finish, operator) | A `done` step missing exactly one of its five values is rejected. |
| `test_output_qty_cannot_exceed_input_qty` | `output_qty > input_qty` is rejected. |
| `test_output_qty_cannot_be_negative` | A negative `output_qty` is rejected. |
| `test_finish_time_before_start_time_is_rejected` | `finished_at` earlier than `started_at` is rejected. |
| `test_boundary_values_are_accepted` (3 cases: output zero, output equal to input, finish equal to start) | The exact limits of the `CHECK` rules are allowed. |

### `test_db_insert.py`: insert helpers

| Test | What it checks |
|---|---|
| `test_insert_definitions_and_opc_tree` | `insert_workstation/operator/part/opc_step` store what they are given, and a child step points to its parent while the root has `NULL`. |

### `test_db_read.py`: read helpers

| Test | What it checks |
|---|---|
| `test_list_functions_return_sorted_rows` | `list_workstations`, `list_operators` and `list_parts` return rows in the documented order. |
| `test_get_part_returns_row_or_none` | `get_part` returns the row, or `None` for an unknown id. |
| `test_get_opc_steps_returns_only_that_part_in_step_order` | `get_opc_steps` returns only the steps of the given part, ordered by `step_no`. |

### `test_create_order.py`: F1, creating an order

Rejections check a key part of the Persian message, so a test cannot pass because a different rule rejected first. Total: 16 tests.

| Test | What it checks |
|---|---|
| `test_create_order_creates_one_step_per_opc_step` | The order is saved with its quantity and time, `completed_at` is empty, and one order step exists per OPC step. |
| `test_order_time_defaults_to_now` | Without an `ordered_at`, the saved time is the current time (between the clock before and after the call). |
| `test_only_root_step_starts_active` (2 cases: `P-001`, `P-002`) | Only the root step is `active`; every other step is `locked`. |
| `test_part_without_opc_cannot_be_ordered` | A part with no OPC is rejected with `ValidationError`; no order is saved. |
| `test_non_positive_quantity_is_rejected` (2 cases: `0`, `-3`) | Zero or negative quantity is rejected; no order is saved. |
| `test_non_integer_quantity_is_rejected` (4 cases: `True`, `2.5`, `"5"`, `None`) | Only a real `int` is a quantity. `True` is an `int` in Python, so the service compares the exact type; no order is saved. |
| `test_quantity_of_one_is_accepted` | The smallest valid quantity is allowed. |
| `test_quantity_above_the_limit_is_rejected` | A quantity above `MAX_ORDER_QUANTITY` (10,000) is rejected, and the message names the limit; no order is saved. |
| `test_quantity_exactly_at_the_limit_is_accepted` | A quantity exactly at the limit is allowed. |
| `test_unknown_part_is_rejected` | An unknown part id is rejected. |
| `test_failure_midway_leaves_no_partial_order` | **Rollback.** The second step insert is made to fail; afterwards there is no order and no order step. |

### `test_complete_step.py`: F2, finishing a step

The core of the project. It covers validation, the transaction and `completed_at`. Rejections check a key part of the Persian message. Total: 22 tests.

| Test | What it checks |
|---|---|
| `test_complete_step_records_values_and_marks_done` | Quantities, times and operator are saved and the status becomes `done`. |
| `test_completing_a_step_activates_only_its_child` | In a chain, only the next step becomes `active`; the rest stay `locked`. |
| `test_step_with_two_children_activates_both` | In the tree part, finishing CNC activates both parallel branches. |
| `test_locked_step_cannot_be_completed` | A `locked` step is rejected ("not active") and stays `locked`. |
| `test_step_cannot_be_completed_twice` | A second submit is rejected and the first values are kept (the `active` check lives inside the `UPDATE`). |
| `test_invalid_values_are_rejected` (7 cases) | Each case breaks one valid value and expects its own message: zero input, output above input, negative output, no operator, end before start, end before the order time, invalid time text. Each is rejected and the step stays `active`. |
| `test_finish_exactly_at_start_is_accepted` | The end time may equal the start time (the rule uses `<`). |
| `test_finish_exactly_at_order_time_is_accepted` | The end time may equal the order time. |
| `test_start_before_parent_finish_is_rejected` | A step that starts before its parent step finished is rejected (the message names the previous step) and stays `active`. |
| `test_start_exactly_at_parent_finish_is_accepted` | Starting at the exact moment the parent finished is allowed. |
| `test_unknown_order_step_is_rejected` | An unknown order step id is rejected. |
| `test_failure_after_marking_done_rolls_back` | **Rollback.** Unlocking the children fails; the step is still `active` and `output_qty` is still empty. |
| `test_completed_at_is_filled_only_by_the_last_step` | `completed_at` stays empty after steps 1 to 3 and is filled by step 4 with its `finished_at`. |
| `test_tree_order_completes_after_both_branches_with_latest_finish` | In the tree part the order closes only after both branches, and `completed_at` is the latest `finished_at`. |
| `test_completing_one_order_does_not_touch_another` | Closing one order leaves another order of the same part open. |
| `test_failure_while_filling_completed_at_rolls_back_the_last_step` | **Rollback.** Filling `completed_at` fails; the last step goes back to `active` and `completed_at` stays empty. |

### `test_list_active_steps.py`: operator page data

| Test | What it checks |
|---|---|
| `test_new_order_shows_only_its_root_step_at_its_workstation` | A new order appears only at the root step's workstation, with the right order, part, quantity and description. |
| `test_finished_step_moves_to_the_next_workstation` | After step 1 is done, the job leaves the cutting station and shows up at CNC. |
| `test_parallel_branches_appear_at_their_own_workstations` | The two parallel branches show up at the paint and polish stations. |
| `test_active_steps_are_ordered_by_order_id` | Jobs at one station are ordered by order id. |
| `test_list_functions_return_the_seed_data` | `list_parts`, `list_workstations` and `list_operators` return the 2, 5 and 3 seed rows. |

### `test_expected_input_qty.py`: step input follows the parent output

| Test | What it checks |
|---|---|
| `test_root_step_input_is_the_order_quantity` | The root step's expected input is the order quantity. |
| `test_next_step_input_is_the_output_of_the_previous_step` | Once a step is done, the next step's expected input is that step's output. |
| `test_input_follows_the_chain_through_several_steps` | The same rule holds step after step along a chain. |
| `test_both_parallel_branches_get_the_parent_output` | In the tree part, both parallel branches get the full output of their shared parent (it is not split). |

### `test_get_drawing_path.py`: the PDF button

Uses pytest's `tmp_path` as the drawings folder, so no real PDF is needed.

| Test | What it checks |
|---|---|
| `test_returns_full_path_of_the_existing_drawing` | The result is the drawings folder plus the part's file name. |
| `test_each_part_gets_its_own_drawing` | `P-002` gets `wheel_frame.pdf`. |
| `test_missing_drawing_file_is_rejected` | A missing file gives a `ValidationError`, not a crash. |
| `test_unknown_order_step_is_rejected` | An unknown order step id is rejected. |

### `test_multi_ordered_parts.py`: report F4

| Test | What it checks |
|---|---|
| `test_part_ordered_twice_is_listed_with_count_and_total` | A part ordered twice shows its order count (2) and total quantity (8). |
| `test_part_ordered_once_is_not_listed` | Parts with a single order are hidden. |
| `test_parts_without_orders_are_not_listed` | With no orders, the report is empty. |
| `test_parts_are_sorted_by_order_count_then_code` | Sorted by order count (descending), then by code. |

### `test_completed_orders.py`: report F3, the list

| Test | What it checks |
|---|---|
| `test_only_completed_orders_are_listed` | Only orders with `completed_at` appear, with the right part, quantity and completion time. |
| `test_no_completed_orders_returns_empty_list` | An order still in progress gives an empty list. |
| `test_chain_delivered_qty_is_the_last_step_output` | In a chain, delivered quantity is the output of the last step (45). |
| `test_tree_delivered_qty_is_the_minimum_of_the_leaves` | In the tree, delivered quantity is the smaller output of the two leaves (`MIN(40, 45) = 40`). This is an upper bound, not an exact count. |
| `test_latest_completion_comes_first` | The most recently completed order is listed first. |

### `test_order_trace.py`: report F3, order detail

| Test | What it checks |
|---|---|
| `test_chain_trace_lists_steps_in_order_with_scrap` | Steps come in `step_no` order with the previous step number, scrap (`input - output`), workstation, description, operator and times. |
| `test_tree_trace_shows_the_shared_previous_step` | The two parallel branches both show step 2 as their previous step. |
| `test_unfinished_steps_have_no_operator_or_scrap` | Steps not done yet have no operator and no scrap value. |
| `test_unknown_order_is_rejected` | An unknown order id gives a `ValidationError`. |

### `test_workstations.py`: add and rename workstations

Names are compared after normalizing (Arabic `ي`/`ك` become Persian `ی`/`ک`, extra spaces collapse), because the `UNIQUE` constraint compares exact text only. Total: 18 tests.

| Test | What it checks |
|---|---|
| `test_create_workstation_saves_the_name_and_returns_its_id` | The name is saved with spaces stripped and the new id is returned. |
| `test_empty_name_is_rejected` (3 cases: empty, spaces only, `None`) | An empty name is rejected; nothing is saved. |
| `test_duplicate_name_is_rejected` | The name of an existing station is rejected; it stays single. |
| `test_duplicate_with_extra_spaces_is_rejected` | The same name with extra spaces around it is still a duplicate. |
| `test_duplicate_with_arabic_letters_is_rejected` | The same name typed with Arabic `ك` and `ي` is a duplicate. |
| `test_different_name_is_accepted` | A different name is accepted (the positive control). |
| `test_update_workstation_saves_the_stripped_name` | Renaming saves the new name with spaces stripped. |
| `test_update_does_not_touch_other_workstations` | After a rename, every other station keeps its name. |
| `test_update_unknown_workstation_is_rejected` | An unknown id is rejected. |
| `test_update_with_empty_name_is_rejected` (3 cases) | An empty new name is rejected; the old name stays. |
| `test_update_to_another_stations_name_is_rejected` | Renaming to the name of another station is rejected; both stations keep their names. |
| `test_update_to_another_stations_name_with_arabic_letters_is_rejected` | The same check when the other name differs only by Arabic letters. |
| `test_update_with_the_same_name_is_accepted` | Saving a station with its own name is not a duplicate (the station itself is skipped). |
| `test_update_can_fix_arabic_letters_in_its_own_name` | A station stored with Arabic letters can be renamed to the Persian spelling. |

### `test_operators.py`: add and rename operators

The unique key is the **pair** (first name, last name), compared after normalizing. Total: 26 tests.

| Test | What it checks |
|---|---|
| `test_create_operator_saves_stripped_names_and_returns_its_id` | Both names are saved with spaces stripped and the new id is returned. |
| `test_empty_name_part_is_rejected` (6 cases) | An empty first name or an empty last name (empty, spaces only, `None`) is rejected; nothing is saved. |
| `test_duplicate_full_name_is_rejected` | An existing full name is rejected. |
| `test_duplicate_with_extra_spaces_is_rejected` | The same full name with extra spaces is a duplicate. |
| `test_duplicate_with_arabic_letters_is_rejected` | The same full name with Arabic `ي` and `ك` is a duplicate. |
| `test_same_first_name_with_a_different_last_name_is_accepted` | Two people may share a first name. |
| `test_same_last_name_with_a_different_first_name_is_accepted` | Two people may share a last name. |
| `test_update_operator_saves_the_stripped_names` | Both new names are saved with spaces stripped. |
| `test_update_does_not_touch_other_operators` | After an edit, every other operator is unchanged. |
| `test_update_unknown_operator_is_rejected` | An unknown id is rejected. |
| `test_update_with_an_empty_name_part_is_rejected` (6 cases) | An empty first or last name is rejected; the old name stays. |
| `test_update_to_another_operators_full_name_is_rejected` | Changing to the full name of an existing operator is rejected; no copy is created. |
| `test_update_to_another_operators_name_with_arabic_letters_is_rejected` | The same check when the other name differs only by Arabic letters. |
| `test_update_with_the_same_full_name_is_accepted` | Saving an operator with the same name is not a duplicate. |
| `test_update_can_change_only_the_last_name` | Changing only the last name works. |
| `test_update_can_fix_arabic_letters_in_its_own_name` | An operator stored with Arabic letters can be fixed to the Persian spelling. |

### `test_parts.py`: add and edit parts

A part is created with `create_part_with_plan`, so the tests here use a real source PDF in `tmp_path` and a minimal one-step plan; the plan rules are in `test_opc_plan.py`. Only `code` is `UNIQUE` in the schema, so part names may repeat. The `drawings/` folder is flat: the stored path is only a file name, never a path. The user picks a real PDF, it must end in `.pdf` (any letter case), and one drawing file belongs to one part (compared like Windows does: letter case is ignored). Editing a part never types a path: without a new file the part keeps its drawing, with one the PDF is copied into `drawings/` and nothing is renamed or overwritten. The duplicate-code and duplicate-file messages name the part that already owns them. Total: 43 tests.

**Creating a part**

| Test | What it checks |
|---|---|
| `test_create_saves_stripped_code_and_name_and_returns_its_id` | Code and name are saved with spaces stripped and the new id is returned. |
| `test_empty_code_or_name_is_rejected` (6 cases) | An empty code or name (empty, spaces only, `None`) is rejected; no part is saved and no file is copied. |
| `test_duplicate_code_is_rejected` | An existing code is rejected. |
| `test_duplicate_code_with_extra_spaces_is_rejected` | The same code with extra spaces is a duplicate. |
| `test_same_name_with_a_different_code_is_accepted` | A part may reuse another part's name. |
| `test_pdf_extension_in_any_case_is_accepted` (3 cases: `a.pdf`, `A.PDF`, `my.drawing.pdf`) | The extension check ignores letter case, and the stored path is the file name. |
| `test_missing_and_wrong_extension_give_different_messages` | No extension and a wrong extension (`.txt`) give different messages. |
| `test_duplicate_code_error_names_the_part_that_uses_it` | The message names the part that already has the code. |
| `test_duplicate_drawing_error_names_the_part_and_its_code` | A file used by another part is rejected, also with a different letter case; the message names the file, the part and its code. |

**Editing a part** (`update_part(conn, drawings_dir, part_id, code, name, source_pdf=None)`)

| Test | What it checks |
|---|---|
| `test_update_part_saves_stripped_code_and_name` | An edit saves code and name with spaces stripped. |
| `test_update_without_a_new_file_keeps_the_drawing_and_touches_no_file` | Without a new file the stored path stays and nothing is copied. |
| `test_update_with_a_blank_file_keeps_the_drawing` (3 cases: `None`, empty, spaces) | A blank file means "no new file". |
| `test_update_does_not_touch_other_parts` | After an edit, the other part keeps its values. |
| `test_update_unknown_part_is_rejected` | An unknown id is rejected. |
| `test_update_with_an_empty_field_is_rejected` (6 cases) | An empty code or name is rejected; the part keeps its old code. |
| `test_update_to_another_parts_code_is_rejected` | Changing to the code of another part is rejected and the message names that part. |
| `test_update_with_its_own_code_is_accepted` | Keeping its own code is not a duplicate (the part itself is skipped). |
| `test_update_name_to_another_parts_name_is_accepted` | Names may repeat, so this edit is accepted. |
| `test_new_file_is_copied_and_the_part_points_to_it` | The chosen PDF is copied with the same content, the part points to it and the original stays. |
| `test_old_drawing_file_stays_in_the_folder` | Replacing the drawing never deletes the old file. |
| `test_file_already_inside_drawings_is_used_without_a_copy` | A file already in `drawings/` is used where it is. |
| `test_choosing_its_own_current_file_is_accepted` | Choosing the part's own current file is not a duplicate. |
| `test_file_with_a_name_already_in_drawings_is_rejected` | A file whose name already exists in `drawings/` is rejected and the existing file is not overwritten. |
| `test_file_used_by_another_part_is_rejected` (2 cases: same name, different letter case) | A file that another part already uses is rejected; the message names the file and the part. |
| `test_bad_new_file_is_rejected_and_nothing_changes` (3 cases: missing, not a PDF, no extension) | A bad file is rejected; the old path, the old code and the drawings folder stay unchanged. |
| `test_failed_copy_rolls_the_update_back_and_leaves_no_partial_file` | **Rollback.** The copy fails after writing a few bytes; the update is rolled back and the half-written file is removed. |

### `test_opc_plan.py`: the process plan (OPC)

Two sections in one file. A plan is a list of steps with `step_no`, `workstation_id`, `parent_step_no` (`None` for the root) and `description`. A plan is only ever saved together with its part, through `create_part_with_plan`. Total: 42 tests.

**1. Tree shape** (`_validate_opc_tree`, pure: no database, no fixtures)

| Test | What it checks |
|---|---|
| `test_valid_chain_is_accepted` | A chain passes. |
| `test_valid_tree_with_two_branches_is_accepted` | A tree with two parallel branches passes. |
| `test_steps_may_be_listed_in_any_order` | The order of the list does not matter. |
| `test_empty_plan_is_rejected` | A plan without steps is rejected. |
| `test_invalid_step_number_is_rejected` (6 cases: `0`, `-1`, `"2"`, `1.5`, `None`, `True`) | Only a positive integer is a valid `step_no`. |
| `test_duplicate_step_number_is_rejected` | Two steps with the same number are rejected. |
| `test_empty_description_is_rejected` (3 cases) | An empty description is rejected. |
| `test_plan_without_a_root_is_rejected` | A plan where every step has a parent is rejected. |
| `test_plan_with_two_roots_is_rejected` | Exactly one root is required. |
| `test_missing_parent_is_rejected` | A parent that is not in the plan is rejected. |
| `test_step_that_is_its_own_parent_is_rejected` | A step that is its own parent is rejected (caught by the cycle check). |
| `test_cycle_detached_from_the_root_is_rejected` | A cycle the root cannot reach is rejected. |

**2. `create_part_with_plan`** (real database, one transaction, `tmp_path` as the drawings folder)

`create_part_with_plan(conn, drawings_dir, code, name, source_pdf, steps)` saves a part, its plan and its drawing together. `source_pdf` is a real PDF chosen by the user: it is copied into the drawings folder and only the file name is stored. The "nothing is saved" tests compare a `_snapshot` (part codes, step count, files in the drawings folder) before and after the rejected call.

| Test | What it checks |
|---|---|
| `test_part_is_saved_with_stripped_values_and_the_file_name_only` | Code and name are saved stripped; the stored path is only the file name. |
| `test_drawing_is_copied_and_the_original_stays` | The PDF is copied with the same content and the original file stays. |
| `test_part_with_plan_links_steps_to_their_parents` | The 4 steps are saved with the right parents. |
| `test_steps_listed_in_any_order_are_saved_correctly` | A shuffled list still links parents correctly (parents are saved first). |
| `test_description_and_station_are_saved` | The description is saved stripped and the station is kept. |
| `test_part_with_a_root_only_plan_is_accepted` | A plan with only a root step is allowed. |
| `test_part_created_with_a_plan_can_be_ordered` | The new part can be ordered: root `active`, the rest `locked`. |
| `test_file_already_inside_drawings_is_used_without_a_copy` | A file already in `drawings/` is used where it is. |
| `test_file_inside_a_drawings_subfolder_is_copied_to_the_root` | A file in a subfolder is copied to the root of `drawings/` and stored as a plain file name; the original stays. |
| `test_existing_file_with_the_same_name_in_drawings_is_rejected` | A file with the same name in `drawings/` is never overwritten; nothing is saved. |
| `test_bad_source_file_is_rejected_and_nothing_is_saved` (5 cases: empty, spaces, `None`, missing file, not a PDF) | A bad source file is rejected; nothing is saved. |
| `test_duplicate_part_code_is_rejected_and_nothing_is_saved` | An existing code is rejected; nothing is saved. |
| `test_drawing_name_used_by_another_part_is_rejected_and_nothing_is_saved` (2 cases) | A file name used by another part is rejected, also with different case. |
| `test_empty_plan_is_rejected_and_the_part_is_not_saved` | An empty plan is rejected; no part is saved. |
| `test_broken_tree_is_rejected_and_the_part_is_not_saved` | A plan with two roots is rejected; no part is saved. |
| `test_unknown_workstation_is_rejected_and_the_part_is_not_saved` | An unknown station is rejected; no part is saved. |
| `test_failure_midway_leaves_no_part_no_steps_and_no_file` | **Rollback.** The third step insert fails; no part, no steps and no file remain. |
| `test_failed_copy_rolls_back_the_part_and_leaves_no_partial_file` | **Rollback.** The copy fails after writing a few bytes; the part is rolled back and the half-written file is removed. |

### `test_orphan_drawings.py`: unused drawing files

`drawings/` is flat and managed by the app. At start the app removes the PDFs there that no part uses. `list_orphan_drawings` finds them and `remove_orphan_drawings` deletes them and returns `(removed count, names that could not be removed)`. Only PDFs directly in the folder count; subfolders are never scanned. Total: 11 tests.

| Test | What it checks |
|---|---|
| `test_unused_pdf_is_listed_and_used_ones_are_not` | A PDF no part uses is listed; the two PDFs the parts use are not. |
| `test_comparison_ignores_letter_case` | `BODY_Polisher.PDF` counts as the used `body_polisher.pdf`. |
| `test_pdf_in_a_subfolder_is_not_listed` | A PDF inside a subfolder is not listed. |
| `test_non_pdf_files_are_ignored` | A `.txt` file is never listed. |
| `test_missing_drawings_folder_gives_an_empty_list` | A folder that does not exist gives an empty list, not an error. |
| `test_database_without_parts_lists_nothing` | Safety: an empty database must never make every file look unused. |
| `test_orphans_are_sorted` | The unused files come back sorted by name. |
| `test_remove_deletes_only_unused_files` | Only the unused PDF is deleted; the used PDF and a `.txt` stay. |
| `test_remove_leaves_files_in_subfolders_alone` | A file in a subfolder is not deleted. |
| `test_remove_with_nothing_unused_changes_nothing` | With nothing unused, nothing is deleted and the result is `(0, [])`. |
| `test_a_locked_file_is_reported_and_the_others_are_still_removed` | `Path.unlink` is made to fail for one file (like a PDF open in Windows): it is reported, stays on disk, and the other unused file is still removed. |

### `test_services_boundary.py`: no `sqlite3.Row` leaves `services`

Guards the boundary between `services` and the UI. It uses the sample orders from `seed.populate_sample_orders`, so every service has rows to return.

| Test | What it checks |
|---|---|
| `test_services_return_plain_dicts_with_the_declared_keys` | All eight list and report services (`list_parts`, `list_opc_steps`, `list_workstations`, `list_operators`, `list_active_steps`, `get_completed_orders`, `get_multi_ordered_parts`, `get_order_trace`) return plain `dict` rows, never `sqlite3.Row`, and each row has exactly the keys of its `TypedDict` (`Part`, `OpcStep`, `Workstation`, `Operator`, `ActiveStep`, `CompletedOrder`, `MultiOrderedPart`, `TraceStep`). If a `SELECT` gains or loses a column without its `TypedDict` changing, this test fails. |

### `test_seed.py`: sample data

| Test | What it checks |
|---|---|
| `test_populate_definitions_creates_expected_rows` | 5 workstations, 3 operators and 2 parts. |
| `test_second_part_has_two_parallel_branches` | Both parts have 4 steps, and the CNC step of `P-002` has two children. |
| `test_sample_drawing_files_exist` | The PDF of every part exists in the real `drawings/` folder. This is the one test that touches the real file system. |
| `test_sample_orders_include_one_completed_order_with_scrap` | One completed order, delivered quantity 18, scrap per step `[0, 1, 0, 1]`. |
| `test_sample_orders_leave_the_other_two_waiting_at_the_right_stations` | One order waits at CNC (`P-001`), one at cutting (`P-002`). |
| `test_sample_orders_make_the_multi_ordered_report_non_empty` | `P-001` appears in the report with 2 orders and a total of 30. |

### `test_tree_layout.py`: pure layout of the process tree

| Test | What it checks |
|---|---|
| `test_chain_positions` | A chain stays in one column, one row below the previous step. |
| `test_binary_tree_positions` | Leaves fill consecutive columns (highest `step_no` leftmost) and each parent is centered above its outer children. |
| `test_two_roots_raise_value_error` | Two steps without a parent are rejected. |
| `test_missing_parent_raises_value_error` | A step pointing at an unknown parent is rejected. |
| `test_unbalanced_tree_positions` | A one-leaf branch next to a three-leaf branch packs leaves right to left and keeps parents centered. |
| `test_fork_after_a_chain_positions` | A chain that forks into two leaves (the shape of `P-002`). |
| `test_layout_accepts_real_trace_rows` | The plain-dict rows of `get_order_trace` work as layout input. |

### `test_tree_view.py`: Flet rendering (no page needed)

| Test | What it checks |
|---|---|
| `test_tree_builds_from_real_rows_with_done_steps` (2 cases: `P-001`, `P-002`) | Real trace rows that include done steps build a Flet control. |
| `test_unknown_status_is_rejected` | A status the renderer cannot draw raises `ValueError`. |
| `test_scroll_starts_at_the_middle_only_when_the_tree_is_wider` (3 cases) | A tree wider than its viewport starts scrolled to the middle (`1000` in `400` gives `300`); a tree that fits needs no scrolling (`0`). |

### `test_widgets.py`: UI display and input helpers

Tests the plain helpers of `ui.widgets`; no Flet page is needed. Total: 27 tests. The plan-draft tests use the `seeded` database.

| Test | What it checks |
|---|---|
| `test_latin_digits_survive_a_persian_round_trip` (3 cases) | Latin digits turned into Persian digits and back come out unchanged. |
| `test_persian_digits_survive_a_latin_round_trip` | A Jalali time text turned into Latin digits and back comes out unchanged. |
| `test_arabic_indic_digits_are_read_as_latin` | Arabic-Indic digits are read as Latin digits. |
| `test_parse_count_reads_persian_and_latin_digits` | A typed count works in both digit sets; bad text gives `None`. |
| `test_parse_time_reads_persian_digits_and_adds_seconds` | A typed time becomes `YYYY-MM-DD HH:MM:SS`; bad text gives `None`. |
| `test_normalize_search_text_unifies_letters_case_and_spaces` | Arabic `ك`/`ي` become Persian `ک`/`ی`, text is lower-cased and extra spaces collapse. |
| `test_search_finds_a_persian_name_from_arabic_typing` | A query typed with Arabic letters finds the Persian name. |
| `test_empty_query_matches_everything` | An empty query, spaces only or `None` matches every name. |
| `test_search_without_a_match_is_false` | A query that is not inside the name does not match. |
| `test_fmt_datetime_shows_jalali_date_with_persian_digits` | A stored Gregorian time is shown as Jalali with Persian digits. |
| `test_fmt_datetime_drops_the_seconds` | The display shows `HH:MM` without seconds. |
| `test_fmt_datetime_shows_a_dash_for_a_missing_time` | A missing time is shown as a dash. |
| `test_displayed_jalali_time_converts_back_to_the_stored_time` (5 cases) | The shown Jalali time converts back to the stored time, including the Nowruz edges and a leap day; only the seconds are lost. |
| `test_plan_to_draft_names_parents_by_step_number` | Saved plan steps become draft steps whose parents are named by `step_no`. |
| `test_plan_to_draft_keeps_station_and_description` | Station and description are copied unchanged. |
| `test_plan_to_draft_is_a_valid_plan_for_services` | The draft passes the tree check of `services`. |
| `test_draft_rows_carry_the_keys_the_tree_reads` | Draft rows get the keys `build_tree_view` reads (previous step, station name). |
| `test_remove_with_descendants_removes_the_whole_branch` | Removing a step removes everything below it. |
| `test_remove_with_descendants_keeps_the_other_branch` | The sibling branch stays. |
| `test_remove_with_descendants_of_the_root_empties_the_draft` | Removing the root empties the draft. |
| `test_remove_with_descendants_does_not_change_its_input` | The original list is not modified. |

## Conventions

- Each `services` concept has its own test file.
- A test builds one valid case and breaks only one value, so it fails on exactly the rule it targets.
- A test that expects a rejection also checks a key part of the Persian message (`match=`) where the file's rules have distinct messages, so it cannot pass because another rule rejected first.
- Rules with a limit (`<`, `<=`) get a "limit is accepted" test next to the "beyond the limit is rejected" test.
- Tests may write SQL directly to prepare or inspect data. Only `ui/` and `services.py` are forbidden from containing SQL.
- `services` returns plain dicts (declared as `TypedDict`s), so tests of `services` read rows by key. The `db` helpers still return `sqlite3.Row`, and tests that call `db` directly read those by key as well.
- Rollback tests patch the function in the `db` module, which works because `services` calls it as `db.<name>`. The file-copy rollback tests patch `services.shutil.copy2` instead.
- Tests that create, copy or delete files use `tmp_path` and compare a snapshot before and after, to prove a rejected call changed nothing.
- Tests of an edit function also check what stayed the same: after a rejected edit, the old values are still there, and saving a record with its own values is not a duplicate.
- Tests that finish several steps use times that follow the plan: step N runs from `(8 + N):00` to `(9 + N):00`, so no step starts before its parent has finished.
