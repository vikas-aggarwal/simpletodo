# AGENTS.md — simpletodo

Welcome to `simpletodo`. This document serves as the primary technical specification, architectural guide, and development standard for AI agents working in this repository.

---

## 1. Project Overview & Core Philosophy

`simpletodo` is a lightweight, keyboard-friendly personal task and habit management system built with Python and Flask. It supports single-instance and recurring tasks, habit streak tracking with historical logs, time-slot scheduling, dynamic categorization, printable weekly planning, and thermal receipt image rendering.

### Core Architectural Principles

1. **Server-Side Rendering (SSR) First**:
   - The user interface is strictly server-side rendered using Flask and Jinja2 templates.
   - State and view computations (such as task bucketing, date calculations, and habit stats) are handled server-side before rendering.
   - Standard HTML `<form>` submissions (POST) and anchor links (`<a>` with query parameters) drive user interaction.

2. **Avoid JavaScript as Much as Possible**:
   - **Do NOT introduce client-side frameworks** (no React, Vue, Angular, Svelte, or complex bundlers/transpilers).
   - JavaScript is strictly limited to progressive enhancements:
     - **Hotwire Turbo (`turbo-frame`) & Stimulus**: Used purely for loading modal dialogs (create/edit task, delete task, filter menu, habit occurrence manager) into an overlay frame without losing scroll position or page context.
     - **Keyboard Navigation (`static/js/keyboardNav.js`)**: Power-user keyboard shortcuts for navigating tasks and marking items as Done/Skip.
     - **Inline preview scripts**: Minimal input listeners (e.g., category color preview).
   - Any new user-facing functionality should work with standard HTML/CSS first.

3. **Modern CSS Over JavaScript**:
   - **Radio Button / Checkbox Hack (`:checked + label`)**: Interactive UI states (Done / Skip / Cancel toggles, time-slot pickers, category buttons, habit tracking switches) use visually hidden inputs styled via CSS `:checked + label`. This eliminates client-side state manipulation.
   - **Dynamic Server-Generated CSS**: Dynamic styles (such as category tag colors) are served directly from the server via `/todos/style` (`templates/style.css`), compiled on-the-fly from the database.
   - **Layout**: Modern responsive layout using Flexbox, CSS variables, sticky headers (`position: sticky`), and print-specific CSS media stylesheets.

