# Exchange Admin Workbench – Developer README

## Layout

```
ExchangeAdminWorkbench.py              entry point: single-instance guard (named mutex), Live/Demo mode (mode.json, first-run chooser, --demo/--live, --restart), crash log
version.py              APP_VERSION, VERSION_NAME, CHANGELOG (single source of truth)
help_content.py         help topics, used by the Help page AND generate_manual.py
generate_manual.py      builds "User Manual.pdf" (reportlab) from help_content + rendered help PNGs
core/
  paths.py              resource dir (frozen or dev), %LOCALAPPDATA%\Exchange Admin Workbench data/log dirs
  storage.py            config (DEFAULT_CONFIG merge, atomic writes), account profiles, CaseStore
  secure.py             DPAPI password protection (ctypes, no pywin32)
  security.py           tamper/decompilation check run first in main() (packaged exe only), license summary + notice to AI tools (source-available wording, 1.7.1)
  psworker.py           PSSession: one hidden powershell/pwsh process + line protocol
  exo.py                every PowerShell script Exchange Admin Workbench runs, parsing, verdict logic
  workflows.py          jobs (connect, check, scan, archive fix, purge steps, mailbox reports)
  engine.py             Engine: four sessions, one job lane (worker thread) per session, per-job cancel, event queue to the UI
  demo.py               DemoSession: fictional Contoso answers for --demo and testing (incl. every catalog tool and simulated known errors)
  demo_tenant.py        demo tenant state + apply(): reads each change's PowerShell and changes the demo tenant; saved to Demo\demo_tenant.json
  saved_reports.py      saved whole-tenant runs (latest + previous per account, DPAPI-encrypted .wbr files) and compare()
  known_errors.py       53 known Exchange, Purview, Entra ID (Graph) and SharePoint errors
  known_errors_users.py 79 common end-user errors (NDRs, AADSTS, Outlook classic/new/web, Office, OneDrive, Teams) with "tools" buttons: patterns, cause, fix, action, auto/ask mode, source
  tools_catalog.py      the catalog: CATEGORIES (risk sections) and TOOLS (fields, builder, risk, undo, row_actions)
  assistant.py          Home's "What are you looking to do?" offline intent matcher
  m365.py               Entra ID (Graph) and SharePoint: modules, connect scripts, GRAPH_PRELUDE helpers
  catalog_more.py       1.3.0 Exchange tools (checks, changes, advanced, tenant); merged into TOOLS with "after"
  catalog_entra.py      Entra ID section (session "graph"): users, passwords, licenses, groups, MFA; license helpers
  catalog_spo.py        SharePoint & OneDrive section (session "spo")
  catalog_teams.py      1.6.0: e_groups (Entra), Teams Admin Center tools (t_*), M365 contacts and domains (m_*); Graph $batch counts
  directory.py          1.6.0: user_detail / group_detail scripts and group_change() (Exchange for DLs, Graph $ref for the rest)
  dashboard.py          Dashboard queries (counts by section) and collect(): fills tiles section by section
  tasks.py              TaskStore (tasks.json): local job history, interrupted tasks, cloud work with check scripts
  export.py             xlsx / csv / pdf / docx export of a results table
  catalog_reports.py    Reports section (reuses Checks' builders or adds report scripts)
  catalog_extra.py      diagnoses (sign-in, mail), Microsoft 365 groups, deleted groups, password expiration
  favorites.py          Favorites: per-account (or shared) lists, suggested set, saved inputs, last-run times
  svchealth.py          Microsoft 365 service health via Graph (healthOverviews + open issues), summarize() for the dot/tile
ui/
  app.py                main window: sidebar, page host, console split, status bar, geometry memory, automation timer
  theme.py              colors (light, dark tuples) and fonts
  compare.py            CompareWindow: what changed between two saved runs, filter, export
  directory.py          1.6.0: UserDetail and GroupDetail windows (open_detail), opened by double-click on tools with "open"
  splash.py             startup splash screen (plain tkinter; progress while App.preload builds every page)
  widgets.py            ConsoleView, DataTable (ttk.Treeview), TrendChart, WrapLabel, dialogs
  pages/                home, dashboard (tiles; each opens a catalog tool via ToolPage.preset), connect, category (risk section + sub-tab list), tool (generic catalog tool page),
                        mailboxes, health, archive, purge (custom sub-tabs), cases, tasks, favorites, svchealth (Service health), console, settings, help
assets/                 icon.svg + help/*.svg (sources) and their rendered PNG/ICO
tools/render_assets.py  SVG -> PNG/ICO (cairosvg); fills {{VERSION}} in about.svg
```

