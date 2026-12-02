# راهنمای تست

[🇬🇧 English](README.md) · 🇮🇷 فارسی

همه‌ی تست‌ها با `pytest` و روی یک **دیتابیس واقعی SQLite در حافظه** (`:memory:`) اجرا می‌شوند که از `schema.sql` واقعی ساخته شده است. هیچ چیزی جعلی (fake) نیست، به‌جز در شش تست rollback و یک تست فایل قفل‌شده (پایین‌تر را ببینید). مجموعه‌ی تست‌ها ۲۸۵ تست در ۲۱ فایل دارد.

```bash
uv run pytest            # run everything
uv run pytest -v         # one line per test
uv run pytest tests/test_complete_step.py   # one file
uv run pytest --collect-only -q             # list tests without running them
```

## شکل مجموعه‌ی تست‌ها

این مجموعه یک هرم تست کلاسیک نیست. قوانین کسب‌وکار و SQL اینجا به‌هم گره خورده‌اند (قیدها، تراکنش‌ها، کوئری‌های گزارش)، پس mock کردن دیتابیس تقریباً چیزی را ثابت نمی‌کند. بیشترین وزن در لایه‌ی میانی است: کد واقعی `services` روی دیتابیس واقعی.

| لایه | چه چیزی را بررسی می‌کند | فایل‌ها |
|---|---|---|
| **Schema** | قیدهای دیتابیس مستقیم با SQL، بدون `services`: کلید خارجی، `UNIQUE`، `CHECK`، `RESTRICT`، `CASCADE` و مرزهایشان | `test_schema.py` |
| **توابع `db`** | فقط توابع درج و خواندن | `test_db_insert.py`, `test_db_read.py` |
| **`services` روی دیتابیس واقعی** (بزرگ‌ترین لایه) | قوانین، تراکنش‌ها و گزارش‌ها، با `db` و SQLite با هم | `test_create_order.py`, `test_complete_step.py`, `test_list_active_steps.py`, `test_expected_input_qty.py`, `test_get_drawing_path.py`, `test_multi_ordered_parts.py`, `test_completed_orders.py`, `test_order_trace.py` |
| **داده‌ی تعریفی** (افزودن و ویرایش) | افزودن و ویرایش ایستگاه، اپراتور و قطعه (همراه روند تولیدش)، با قاعده‌های تکراری و فایل نقشه | `test_workstations.py`, `test_operators.py`, `test_parts.py`, `test_opc_plan.py` |
| **پاکسازی پوشه‌ی نقشه‌ها** | پیدا کردن و حذف PDFهای `drawings/` که هیچ قطعه‌ای استفاده نمی‌کند (هنگام شروع برنامه اجرا می‌شود) | `test_orphan_drawings.py` |
| **مرز خروجی `services`** | هیچ `sqlite3.Row` به UI نمی‌رسد: هر سرویس فهرست و گزارش، `dict` ساده با کلیدهای اعلام‌شده برمی‌گرداند | `test_services_boundary.py` |
| **Seed** | داده‌ی نمونه و سفارش‌های نمونه که از طریق `services` ساخته می‌شوند | `test_seed.py` |
| **چیدمان درخت** | تابع خالص چیدمان، به‌علاوه‌ی استفاده‌ی آن روی ردیف‌های واقعی trace | `test_tree_layout.py` |
| **رندر درخت** | `build_tree_view` از ردیف‌های واقعی trace یک کنترل Flet می‌سازد، و تابع کمکی offset اسکرول | `test_tree_view.py` |
| **کمک‌های UI** | تبدیل ارقام، خواندن ورودی تایپ‌شده، جستجوی فهرست، نمایش شمسی زمان و کمک‌های پیش‌نویس روند در `ui.widgets`، بدون صفحه‌ی Flet | `test_widgets.py` |
| **صفحه‌های UI** | اینجا پوشش داده نشده‌اند | — |

بیشتر این‌ها تست‌های یکپارچگی سبک‌اند: چند لایه‌ی واقعی که با هم کار می‌کنند. تست‌های واحد خالص در `test_tree_layout.py`، بخش‌های ارقام، ورودی، جستجو و زمان در `test_widgets.py` و بخش اول `test_opc_plan.py` هستند (بررسی شکل درخت؛ بدون صفحه‌ی Flet و بدون SQL). تست‌های پیش‌نویس روند در `test_widgets.py` برای داشتن روند واقعی از دیتابیس `seeded` می‌خوانند؛ فقط آخرین تست `test_tree_layout.py` ردیف‌های واقعی trace را که از `services` می‌آیند به چیدمان می‌دهد.

تنها جعلی‌ها شش تست rollback و یک تست فایل قفل‌شده‌اند. چهار تست rollback با `monkeypatch` یک تابع `db` را در میانه‌ی کار شکست می‌دهند: `test_create_order.py`، `test_complete_step.py` (دو تا) و `test_opc_plan.py` (برای `create_part_with_plan`). دو تست دیگر کپی فایل (`shutil.copy2`) را در میانه‌ی کار شکست می‌دهند: یکی در `test_opc_plan.py` (`create_part_with_plan`) و یکی در `test_parts.py` (`update_part`). دیتابیس باز هم واقعی است، چون هدف اثبات این است که تراکنش واقعی هیچ داده‌ی نیمه‌نوشته و هیچ فایل نیمه‌کپی‌شده‌ای باقی نمی‌گذارد. تست فایل قفل‌شده در `test_orphan_drawings.py` برای یک فایل `Path.unlink` را شکست می‌دهد تا PDFی را که ویندوز باز نگه داشته شبیه‌سازی کند.

توابعی که فقط یک نوشتن دارند (مثل `create_workstation` و `update_workstation`) تست rollback ندارند: با یک `INSERT` یا `UPDATE` چیزی نیمه‌نوشته نمی‌ماند. `create_part_with_plan` چند ردیف می‌نویسد و یک فایل کپی می‌کند و `update_part` یک ردیف می‌نویسد و ممکن است فایلی کپی کند، پس هر دو تست rollback دارند.

## راه‌اندازی مشترک (`conftest.py`)

| Fixture | چه چیزی می‌دهد |
|---|---|
| `conn` | یک دیتابیس خالی تازه در حافظه با اسکیما. بعد از هر تست بسته می‌شود. |
| `seeded` | `conn` به‌علاوه‌ی تعریف‌های نمونه‌ی commit‌شده (۵ ایستگاه، ۳ اپراتور، ۲ قطعه). **بدون سفارش.** |

قطعه‌های نمونه‌ای که در تست‌های زیادی استفاده می‌شوند:

- `P-001`: یک زنجیره‌ی ۴ مرحله‌ای (برش، CNC، رنگ‌کاری، مونتاژ).
- `P-002`: یک درخت. برش، بعد CNC، بعد دو شاخه‌ی موازی (رنگ‌کاری و پولیش) که هر دو برگ‌اند.

