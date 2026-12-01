# Test guide

🇬🇧 English · [🇮🇷 فارسی](README.fa.md)

All tests run with `pytest` against a **real SQLite database in memory** (`:memory:`), built from the real `schema.sql`. Nothing is faked except in six rollback tests (see below).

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
| **Schema** | Database constraints directly with SQL, without `services` | `test_schema.py` |
| **`db` functions** | Insert and read helpers alone | `test_db_insert.py`, `test_db_read.py` |
| **`services` on a real DB** (the largest layer) | Rules, transactions and reports, through `db` and SQLite together | `test_create_order.py`, `test_complete_step.py`, `test_list_active_steps.py`, `test_expected_input_qty.py`, `test_get_drawing_path.py`, `test_multi_ordered_parts.py`, `test_completed_orders.py`, `test_order_trace.py` |
| **Definition data** (create and edit) | Adding and editing workstations, operators, parts and process plans (OPC), with their duplicate and path rules | `test_workstations.py`, `test_operators.py`, `test_parts.py`, `test_opc_plan.py` |
| **`services` output boundary** | No `sqlite3.Row` reaches the UI: every list and report service returns plain dicts with the declared keys | `test_services_boundary.py` |
| **Seed** | Sample data and sample orders built through `services` | `test_seed.py` |
| **Tree layout** | The pure layout function, plus its use on real trace rows | `test_tree_layout.py` |
| **Tree rendering** | `build_tree_view` builds a Flet control from real trace rows | `test_tree_view.py` |
| **UI helpers** | Digit conversion, typed-input parsing, list search, Jalali time display and plan-draft helpers of `ui.widgets`, without a Flet page | `test_widgets.py` |
| **UI pages** | Not covered here | — |

Most of these are light integration tests: several real layers working together. The pure unit tests are in `test_tree_layout.py`, the digit, input, search and time sections of `test_widgets.py`, and the first half of `test_opc_plan.py` (the tree shape check, no Flet page and no SQL). The plan-draft tests in `test_widgets.py` read a seeded database for realistic plans; only the last test of `test_tree_layout.py` feeds real trace rows from `services` to the layout.

The only fakes are six rollback tests. Five use `monkeypatch` to make one `db` function fail halfway: `test_create_order.py`, `test_complete_step.py` (two) and `test_opc_plan.py` (two, for `create_opc_plan` and `create_part_with_plan`). The sixth, also in `test_opc_plan.py`, makes the file copy (`shutil.copy2`) fail halfway. The database stays real, because the point is to prove that the real transaction leaves no half-written data, and no half-copied file.

The single-write functions (`create_workstation`, `update_part` and the like) have no rollback test: with one `INSERT` or `UPDATE` there is nothing that can be left half-written. `create_part_with_plan` writes several rows and copies a file, so it has rollback tests.

## Shared setup (`conftest.py`)

| Fixture | What it gives |
|---|---|
| `conn` | A fresh empty in-memory database with the schema applied. Closed after each test. |
| `seeded` | `conn` plus the sample definitions committed (5 workstations, 3 operators, 2 parts). **No orders.** |

Sample parts used in many tests:

- `P-001`: a chain of 4 steps (cut, CNC, paint, assembly).
- `P-002`: a tree. Cut, then CNC, then two parallel branches (paint and polish) that are both leaves.

Small helpers such as `_part_id`, `_new_order`, `_order_step_id`, `_station_id` and `_operator_id` are repeated in each file on purpose. They are not fixtures, so each file can be read on its own.

Tests that copy files (`create_part_with_plan`, `get_drawing_path`) use pytest's `tmp_path`, so the real `drawings/` folder is never changed. The only test that reads it is `test_sample_drawing_files_exist`.

## File by file

### `test_schema.py`: database constraints

Inserts raw rows with SQL and checks that the schema itself rejects bad data. `services` is not involved.

