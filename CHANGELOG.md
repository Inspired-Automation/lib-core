# Changelog

All notable changes to `automation-core` are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.16.1] - 2026-12-14

### Fixed
- A log line holding a character the console's code page lacks is no longer lost from the console. Under the Control Room a bot's stdout is redirected to a file, so Python opens it in the machine's ANSI code page (cp1252 on our hosts) and not in UTF-8 as it does a real console window. A record holding any other character then raised `UnicodeEncodeError` inside the console handler: logging printed a `--- Logging error ---` traceback of 30 to 40 lines in its place and the record itself never reached the console, which is what the Control Room builds a failed run's headline and log tail from. Seen in Control Room job 40636 on 2026-12-14: `logging.exception("Fatal error in %s", ...)` was reporting a Playwright `Locator.click` timeout whose message quoted the page's pagination arrow (U+25B7), and the job page showed logging's own traceback where the bot's ERROR line should have been. `configure()` now gives stdout the `backslashreplace` error handler before it adds the console handler, which is the handler Python already gives stderr, so such a character is written as its escape (`\u25b7`) and the line survives.
  - The encoding is not changed. Everything the code page can write comes out byte for byte as before, so nothing that reads a bot's console output sees a difference in text it could already read.
  - `print()` writes to the same stream, so after `setup()` a `print()` of such a character no longer raises `UnicodeEncodeError` either. Before `setup()` it still does.
  - A stdout whose error handler already copes (`replace`, say, set through `PYTHONIOENCODING`) is left as it was set. One that cannot be reconfigured is left alone, and setup carries on.
  - The log file is untouched: it is UTF-8 and has always held the character itself.

## [1.16.0] - 2026-11-01