## How commands run

- `PSSession.start()` writes `HOST_SCRIPT` to `%LOCALAPPDATA%\Exchange Admin Workbench\exodeck_host.ps1` and starts `pwsh` (or `powershell.exe`) with `-NoProfile -ExecutionPolicy Bypass -File`. It's started with `CREATE_NEW_CONSOLE` and `SW_HIDE`: a real but hidden console. Microsoft's sign-in needs a parent window; `CREATE_NO_WINDOW` can break it.
- Protocol: Python writes one line per request, `base64(json{id, script, json, strict})`. The host dot-sources the script, so variables and the Exchange connection persist. It replies with one line, `@@EXODECK@@` + `base64(json{id, ok, text, errors, data})`. Anything else on stdout (Write-Host, warnings) is logged as info.
- `json=True` returns the pipeline objects as JSON in `data` (scripts return `[pscustomobject]`s with plain values) and a Format-List rendering in `text` for the console.
- `strict=True` makes any non-terminating error mark the result as failed.
- PS 5.1 array quirk: the host runs `Remove-TypeData System.Array`, and Python's `exo.as_list()` also unwraps `{value, Count}`.
- Exchange and Purview are separate `PSSession`s. Purview connects with `-EnableSearchOnlySession`, because retention policy changes fail to deploy without it.
- `exo.PRELUDE` defines `ConvertTo-XdBytes` and `Get-XdMailboxHealth` in the Exchange session after sign-in. Sizes are parsed from the `"(123,456 bytes)"` part of ByteQuantifiedSize strings, so locale doesn't matter.
- Each builder in exo.py returns `(script, display)`. The console shows `display` (the real cmdlets, readable) unless Settings › "Show full scripts" is on.

## Known errors

`Engine.log` matches every error, warning and info line from a session against `known_errors.match()` and writes a TIP line (once per minute per issue). `JobContext.run(..., recover=True, kb_op=...)` tries generic fixes when a command fails: wait_retry, reconnect, fresh_session, connect_purview, reconnect_purview. Individual steps pass their own handlers to `workflows.recover()`, for example `_run_on_mailbox` for use_guid, remove_disabled_archive and org_autoexpand. `known_errors.effective_mode()` applies the Settings choice. `ctx.ask()` blocks the worker thread until the UI answers.

## Catalog tools

`ui/pages/category.py` builds `ITEMS` and `LOCATION` (sub-tab key → section) from `tools_catalog.TOOLS` plus the four custom pages. `App.show("tool:perms")` or `App.show("mailboxes")` opens the right section and sub-tab. `workflows.run_tool` runs `batch` (one command, JSON objects), `each` (once per target; rows get Mailbox + Result) or `custom` (a Python job). `workflows.run_row_action` runs a report's row action on the selected rows. Each catalog script starts with `# tool:<id> {values}` so demo mode can answer it. Demo changes need no per-tool code: `demo_tenant.apply()` reads the cmdlets themselves after each successful command, so a new change tool is covered if it uses a cmdlet apply() knows (add a branch there if not), and its check should read the same state.

## Admin centers and detail windows (1.6.0)

- CATEGORIES has `m365`, `entra` (Entra ID Admin Center) and `teams`. A tool's `"pin"` sorts it first in its section; `"open": "user"|"group"` makes double-click (or the Open… button) call `ui.directory.open_detail`.
- The M365 Admin Center list is `M365_MENU` in `ui/pages/category.py`: headings and entries. `embed:tool:<id>` builds a real ToolPage copy under the key `m365:tool:<id>`; anything else becomes `link:m365:<target>` (shown with ↗, no page of its own) and `select()` follows it with `App.show(target)`, so Back returns. `real_key()` maps both kinds to the real tool for stars, last-run times and Favorites.
- UserDetail buttons call `go(tool_id, run)`: close the window, `App.show("tool:"+id)` and `page.preset({field: upn}, autorun=run)`. Checks run straight away; changes still confirm.
- GroupDetail changes go through `core.directory.group_change`; it reopens itself after a change. Dynamic and on-premises-synced groups are read-only.
- New Graph scopes (one consent on first use): Team.ReadBasic.All, TeamMember.ReadWrite.All, Channel.ReadBasic.All, TeamSettings.ReadWrite.All, Team.Create, Domain.Read.All.
- `FavStar` (ui/widgets.py) is the Favorite button for custom pages (mailboxes, health, archive, purge); pages implement `on_favorites()` to repaint it.
- `App.connecting` (set of services) + `connecting_text()`; pages with `on_connection` repaint, so Home and Accounts & Connect show ⏳ Connecting….