| Test | What it checks |
|---|---|
| `test_foreign_keys_are_enforced` | An order for a part that does not exist is rejected (`PRAGMA foreign_keys` is on). |
| `test_second_root_step_for_same_part_is_rejected` | A part can have only one root step (partial unique index). |
| `test_new_order_has_no_completion_time` | A new order has `completed_at = NULL`. |
| `test_done_step_with_all_values_is_accepted` | A fully filled `done` step is accepted (the positive control). |
| `test_done_step_must_have_all_recorded_values` | A `done` step with all values empty is rejected. |
| `test_done_step_without_output_qty_is_rejected` | A `done` step missing only `output_qty` is rejected. |
| `test_output_qty_cannot_exceed_input_qty` | `output_qty > input_qty` is rejected. |
| `test_output_qty_cannot_be_negative` | A negative `output_qty` is rejected. |
| `test_finish_time_before_start_time_is_rejected` | `finished_at` earlier than `started_at` is rejected. |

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

| Test | What it checks |
|---|---|
| `test_create_order_creates_one_step_per_opc_step` | The order is saved with its quantity and time, `completed_at` is empty, and one order step exists per OPC step. |
| `test_only_root_step_starts_active` (2 cases: `P-001`, `P-002`) | Only the root step is `active`; every other step is `locked`. |
| `test_part_without_opc_cannot_be_ordered` | A part with no OPC is rejected with `ValidationError`; no order is saved. |
| `test_non_positive_quantity_is_rejected` (2 cases: `0`, `-3`) | Zero or negative quantity is rejected; no order is saved. |
| `test_quantity_above_the_limit_is_rejected` | A quantity above `MAX_ORDER_QUANTITY` (10,000) is rejected; no order is saved. |
| `test_quantity_exactly_at_the_limit_is_accepted` | A quantity exactly at the limit is allowed. |
| `test_unknown_part_is_rejected` | An unknown part id is rejected. |
| `test_failure_midway_leaves_no_partial_order` | **Rollback.** The second step insert is made to fail; afterwards there is no order and no order step. |

### `test_complete_step.py`: F2, finishing a step

The core of the project. It covers validation, the transaction and `completed_at`.

| Test | What it checks |
|---|---|
| `test_complete_step_records_values_and_marks_done` | Quantities, times and operator are saved and the status becomes `done`. |
| `test_completing_a_step_activates_only_its_child` | In a chain, only the next step becomes `active`; the rest stay `locked`. |
| `test_step_with_two_children_activates_both` | In the tree part, finishing CNC activates both parallel branches. |
| `test_locked_step_cannot_be_completed` | A `locked` step is rejected and stays `locked`. |
| `test_step_cannot_be_completed_twice` | A second submit is rejected and the first values are kept (the `active` check lives inside the `UPDATE`). |
| `test_invalid_values_are_rejected` (7 cases) | Each case breaks one valid value: zero input, output above input, negative output, no operator, end before start, end before the order time, invalid time text. Each is rejected and the step stays `active`. |
| `test_start_before_parent_finish_is_rejected` | A step that starts before its parent step finished is rejected and stays `active`. |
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

Only `code` is `UNIQUE` in the schema, so part names may repeat. The drawing path must be relative to `drawings/` (not absolute, no `..` part), and one drawing file belongs to one part (compared like Windows does: case and separators ignored). The drawing file must end in `.pdf` (any letter case). The existence of the PDF file is not checked here; it is checked when the file is opened. The duplicate-code and duplicate-file messages name the part that already owns them. Total: 65 tests.