helperهای کوچکی مثل `_part_id`، `_new_order`، `_order_step_id`، `_station_id` و `_operator_id` عمداً در هر فایل تکرار شده‌اند. fixture نیستند، پس هر فایل را می‌شود جداگانه خواند.

تست‌هایی که فایل کپی می‌کنند، می‌سازند یا حذف می‌کنند (`create_part_with_plan`، `update_part`، `get_drawing_path` و پاکسازی نقشه‌های بی‌صاحب) از `tmp_path` در pytest استفاده می‌کنند، پس پوشه‌ی واقعی `drawings/` هرگز تغییر نمی‌کند. تنها تستی که آن را می‌خواند `test_sample_drawing_files_exist` است.

## فایل به فایل

### `test_schema.py`: قیدهای دیتابیس

ردیف‌های خام را با SQL درج می‌کند و بررسی می‌کند که خود اسکیما داده‌ی بد را رد کند. `services` دخیل نیست. چون `services` پیش از نوشتن تکراری‌ها را چک می‌کند، این‌ها تنها تست‌هایی‌اند که ثابت می‌کنند دیتابیس پشتیبانِ آن چک‌هاست. مجموع: ۳۰ تست.

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_foreign_keys_are_enforced` | سفارش برای قطعه‌ای که وجود ندارد رد می‌شود (`PRAGMA foreign_keys` روشن است). |
| `test_definition_row_used_by_an_order_cannot_be_deleted` (۴ حالت: ایستگاه، اپراتور، مرحله‌ی روند، قطعه) | `ON DELETE RESTRICT`: ردیفی که سفارشی به آن اشاره می‌کند حذف نمی‌شود. |
| `test_deleting_an_order_deletes_its_steps` | تنها `CASCADE`: حذف سفارش، مرحله‌های سفارشش را هم پاک می‌کند. |
| `test_duplicate_part_code_is_rejected` | دو قطعه نمی‌توانند کد یکسان داشته باشند (`UNIQUE`). |
| `test_duplicate_workstation_name_is_rejected` | دو ایستگاه نمی‌توانند نام یکسان داشته باشند. |
| `test_duplicate_operator_full_name_is_rejected` | دو اپراتور نمی‌توانند نام و نام خانوادگی یکسان با هم داشته باشند. |
| `test_duplicate_step_number_in_one_part_is_rejected` | یک قطعه نمی‌تواند دو مرحله با `step_no` یکسان داشته باشد. |
| `test_same_plan_step_cannot_be_added_twice_to_one_order` | یک سفارش نمی‌تواند یک مرحله‌ی روند را دو بار داشته باشد. |
| `test_second_root_step_for_same_part_is_rejected` | یک قطعه فقط یک مرحله‌ی ریشه می‌تواند داشته باشد (partial unique index). |
| `test_new_order_has_no_completion_time` | سفارش تازه `completed_at = NULL` دارد. |
| `test_order_quantity_must_be_positive` (۲ حالت: `0`, `-1`) | تعداد سفارش صفر یا منفی رد می‌شود. |
| `test_step_status_must_be_one_of_the_three_values` | وضعیتی غیر از `locked`، `active` یا `done` رد می‌شود. |
| `test_input_qty_must_be_positive` | `input_qty` صفر رد می‌شود. |
| `test_done_step_with_all_values_is_accepted` | مرحله‌ی `done` با همه‌ی مقادیر پذیرفته می‌شود (کنترل مثبت). |
| `test_done_step_must_have_all_recorded_values` | مرحله‌ی `done` که همه‌ی مقادیرش خالی است رد می‌شود. |
| `test_done_step_missing_one_value_is_rejected` (۵ حالت: ورودی، خروجی، شروع، پایان، اپراتور) | مرحله‌ی `done` که دقیقاً یکی از پنج مقدارش خالی است رد می‌شود. |
| `test_output_qty_cannot_exceed_input_qty` | `output_qty > input_qty` رد می‌شود. |
| `test_output_qty_cannot_be_negative` | `output_qty` منفی رد می‌شود. |
| `test_finish_time_before_start_time_is_rejected` | `finished_at` زودتر از `started_at` رد می‌شود. |
| `test_boundary_values_are_accepted` (۳ حالت: خروجی صفر، خروجی برابر ورودی، پایان برابر شروع) | مرزهای دقیق قیدهای `CHECK` مجازند. |

### `test_db_insert.py`: توابع درج

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_insert_definitions_and_opc_tree` | `insert_workstation/operator/part/opc_step` همان چیزی را که می‌گیرند ذخیره می‌کنند، و مرحله‌ی فرزند به والدش اشاره می‌کند در حالی که ریشه `NULL` دارد. |

### `test_db_read.py`: توابع خواندن

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_list_functions_return_sorted_rows` | `list_workstations`، `list_operators` و `list_parts` ردیف‌ها را به ترتیب مستندشده برمی‌گردانند. |
| `test_get_part_returns_row_or_none` | `get_part` ردیف را برمی‌گرداند، یا برای id ناشناس `None`. |
| `test_get_opc_steps_returns_only_that_part_in_step_order` | `get_opc_steps` فقط مرحله‌های قطعه‌ی داده‌شده را به ترتیب `step_no` برمی‌گرداند. |

### `test_create_order.py`: F1، ثبت سفارش

تست‌های رد شدن، بخش کلیدی پیام فارسی را هم چک می‌کنند، تا تستی به‌خاطر رد شدن با قاعده‌ی دیگر بی‌دلیل سبز نماند. مجموع: ۱۶ تست.

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_create_order_creates_one_step_per_opc_step` | سفارش با تعداد و زمانش ذخیره می‌شود، `completed_at` خالی است و به‌ازای هر مرحله‌ی OPC یک مرحله‌ی سفارش وجود دارد. |
| `test_order_time_defaults_to_now` | بدون `ordered_at`، زمان ذخیره‌شده همین الان است (بین ساعت پیش و پس از فراخوانی). |
| `test_only_root_step_starts_active` (۲ حالت: `P-001`, `P-002`) | فقط مرحله‌ی ریشه `active` است؛ بقیه `locked`اند. |
| `test_part_without_opc_cannot_be_ordered` | قطعه‌ی بدون OPC با `ValidationError` رد می‌شود؛ هیچ سفارشی ذخیره نمی‌شود. |
| `test_non_positive_quantity_is_rejected` (۲ حالت: `0`, `-3`) | تعداد صفر یا منفی رد می‌شود؛ هیچ سفارشی ذخیره نمی‌شود. |
| `test_non_integer_quantity_is_rejected` (۴ حالت: `True`, `2.5`, `"5"`, `None`) | فقط `int` واقعی تعداد حساب می‌شود. در Python مقدار `True` هم `int` است، پس سرویس نوع دقیق را مقایسه می‌کند؛ هیچ سفارشی ذخیره نمی‌شود. |
| `test_quantity_of_one_is_accepted` | کوچک‌ترین تعداد معتبر مجاز است. |
| `test_quantity_above_the_limit_is_rejected` | تعداد بیشتر از `MAX_ORDER_QUANTITY` (۱۰٬۰۰۰) رد می‌شود و پیام سقف را می‌گوید؛ هیچ سفارشی ذخیره نمی‌شود. |
| `test_quantity_exactly_at_the_limit_is_accepted` | تعداد دقیقاً برابر سقف مجاز است. |
| `test_unknown_part_is_rejected` | id قطعه‌ی ناشناس رد می‌شود. |
| `test_failure_midway_leaves_no_partial_order` | **Rollback.** درج مرحله‌ی دوم عمداً شکست می‌خورد؛ بعد از آن نه سفارشی هست و نه مرحله‌ی سفارشی. |