4. **Entry Point**:
   - The application entry point is [`app.py`](file:///home/vikas/Projects/simpletodo/app.py).
   - It runs a WSGI server (`wsgiref.simple_server.make_server`) serving `simpleTodo.APP` on port `8080`.

---

## 2. Repository Layout

```
simpletodo/
├── app.py                            # Application entry point (WSGI server on port 8080)
├── simpleTodo.py                     # Flask application factory, REST APIs & UI registration
├── TodoTypes.py                      # Data models, TypedDict schemas, and Enums
├── requirements.txt                  # Python runtime dependencies
├── automatedTestingRequirements.txt  # Testing dependencies (behave, selenium, assertpy)
├── mypy.ini                          # Type-checking configuration
├── conf/
│   ├── production.py                 # Production configuration (default: SQLite)
│   └── testing.py                    # Automated test configuration (automatedTesting.db)
├── db/
│   ├── dbManager.py                  # Abstract DBManager base class, filter parser, DAO factory
│   ├── sqlite/                       # SQLite backend (Default)
│   │   ├── simpleTodoDataAccessSqlite3.py
│   │   └── upgradeSqliteDatabase.py  # Schema creation, migrations & seed categories
│   └── mongo/                        # MongoDB backend (Alternative/Legacy)
│       └── simpleTodoDataAccessMongo.py
├── ui/
│   ├── UIHandler.py                  # Web route handlers, form submission handlers, views
│   └── TaskUtils.py                  # Bucketing, timezone management, view model transforms
├── util/
│   ├── commons.py                    # Form validations, slot mappings, payload sanitizers
│   ├── recur.py                      # Natural language recurrence parsing & date calculation
│   └── thermalPrintImageGenerator.py # Pillow-based receipt generator for 2-inch thermal printers
├── templates/                        # Jinja2 server-rendered templates
│   ├── homepage.html                 # Main dashboard (grouped by status or time slot)
│   ├── editCreateTask.html           # Modal/page for creating and updating tasks
│   ├── deleteTask.html               # Task deletion confirmation modal
│   ├── manageHabitTask.html          # Catch-up manager for missed habit occurrences
│   ├── editCreateCategory.html       # Category creator with live preview
│   ├── filter.html                   # Query builder and quick filter links
│   ├── habitReport.html              # Monthly habit completion matrix
│   ├── plan.html                     # Printable multi-day weekly planner
│   └── style.css                     # Dynamically rendered category & slot CSS
├── static/
│   ├── css/
│   │   ├── style.css                 # Base application stylesheet
│   │   ├── homepage.css              # Overlay & homepage layout styles
│   │   └── plan.css                  # Print-optimized styles for weekly planner
│   └── js/
│       ├── turbo.es2017-esm.js       # Hotwire Turbo library
│       ├── stimulus.js               # Stimulus micro-framework
│       ├── homepage.js               # Turbo Frame modal overlay controller
│       └── keyboardNav.js            # Keyboard shortcuts controller
├── features/                         # Behave BDD test suite
│   ├── environment.py                # Selenium WebDriver setup & DB fixture cleanup
│   ├── steps/                        # Step definitions (create, edit, interact, categories)
│   └── *.feature                     # Feature specifications
└── tests/
    ├── test_simpleTodoTest.py        # Unit tests (unittest)
    └── TestPlan.org                  # Test plan and test matrix documentation
```

---

## 3. Data Model & Architecture

### Database Schema (SQLite)

The primary database is SQLite (`simpleTodo.db` by default, or `automatedTesting.db` during automated testing).

- **`todos`**:
  - `todo_id` (*INTEGER, primary key/unique*): Unique identifier.
  - `task_name` (*TEXT*): Title of the task.
  - `due_date` (*TEXT, ISO format*): Due date in UTC.
  - `frequency` (*TEXT*): Recurrence rule (e.g., `"daily"`, `"weekly"`, `"every 2 weeks"`).
  - `time_slot` (*INTEGER*): Integer slot key (1 to 6) or `None`.
  - `track_habit` (*INTEGER/BOOLEAN*): `1` if habit tracking is enabled, `0` otherwise.
  - `category` (*TEXT*): References `categories.internal_name`.
  - `remind_before_days` (*INTEGER*): Advance notice period before due date.
  - `duration` (*INTEGER*): Estimated duration in minutes.
  - `description` (*TEXT*): Detailed notes for the task.
- **`todo_logs`**:
  - `todo_id` (*INTEGER*): Reference to todo item.
  - `action` (*TEXT*): Action taken (`"Done"` or `"Skip"`).
  - `due_date` (*TEXT*): Date the action applied to.
  - `creation_timestamp` (*TEXT*): Timestamp of the action submission.
- **`categories`**:
  - `internal_name` (*TEXT*): Slug identifier (e.g., `health`, `bills`, `learning`).
  - `display_name` (*TEXT*): Human-readable label.
  - `background_color` (*TEXT*): Hex color code for badges and labels.
- **`todo_schema_version`**:
  - `version` (*INTEGER*): Current database migration version (current: `4`).

### Task Buckets & Views

Tasks are organized into partitions on the dashboard:
- **`ALERTS`**: Tasks whose due date falls within `today + remindBeforeDays`.
- **`PENDING`**: Overdue tasks (`due_date < today`).
- **`TODAY`**: Tasks due today (`due_date == today` or `due_date is None`).
- **`UPCOMING`**: Tasks due in the future beyond today and the alert threshold.

When grouping by slots (`?groupBy=slots`), tasks are partitioned into defined time slots:
- `1`: Early Morning
- `2`: Before Breakfast
- `3`: Before Lunch
- `4`: Evening
- `5`: Before Dinner
- `6`: Before Sleep
- `None`: Anytime

### Recurrence Engine (`util/recur.py`)

Supports natural phrases:
- `"daily"`, `"weekly"`, `"monthly"`, `"yearly"`
- Day names: `"monday"`, `"tuesday"`, etc.
- Multipliers: `"every <n> days"`, `"every <n> weeks"`, `"every <n> months"`, `"every <n> years"`

### Timezone Handling

- **Storage**: All timestamps and due dates in the database are stored in **UTC** without timezone offsets (`replace(tzinfo=None)`).
- **Presentation & Computation**: Date calculations (identifying today vs. pending vs. future) convert UTC times into the user UI timezone (defaulting to `Asia/Kolkata` via `TaskUtils.__get_ui_time_zone()`).

---

## 4. Key Workflows & UI Mechanics

### Batch Task Submissions (`/todos/home` POST)
The main dashboard is a single form. Users can modify the `next_due` date and select `Done` or `Skip` for multiple tasks simultaneously.
- Radio buttons for `Done`, `Skip`, or `None` are submitted as `<todo_id>_done_or_skip`.
- Target next dates are submitted as `<todo_id>_next_due`.
- `UIHandler.__process_updates` decodes the key prefix, runs validations, and dispatches actions to `TODO_DATA.process_todo_action`.

### Habit Tracking vs. Standard Tasks
- **Standard Task (`trackHabit = False`)**: Marking as Done advances the task's due date to the next recurrence (or today if none specified). No history entry is logged.
- **Habit Task (`trackHabit = True`)**: Marking as Done or Skip logs an event in `todo_logs` and advances the due date. The dashboard shows historical `Done (<count>)` and `Skip (<count>)` tallies.
- **Catching Up Missed Habit Occurrences (`/todos/manage/<id>`)**: If a recurring habit is overdue by multiple occurrences, the user can manage all missed dates individually via `manageHabitTask.html`.

### Filter Query Syntax
The filter engine supports structured semicolon-delimited queries in the `query` URL parameter:
```
attribute=value;attribute!=value;attributeLIKEvalue;attributeINval1,val2
```
Supported attributes: `frequency`, `trackHabit`, `task`, `category`, `timeSlot`.

---

## 5. Development & Testing Commands

### Running Locally

```bash
# 1. Activate virtual environment
source .venv/bin/activate  # or your local venv path

# 2. Run application
python app.py
```
Application will be available at `http://localhost:8080/todos/home`.

### Running Automated Tests (Behave BDD)

```bash
# Terminal 1: Start server in automated testing mode
export automatedTesting=true
python app.py

# Terminal 2: Run BDD tests
behave
# Or run a specific scenario:
behave -n "Create Task with Title only"
```

### Type Checking

```bash
mypy .
```
The codebase uses `runtime-type-checker` alongside `mypy`. Ensure models and payloads conform to the definitions in [`TodoTypes.py`](file:///home/vikas/Projects/simpletodo/TodoTypes.py).

---

## 6. Guidelines for AI Agents

When editing or extending `simpletodo`, you MUST adhere to the following rules:

1. **Do Not Add JavaScript Frameworks or Heavy Client Scripts**:
   - Maintain the SSR + Modern CSS design pattern.
   - Do not replace form posts with `fetch()` or client-side AJAX unless explicitly instructed.
   - Keep any required JS as small, modular ES modules compatible with Hotwire Turbo.

2. **Use Modern CSS Techniques for Interactions**:
   - For toggle states, button groups, and switches, use `<input type="radio">` or `<input type="checkbox">` hidden offscreen with styled `<label>` elements and CSS `:checked + label`.
   - Update `templates/style.css` if new dynamic, user-configured styles are introduced.

3. **Preserve Timezone and Date Invariants**:
   - Dates stored in SQLite/Mongo must be UTC.
   - Dates displayed in HTML inputs (`<input type="date">`) must be formatted as `%Y-%m-%d` in the local UI timezone.

4. **Strict Typing with `TodoTypes.py`**:
   - Whenever modifying data attributes on tasks, logs, or categories, update `TodoTypes.py`.
   - Ensure payload validation runs through `commons.py` and validates with `runtime_type_checker.check_type`.

5. **Query Parameter Continuity**:
   - When redirecting after actions (e.g., editing, deleting, managing habits), preserve active filter and view query parameters (`query`, `till`, `groupBy`) so the user's filtered view does not reset unexpectedly.

6. **Database Upgrades**:
   - When modifying the SQLite schema, add a migration step in [`db/sqlite/upgradeSqliteDatabase.py`](file:///home/vikas/Projects/simpletodo/db/sqlite/upgradeSqliteDatabase.py) and increment the schema version in both `upgradeSqliteDatabase.py` and `db/dbManager.py`.