| Test | What it checks |
|---|---|
| `test_create_part_saves_stripped_values_and_returns_its_id` | Code, name and path are saved with spaces stripped and the new id is returned. |
| `test_empty_field_is_rejected` (9 cases) | An empty code, name or path (empty, spaces only, `None`) is rejected; nothing is saved. |
| `test_duplicate_code_is_rejected` | An existing code is rejected. |
| `test_duplicate_code_with_extra_spaces_is_rejected` | The same code with extra spaces is a duplicate. |
| `test_different_code_is_accepted` | A new code is accepted (the positive control). |
| `test_same_name_with_a_different_code_is_accepted` | A part may reuse another part's name. |
| `test_unsafe_drawing_path_is_rejected` (6 cases) | Absolute paths (`C:\...`, `/...`, `\...`) and paths with a `..` part are rejected. |
| `test_safe_relative_drawing_path_is_accepted` (4 cases) | Relative paths are allowed, including `my..file.pdf` (`..` inside a name is not a `..` part). |
| `test_drawing_file_used_by_another_part_is_rejected` (3 cases) | A file already used by another part is rejected, also with different case or a `./` prefix. |
| `test_same_file_with_another_separator_or_case_is_rejected` | `sub/a.pdf` and `SUB\A.pdf` are the same file. |
| `test_update_part_saves_stripped_values` | An edit saves code, name and path with spaces stripped. |
| `test_update_does_not_touch_other_parts` | After an edit, the other part keeps its values. |
| `test_update_unknown_part_is_rejected` | An unknown id is rejected. |
| `test_update_with_an_empty_field_is_rejected` (7 cases) | An empty code, name or path is rejected; the part keeps its old code. |
| `test_update_with_an_unsafe_path_is_rejected` (3 cases) | An unsafe path is rejected; the part is unchanged. |
| `test_update_to_another_parts_code_is_rejected` | Changing to the code of another part is rejected. |
| `test_update_to_another_parts_drawing_is_rejected` (2 cases) | Changing to a file used by another part is rejected, also with different case; the old path stays. |
| `test_update_with_its_own_code_and_drawing_is_accepted` | Keeping its own code and file is not a duplicate (the part itself is skipped). |
| `test_update_can_change_only_the_drawing_case` | Changing only the case of its own file name is allowed. |
| `test_update_name_to_another_parts_name_is_accepted` | Names may repeat, so this edit is accepted. |
| `test_drawing_path_without_a_pdf_extension_is_rejected` (6 cases: `drawing`, `drawing.`, `.pdf`, `a.txt`, `a.pdf.exe`, `sub.pdf/drawing`) | A path that does not end in `.pdf` is rejected; nothing is saved. |
| `test_pdf_extension_in_any_case_is_accepted` (3 cases) | `a.pdf`, `A.PDF` and `sub/my.drawing.pdf` are accepted. |
| `test_update_with_a_non_pdf_path_is_rejected` (3 cases) | An edit to a path without `.pdf` is rejected; the old path stays. |
| `test_update_to_a_pdf_in_capital_letters_is_accepted` | An edit to `NEW.PDF` is accepted. |
| `test_missing_and_wrong_extension_give_different_messages` | No extension and a wrong extension (`.txt`) give different messages. |
| `test_duplicate_code_error_names_the_part_that_uses_it` | The message names the part that already has the code. |
| `test_duplicate_drawing_error_names_the_part_and_its_code` | The message names the file, the part and its code. |
| `test_update_duplicate_code_error_names_the_other_part` | Same, for an edit to another part's code. |
| `test_update_duplicate_drawing_error_names_the_other_part_and_its_code` | Same, for an edit to another part's file. |

### `test_opc_plan.py`: the process plan (OPC)

Three sections in one file. A plan is a list of steps with `step_no`, `workstation_id`, `parent_step_no` (`None` for the root) and `description`. Total: 53 tests.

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

**2. `create_opc_plan`** (real database, one transaction)

| Test | What it checks |
|---|---|
| `test_chain_is_saved_with_parents_linked` | Every saved step points to the real id of its parent. |
| `test_tree_branches_both_point_to_their_parent` | Both parallel branches point to the same parent. |
| `test_steps_listed_in_any_order_are_saved_correctly` | A shuffled list still links parents correctly (parents are saved first). |
| `test_description_and_station_are_saved` | The description is saved stripped and the station is kept. |
| `test_part_with_a_saved_plan_can_be_ordered` | A part with a new plan can be ordered: the root is `active`, the rest `locked`. |
| `test_unknown_part_is_rejected_for_a_plan` | An unknown part id is rejected. |
| `test_part_that_already_has_a_plan_is_rejected` | A part that already has steps is rejected; its 4 steps stay. |
| `test_second_plan_for_the_same_part_is_rejected` | A second plan for the same part is rejected; the first stays. |
| `test_unknown_workstation_is_rejected_and_nothing_is_saved` | An unknown station is rejected; no step is saved. |
| `test_broken_tree_is_rejected_and_nothing_is_saved` | A broken tree is rejected before anything is written. |
| `test_failure_midway_leaves_no_partial_plan` | **Rollback.** The third step insert is made to fail; afterwards no step of the plan exists. |