### `test_complete_step.py`: F2، پایان مرحله

هسته‌ی پروژه. اعتبارسنجی، تراکنش و `completed_at` را پوشش می‌دهد. تست‌های رد شدن، بخش کلیدی پیام فارسی را چک می‌کنند. مجموع: ۲۲ تست.

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_complete_step_records_values_and_marks_done` | تعدادها، زمان‌ها و اپراتور ذخیره می‌شوند و وضعیت `done` می‌شود. |
| `test_completing_a_step_activates_only_its_child` | در یک زنجیره فقط مرحله‌ی بعدی `active` می‌شود؛ بقیه `locked` می‌مانند. |
| `test_step_with_two_children_activates_both` | در قطعه‌ی درختی، پایان CNC هر دو شاخه‌ی موازی را فعال می‌کند. |
| `test_locked_step_cannot_be_completed` | مرحله‌ی `locked` رد می‌شود («فعال نیست») و `locked` می‌ماند. |
| `test_step_cannot_be_completed_twice` | ثبت دوم رد می‌شود و مقادیر اول حفظ می‌شوند (شرط `active` داخل `UPDATE` است). |
| `test_invalid_values_are_rejected` (۷ حالت) | هر حالت یک مقدار معتبر را خراب می‌کند و پیام مخصوص خودش را انتظار دارد: ورودی صفر، خروجی بیشتر از ورودی، خروجی منفی، بدون اپراتور، پایان قبل از شروع، پایان قبل از زمان سفارش، متن زمان نامعتبر. هر کدام رد می‌شود و مرحله `active` می‌ماند. |
| `test_finish_exactly_at_start_is_accepted` | زمان پایان می‌تواند برابر زمان شروع باشد (قاعده با `<` نوشته شده). |
| `test_finish_exactly_at_order_time_is_accepted` | زمان پایان می‌تواند برابر زمان سفارش باشد. |
| `test_start_before_parent_finish_is_rejected` | مرحله‌ای که قبل از پایان مرحله‌ی والدش شروع شود رد می‌شود (پیام «مرحله‌ی قبلی» را می‌گوید) و `active` می‌ماند. |
| `test_start_exactly_at_parent_finish_is_accepted` | شروع دقیقاً در لحظه‌ی پایان والد مجاز است. |
| `test_unknown_order_step_is_rejected` | id مرحله‌ی سفارش ناشناس رد می‌شود. |
| `test_failure_after_marking_done_rolls_back` | **Rollback.** باز کردن فرزندها شکست می‌خورد؛ مرحله هنوز `active` است و `output_qty` هنوز خالی است. |
| `test_completed_at_is_filled_only_by_the_last_step` | `completed_at` بعد از مرحله‌های ۱ تا ۳ خالی می‌ماند و مرحله‌ی ۴ آن را با `finished_at` خودش پر می‌کند. |
| `test_tree_order_completes_after_both_branches_with_latest_finish` | در قطعه‌ی درختی سفارش فقط بعد از هر دو شاخه بسته می‌شود و `completed_at` برابر دیرترین `finished_at` است. |
| `test_completing_one_order_does_not_touch_another` | بستن یک سفارش، سفارش دیگری از همان قطعه را باز می‌گذارد. |
| `test_failure_while_filling_completed_at_rolls_back_the_last_step` | **Rollback.** پر کردن `completed_at` شکست می‌خورد؛ آخرین مرحله به `active` برمی‌گردد و `completed_at` خالی می‌ماند. |

### `test_list_active_steps.py`: داده‌ی صفحه‌ی اپراتور

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_new_order_shows_only_its_root_step_at_its_workstation` | سفارش تازه فقط در ایستگاه مرحله‌ی ریشه دیده می‌شود، با سفارش، قطعه، تعداد و شرح درست. |
| `test_finished_step_moves_to_the_next_workstation` | بعد از پایان مرحله‌ی ۱، کار از ایستگاه برش می‌رود و در CNC ظاهر می‌شود. |
| `test_parallel_branches_appear_at_their_own_workstations` | دو شاخه‌ی موازی در ایستگاه‌های رنگ‌کاری و پولیش دیده می‌شوند. |
| `test_active_steps_are_ordered_by_order_id` | کارهای یک ایستگاه بر اساس شماره‌ی سفارش مرتب‌اند. |
| `test_list_functions_return_the_seed_data` | `list_parts`، `list_workstations` و `list_operators` به‌ترتیب ۲، ۵ و ۳ ردیف seed را برمی‌گردانند. |

### `test_expected_input_qty.py`: ورودی مرحله از خروجی والد می‌آید

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_root_step_input_is_the_order_quantity` | ورودی مورد انتظار مرحله‌ی ریشه برابر تعداد سفارش است. |
| `test_next_step_input_is_the_output_of_the_previous_step` | وقتی یک مرحله تمام شود، ورودی مورد انتظار مرحله‌ی بعد برابر خروجی آن است. |
| `test_input_follows_the_chain_through_several_steps` | همین قاعده مرحله به مرحله در طول یک زنجیره برقرار است. |
| `test_both_parallel_branches_get_the_parent_output` | در قطعه‌ی درختی، هر دو شاخه‌ی موازی کل خروجی والد مشترکشان را می‌گیرند (تقسیم نمی‌شود). |

### `test_get_drawing_path.py`: دکمه‌ی PDF

از `tmp_path` در pytest به‌عنوان پوشه‌ی نقشه‌ها استفاده می‌کند، پس به PDF واقعی نیازی نیست.

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_returns_full_path_of_the_existing_drawing` | نتیجه برابر پوشه‌ی نقشه‌ها به‌علاوه‌ی نام فایل قطعه است. |
| `test_each_part_gets_its_own_drawing` | `P-002` فایل `wheel_frame.pdf` را می‌گیرد. |
| `test_missing_drawing_file_is_rejected` | فایل گم‌شده `ValidationError` می‌دهد، نه کرش. |
| `test_unknown_order_step_is_rejected` | id مرحله‌ی سفارش ناشناس رد می‌شود. |