### Added
- `Context.decide()`, the bot side of the Control Room's decision agents (agent 0.72.0 or later): a named question, or a few questions over the same input, with a fixed set of options, answered by a decision model (Microsoft-Decision-1 on Foundry) through the Control Room, so the credential stays central, every call is one logged run against the job, and the wording, options and threshold are edited in the console rather than shipped in the bot.
  - `decision = ctx.decide("failure_triage", error_text=text)`: the keyword arguments are the agent's inputs (`ctx.decide(name, {...})` takes a dict for a name that clashes with a parameter). One POST to `{cr_url}/api/v1/decisions/{agent}` with the job's own token, both read fresh from job.json, where agent 0.72.0 writes them as `cr_url` and `cr_token`.
  - `Decision`: `decision["cause"]` is the decided choice or None whenever the Control Room did not stand behind one (below the agent's threshold, the model picked its built-in "cannot tell", or the model call failed), so a bot cannot mistake "ask a person" for an answer and `decision["cause"] == "credentials"` is always safe. `decision.answer("cause")` has the kind (`choice` or `noul`, whose choices are `yes` and `no`), the confidence and every option's probability; `decision.decided`, `decision.choices`, `decision.outcome`, `decision.run_id` and `decision.raw` are there for a bot that wants to make its own call. A typo in an output name raises `KeyError` rather than returning None.
  - `DecisionUnavailable` is raised when no answer could be had: a hand run (no job file), a job file without `cr_url`/`cr_token` (an agent older than 0.72.0), the Decisions kill switch off in the console (503), an unknown or disabled agent (404), a refused token or a job id that is not the token's (401), inputs over the cap (413), a timeout, or the Control Room unreachable. A bot that can carry on without the decision catches it; one that cannot lets it fail the run. The message names the agent and the reason, never the token.
  - One retry on a connection error only (the request never reached the Control Room, so nothing was logged twice); never on a read timeout (30 seconds by default, `timeout_s=` to change) or on an HTTP status. One info line per call with the agent, run id, outcome and the decided choices; the token and the inputs are never logged.
  - Suggestions only: the Control Room answers and never acts on a bot's behalf. What to do with the answer is the bot's decision.

## [1.15.0] - 2026-10-30

### Added
- `Context.request_assist()`, for a bot that needs a person in its session (a captcha is the standing example), and the `Assist` it returns. It speaks the Control Room agent's human-assist protocol (agent 0.45.0 or later), which every bot had been hand-rolling: write `assist.request` in the job directory, wait for the agent to write `assist.json` with the noVNC URL, write `assist.release` to carry on.
  - Used as a context manager: `with ctx.request_assist("Solve the captcha on the login page", timeout_s=900) as assist:`. Entering writes the request (JSON `{"reason": ...}`, the shape the agent reads) and, unless `wait=False`, blocks until the session is live. Leaving always writes the release, on an exception too, so nobody is left holding a session for a bot that has given up.
  - The job directory is the directory of `ctx.job_file`, where `cr_errors.json` already goes.
  - A URL that does not arrive within `timeout_s` (default 120 seconds) logs a warning and never raises: the person can still be reached from the job page. `assist.url` is read fresh on each access, so a bot can poll it, and `assist.wait_for_url()` waits again.
  - With no job file (a hand run) it is a no-op with one logged warning, so the same code runs on a developer's machine.
  - The URL is never logged: it is the credential for the session, and a log file on a share has more readers than the person being asked to help.
  - A request the agent has not consumed yet is withdrawn on leaving, so it cannot start a session after the bot has moved on, and a release left over from an earlier block in the same run is cleared before a new request, so it cannot end the new session on the agent's first tick.

## [1.14.0] - 2026-10-29

### Added
- `automation_core.email`, for building and sending branded HTML email to the team's email design spec. Bots had each written their own Graph `sendMail` code and their own HTML: `automation-companies-house-main-reporting`, `automation-daily-quality-report`, `automation-sugarcrm-data-collector-sync` and `automation-query-monitor` all carry a copy, with different layouts, and the library's own sender could send neither HTML nor attachments.
  - The spec (`email-design-spec.md`) and base template (`email-base-template.html`) ship in the package, so any project can read the rules without this repository, and the renderer reads its shell and footer from the template file rather than a copy in code.
  - Every email opens with an Inspired Automation header band: the wordmark on the left and the email type on the right, as live text on midnight rather than an image, so Outlook has nothing to block and dark mode leaves it alone.
  - `Email` holds the spec's components (`Banner`, `Kpi`, `Table`, `Group`, `Column`, `Section`, `Button`, `AttachedFile`, `FolderLink`, `WebLink`) and `render()` lays them out in the order the spec fixes, escaping every value. Rules that depend only on how an email is built raise `ValueError` (an Alert needs an Error or Warning banner and a "What to do" list; two to four KPIs). Rules that depend on the data never fail a run: a long subject logs a warning, and a table over 15 rows is cut with "Showing 15 of N rows."
  - Number columns are right-aligned with thousands separators, detected from the values. Identifier columns are declared `Column("MPAN")`, so an MPAN is never shown as `1,234,567,890,123`.
  - `email.formatting` gives the spec's number, money, percent, size, date and time formats. UK local time is computed from the fixed UK daylight saving rule, because `zoneinfo` needs the `tzdata` package on Windows and a server without it would fail to send its alert.
  - `send_email()` sends through Graph with any number of `;`- or `,`-separated recipients, cc, bcc and attachments. Above 2.5 MB of attachments it switches to a draft plus upload session, which Graph requires above 3 MB, and deletes the draft if sending fails. Graph's error text is kept in the raised `HTTPError`.

### Changed
- **The error notification email is now a branded HTML Alert**, sent with importance high. It has a status banner, a summary naming the host and time, a "What to do" list, the traceback (last 60 lines), an issues table, run details, and a link to the log file.
- **Its subject changed**, to the spec's pattern: `Failed: <Process> | 27/10/2026 14:30 GMT` (was `[CRITICAL] <Process> failed`) and `Action needed: <Process>: N issues during run | ...` (was `[<Process>] N issue(s) during run`). Outlook rules that match the old subjects need updating.
- **The email no longer carries the JSON meta block.** The Power Automate flow it was added for in 1.3.0 is retired, and the Control Room reads `cr_errors.json`. `META_BEGIN`, `META_END` and `META_SCHEMA_VERSION` remain, and Freshservice tickets are unchanged: same subjects, same `<pre>` body, same meta block.
- A notification that fails while being *built*, not only while being sent, is now logged without crashing the run.
- `notification_recipient` may hold several addresses separated by `;` or `,`.

## [1.13.1] - 2026-10-24

### Fixed
- The log file no longer stops being written for the rest of a run when its network share drops. `configure()` used a plain `logging.FileHandler`, which opens the file once; a stale handle then failed every write with `FileNotFoundError` or `OSError: [Errno 22] Invalid argument` and printed a `--- Logging error ---` traceback per record. Seen in `automation-meter-matching-capture` on 2026-10-23: about 23:00, five hours into an eleven-hour capture, the share dropped and every later line was missing from the log file, while the run itself went on to succeed. The new `ReopeningFileHandler` reopens the file in append mode and writes the record again. If the share stays down, it counts the lost lines, retries at most every 30 seconds, prints one traceback per outage, and writes a WARNING with the count of missing lines when the file is back. The console output is unchanged.

## [1.13.0] - 2026-08-28

### Added
- `automation_core.gui.grid`, for reading a WinForms or DevExpress data grid. This was the blocking problem in the Energy Manager migration: the data exists only in the GUI, there is no database route to it, and the Automation Anywhere bot got it out by exporting to Excel and driving a Save-As dialog.
  - `read_grid()` returns a list of rows, each a `{column: value}` dict, in row order, with every row carrying every column so a missing cell is an explicit `None` rather than an absent key. `read_grid_column()` and `grid_row_count()` are conveniences over it.
  - The mechanism, established by measurement: UIA exposes each cell as a `DataItem` whose **name is the cell's address** (`"Location row 0"`) and whose **value is in the LegacyIAccessible `Value` property**, with the ValuePattern as a second route. The grid itself has no usable Table or Grid pattern at all, and pywinauto's own `column_count()` refuses with "not work properly for WinForms DataGrid".
  - Verified live against Energy Manager: `gcDataSets` read as 2 rows across 9 columns, `gcSites` as 8 rows across 2. This removes the Excel round trip entirely, along with the eight `taskkill /f` calls the AA bot needed to keep it working.
  - Two caveats are documented rather than hidden: cells exist only while the grid's form is the rendered one, and only *realised* rows are present, so a virtualised grid must be scrolled to be read in full.
- `GuiApp.wait_until_settled()`, and `EnergyManager.login()` now calls it.

### Fixed
- Enumerating a freshly started application could crash it. Energy Manager's main shell appears about 33 seconds before it has finished building its MDI child forms, and a UIA tree walk begun ~4 seconds after login took the process down with an unhandled exception in `clr.dll`. Five UIA walks against the same shell once settled were completely clean, so the fix is to wait rather than to avoid UIA. Settling is detected with the **win32** backend deliberately: it reads window structure through the window manager and never calls into the application, so the safety check cannot trigger the failure it is checking for.


## [1.12.0] - 2026-08-28

### Added
- `automation_core.gui.monitor`, for operations that run for hours rather than seconds. A bigger timeout is not the answer to a long operation: it has to be watched, because it can fail halfway with a dialog, it can hang, and something has to show it is still alive.
  - `wait_for_operation()` polls a caller-supplied "is it still running" test, watches for the application's error dialogs on every poll, dismisses them, captures a screenshot of any failure, and emits a heartbeat so a multi-hour run does not look hung. Returns a `MonitorResult` with an `Outcome` rather than raising: a failed operation is something to log and report, not an exception for someone else to catch.
  - The shape is taken from the Automation Anywhere bots this library replaces, and preserves four details that a naive implementation gets wrong. Completion is checked **before** sleeping, so a fast operation is not held for a full interval. The timeout is **per operation** and comes from config, because a download and an upload do not take the same time. Errors are looked for on **every poll** rather than waited for. Every failure path captures evidence before acting.
  - `window_gone()` and `control_gone()` cover the two ways an operation reports progress: a top-level window of its own, or a progress bar inside an existing form that opens no window at all. Both read only `IsWindow` and `IsWindowVisible`, so nothing is sent to the application. Reading a progress bar's actual position is deliberately not offered: the neighbouring `PBM_GETRANGE` takes a pointer that the target dereferences in its own process, and getting it wrong crashes the application being automated.
- `EnergyManager.wait_for_operation()`, wired to Energy Manager's real error dialogs (`Internet Connection Error`, `Unexpected Error`), with `progress_window_running()` and `progress_control_running()` for the two cases above.
- `run_parameters` in `energy_manager.yaml`: what the Automation Anywhere bots' `strType`, `intMONLY`, `intCalculateVirtual` and `intDuration` actually meant, and why `strUid` is not carried over.

### Fixed
- `poll_count()` rejects a non-positive poll interval instead of dividing by it. The first implementation raised `ZeroDivisionError`; the obvious patch, treating zero as "poll every second", would have turned a caller's typo into a loop that spins a core for hours. Tests that want no delay inject a no-op `sleep` into `wait_for_operation` instead, so they exercise the real control flow at realistic intervals: a simulated two-hour download at 60-second polling runs all 120 polls instantly.


## [1.11.0] - 2026-08-28

### Added
- `automation_core.gui.discover`, the discovery tooling that generates the selector maps in `automation_core.gui.apps`. It ships with the library on purpose: v1.10.0 shipped a knowledge base whose regeneration instructions pointed at a script that was not in the package, and a map nobody can regenerate is a map that quietly rots.
  - `python -m automation_core.gui.discover.snapshot` maps a whole window under both backends, proves a selector for every worthwhile control by executing it, and diffs two snapshots to show what an action changed.
  - `python -m automation_core.gui.discover.watcher` snapshots every window a process opens as it opens, which is the only way to catch a dialog that appears and is dismissed, or to map a launch and login sequence.
  - `discover.probe` holds the shared logic: dual-backend metadata, candidate selectors graded for how stable their anchor is, control-type normalisation across the UIA, CLR and Win32 vocabularies, and tree walking that filters `EnumChildWindows` down to real children.
  - Only the headless tools ship. The hover inspector needs a human at the keyboard plus `pynput` and `tkinter`, so it stays in the discovery project and adds no dependency here.
- `automation_core/gui/PLAYBOOK.md` ships as package data, beside the driver it describes, so a consuming project has the reasoning without needing this repository checked out.

### Changed
- `energy_manager.yaml`'s regeneration instructions now name a command that exists, and explain that `build_marker` is the staleness check: when it stops matching the application's WinForms class-name suffix, every selector needs reproving.
- Hotkey translation is no longer duplicated. `discover.probe` re-exports `to_send_keys` from `automation_core.gui.keys` rather than carrying a second copy of the table.

### Fixed
- 43 tests covering the probe logic (stability grading, tree flattening, control-type normalisation, volatile class-name detection) moved into this repository with the code they test. They previously lived in the discovery project, so the logic had shipped in v1.10.0 with no coverage here.


## [1.10.0] - 2026-08-28

### Added
- `automation_core.gui`, an optional layer over `pywinauto` for driving Windows desktop applications. Install with `pip install automation-core[gui]`; it is Windows only, so it is an extra rather than a dependency and `automation_core` itself never imports it.
  - `gui.windows` finds top-level windows by enumerating handles and reading cached captions, then addresses them by handle. pywinauto's `title=` matching compares against `WM_GETTEXT`, which a busy or wedged UI thread does not answer: Energy Manager's login form answered on a clean launch and then returned empty for minutes after a rejected login, which is the worst failure shape there is.
  - `gui.controls` wraps the actions whose obvious form fails silently. Clicks are posted rather than sent, because `wrapper.click()` uses `SendMessage` and will not return until the application finishes handling it, so a button that opens a modal dialog hangs the bot forever. Text is set atomically rather than typed. Controls are waited for on `visible enabled ready`, never `exists`, because a hidden win32 control is still in the tree. `ControlOffScreen` catches the case where a control reports itself visible while sitting at coordinates like (-31950, -31803).
  - `gui.keys.to_send_keys` translates a UIA shortcut display string ("Ctrl+Alt+1") into a `send_keys` spec ("^%1"), refusing anything it cannot translate confidently rather than sending a guessed key combination to a live application.
  - `gui.app.GuiApp` is the base for an application driver: launch or attach, find windows safely, and get specifications per backend. An application may need more than one backend.
- `automation_core.gui.apps.energy_manager`, a driver for Energy Manager, with its knowledge base in `energy_manager.yaml` beside it. Covers the launch and login sequence (`Enter Password`, then `Client Group`, then the main shell), opening Web Extensions by its Ctrl+Alt+1 shortcut, and scoping control lookups to the owning MDI child form. The YAML records which backend suits which region of the UI, the two distinct credential pairs, the selectors that must never be used, and an explicit list of what has not been mapped yet.

### Changed
- `conftest.py` puts `src` on `sys.path`, so the test suite exercises the working tree rather than whichever release happens to be installed in site-packages.


## [1.9.0] - 2026-08-04

### Added
- `load_config` is now exported from the top-level package, so a bot that
  needs its own settings can `from automation_core import load_config`
  instead of reaching into `automation_core.config`. It returns the
  merged configuration (`team.yaml` with the project's
  `config/config.yaml` layered over it), which is what `setup()` reads
  internally but does not return: `Context` carries only the derived
  values the library itself needs. There was no supported way to read an
  arbitrary config key, so every bot either re-implemented the loader
  and the share path or imported a submodule the docs had to call out as
  an exception.

Backward compatible in both directions: `from automation_core.config
import load_config` keeps working and stays the form to use on 1.8.1 and
earlier. `ConfigurationError` is deliberately still submodule-only, in
line with the guidance that a bot which cannot read `team.yaml` should
stop rather than handle it.

## [1.8.1] - 2026-07-29

Documentation only — **no functional change**. The installed package is
identical to 1.8.0; released so the guidance below has a version to point at.

### Documentation
- Documented the team-wide convention for persisting the Control Room job id:
  when a bot writes `ctx.job_id` to a database, `None` is stored as `0`,
  meaning "not started by the Control Room". `NULL` is the more faithful
  representation, but not every target column can hold it — some are
  `NOT NULL`, and some are part of a primary key or unique constraint — and a
  mixed `NULL`/`0` scheme silently breaks reporting queries. Coalesce at the
  insert with `0 if ctx.job_id is None else ctx.job_id` (not `or 0`, which is
  correct only while real job ids are never `0`), document the sentinel beside
  the column, and use `WHERE job_id > 0` for "real Control Room runs only".
- Recorded that `ctx.job_id` stays `None` by design and that the library
  applies no sentinel of its own: the substitution belongs at the boundary
  that needs it, not in shared library state. `lib-core` touches no databases.
- Noted that `job_id` is not a run parameter — it is a sibling top-level key
  of `params` in `job.json`, read as `ctx.job_id`, and must never be declared
  with `param()` or in `params.json`.

See `CLAUDE.md` ("Storing the Job ID") and `lib-core-spec.md` §3.4.

## [1.8.0] - 2026-07-26

### Added
- `Context.job_file`: the path to the `--job-file`/`CR_JOB_FILE` job.json
  this run was invoked with, `None` for a hand run. Used to locate the
  new error sidecar below; not otherwise meant for bots to read directly.
- `collect_errors` now writes a `cr_errors.json` sidecar next to the job
  file (schema `{schema, is_critical, error_count, timestamp_utc, errors,
  traceback}`) whenever it has anything to report: on a clean exit with
  non-fatal errors collected, or on an unhandled exception. This lets the
  Control Room agent read a run's collected/critical errors back into the
  job's terminal report after the bot exits, so the same errors already
  sent to Freshservice or email also show up in the console. Written
  unconditionally (independent of `notifications.enabled`) and is a
  no-op when `ctx.job_file` is `None`; a write failure only logs a
  warning and never affects the run or the existing notification.
  Requires Control Room agent >= 0.29.0 to be read; older agents, plain
  script bots, and any bot not using `collect_errors` are unaffected.

### Changed
- The notification meta block's error serialization now shares
  `errors.serialize_errors` instead of duplicating the logic; no
  observable change to the notification body.

## [1.7.0] - 2026-07-24

### Added
- Code-first run-parameter declarations. A bot declares the parameters it reads
  directly in code with `param(name, type, *, required=False, description="",
  choices=None, default=None)` (exported from `automation_core`), instead of a
  hand-written `params.json`. `param()` returns a `Param`; read the supplied
  value at runtime with `.read(ctx.params)`, which returns the declared default
  when the param was not supplied. Declare at module scope with literal
  arguments: the Control Room reads these declarations straight from the
  deployed source to build its parameter-entry form (it parses the calls, it
  does not run the bot), so a declaration can never drift from the code that
  uses it. Type may be a Python builtin (`str`/`int`/`float`/`bool`) or its
  JSON-type name. `choices` restricts the value to a fixed set, which the
  Control Room renders as a dropdown.
- `setup()` validates supplied params against the code declarations when any
  `param()` is declared, falling back to `params.json` otherwise; mismatches
  (missing required, wrong type, value not in `choices`) are logged as warnings
  without failing the run.
- `params.json` entries and validation accept an optional `choices` list, kept
  consistent with the code-first path.

## [1.6.0] - 2026-07-24

### Added
- `setup()` now falls back to the `CR_JOB_FILE` environment variable to locate
  the job file when `--job-file` is not on the command line. The Control Room
  agent's project-bot wrapper exports this variable, so a project launched
  through a `run.bat` that does not forward its arguments to Python still gets
  `ctx.job_id` and `ctx.params` populated (previously a project bot only
  received them if the job-file argument reached the interpreter). The explicit
  `--job-file` argument still wins when both are present. Reading remains
  never-fail: with neither source, `job_id` is `None` and `params` is `{}`.

## [1.5.0] - 2026-07-24

### Added
- `Context.job_id`: the Control Room job id a run belongs to, read from the
  same `--job-file` as `ctx.params` (job.json's `job_id`). `None` for a hand
  run or any run the Control Room did not start. Read it with `ctx.job_id`.
- The job id is now folded into the log filename:
  `<ProcessName>_<YYYYMMDD>_<HHMMSS>_job<job_id>.log` when a job id is present,
  so concurrent runs of the same bot (an `allow_overlap` bot, a multi-session
  node, or a dev hand run overlapping a production run) each get their own log
  file instead of interleaving into one. A run with no job id falls back to a
  process-id suffix (`_p<pid>.log`) so two same-second hand runs on a host also
  stay separate.
- `job_id` added to the machine-readable notification meta block so a failure
  email or ticket links straight back to the exact Control Room job (`null` on
  a hand run). The human-readable body gains a `Job ID:` line.

### Changed
- Notification meta `META_SCHEMA_VERSION` bumped `1` -> `2` for the additive
  `job_id` field. The change is backward compatible: a v1 consumer that ignores
  unknown keys keeps working.

## [1.4.1] - 2026-07-22

### Fixed
- `TEAM_YAML_PATH` pointed at a non-existent share segment `\Public\!IE\`
  (missing trailing `S`), introduced during the 2026-07-15 `I:` → UNC
  conversion. Corrected to `\Public\!IES\`. Every `setup()` call on 1.3.0 and
  1.4.0 failed with `ConfigurationError` ("Required team config not found")
  because the path did not resolve; projects on those versions must upgrade to
  1.4.1. Also corrected the path in the README, spec, and CLAUDE.md.

## [1.4.0] - 2026-07-22

### Added
- `params.json` run-parameter declarations contract. A bot that consumes run
  params (`ctx.params`) ships a `params.json` at its repo root declaring each
  param (`name`, `type`, `required`, `description`) so the Control Room
  orchestrator can render a parameter-entry GUI before a run.
- `automation_core.load_param_definitions(root=None)`: reads and validates
  `params.json`, returning normalised declarations (`[]` when absent, raises
  `ConfigurationError` when malformed).
- `setup()` now validates the supplied `ctx.params` against `params.json` when
  present, logging any mismatch (missing required param, wrong type, undeclared
  key) as a warning without failing the run.

## [1.3.0] - 2026-07-22

### Added
- `Context.params`: run parameters handed to a bot by the Control Room.
  `setup()` reads a `--job-file <path>` argument off the command line (parsed
  with `parse_known_args`, so a bot's own arguments are left untouched) and
  exposes the job.json `params` object as `ctx.params`. Reading params never
  fails a run: a hand run with no `--job-file`, a missing/malformed file, or a
  non-object `params` value all yield an empty dict (the latter two are logged
  as a warning). Read values with `ctx.params.get("name", default)`.
- Machine-readable JSON meta block appended to every notification body, wrapped
  in `---AUTOMATION-META-BEGIN---` / `---AUTOMATION-META-END---` markers so
  downstream automations (e.g. a Power Automate flow) can extract and parse it
  without scraping the human-readable text. Includes schema version, process
  name, severity, error count, timestamp, host, user, log file path, and the
  list of errors (exceptions stringified). Marker strings and schema version
  (`META_SCHEMA_VERSION = 1`) are exported from `automation_core.notifications`.

### Changed
- `TEAM_YAML_PATH` now uses the UNC share
  (`\\inspiredenergysolutions.local\DFS\Public\!IES\...`) instead of the
  mapped `I:` drive letter, so config loading works without a drive mapping.

## [1.2.2] - 2026-07-08

### Changed
- Lowered the minimum supported Python version from 3.14 to 3.13
  (`requires-python = ">=3.13"`). No code changes were required; the library
  uses no 3.14-only features.

### Fixed
- `automation_core.__version__` was still `1.2.0`; it now matches the package
  version again.

## [1.2.1] - 2026-06-02
   
   ### Added
   - `automation_core: notification dispatched via <method> for <process_name>` log line after successful dispatch, so it's clear from logs whether notification was actually sent.
   
   ### Removed
   - Internal debug print statements left over from troubleshooting.

## [1.2.0] - 2026-06-02

### Added
- Required `freshservice.defaults` block in `team.yaml` (`workspace_id`, `group_id`,
  `requester_email`, `type`, `tags`), validated at setup when `notifications.method`
  is `freshservice`. Its values populate the ticket payload (`workspace_id`,
  `group_id`, `type`, `email` from `requester_email`, and `tags`), with a `critical`
  or `summary` tag appended per ticket. Missing or empty fields raise
  `ConfigurationError` at setup, naming the offending field.

### Fixed
- Freshservice API URL construction now normalises the configured `freshservice.domain`
  via `normalize_base_url()` (strips surrounding whitespace, a leading `http(s)://`
  scheme, trailing slashes, and a trailing `/api/v2`), so any reasonable input format
  produces a valid URL instead of a malformed one.

## [1.1.0] - 2026-06-01

### Added
- `notifications.enabled` config setting (`auto` | `always` | `never`), read from the merged
  config to control notification dispatch. `auto` (or absent) keeps the existing path-based
  behaviour (production notifies; development suppresses unless `AUTOMATION_FORCE_NOTIFY=1`);
  `always` forces dispatch regardless of path or env var; `never` suppresses dispatch
  unconditionally (the env var does not override it).

## [1.0.0] - 2026-06-01

### Added
- `setup(process_name)` -- loads team.yaml and config.yaml, configures logging, detects prod/dev mode, returns `Context`.
- `collect_errors(ctx)` context manager -- collects non-fatal errors via `errors.add()`, dispatches summary notification on clean exit with errors, dispatches critical notification with traceback on uncaught exception.
- `ErrorCollector` with `add()`, `count`, and `has_errors`.
- Email notifications via Microsoft Graph (`msal` + `requests`).
- Freshservice ticket notifications via Freshservice REST API.
- Dev/prod detection via `Path.cwd()` vs `paths.production_root`; override with `AUTOMATION_FORCE_NOTIFY=1`.
- Deep-merge of team.yaml and per-project config.yaml.

## [0.1.0] - 2026-06-01

Initial scaffold.