**3. `create_part_with_plan`** (real database, one transaction, `tmp_path` as the drawings folder)

`create_part_with_plan(conn, drawings_dir, code, name, source_pdf, steps)` saves a part, its plan and its drawing together. `source_pdf` is a real PDF chosen by the user: it is copied into the drawings folder and only the relative path is stored. The "nothing is saved" tests compare a `_snapshot` (part codes, step count, files in the drawings folder) before and after the rejected call.

| Test | What it checks |
|---|---|
| `test_part_is_saved_with_stripped_values_and_the_file_name_only` | Code and name are saved stripped; the stored path is only the file name. |
| `test_drawing_is_copied_and_the_original_stays` | The PDF is copied with the same content and the original file stays. |
| `test_part_with_plan_links_steps_to_their_parents` | The 4 steps are saved with the right parents. |
| `test_part_with_a_root_only_plan_is_accepted` | A plan with only a root step is allowed. |
| `test_part_created_with_a_plan_can_be_ordered` | The new part can be ordered: root `active`, the rest `locked`. |
| `test_file_already_inside_drawings_is_used_without_a_copy` | A file already in `drawings/` is used where it is. |
| `test_file_inside_a_drawings_subfolder_keeps_its_relative_path` | A file in a subfolder is stored as `sub/h.pdf`. |
| `test_existing_file_with_the_same_name_in_drawings_is_rejected` | A file with the same name in `drawings/` is never overwritten; nothing is saved. |
| `test_bad_source_file_is_rejected_and_nothing_is_saved` (5 cases: empty, spaces, `None`, missing file, not a PDF) | A bad source file is rejected; nothing is saved. |
| `test_bad_part_field_is_rejected_and_nothing_is_saved` (2 cases) | An empty code or name is rejected; nothing is saved. |
| `test_duplicate_part_code_is_rejected_and_nothing_is_saved` | An existing code is rejected; nothing is saved. |
| `test_drawing_name_used_by_another_part_is_rejected_and_nothing_is_saved` (2 cases) | A file name used by another part is rejected, also with different case. |
| `test_empty_plan_is_rejected_and_the_part_is_not_saved` | An empty plan is rejected; no part is saved. |
| `test_broken_tree_is_rejected_and_the_part_is_not_saved` | A plan with two roots is rejected; no part is saved. |
| `test_unknown_workstation_is_rejected_and_the_part_is_not_saved` | An unknown station is rejected; no part is saved. |
| `test_failure_midway_leaves_no_part_no_steps_and_no_file` | **Rollback.** The third step insert fails; no part, no steps and no file remain. |
| `test_failed_copy_rolls_back_the_part_and_leaves_no_partial_file` | **Rollback.** The copy fails after writing a few bytes; the part is rolled back and the half-written file is removed. |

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
- Tests may write SQL directly to prepare or inspect data. Only `ui/` and `services.py` are forbidden from containing SQL.
- `services` returns plain dicts (declared as `TypedDict`s), so tests of `services` read rows by key. The `db` helpers still return `sqlite3.Row`, and tests that call `db` directly read those by key as well.
- Rollback tests patch the function in the `db` module, which works because `services` calls it as `db.<name>`. The file-copy rollback test patches `services.shutil.copy2` instead.
- Tests that create or copy files use `tmp_path` and compare a snapshot before and after, to prove a rejected call changed nothing.
- Tests of an edit function also check what stayed the same: after a rejected edit, the old values are still there, and saving a record with its own values is not a duplicate.
- Tests that finish several steps use times that follow the plan: step N runs from `(8 + N):00` to `(9 + N):00`, so no step starts before its parent has finished.