### `test_multi_ordered_parts.py`: گزارش F4

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_part_ordered_twice_is_listed_with_count_and_total` | قطعه‌ای که دو بار سفارش شده، تعداد سفارش (۲) و مجموع تعداد (۸) را نشان می‌دهد. |
| `test_part_ordered_once_is_not_listed` | قطعه‌های با یک سفارش پنهان‌اند. |
| `test_parts_without_orders_are_not_listed` | بدون سفارش، گزارش خالی است. |
| `test_parts_are_sorted_by_order_count_then_code` | مرتب بر اساس تعداد سفارش (نزولی)، بعد بر اساس کد. |

### `test_completed_orders.py`: گزارش F3، فهرست

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_only_completed_orders_are_listed` | فقط سفارش‌های دارای `completed_at` می‌آیند، با قطعه، تعداد و زمان تکمیل درست. |
| `test_no_completed_orders_returns_empty_list` | سفارشی که هنوز در جریان است فهرست خالی می‌دهد. |
| `test_chain_delivered_qty_is_the_last_step_output` | در یک زنجیره، تعداد تحویل‌شده برابر خروجی آخرین مرحله است (۴۵). |
| `test_tree_delivered_qty_is_the_minimum_of_the_leaves` | در درخت، تعداد تحویل‌شده برابر کوچک‌تر خروجی دو برگ است (`MIN(40, 45) = 40`). این حد بالا است، نه شمارش دقیق. |
| `test_latest_completion_comes_first` | تازه‌ترین سفارش تکمیل‌شده اول فهرست می‌آید. |

### `test_order_trace.py`: گزارش F3، جزئیات سفارش

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_chain_trace_lists_steps_in_order_with_scrap` | مرحله‌ها به ترتیب `step_no` می‌آیند، با شماره‌ی مرحله‌ی قبلی، ضایعات (`input - output`)، ایستگاه، شرح، اپراتور و زمان‌ها. |
| `test_tree_trace_shows_the_shared_previous_step` | هر دو شاخه‌ی موازی مرحله‌ی ۲ را به‌عنوان مرحله‌ی قبلی نشان می‌دهند. |
| `test_unfinished_steps_have_no_operator_or_scrap` | مرحله‌هایی که هنوز تمام نشده‌اند اپراتور و ضایعات ندارند. |
| `test_unknown_order_is_rejected` | id سفارش ناشناس `ValidationError` می‌دهد. |

### `test_workstations.py`: افزودن و تغییر نام ایستگاه

نام‌ها بعد از نرمال‌سازی مقایسه می‌شوند (`ي`/`ك` عربی به `ی`/`ک` فارسی تبدیل می‌شوند و فاصله‌های اضافه یکی می‌شوند)، چون قید `UNIQUE` فقط متن دقیق را مقایسه می‌کند. مجموع: ۱۸ تست.

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_create_workstation_saves_the_name_and_returns_its_id` | نام با حذف فاصله‌های دو سر ذخیره می‌شود و id تازه برمی‌گردد. |
| `test_empty_name_is_rejected` (۳ حالت: خالی، فقط فاصله، `None`) | نام خالی رد می‌شود؛ چیزی ذخیره نمی‌شود. |
| `test_duplicate_name_is_rejected` | نام یک ایستگاه موجود رد می‌شود؛ همان یکی می‌ماند. |
| `test_duplicate_with_extra_spaces_is_rejected` | همان نام با فاصله‌ی اضافه هم تکراری است. |
| `test_duplicate_with_arabic_letters_is_rejected` | همان نام با `ك` و `ي` عربی تکراری است. |
| `test_different_name_is_accepted` | نام متفاوت پذیرفته می‌شود (کنترل مثبت). |
| `test_update_workstation_saves_the_stripped_name` | تغییر نام، نام تازه را با حذف فاصله‌های دو سر ذخیره می‌کند. |
| `test_update_does_not_touch_other_workstations` | بعد از تغییر نام، بقیه‌ی ایستگاه‌ها نامشان را حفظ می‌کنند. |
| `test_update_unknown_workstation_is_rejected` | id ناشناس رد می‌شود. |
| `test_update_with_empty_name_is_rejected` (۳ حالت) | نام تازه‌ی خالی رد می‌شود؛ نام قبلی می‌ماند. |
| `test_update_to_another_stations_name_is_rejected` | تغییر به نام ایستگاه دیگر رد می‌شود؛ هر دو ایستگاه نامشان را حفظ می‌کنند. |
| `test_update_to_another_stations_name_with_arabic_letters_is_rejected` | همین بررسی وقتی نام دیگر فقط در حروف عربی فرق دارد. |
| `test_update_with_the_same_name_is_accepted` | ذخیره‌ی ایستگاه با نام خودش تکراری نیست (خودِ ایستگاه کنار گذاشته می‌شود). |
| `test_update_can_fix_arabic_letters_in_its_own_name` | ایستگاهی که با حروف عربی ذخیره شده می‌تواند به املای فارسی تغییر کند. |

### `test_operators.py`: افزودن و تغییر نام اپراتور

