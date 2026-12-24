# ردیاب تولید (Production Tracker)

<p>
  <a href="https://github.com/AliAminiCode/production-tracker/actions/workflows/ci.yml?query=branch%3Amain"><img align="right" src="https://github.com/AliAminiCode/production-tracker/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="README.md">🇬🇧 English</a> · 🇮🇷 فارسی
</p>

یک برنامه‌ی دسکتاپ برای ردیابی تولید قطعات ماشین‌آلات، از ثبت سفارش تا تکمیل آن. هر قطعه یک روند تولید ثابت (OPC) دارد که از مرحله‌هایی با ساختار درختی ساخته شده است. با ثبت یک سفارش تولید، برای هر مرحله یک کار ساخته می‌شود، اپراتور هر ایستگاه تعداد و زمان‌های کار خودش را ثبت می‌کند و با پایان یک مرحله، مرحله‌ی بعد باز می‌شود. ساخته‌شده با Python، [Flet](https://flet.dev) و SQLite، با رابط کاربری فارسی (راست‌به‌چپ).

## امکانات

- **روند تولید درختی**: هر مرحله حداکثر یک والد دارد و می‌تواند به چند شاخه‌ی موازی برسد. هر مرحله فقط بعد از پایان والدش شروع می‌شود.
- **سفارش تولید**: با انتخاب قطعه و تعداد، برای هر مرحله‌ی روند یک کار ساخته می‌شود. فقط مرحله‌ی ریشه فعال شروع می‌شود و بقیه قفل‌اند.
- **فرم اپراتور**: انتخاب ایستگاه، دیدن کارهای فعال آن، باز کردن نقشه‌ی PDF قطعه و ثبت تعداد خروجی، زمان شروع، زمان پایان و اپراتور. تعداد ورودی تایپ نمی‌شود: برابر خروجی مرحله‌ی والد است (برای مرحله‌ی ریشه، تعداد سفارش).
- **پیگیری ضایعات**: ضایعات هر مرحله برابر `ورودی - خروجی` است؛ جدا ذخیره نمی‌شود و برای هر مرحله نمایش داده می‌شود.
- **سه گزارش**: سفارش‌های تکمیل‌شده (با جزئیات مرحله‌به‌مرحله، نمای درختی و تعداد تحویل‌شده)، قطعات پرسفارش و سفارش‌های در جریان.
- **داده‌ی تعریفی**: افزودن و ویرایش ایستگاه، اپراتور و قطعه. قطعه‌ی تازه همراه روند تولیدش (با درخت تعاملی پیش‌نویس) ذخیره می‌شود و فایل PDF آن به `drawings/` کپی می‌شود. در ویرایش قطعه می‌شود نقشه را با PDF دیگری جایگزین کرد. هیچ چیز حذف نمی‌شود و روند ذخیره‌شده ویرایش نمی‌شود.
- **کاربران و دسترسی (HTTP API)**: ورود با توکن نشست و نقش‌های admin و اپراتور؛ اپراتور فقط در ایستگاه‌هایی کار می‌کند که admin اجازه داده است.
- **HTTP API**: همان هسته با FastAPI و مستندات تعاملی Swagger.
- **پاکسازی پوشه‌ی نقشه‌ها**: پوشه‌ی `drawings/` را خود برنامه مدیریت می‌کند. هنگام شروع، PDFهایی که هیچ قطعه‌ای استفاده نمی‌کند پاک می‌شوند.
- **منطق تراکنشی**: پایان یک مرحله، باز شدن مرحله‌های بعدی و بستن سفارش در یک تراکنش دیتابیس انجام می‌شود.
- **سبک و ساده**: `sqlite3` کتابخانه‌ی استاندارد بدون ORM، و `flet` برای رابط کاربری.

## تصاویر

<table>
  <tr>
    <td width="33%"><img src="images/operator.png" alt="صفحه‌ی اپراتور"></td>
    <td width="33%"><img src="images/new-order.png" alt="ثبت سفارش"></td>
    <td width="34%" rowspan="2"><img src="images/order-trace.png" alt="روند سفارش با نمای درختی"></td>
  </tr>
  <tr>
    <td width="33%"><img src="images/completed-orders.png" alt="سفارش‌های تکمیل‌شده"></td>
    <td width="33%"><img src="images/multi-ordered-parts.png" alt="قطعات پرسفارش"></td>
  </tr>
</table>

برای دیدن تصاویر بیشتر (ویرایش قطعه، ایستگاه‌ها، اپراتورها و دیالوگ‌های مرحله) [همه‌ی تصاویر را ببینید](https://github.com/AliAminiCode/production-tracker/tree/main/images).

## نصب

نیازمند **ویندوز**، **Python 3.12+** و [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/AliAminiCode/production-tracker.git
cd production-tracker
uv sync
```

## شروع سریع

```bash
uv run python -m production_tracker.seed
uv run production-tracker
```

دستور seed فایل `production_tracker.db` را از `schema.sql` می‌سازد و داده‌ی نمونه در آن می‌ریزد: پنج ایستگاه، سه اپراتور، دو قطعه (یک زنجیره‌ی خطی و یک درخت با دو شاخه‌ی موازی) و سه سفارش نمونه. اگر فایل دیتابیس از قبل وجود داشته باشد، اسکریپت پیش از حذف آن می‌پرسد.

دستورها را از پوشه‌ی پروژه و با `uv run` اجرا کنید. با `config.toml` پیش‌فرض، مسیرها نسبت به ریشه‌ی پروژه‌اند و فایل دیتابیس در git نیست، پس روی یک کلون تازه اجرای seed لازم است.

دکمه‌ی «نمایش نقشه» فایل PDF قطعه را از `drawings/` با برنامه‌ی پیش‌فرض ویندوز باز می‌کند (`os.startfile`)؛ به همین دلیل برنامه فقط روی ویندوز اجرا می‌شود.

### پیکربندی

فایل `config.toml` چهار مسیر دارد: `db_path`، `drawings_dir`، `assets_dir` و `log_file`. هر کدام باید متن غیرخالی باشد.

- مسیر نسبی از پوشه‌ی خودِ فایل تنظیمات شروع می‌شود (نه از پوشه‌ی جاری). مسیر مطلق همان‌طور که هست استفاده می‌شود.
- برای استفاده از فایل تنظیمات دیگر، متغیر محیطی `PRODUCTION_TRACKER_CONFIG` را برابر مسیر آن بگذارید. مقدار خالی یعنی تنظیم نشده و مقدار نسبی از پوشه‌ی جاری شروع می‌شود. برنامه و دستور seed هر دو همین فایل را می‌خوانند.
- برنامه پوشه‌ی دیتابیس را نمی‌سازد: باید از قبل وجود داشته باشد، تا مسیر اشتباه بی‌صدا یک دیتابیس خالی نسازد. پوشه‌ی لاگ هنگام شروع ساخته می‌شود و پوشه‌ی نقشه‌ها هنگام کپی اولین نقشه.

مثال در PowerShell:

```powershell
$env:PRODUCTION_TRACKER_CONFIG = "D:\tracker\config.toml"
uv run python -m production_tracker.seed
uv run production-tracker
```

### API محلی

```bash
uv run production-tracker-api
```

مستندات تعاملی (Swagger) در `http://127.0.0.1:8000/docs` است. سرور فقط روی همین کامپیوتر گوش می‌دهد و درخواست‌ها روی همان دیتابیس برنامه می‌نویسند.

تنها admin را یک بار روی همان کامپیوتری که دیتابیس دارد بسازید:

```bash
uv run python -m production_tracker.admin
```

`POST /login` یک توکن می‌دهد که با هدر `Authorization: Bearer <token>` فرستاده می‌شود؛ نشست ۱۲ ساعت اعتبار دارد و `POST /logout` آن را پایان می‌دهد.

| کاربر | مجاز است |
|---|---|
| admin | همه‌چیز: داده‌ی تعریفی، ورود و ایستگاه‌های اپراتورها، ثبت سفارش، گزارش‌ها و ثبت کار به نام هر اپراتور |
| اپراتور | خواندن داده‌ی تعریفی؛ دیدن، باز کردن نقشه و پایان کارها فقط در ایستگاه‌های مجاز و فقط به نام خودش |

برنامه‌ی دسکتاپ هسته را مستقیم صدا می‌زند و هنوز ورود ندارد.

### پوشه‌ی نقشه‌ها

پوشه‌ی `drawings/` تخت (flat) است: دیتابیس فقط نام فایل را ذخیره می‌کند، نه مسیر. PDFی که در برنامه انتخاب می‌کنید با همان نام خودش به `drawings/` کپی می‌شود (فایل انتخاب‌شده از یک زیرپوشه هم به سطح اول کپی می‌شود) و فایلی که از قبل با همان نام آنجا باشد هرگز بازنویسی نمی‌شود. PDFهای اضافه‌شده در git نیستند (فقط دو نقشه‌ی نمونه هستند).

این پوشه را خود برنامه مدیریت می‌کند: هر بار که برنامه شروع می‌شود، PDFهایی که مستقیم داخل `drawings/` هستند و هیچ قطعه‌ای استفاده نمی‌کند پاک می‌شوند. PDFهای دیگری را آنجا نگه ندارید و `drawings_dir` را روی یک پوشه‌ی مشترک نگذارید. زیرپوشه‌ها و فایل‌های غیر PDF هرگز دست نمی‌خورند، دیتابیسِ بدون قطعه هیچ‌وقت باعث حذف نمی‌شود، و پوشه‌ای که هیچ‌کدام از نقشه‌های ثبت‌شده در آن نیست پوشه‌ی اشتباه فرض می‌شود و پاکسازی نمی‌شود.

## معماری

کد سه لایه دارد و بین UI و هسته یک client قرار می‌گیرد. فقط `db.py` شامل SQL است.

```mermaid
flowchart LR
    ui["ui/ (Flet pages)"] --> client["client.py<br/>LocalClient"]
    client --> services["services/<br/>rules and transactions"]
    http["http_client.py<br/>HttpClient"] --> api["api.py<br/>FastAPI"]
    api --> services
    services --> db["db.py<br/>all SQL"]
    db --> sqlite[("SQLite")]
```

- **`ui/`** فقط نمایش و ورودی را انجام می‌دهد. با یک شیء client کار می‌کند و هرگز `services` یا `db` را import نمی‌کند.
- **`client.py`** تنها درگاه بین UI و هسته است. `LocalClient` در همان پردازش `services` را صدا می‌زند و اتصال دیتابیس و پوشه‌ی نقشه‌ها را نگه می‌دارد، پس صفحه‌ها آن‌ها را نمی‌بینند. هر متد نام و پارامترهای تابع `services` خودش را دارد. بعداً می‌شود یک client شبکه‌ای جایش گذاشت، بدون اینکه صفحه‌ها عوض شوند.
- **`services/`** ورودی را اعتبارسنجی می‌کند، خطای `ValidationError` را با پیام فارسی می‌دهد و تراکنش‌ها (`with conn:`) را مدیریت می‌کند، از جمله کپی نقشه در `create_part_with_plan` و `update_part`. فایل‌های نقشه‌ی بی‌صاحب را هم پیدا و حذف می‌کند. ردیف‌ها را به‌صورت `dict` ساده (با `TypedDict` اعلام‌شده) برمی‌گرداند، پس UI هرگز به `sqlite3.Row` وابسته نیست. رمزها، نشست‌ها و قواعد دسترسی هم اینجاست.
- **`api.py`** هسته را روی HTTP می‌دهد (هر درخواست اتصال خودش را دارد) و **`http_client.py`** متدهای `LocalClient` را روی HTTP دارد؛ برنامه‌ی دسکتاپ هنوز از آن استفاده نمی‌کند.
- **`db.py`** همه‌ی کوئری‌ها را دارد. کوئری‌ها پارامتری‌اند و `PRAGMA foreign_keys = ON` روی هر اتصال فعال می‌شود.

### مدل داده

هشت جدول. `users` کاربران، `sessions` نشست‌های ورود و `user_workstations` ایستگاه‌های مجاز هر اپراتور را نگه می‌دارد. `opc_steps` روند ثابت یک قطعه است و `order_steps` اجرای آن روند برای یک سفارش.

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

قیدهای کلیدی: هر قطعه فقط یک مرحله‌ی ریشه دارد (partial unique index)، مرحله‌ی `done` باید همه‌ی مقادیر ثبت‌شده را داشته باشد، و `0 <= output_qty <= input_qty`.

## تصمیم‌های طراحی

- **درخت بدون ادغام.** روند یک درخت است، پس شاخه‌های موازی اجزای مختلف یک واحد نهایی مدل شده‌اند. تعداد سفارش برابر تعداد واحد نهایی است و خروجی والد بین فرزندانش تقسیم نمی‌شود.
- **تعداد تحویل‌شده حد بالا است.** برابر `MIN(output_qty)` مرحله‌های بدون فرزند (برگ‌ها) است. تک‌تک قطعه‌ها ردیابی نمی‌شوند، پس این عدد دقیق ادعا نشده است.
- **`completed_at` عمداً ذخیره می‌شود.** کپی عمدی آخرین `finished_at` است و در همان تراکنشی نوشته می‌شود که آخرین مرحله را تمام می‌کند. این کار گزارش تکمیل‌شده‌ها را به یک `WHERE completed_at IS NOT NULL` ساده تبدیل می‌کند.
- **شرط فعال بودن داخل `UPDATE` است.** `WHERE status = 'active'` به‌علاوه‌ی بررسی `rowcount` ثبت دوباره با دابل‌کلیک را غیرممکن می‌کند.
- **قطعه و روندش با هم ذخیره می‌شوند.** یک تراکنش قطعه و همه‌ی مرحله‌ها را می‌نویسد و PDF را آخر کپی می‌کند؛ کپی ناموفق همه‌چیز را rollback می‌کند، پس قطعه‌ی بدون روند ساخته نمی‌شود.
- **برنامه صاحب پوشه‌ی نقشه‌هاست.** پوشه تخت است و هر PDF داخلش متعلق به یک قطعه است، پس فایل‌های بی‌صاحب هنگام شروع پاک می‌شوند. فایل قدیمیِ نقشه‌ی جایگزین‌شده بی‌صاحب می‌شود و در شروع بعدی حذف می‌شود؛ هیچ فایلی تغییر نام نمی‌دهد یا بازنویسی نمی‌شود.
- **بدون حذف و بدون ویرایش روند.** داده‌ی تعریفی به سفارش‌ها وصل است (`ON DELETE RESTRICT`) و حذف تاریخچه را خراب می‌کند. ویرایش روند ذخیره‌شده سفارش‌های ساخته‌شده را ناسازگار می‌کند؛ راه‌حل درست نسخه‌بندی روند است که خارج از محدوده ماند.
- **UI با client حرف می‌زند، نه با هسته.** صفحه‌ها متدهای `LocalClient` را صدا می‌زنند که آینه‌ی توابع `services` هستند؛ پس بعداً می‌شود هسته را از راه شبکه صدا زد، بدون بازنویسی صفحه‌ها.
- **بدون ORM.** جدول‌ها کم‌اند و SQL و تراکنش‌ها شفاف و قابل‌توضیح می‌مانند.

## تاریخ شمسی

زمان‌ها با انتخاب‌گر تاریخ شمسی به‌علاوه‌ی `HH:MM` تایپ‌شده وارد می‌شوند. زمان‌های جدول‌های گزارش هم به شمسی تبدیل و با ارقام فارسی نمایش داده می‌شوند. دیتابیس همیشه تاریخ میلادی با قالب `YYYY-MM-DD HH:MM:SS` ذخیره می‌کند، پس تبدیل فقط در مرز برنامه، یعنی در UI، انجام می‌شود.

## ساختار پروژه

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

## تست

`pytest` روی یک دیتابیس در حافظه که از `schema.sql` ساخته می‌شود اجرا می‌شود. قیدهای اسکیما، ثبت سفارش، پایان مرحله (اعتبارسنجی، باز شدن فرزندها، پر شدن `completed_at`، rollback در خطا)، گزارش‌ها، رمز، ورود، نشست و دسترسی، HTTP API و `HttpClient`، روند مرحله‌ها، افزودن و ویرایش ایستگاه، اپراتور و قطعه، قواعد روند تولید، ذخیره‌ی قطعه با روند و نقشه و جایگزینی نقشه (همراه rollback)، پاکسازی فایل‌های نقشه‌ی بی‌صاحب، داده‌ی seed، لایه‌ی client، مسیرهای پیکربندی، چیدمان و رندر درخت و کمک‌های نمایش UI (ارقام، ورودی تایپ‌شده، جستجوی فهرست، نمایش شمسی زمان، پیش‌نویس روند) را پوشش می‌دهد.

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

برای ساختار مجموعه‌ی تست، fixtureها و قراردادهای نوشتن تست، [راهنمای تست](tests/README.md) را ببینید (فقط انگلیسی).

## نقشه‌ی راه

- برنامه‌ی دسکتاپ روی HTTP API، همراه با ورود
- Docker و launcher برای اجرای سرور و برنامه
- Admin و User CLI با پیام‌های خطای فارسی و انگلیسی
- ایجنتی که با همان قواعد بیزینس کار می‌کند