## Reports and export (1.4.0)

`core/catalog_reports.py` builds the Reports section from `tools_catalog.BY_ID` (called at the end of tools_catalog). `_reuse()` wraps an existing Check's builder with fixed values; `_new()` adds a report with its own script. Every report has `group` (list heading) and `formats`. `core/export.py` writes xlsx/csv/pdf/docx from (columns, rows); `ToolPage.export_menu()` shows the tool's formats (default `export.DEFAULT_FORMATS`). Add a report = one `_new(...)`/`_reuse(...)` line plus, for new scripts, a demo answer in `DemoSession._report`.

## Threading

The UI thread never touches PowerShell. `Engine.submit(name, fn, ..., lane=)` queues a `Job` in its **lane** (exo, ipps, graph, spo; `App.run_job` passes the tool's session as the lane). Each lane has its own worker thread: jobs in one lane run in order, lanes run in parallel. A job that touches another session is still safe: `PSSession.run` holds a per-session lock, so commands on one session never overlap. Jobs report to the UI only through `ctx.ui(fn, ...)`, `ctx.progress()` and `Engine.log()`, which all go through `Engine.events` (progress and job events carry the job id). `App._pump()` drains that queue every 80 ms on the Tk thread.

**Progress from PowerShell:** the host script defines `Send-XdProgress done total text`; it prints a `@@EXODECK_PROG@@` line that `PSSession._read_stdout` hands to the running command's `progress` callback (`JobContext.run` passes `ctx.progress`). Long loops call it once per item; `Get-XdGraphAll` calls it per extra page. **Cancel** is per job (`Job.cancel`; `Engine.cancel(job_id)` or all). `PSSession.run` writes a cancel flag file (`cancel-<session>.flag` in the data folder) that `Send-XdProgress` checks, so a long script stops at its next item; after 20 s without a result it gives up waiting. A script without progress calls keeps running inside PowerShell (Console › Restart sessions kills it).

**UI:** `ToolPage` shows its own progress box (bar, "n of N: name", elapsed, Cancel) via `run_job(..., on_progress=)`; the status bar shows the first running job, the count of others and waiting ones. `App.notify()` shows a bottom-right note with Open when a job that took 20 s or more finishes while you're on another page.

## Data

`%LOCALAPPDATA%\Exchange Admin Workbench\`:

- `config.json`: settings, profiles and window geometry. Passwords are stored only as DPAPI hex blobs, which only the same Windows user on the same PC can decrypt; PowerShell's `ConvertTo-SecureString` reads them directly.
- `cases-<profile id>.json`: one file per tenant.
- `logs\session-YYYY-MM-DD.log`: every command and its full output. The UI console trims outputs over 60 lines.
- `logs\crash.log`: unhandled exceptions at startup.
- `saved_reports\<account id>\`: the latest and previous run of each whole-tenant report (`<key>.current.wbr`, `<key>.previous.wbr`; plain header line + DPAPI-encrypted, compressed rows). Kept across updates; delete the folder to forget them.
- **Back up and restore (1.8.0):** `core/settings_io.py` (build/write/read/open_payload/conflicts/apply) and `ui/backup.py` (Export and Import dialogs; Settings › Back up and restore, Live only). File: JSON `.wbsettings` with a plain `manifest` and a payload that is AES-256-GCM encrypted (key from PBKDF2-HMAC-SHA256, 600,000 rounds, random salt; `cryptography` package, added to requirements.txt) whenever the user sets a password; a password is required when saved passwords (DPAPI blobs, decrypted with `secure.unprotect` and re-protected on import) or saved reports (DPAPI-sealed .wbr, stored decrypted and re-sealed on import) are included. `NOT_SETTINGS` keeps window positions, caches and last-location out of the Settings part. Merge matches accounts by id, else admin UPN (+ tenant id when both have one); account ids from the file are mapped onto matching accounts for favorites, reports and cases. After import, `App.restart_app()` (shared with Reset everything).
- **Sign-in window (1.7.0, widened in 1.7.1):** `core/winfocus.py` (ctypes: EnumWindows, Toolhelp32 process tree, SetWindowPos topmost toggle) raises Microsoft's sign-in window over the Workbench while `App.connecting` is non-empty. It raises each new window once if it comes from the connecting PowerShell (or its children), from a Windows account-broker process (`BROKER_EXES` or its children, whatever the title), or has a Microsoft sign-in title (`STRONG_TITLES`), and logs titled windows it skips. Microsoft.Graph.Authentication 2.34+ always signs in through WAM (`Set-MgGraphOption -DisableLoginByWAM` no longer has any effect), so the Entra window is always the broker's.
- **Script checks (1.7.0):** `python tools\check_scripts.py` (also run by build_exe.bat; a problem stops the build). Demo mode never runs real PowerShell, so these bug classes only show on a real tenant: a script assigning the PS host's variables (`$__req`, `$__line`, `$__errors`, `$__text`, `$__data`, `$__ok`, `$__sb`, `$__objs`, `$__utf8`, `$global:__Xd*`; the host dot-sources every script), PowerShell 7-only syntax (most admins run Windows PowerShell 5.1), Graph change output not discarded, and running totals not reset (scripts share one session).
- **Updates (1.7.0):** `core/updates.py` reads `api.github.com/repos/bkrampersad-cmd/ExchangeAdminWorkbench/releases` (no auth, 60/hour/IP). The release keeps one tag, so the version is parsed from the installer asset name (`Exchange Admin Workbench Setup vX.Y.Z.exe`; keep that naming), else from the release title or tag. Settings › Updates downloads the asset to %TEMP% (`.part` then rename), `os.startfile`s it and closes the app. `installer.iss` has `DirExistsWarning=no` so upgrades don't ask about the existing folder.
- **Reset everything (Live, 1.6.0):** Settings › Reset everything → `App.reset_live()` (aware tick + typed RESET) → `paths.request_live_reset()` writes `live_reset.flag`, normal close/restart. At the next start `paths.apply_live_reset()` (`main()`, Live only) deletes everything in the root folder except `Demo\`, `mode.json` and the flags, and rewrites config.json with only `DEMO_RESET_KEEP`.
- **Uninstall (1.6.0):** `installer.iss` `CurUninstallStepChanged(usPostUninstall)` asks (MsgBox Yes/No, No default; same pattern as Family Vault's installer) whether to also remove all settings. Yes → DelTrees `{localappdata}\Exchange Admin Workbench` and the old `{localappdata}\ExoDeck` (else `_migrate_old_data` would copy it back on the next install). Silent uninstalls keep data. Upgrades don't run the uninstaller.
- `Demo\`: demo mode's separate config, cases, logs and `demo_tenant.json` (the demo tenant, with every change made in the demo). Reset demo empties this folder at the next start (`demo_reset.flag` in the root folder) and keeps only the look settings.
- `exodeck_host.ps1`: rewritten every time a session starts.

## Build

1. `build_exe.bat`: creates or uses `venv`, installs `requirements.txt`, runs `generate_manual.py`, then runs PyInstaller (`--onedir --windowed`, `--add-data assets`, `--collect-data customtkinter`).
2. `build_installer.bat`: reads `APP_VERSION` from version.py, refuses a stale build, and compiles `installer.iss` into `installer_output\Exchange Admin Workbench Setup vX.Y.Z.exe`. It's a per-user install that needs no admin rights.
3. Artwork: edit the SVGs, then run `python tools/render_assets.py`. It needs cairosvg, which requires the Cairo library and is easiest on Linux/WSL. The rendered PNG/ICO files are committed, so normal builds don't need Cairo.

## Testing

- `python ExchangeAdminWorkbench.py --demo` (or `run_demo.bat`) runs every page against `DemoSession`, using its own data folder (`%LOCALAPPDATA%\Exchange Admin Workbench\Demo`) and a seeded "Contoso (demo)" account. Two Contoso users reproduce the original problem: Ben Carter at 131.6 GB and Maya Lopez at 113.7 GB. Maya's first Managed Folder Assistant call fails with 0x80040200, to exercise the GUID fallback.
- In the build sandbox, the full GUI flow (connect → report → filters → detail → scan → check → archive fix → exclude → policy Success → purge → monitor → ready → cases → console/settings/help → light mode → close) was driven under Xvfb, with zero unexpected errors.
- **Not verifiable in the sandbox:** real PowerShell, the real Microsoft sign-in window, DPAPI, the Windows mutex, PyInstaller and Inno Setup. Test these on Windows (the checklist is in HANDOFF.md, which is kept with the project and not published in the repository).

## Release checklist

- Bump `APP_VERSION` / `VERSION_NAME` / `RELEASE_DATE` and add a `CHANGELOG` entry (newest first) in version.py.
- Update the HANDOFF.md version history to match (private project file, not in the repository).
- `python tools/render_assets.py` (the About banner shows the version).
- `build_exe.bat`, then `build_installer.bat`.
- Check for British spellings before shipping (`colour`, `centre`, `grey`, `favourite`, `-ise`).

## Dashboard and the report cache (1.2.0)

`ui/pages/dashboard.py` defines `GROUPS` of tiles: `(key, label, value function, action)`. A value function gets the
snapshot from `core/dashboard.collect` (keys `mailboxes`, `inactive`, `quarantine`, `tenant`, or `<key>_error`), the report
cache, and the app, and returns `(value text, level, note)` with level `bad | warn | ok | none`. An action is `page:<key>`
or `("tool", id, values, everyone, autorun)`, which opens the tool and calls `ToolPage.preset()` (fills the form, ticks
All, runs it if it's read-only and you're signed in).

Every read-only tool run stores `{rows, flagged, all, values, when}` in `cfg["report_cache"][profile id][tool id]`
(`ToolPage._remember_result`; flagged = rows the tool's `highlight` marks). Slow per-mailbox numbers (suspicious rules,
unused mailboxes) come from there instead of running on every Refresh. The last snapshot is kept in
`cfg["dashboard_cache"][profile id]`; the page refreshes itself on open when it's more than an hour old.

## Sessions, history and secrets (1.3.0)

`Engine` has four sessions: `exo`, `ipps`, `graph` (Microsoft.Graph.Authentication, Invoke-MgGraphRequest) and `spo`
(SharePoint Online Management Shell; always `powershell.exe` 5.1). `ctx.session(key)` / `engine.session(key)` return
one; a catalog tool names its session with `"session": "graph"` (default `exo`), and `run_tool`, `run_row_action`,
`ToolPage.run` (`run_job(need=...)`) and `preset(autorun)` all use it. Each service is a separate process because the
Graph and Exchange modules ship different MSAL versions.

Every command run is recorded by `PSSession.recorder` → `Engine.history` (time, session, display, script, ok). Console ›
Export session commands writes it as a .ps1 (`ui/pages/console.export_script`). Pass `secret=True` to `ctx.run` for any
script containing a password: the history keeps only the display, and displays must mask the password. Generated
passwords are created in Python (`catalog_entra.random_password`) and only appear in result rows.

`ctx.choose(title, text, options)` asks the user to pick one option from the worker thread (W.choose). Used for
license selection (Assign licenses, Add a user, Convert to user mailbox).

Navigation: `App.show()` records the previous location (`App.location()`: page key or sub-tab key) in `_history`;
the Back bar above the page host shows the last one. Section sub-tab buttons call `app.show(key)` so they're recorded.

`App._confirm_exit()` asks before closing when a job is running or cases are purging / waiting for the policy.
Light mode is the default until `cfg["appearance_chosen"]` is set by Settings.

## Known errors: matching and pasted errors

`known_errors.match(text, op)` prefers entries for the current step (op), then general entries, then others; within
each group the entry with the longest matched text wins, so specific Graph/SharePoint messages beat generic ones such as
"access denied". The Home box (`assistant.ask`) runs the same match on pasted text, so every new entry is automatically
recognized there and listed in Help › Known errors. When adding an entry, paste the real error into the Home box to check.

End-user entries (`known_errors_users.py`) have `"audience": "user"` and `"tools": [(label, page key)]`. `assistant.ask`
shows those as buttons; with no tools it offers Check the web (`assistant.web_query` strips emails, GUIDs, URLs, server and
tenant names). Matching adds 40 points when the matched text contains an error code (bounce code, AADSTS, 0x..., CAA...),
so codes beat generic words like "access denied".

## License and contributions (1.7.1)

The source is public on GitHub for viewing only (source-available, not open source): LICENSE.md Section 1 allows viewing, reading and keeping a copy, plus GitHub forks for viewing; Section 2 forbids modifying, building or running a modified version, copying code into other projects, decompiling the packaged exe and competing products. CONTRIBUTING.md: Issues welcome, pull requests not accepted (turn PRs off in the repository settings), and Issue content may be used freely. The same wording lives in three places: LICENSE.md, `core/security.py` (LICENSE_TEXT and NOTICE_TO_AI_TOOLS, shown in Help › About › License information) and the README License section. Change all three together.