کلید یکتا **جفت** (نام، نام خانوادگی) است و بعد از نرمال‌سازی مقایسه می‌شود. مجموع: ۲۶ تست.

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_create_operator_saves_stripped_names_and_returns_its_id` | هر دو نام با حذف فاصله‌های دو سر ذخیره می‌شوند و id تازه برمی‌گردد. |
| `test_empty_name_part_is_rejected` (۶ حالت) | نام یا نام خانوادگی خالی (خالی، فقط فاصله، `None`) رد می‌شود؛ چیزی ذخیره نمی‌شود. |
| `test_duplicate_full_name_is_rejected` | نام کامل موجود رد می‌شود. |
| `test_duplicate_with_extra_spaces_is_rejected` | همان نام کامل با فاصله‌ی اضافه تکراری است. |
| `test_duplicate_with_arabic_letters_is_rejected` | همان نام کامل با `ي` و `ك` عربی تکراری است. |
| `test_same_first_name_with_a_different_last_name_is_accepted` | دو نفر می‌توانند نام یکسان داشته باشند. |
| `test_same_last_name_with_a_different_first_name_is_accepted` | دو نفر می‌توانند نام خانوادگی یکسان داشته باشند. |
| `test_update_operator_saves_the_stripped_names` | هر دو نام تازه با حذف فاصله‌های دو سر ذخیره می‌شوند. |
| `test_update_does_not_touch_other_operators` | بعد از ویرایش، بقیه‌ی اپراتورها بدون تغییرند. |
| `test_update_unknown_operator_is_rejected` | id ناشناس رد می‌شود. |
| `test_update_with_an_empty_name_part_is_rejected` (۶ حالت) | نام یا نام خانوادگی خالی رد می‌شود؛ نام قبلی می‌ماند. |
| `test_update_to_another_operators_full_name_is_rejected` | تغییر به نام کامل اپراتور موجود رد می‌شود؛ نسخه‌ی تکراری ساخته نمی‌شود. |
| `test_update_to_another_operators_name_with_arabic_letters_is_rejected` | همین بررسی وقتی نام دیگر فقط در حروف عربی فرق دارد. |
| `test_update_with_the_same_full_name_is_accepted` | ذخیره‌ی اپراتور با همان نام تکراری نیست. |
| `test_update_can_change_only_the_last_name` | تغییر فقط نام خانوادگی کار می‌کند. |
| `test_update_can_fix_arabic_letters_in_its_own_name` | اپراتوری که با حروف عربی ذخیره شده می‌تواند به املای فارسی اصلاح شود. |

### `test_parts.py`: افزودن و ویرایش قطعه

قطعه با `create_part_with_plan` ساخته می‌شود، پس تست‌های اینجا یک PDF واقعی در `tmp_path` و یک روند حداقلی یک‌مرحله‌ای به کار می‌برند؛ قواعد روند در `test_opc_plan.py` است. در اسکیما فقط `code` یکتا است، پس نام قطعه‌ها می‌تواند تکراری باشد. پوشه‌ی `drawings/` تخت (flat) است: مسیر ذخیره‌شده فقط یک نام فایل است، نه مسیر. کاربر یک PDF واقعی انتخاب می‌کند، پسوندش باید `.pdf` باشد (هر حالت حروف) و یک فایل نقشه فقط به یک قطعه تعلق دارد (مثل ویندوز مقایسه می‌شود: حروف بزرگ و کوچک مهم نیست). در ویرایش قطعه هیچ مسیری تایپ نمی‌شود: بدون فایل تازه، قطعه نقشه‌ی خودش را نگه می‌دارد و با فایل تازه، PDF به `drawings/` کپی می‌شود و هیچ چیز تغییر نام نمی‌دهد یا بازنویسی نمی‌شود. پیام خطای کد یا فایل تکراری، نام قطعه‌ی دارنده را می‌گوید. مجموع: ۴۳ تست.

**ساخت قطعه**

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_create_saves_stripped_code_and_name_and_returns_its_id` | کد و نام با حذف فاصله‌های دو سر ذخیره می‌شوند و id تازه برمی‌گردد. |
| `test_empty_code_or_name_is_rejected` (۶ حالت) | کد یا نام خالی (خالی، فقط فاصله، `None`) رد می‌شود؛ قطعه‌ای ذخیره و فایلی کپی نمی‌شود. |
| `test_duplicate_code_is_rejected` | کد موجود رد می‌شود. |
| `test_duplicate_code_with_extra_spaces_is_rejected` | همان کد با فاصله‌ی اضافه تکراری است. |
| `test_same_name_with_a_different_code_is_accepted` | یک قطعه می‌تواند نام قطعه‌ی دیگر را تکرار کند. |
| `test_pdf_extension_in_any_case_is_accepted` (۳ حالت: `a.pdf`، `A.PDF`، `my.drawing.pdf`) | بررسی پسوند به حروف بزرگ و کوچک حساس نیست و مسیر ذخیره‌شده نام فایل است. |
| `test_missing_and_wrong_extension_give_different_messages` | نبودن پسوند و پسوند اشتباه (`.txt`) پیام‌های متفاوت می‌دهند. |
| `test_duplicate_code_error_names_the_part_that_uses_it` | پیام، نام قطعه‌ای را که کد را دارد می‌گوید. |
| `test_duplicate_drawing_error_names_the_part_and_its_code` | فایلی که قطعه‌ی دیگری دارد رد می‌شود، حتی با حروف متفاوت؛ پیام نام فایل، قطعه و کد آن را می‌گوید. |

**ویرایش قطعه** (`update_part(conn, drawings_dir, part_id, code, name, source_pdf=None)`)

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_update_part_saves_stripped_code_and_name` | ویرایش، کد و نام را با حذف فاصله‌های دو سر ذخیره می‌کند. |
| `test_update_without_a_new_file_keeps_the_drawing_and_touches_no_file` | بدون فایل تازه، مسیر ذخیره‌شده می‌ماند و چیزی کپی نمی‌شود. |
| `test_update_with_a_blank_file_keeps_the_drawing` (۳ حالت: `None`، خالی، فقط فاصله) | فایل خالی یعنی «فایل تازه‌ای نیست». |
| `test_update_does_not_touch_other_parts` | بعد از ویرایش، قطعه‌ی دیگر مقادیرش را حفظ می‌کند. |
| `test_update_unknown_part_is_rejected` | id ناشناس رد می‌شود. |
| `test_update_with_an_empty_field_is_rejected` (۶ حالت) | کد یا نام خالی رد می‌شود؛ قطعه کد قبلی‌اش را نگه می‌دارد. |
| `test_update_to_another_parts_code_is_rejected` | تغییر به کد قطعه‌ی دیگر رد می‌شود و پیام نام آن قطعه را می‌گوید. |
| `test_update_with_its_own_code_is_accepted` | نگه داشتن کد خودش تکراری نیست (خودِ قطعه کنار گذاشته می‌شود). |
| `test_update_name_to_another_parts_name_is_accepted` | نام‌ها می‌توانند تکراری باشند، پس این ویرایش پذیرفته می‌شود. |
| `test_new_file_is_copied_and_the_part_points_to_it` | PDF انتخاب‌شده با همان محتوا کپی می‌شود، قطعه به آن اشاره می‌کند و فایل اصلی می‌ماند. |
| `test_old_drawing_file_stays_in_the_folder` | جایگزینی نقشه هرگز فایل قبلی را پاک نمی‌کند. |
| `test_file_already_inside_drawings_is_used_without_a_copy` | فایلی که از قبل در `drawings/` است همان‌جا استفاده می‌شود. |
| `test_choosing_its_own_current_file_is_accepted` | انتخاب فایل فعلی خودِ قطعه تکراری حساب نمی‌شود. |
| `test_file_with_a_name_already_in_drawings_is_rejected` | فایلی که هم‌نامش در `drawings/` هست رد می‌شود و فایل موجود بازنویسی نمی‌شود. |
| `test_file_used_by_another_part_is_rejected` (۲ حالت: همان نام، حروف متفاوت) | فایلی که قطعه‌ی دیگری استفاده می‌کند رد می‌شود؛ پیام نام فایل و قطعه را می‌گوید. |
| `test_bad_new_file_is_rejected_and_nothing_changes` (۳ حالت: گم‌شده، غیر PDF، بدون پسوند) | فایل بد رد می‌شود؛ مسیر قبلی، کد قبلی و پوشه‌ی نقشه‌ها بدون تغییر می‌مانند. |
| `test_failed_copy_rolls_the_update_back_and_leaves_no_partial_file` | **Rollback.** کپی بعد از نوشتن چند بایت شکست می‌خورد؛ ویرایش rollback می‌شود و فایل نیمه‌نوشته پاک می‌شود. |

### `test_opc_plan.py`: روند تولید (OPC)

دو بخش در یک فایل. یک روند فهرستی از مرحله‌ها با `step_no`، `workstation_id`، `parent_step_no` (برای ریشه `None`) و `description` است. روند فقط همراه قطعه‌اش و از طریق `create_part_with_plan` ذخیره می‌شود. مجموع: ۴۲ تست.

**۱. شکل درخت** (`_validate_opc_tree`، خالص: بدون دیتابیس و بدون fixture)

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_valid_chain_is_accepted` | یک زنجیره پذیرفته می‌شود. |
| `test_valid_tree_with_two_branches_is_accepted` | درخت با دو شاخه‌ی موازی پذیرفته می‌شود. |
| `test_steps_may_be_listed_in_any_order` | ترتیب فهرست اهمیتی ندارد. |
| `test_empty_plan_is_rejected` | روند بدون مرحله رد می‌شود. |
| `test_invalid_step_number_is_rejected` (۶ حالت: `0`، `-1`، `"2"`، `1.5`، `None`، `True`) | فقط عدد صحیح مثبت `step_no` معتبر است. |
| `test_duplicate_step_number_is_rejected` | دو مرحله با شماره‌ی یکسان رد می‌شود. |
| `test_empty_description_is_rejected` (۳ حالت) | شرح خالی رد می‌شود. |
| `test_plan_without_a_root_is_rejected` | روندی که همه‌ی مرحله‌هایش والد دارند رد می‌شود. |
| `test_plan_with_two_roots_is_rejected` | دقیقاً یک ریشه لازم است. |
| `test_missing_parent_is_rejected` | والدی که در روند نیست رد می‌شود. |
| `test_step_that_is_its_own_parent_is_rejected` | مرحله‌ای که والد خودش است رد می‌شود (چک حلقه آن را می‌گیرد). |
| `test_cycle_detached_from_the_root_is_rejected` | حلقه‌ای که از ریشه به آن نمی‌رسیم رد می‌شود. |

**۲. `create_part_with_plan`** (دیتابیس واقعی، یک تراکنش، `tmp_path` به‌جای پوشه‌ی نقشه‌ها)

`create_part_with_plan(conn, drawings_dir, code, name, source_pdf, steps)` یک قطعه، روندش و نقشه‌اش را با هم ذخیره می‌کند. `source_pdf` یک فایل PDF واقعی است که کاربر انتخاب کرده؛ به پوشه‌ی نقشه‌ها کپی می‌شود و فقط نام فایل ذخیره می‌شود. تست‌های «چیزی ذخیره نمی‌شود» یک `_snapshot` (کد قطعه‌ها، تعداد مرحله‌ها، فایل‌های پوشه‌ی نقشه‌ها) را پیش و پس از فراخوانی ردشده مقایسه می‌کنند.

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_part_is_saved_with_stripped_values_and_the_file_name_only` | کد و نام بدون فاصله‌ی دو سر ذخیره می‌شوند و مسیر ذخیره‌شده فقط نام فایل است. |
| `test_drawing_is_copied_and_the_original_stays` | PDF با همان محتوا کپی می‌شود و فایل اصلی می‌ماند. |
| `test_part_with_plan_links_steps_to_their_parents` | ۴ مرحله با والدهای درست ذخیره می‌شوند. |
| `test_steps_listed_in_any_order_are_saved_correctly` | فهرست به‌هم‌ریخته هم والدها را درست وصل می‌کند (والد اول ذخیره می‌شود). |
| `test_description_and_station_are_saved` | شرح با حذف فاصله‌های دو سر ذخیره می‌شود و ایستگاه حفظ می‌شود. |
| `test_part_with_a_root_only_plan_is_accepted` | روند فقط با مرحله‌ی ریشه مجاز است. |
| `test_part_created_with_a_plan_can_be_ordered` | قطعه‌ی تازه قابل سفارش است: ریشه `active` و بقیه `locked`. |
| `test_file_already_inside_drawings_is_used_without_a_copy` | فایلی که از قبل در `drawings/` است همان‌جا استفاده می‌شود. |
| `test_file_inside_a_drawings_subfolder_is_copied_to_the_root` | فایل داخل زیرپوشه به ریشه‌ی `drawings/` کپی و با نام ساده‌ی فایل ذخیره می‌شود؛ فایل اصلی می‌ماند. |
| `test_existing_file_with_the_same_name_in_drawings_is_rejected` | فایل هم‌نام در `drawings/` هرگز بازنویسی نمی‌شود؛ چیزی ذخیره نمی‌شود. |
| `test_bad_source_file_is_rejected_and_nothing_is_saved` (۵ حالت: خالی، فقط فاصله، `None`، فایل گم‌شده، غیر PDF) | فایل مبدأ نامعتبر رد می‌شود؛ چیزی ذخیره نمی‌شود. |
| `test_duplicate_part_code_is_rejected_and_nothing_is_saved` | کد موجود رد می‌شود؛ چیزی ذخیره نمی‌شود. |
| `test_drawing_name_used_by_another_part_is_rejected_and_nothing_is_saved` (۲ حالت) | نام فایلی که قطعه‌ی دیگری دارد رد می‌شود، حتی با حروف متفاوت. |
| `test_empty_plan_is_rejected_and_the_part_is_not_saved` | روند خالی رد می‌شود؛ قطعه ذخیره نمی‌شود. |
| `test_broken_tree_is_rejected_and_the_part_is_not_saved` | روند با دو ریشه رد می‌شود؛ قطعه ذخیره نمی‌شود. |
| `test_unknown_workstation_is_rejected_and_the_part_is_not_saved` | ایستگاه ناشناس رد می‌شود؛ قطعه ذخیره نمی‌شود. |
| `test_failure_midway_leaves_no_part_no_steps_and_no_file` | **Rollback.** درج مرحله‌ی سوم شکست می‌خورد؛ نه قطعه می‌ماند، نه مرحله، نه فایل. |
| `test_failed_copy_rolls_back_the_part_and_leaves_no_partial_file` | **Rollback.** کپی بعد از نوشتن چند بایت شکست می‌خورد؛ قطعه rollback می‌شود و فایل نیمه‌نوشته پاک می‌شود. |

### `test_orphan_drawings.py`: فایل‌های نقشه‌ی بی‌صاحب

پوشه‌ی `drawings/` تخت است و برنامه آن را مدیریت می‌کند. هنگام شروع، برنامه PDFهایی را که هیچ قطعه‌ای استفاده نمی‌کند پاک می‌کند. `list_orphan_drawings` آن‌ها را پیدا می‌کند و `remove_orphan_drawings` حذفشان می‌کند و `(تعداد حذف‌شده، نام فایل‌هایی که حذف نشدند)` برمی‌گرداند. فقط PDFهای مستقیماً داخل پوشه حساب می‌شوند؛ زیرپوشه‌ها هرگز بررسی نمی‌شوند. مجموع: ۱۱ تست.

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_unused_pdf_is_listed_and_used_ones_are_not` | PDFی که هیچ قطعه‌ای استفاده نمی‌کند فهرست می‌شود؛ دو PDF مورد استفاده‌ی قطعه‌ها نه. |
| `test_comparison_ignores_letter_case` | `BODY_Polisher.PDF` همان `body_polisher.pdf` مورد استفاده حساب می‌شود. |
| `test_pdf_in_a_subfolder_is_not_listed` | PDF داخل زیرپوشه فهرست نمی‌شود. |
| `test_non_pdf_files_are_ignored` | فایل `.txt` هرگز فهرست نمی‌شود. |
| `test_missing_drawings_folder_gives_an_empty_list` | پوشه‌ی ناموجود فهرست خالی می‌دهد، نه خطا. |
| `test_database_without_parts_lists_nothing` | ایمنی: دیتابیس خالی هرگز نباید همه‌ی فایل‌ها را بی‌صاحب نشان دهد. |
| `test_orphans_are_sorted` | فایل‌های بی‌صاحب بر اساس نام مرتب برمی‌گردند. |
| `test_remove_deletes_only_unused_files` | فقط PDF بی‌صاحب حذف می‌شود؛ PDF مورد استفاده و یک `.txt` می‌مانند. |
| `test_remove_leaves_files_in_subfolders_alone` | فایل داخل زیرپوشه حذف نمی‌شود. |
| `test_remove_with_nothing_unused_changes_nothing` | وقتی چیزی بی‌صاحب نیست، چیزی حذف نمی‌شود و نتیجه `(0, [])` است. |
| `test_a_locked_file_is_reported_and_the_others_are_still_removed` | `Path.unlink` برای یک فایل شکست می‌خورد (مثل PDFی که در ویندوز باز است): گزارش می‌شود، روی دیسک می‌ماند و فایل بی‌صاحب دیگر باز هم حذف می‌شود. |

### `test_services_boundary.py`: هیچ `sqlite3.Row` از `services` بیرون نمی‌آید

مرز بین `services` و UI را نگهبانی می‌کند. از سفارش‌های نمونه‌ی `seed.populate_sample_orders` استفاده می‌کند تا هر سرویس ردیفی برای برگرداندن داشته باشد.

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_services_return_plain_dicts_with_the_declared_keys` | هر هشت سرویس فهرست و گزارش (`list_parts`، `list_opc_steps`، `list_workstations`، `list_operators`، `list_active_steps`، `get_completed_orders`، `get_multi_ordered_parts`، `get_order_trace`) ردیف‌های `dict` ساده برمی‌گردانند، نه `sqlite3.Row`، و هر ردیف دقیقاً همان کلیدهای `TypedDict` خودش را دارد (`Part`، `OpcStep`، `Workstation`، `Operator`، `ActiveStep`، `CompletedOrder`، `MultiOrderedPart`، `TraceStep`). اگر `SELECT` ستونی کم یا زیاد کند و `TypedDict` عوض نشود، این تست می‌شکند. |

### `test_seed.py`: داده‌ی نمونه

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_populate_definitions_creates_expected_rows` | ۵ ایستگاه، ۳ اپراتور و ۲ قطعه. |
| `test_second_part_has_two_parallel_branches` | هر دو قطعه ۴ مرحله دارند و مرحله‌ی CNC در `P-002` دو فرزند دارد. |
| `test_sample_drawing_files_exist` | فایل PDF هر قطعه در پوشه‌ی واقعی `drawings/` وجود دارد. این تنها تستی است که به فایل‌سیستم واقعی دست می‌زند. |
| `test_sample_orders_include_one_completed_order_with_scrap` | یک سفارش تکمیل‌شده، تعداد تحویل‌شده ۱۸، ضایعات هر مرحله `[0, 1, 0, 1]`. |
| `test_sample_orders_leave_the_other_two_waiting_at_the_right_stations` | یک سفارش در CNC منتظر است (`P-001`) و یکی در برش (`P-002`). |
| `test_sample_orders_make_the_multi_ordered_report_non_empty` | `P-001` در گزارش با ۲ سفارش و مجموع ۳۰ دیده می‌شود. |

### `test_tree_layout.py`: چیدمان خالص درخت روند

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_chain_positions` | زنجیره در یک ستون می‌ماند و هر مرحله یک ردیف پایین‌تر از قبلی است. |
| `test_binary_tree_positions` | برگ‌ها ستون‌های متوالی را پر می‌کنند (بزرگ‌ترین `step_no` در چپ‌ترین ستون) و هر والد بالای وسط فرزندان بیرونی‌اش قرار می‌گیرد. |
| `test_two_roots_raise_value_error` | دو مرحله‌ی بدون والد رد می‌شود. |
| `test_missing_parent_raises_value_error` | مرحله‌ای که به والد ناشناس اشاره می‌کند رد می‌شود. |
| `test_unbalanced_tree_positions` | شاخه‌ی تک‌برگی کنار شاخه‌ی سه‌برگی: برگ‌ها از راست به چپ چیده می‌شوند و والدها وسط می‌مانند. |
| `test_fork_after_a_chain_positions` | زنجیره‌ای که به دو برگ منشعب می‌شود (شکل `P-002`). |
| `test_layout_accepts_real_trace_rows` | ردیف‌های `dict` ساده‌ی خروجی `get_order_trace` به‌عنوان ورودی چیدمان کار می‌کنند. |

### `test_tree_view.py`: رندر Flet (بدون نیاز به page)

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_tree_builds_from_real_rows_with_done_steps` (۲ حالت: `P-001`, `P-002`) | ردیف‌های واقعی trace که مرحله‌ی `done` دارند یک کنترل Flet می‌سازند. |
| `test_unknown_status_is_rejected` | وضعیتی که رندر نمی‌تواند بکشد `ValueError` می‌دهد. |
| `test_scroll_starts_at_the_middle_only_when_the_tree_is_wider` (۳ حالت) | درختی که از نمای خودش پهن‌تر است از وسط شروع می‌شود (`۱۰۰۰` در `۴۰۰` می‌شود `۳۰۰`)؛ درختی که جا می‌شود اسکرول لازم ندارد (`۰`). |

### `test_widgets.py`: کمک‌های نمایش و ورودی UI

توابع ساده‌ی `ui.widgets` را تست می‌کند؛ به صفحه‌ی Flet نیازی نیست. مجموع: ۲۷ تست. تست‌های پیش‌نویس روند از دیتابیس `seeded` استفاده می‌کنند.

| تست | چه چیزی را بررسی می‌کند |
|---|---|
| `test_latin_digits_survive_a_persian_round_trip` (۳ حالت) | ارقام لاتین که به فارسی و دوباره به لاتین برگردند بدون تغییر می‌مانند. |
| `test_persian_digits_survive_a_latin_round_trip` | متن زمان شمسی که به ارقام لاتین و دوباره به فارسی برگردد بدون تغییر می‌ماند. |
| `test_arabic_indic_digits_are_read_as_latin` | ارقام عربی-هندی به ارقام لاتین خوانده می‌شوند. |
| `test_parse_count_reads_persian_and_latin_digits` | تعداد تایپ‌شده با هر دو نوع رقم خوانده می‌شود؛ متن نامعتبر `None` می‌دهد. |
| `test_parse_time_reads_persian_digits_and_adds_seconds` | زمان تایپ‌شده به `YYYY-MM-DD HH:MM:SS` تبدیل می‌شود؛ متن نامعتبر `None` می‌دهد. |
| `test_normalize_search_text_unifies_letters_case_and_spaces` | `ك`/`ي` عربی به `ک`/`ی` فارسی تبدیل می‌شوند، حروف کوچک می‌شوند و فاصله‌های اضافه یکی می‌شوند. |
| `test_search_finds_a_persian_name_from_arabic_typing` | تایپ با حروف عربی، نام فارسی را پیدا می‌کند. |
| `test_empty_query_matches_everything` | عبارت خالی، فقط فاصله یا `None` همه‌ی نام‌ها را نشان می‌دهد. |
| `test_search_without_a_match_is_false` | عبارتی که داخل نام نیست، تطابق نمی‌دهد. |
| `test_fmt_datetime_shows_jalali_date_with_persian_digits` | زمان میلادی ذخیره‌شده به‌صورت شمسی با ارقام فارسی نمایش داده می‌شود. |
| `test_fmt_datetime_drops_the_seconds` | نمایش فقط `HH:MM` است و ثانیه ندارد. |
| `test_fmt_datetime_shows_a_dash_for_a_missing_time` | زمان خالی با خط تیره نمایش داده می‌شود. |
| `test_displayed_jalali_time_converts_back_to_the_stored_time` (۵ حالت) | زمان شمسی نمایش‌داده‌شده به زمان ذخیره‌شده برمی‌گردد (شامل مرز نوروز و روز کبیسه)؛ فقط ثانیه از دست می‌رود. |
| `test_plan_to_draft_names_parents_by_step_number` | مرحله‌های ذخیره‌شده به پیش‌نویسی تبدیل می‌شوند که والدها را با `step_no` نام می‌برد. |
| `test_plan_to_draft_keeps_station_and_description` | ایستگاه و شرح بدون تغییر کپی می‌شوند. |
| `test_plan_to_draft_is_a_valid_plan_for_services` | پیش‌نویس از بررسی درخت `services` رد می‌شود. |
| `test_draft_rows_carry_the_keys_the_tree_reads` | ردیف‌های پیش‌نویس کلیدهای موردنیاز `build_tree_view` را می‌گیرند (مرحله‌ی قبلی، نام ایستگاه). |
| `test_remove_with_descendants_removes_the_whole_branch` | حذف یک مرحله همه‌ی زیرمجموعه‌اش را هم حذف می‌کند. |
| `test_remove_with_descendants_keeps_the_other_branch` | شاخه‌ی هم‌سطح می‌ماند. |
| `test_remove_with_descendants_of_the_root_empties_the_draft` | حذف ریشه پیش‌نویس را خالی می‌کند. |
| `test_remove_with_descendants_does_not_change_its_input` | فهرست اصلی تغییر نمی‌کند. |

## قراردادها

- هر مفهوم `services` فایل تست خودش را دارد.
- هر تست یک حالت معتبر می‌سازد و فقط یک مقدار را خراب می‌کند، تا دقیقاً روی همان قاعده شکست بخورد.
- تستی که رد شدن را انتظار دارد، جایی که قاعده‌های فایل پیام‌های جدا دارند، بخش کلیدی پیام فارسی را هم چک می‌کند (`match=`)، تا به‌خاطر رد شدن با قاعده‌ی دیگر بی‌دلیل سبز نماند.
- قاعده‌های دارای حد (`<`، `<=`) کنار تست «بیشتر از حد رد می‌شود»، تست «خودِ حد پذیرفته می‌شود» هم دارند.
- تست‌ها می‌توانند برای آماده‌سازی یا بررسی داده مستقیم SQL بنویسند. فقط `ui/` و `services.py` اجازه‌ی داشتن SQL ندارند.
- `services` ردیف‌ها را به‌صورت `dict` ساده (با `TypedDict` اعلام‌شده) برمی‌گرداند، پس تست‌های `services` ردیف‌ها را با کلید می‌خوانند. توابع `db` هنوز `sqlite3.Row` برمی‌گردانند و تست‌هایی که مستقیم `db` را صدا می‌زنند هم آن‌ها را با کلید می‌خوانند.
- تست‌های rollback تابع را در ماژول `db` patch می‌کنند، که کار می‌کند چون `services` آن را به‌صورت `db.<name>` صدا می‌زند. تست‌های rollback کپی فایل به‌جای آن `services.shutil.copy2` را patch می‌کنند.
- تست‌هایی که فایل می‌سازند، کپی می‌کنند یا حذف می‌کنند از `tmp_path` و مقایسه‌ی snapshot پیش و پس از اجرا استفاده می‌کنند تا ثابت کنند فراخوانی ردشده چیزی را تغییر نداده است.
- تست‌های توابع ویرایش علاوه بر تغییر، چیزهای بدون تغییر را هم بررسی می‌کنند: بعد از ویرایش ردشده مقدارهای قبلی هنوز هستند، و ذخیره‌ی یک رکورد با مقدارهای خودش تکراری حساب نمی‌شود.
- تست‌هایی که چند مرحله را تمام می‌کنند زمان‌هایی مطابق روند می‌گذارند: مرحله‌ی N از `(8 + N):00` تا `(9 + N):00` اجرا می‌شود، پس هیچ مرحله‌ای قبل از پایان والدش شروع نمی‌شود.
