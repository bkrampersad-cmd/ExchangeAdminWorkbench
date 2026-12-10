# Exchange Admin Workbench – Decisions

Non-obvious calls, newest first, with the reasoning and alternatives considered.

## 2026-12-10 – v1.7.0

**Version moved to 1.7.0, not 1.6.1.** Kevin rebuilt "1.6.1" many times while testing fixes and asked to go up a level so the published installer can't be confused with a test build. It also has new features (Check for updates, sign-in window in front), which per the versioning rule means a minor bump anyway.

**Check for updates reads the version from the installer file name.** Kevin's GitHub release reuses one tag (ExchangeAdminWorkbench) and replaces the asset, so the tag never changes. The API's release list is read without sign-in, and the highest `vX.Y.Z` in an .exe asset name wins (falling back to the release title or tag). Button only, no automatic check at start-up: Kevin asked for a button, and a start-up call to GitHub would add a network dependency to every launch.

**The PS host protects its own state instead of running scripts in a child scope.** Scripts are dot-sourced so helper functions and module state stay loaded. Switching to a child scope would have fixed variable clobbering for good but risked breaking the Exchange/Graph helper preludes and connect state, which can't be tested outside a real tenant. So the host copies the request id/options to `$global:__Xd*` before running a script, Python rejects a reply without a valid id, and `tools/check_scripts.py` (run by the build) catches scripts that assign host variables.

**Sign-in window: raise it from the Workbench, not from PowerShell.** Windows' foreground rules stop a background process (the hidden PowerShell or the account broker) from coming to the front. The Workbench is the foreground app, so it may raise another window. It raises each new sign-in window once and never again, so it can't fight the user. Silent sign-ins show no window, so nothing happens.

## 2026-12-09 – v1.6.0

**Reset everything wipes at the next start, like Reset demo.** Deleting files while the app runs races with the saves made on the way out (config, tasks, geometry). A flag file plus deletion in `main()` before anything loads can't be undone by a late save. It keeps the look and window keys (the skill's rule: a reset shouldn't make the window jump), the Demo folder (separate mode, has its own reset) and mode.json (so it doesn't ask Live or Demo again). Typed RESET plus the "I understand" tick matches the app's rule for things that can't be undone. The old settings-only reset stays as "Reset these settings".

**Uninstall keeps data by default and asks.** A Yes/No message box (No = keep) after the files are removed, the same pattern as Family Vault's installer, which is known to work; a custom two-option form would read nicer but is untested Pascal. Upgrades never run the uninstaller, so "install on top only updates" already held; the question only appears on a real uninstall. Keep is the default and silent uninstalls keep, so scripted reinstalls never lose accounts. Remove all also deletes the 1.0.x ExoDeck folder, because `_migrate_old_data` would otherwise copy it back on the next install.

**Link, don't move, for the M365 Admin Center.** Kevin asked to mirror the Microsoft admin center and maybe move tools into it. Moving would break Favorites, saved inputs, assistant targets and muscle memory in the existing sections. Instead the M365 list holds headings and entries; most are links (↗) that open the real tool in its section, and Back (already in the app) returns. Kevin agreed ("that's why we created a back button"). Active users and Active teams & groups are embedded copies so the section works on its own; stars, last-run times and Favorites map to the real tool via `real_key()`.

**Teams via Graph only, common tasks only.** A full Teams admin center (policies, phone numbers, meeting settings) needs the MicrosoftTeams PowerShell module, another sign-in and another lane. Kevin said the common items are "fine enough", so the Teams section uses the existing Graph session with a few extra scopes (one consent prompt).

**Detail windows jump to tools instead of duplicating them.** The user window's buttons open the existing tool with the person filled in (checks run straight away, changes still confirm), so there is one implementation of each change with its undo text and confirmation. Group membership is the exception: adding and removing in place is the point of the window, and it still confirms.

**Group changes pick the right API.** Distribution lists and mail-enabled security groups can't be changed through Graph, so `group_change` uses Exchange cmdlets for them and Graph `$ref` for Microsoft 365 and security groups. Dynamic and on-premises-synced groups are shown read-only rather than failing.

**Counts in one Graph $batch.** Member and owner counts for every group would be two calls per group; `Invoke-XdBatch` sends 20 requests per call.

## 2026-12-07 – v1.5.0

**Save whole-tenant runs, two per report.** Kevin wants a report he ran two days ago and didn't export to still be there, and to see what changed. Saving only runs on the whole tenant (Reports, Mailboxes, Checks on everyone or with no person field) keeps it to the reports people come back to; one-person lookups are quick to rerun and would pile up. Two copies (latest + previous) is the minimum that makes Compare possible and keeps storage bounded; a new run drops the oldest. Rejected: a full history with a picker (more UI, more data at rest, little extra value); saving every tool run.

**Encrypt saved results with DPAPI.** They hold tenant data (names, addresses, sizes, permissions) at rest. DPAPI for the current Windows user needs no key management, matches how saved passwords are already protected, and makes copied files unreadable; Kevin agreed exports are how data leaves the app. A small plain header (title, date, row count) stays readable so lists can show "last run" without decrypting every file.

**Compare matches rows by identity, not position.** Each report picks the fewest identifying columns (IDs first, then address, name…) that make every row unique in both runs, so a mailbox that grew shows as "Changed" with the exact difference instead of a remove + add. Sign-in and sync times are ignored by default because they change on every run and would bury real changes. Rejected: per-report hand-written keys for all 120+ reports (a `compare_key` override exists for any report where the guess is wrong).

**Versioning restarts with every build.** 1.4.0 was the first build installed on the live tenant, so its changelog is frozen; everything after it is 1.5.0, and fix-only builds will be 1.5.x.

## 2026-12-03 – v1.4.0

**The demo reads the real commands instead of faking each tool.** When Kevin found Block senders "worked" in demo but never showed in Checks, an audit showed most change tools did the same. Rather than add demo code to each of ~50 tools (and every row action), `demo_tenant.apply()` parses the PowerShell each change actually sends and changes one shared demo tenant, and the checks read from it. That covers tools, row actions and multi-step tools at once, keeps the demo honest about what the live command does, and a new tool usually works in demo for free. Rejected: per-tool demo handlers (most of them were already missing); a full PowerShell emulator (far too big).

**The demo tenant is saved between runs, with a Reset button.** Kevin wants to "mess it up and go back". Keeping changes makes the demo feel real (and fixed purges that never finished across restarts); Reset demo gives the clean start back. The reset happens at the next start-up, not on click, because closing the app saves config, cases and favorites on the way out and would bring some of it back. Look settings (appearance, splash, window, console, column widths) survive a reset because they're not demo data. Placed under the DEMO MODE badge (always visible in demo, absent in Live) and in Settings next to the mode switch.

**What can this person access? lists every kind of access with how it's given.** Kevin asked for Full Access, Send As, Send on Behalf, shared mailboxes, delegated access "and anything else relevant". Added the mailbox type (so shared mailboxes stand out without a separate list), access through mail-enabled security groups (the common way access is really granted, and invisible to a per-user check), groups they own, mailboxes forwarding to them, and calendar delegate / Inbox / mailbox-root folder permissions. Folder permissions are off by default because they need three calls per mailbox. A Via column says whether access is direct or through a group; removing a group-based row is skipped with the reason, because removing it would mean removing the whole group's access. Rejected: a separate "delegates" tool (the same person-centric question); scanning every folder (too slow for little gain).

**Reports reuse Checks where one exists.** 21 of 36 reports call an existing Check's builder with fixed settings, so there's one script per query, demo answers are shared, and a fix to a Check fixes its report. Reports are a separate section anyway (not just an Export button on Checks) because Kevin asked for one place to go for "just reports", and because reports want fixed, all-tenant settings and printable output while Checks are for investigating and acting on rows. Rejected: duplicating scripts per report; a report designer.

**Formats differ by report.** PDF and Word are offered for lists people read or hand over (directory, license summary, admins, mailbox sizes); very long or wide raw lists (inbox rules, every address, every group member) are Excel/CSV only, because a 3,000-row Word table is unusable and slow to build. Every other results table gets Excel + CSV.

**Export what the table shows.** The export takes the visible rows in the table's sort order and states the filter in the file, so "filter, sort, export" gives exactly what's on screen. Hidden id columns are left out.

**openpyxl and python-docx** rather than writing XLSX/DOCX XML by hand: both are small, pure Python and PyInstaller-friendly (docx needs `--collect-data docx` for its template). PDF stays on reportlab, already used for the manual.

**One job lane per session, not one global queue or free-for-all threads.** A long Exchange report used to block every other task. Lanes let Entra/SharePoint/Purview work run beside it while keeping each session's commands in order (sessions hold state such as the connection and prelude functions, and some jobs are multi-step). Rejected: a thread per job (two jobs interleaving commands on one session) and a second Exchange session (doubles sign-ins and throttling).

**Cooperative cancel through a flag file.** Killing the PowerShell process stops a command instantly but drops the sign-in (another MFA prompt). Long scripts instead check a flag file at each item via `Send-XdProgress`, which also streams the "n of N" progress, so cancel stops within one mailbox and the session stays signed in.

**Closing ends local tasks; we don't keep them running in the background.** The Workbench's PowerShell sessions are its child processes holding the sign-in, so they can't outlive the app without a separate background service (and a service holding admin tokens is a security risk Kevin would have to manage). Instead the exit warning says exactly what stops, Tasks records where it stopped, and the next start says so. Work Microsoft runs server-side (compliance search/purge, retention, Purge Wizard) is tracked and re-checked instead.

**Sign out on exit.** `Disconnect-ExchangeOnline` removes the temporary module folder each Connect-ExchangeOnline leaves in %TEMP% and ends the server-side session cleanly; skipping it leaves both behind. It's done in parallel with a 10 s cap so closing stays quick; a busy session is ended without it.

**Demo mode switch restarts the app.** Demo and Live use different data folders, engines (DemoSession vs PowerShell) and accounts, chosen before anything loads. Rebuilding all of that in place risks mixing demo and real state; a restart through the normal close (proper sign-out) is clean and takes a few seconds. The mode lives in `mode.json` outside both data folders.

**Pre-build pages instead of making each page lighter.** Most of a section's first-open time is customtkinter layout (scrollable frames, many buttons). Building pages in idle time after startup makes every first open instant without rewriting the widgets; it pauses while the user is clicking or typing so it never fights them.

**Favorites are per account, with an opt-in shared list.** Different tenants usually mean different jobs (a client's help desk vs. your own tenant), so the list follows the account like Cases do; a switch in Settings covers admins who want one list everywhere. New accounts get six suggested tools so the page is never empty. Saved-input favorites store plain field values (never passwords) rather than recorded scripts, so they keep working when a tool's script changes.

**Service health in the app, not just a link.** Graph's serviceAnnouncement API is the same data as the admin center and only needs the Entra sign-in Kevin already uses, so the status-bar dot can answer "is it us or Microsoft?" without leaving the app. The browser buttons stay for the admin center and the public status page (which works signed out, for big outages), and their addresses are settings because Microsoft moves these pages. It lives in the bottom group (tenant-level, like Accounts & Connect) rather than among the Exchange sections. Rejected: scraping the public status page (fragile, not tenant-specific) and checking more often than 15 minutes (Microsoft posts updates about every 30–60 minutes).

**Splash screen that builds everything first, rather than a faster window that is still loading.** With background warm-up, the window appeared in a few seconds but sections opened in the first moments still paused. Kevin preferred a few more seconds up front behind a splash with real progress (it also covers the import time, when nothing was on screen). It's plain tkinter so it shows before customtkinter loads, and it's a setting: off gives the old behavior. Rejected: PyInstaller's `--splash` (only covers unpacking, which onedir barely has, and can't show our progress); a fixed-length splash (artificial waiting).

**On a Windows restart, sign out fast instead of asking Windows to wait.** Apps get a few seconds once Windows starts closing them, and an update reboot doesn't wait for anyone. So the sessions sign out in parallel with a 4-second budget, and whatever doesn't finish is ended. That's safe because Exchange Online's REST-based sessions, Graph and SharePoint keep nothing open on Microsoft's side; Disconnect mainly clears the local token cache and temp module. Rejected: blocking shutdown until everything closes (Windows overrides it, and a blocked overnight reboot is worse).

**Tamper check and AI notice, like Kevin's other desktop apps.** Ported from Desktop Icon Manager rather than reinvented: it can't stop a determined reverse engineer (no Python app can), but it warns clearly and the license notice travels inside the exe so AI tools asked to analyze it are told not to. Source runs skip it so development isn't affected.

**Aliases: Show is the default action.** A change tool that opens on a read-only action can't change anything by accident; `risk_for` makes the badge and button say Read-only/Show until Add or Remove is picked.

## 2026-12-03 – v1.3.0

**Entra ID through Invoke-MgGraphRequest, not the Graph SDK cmdlets.** Only Microsoft.Graph.Authentication is needed (one small module instead of ~40), there's no module-version drift between Users/Groups/Identity modules, and the console shows the real REST call. Rejected: AzureAD/MSOnline (retired) and the full Microsoft.Graph SDK.

**One PowerShell process per service.** ExchangeOnlineManagement and Microsoft.Graph ship different MSAL versions; loading both in one process is a known "Could not load file or assembly" failure. SharePoint's module only loads in Windows PowerShell 5.1, so that session always uses powershell.exe. Rejected: PnP.PowerShell (needs each tenant to register its own app since 2024, which breaks the share-with-other-companies goal).

**Convert to shared removes all licenses, but only when it's safe.** Under 50 GB, no archive, no litigation hold; otherwise the license is kept and the row says why (Kevin's request). Converting to a user mailbox picks a license with an Exchange service plan and free seats; with none free it refuses rather than leaving an unlicensed user mailbox (which is disconnected after 30 days).

**Passwords never leave the results table.** Generated in Python with `secrets`, sent to PowerShell with `secret=True` (the command history keeps only the masked display), and the PowerShell output never includes them. The Temporary Access Pass runs quiet and logs a masked line. Rejected: showing the password in the console (it's also written to the daily log file).

**Release + allow uses Release-QuarantineMessage -AllowSender.** It's the same as the portal's "release and allow"; Microsoft refuses it for malware and high-confidence phishing (known error entry explains the Submissions route). Block sender uses the Tenant allow/block list so it applies to everyone.

**Unblocking a restricted sender is "hard to undo".** Microsoft re-blocks an account that keeps sending spam and limits how often an account can be unblocked, so the confirmation says to secure the account first.

**Removing old mobile devices is "Can be undone".** Remove-MobileDevice only deletes the partnership; a phone still in use re-creates it at its next sync. Wipes stay separate and typed.

**Back button is browser-style history of locations** (page or sub-tab), recorded in App.show(), with section list clicks routed through it. Rejected: a Back only for Dashboard tiles (Kevin hits the same problem from Home and tool links).

**Exit warning only when something is actually in flight** (a job, purging users, users waiting for the policy) and it says plainly that Microsoft continues without the app.

**Light mode by default until the user chooses.** Existing configs saved "Dark" automatically, so a flag (`appearance_chosen`) tells a real choice from the old default.

**Require MFA re-register deletes methods rather than calling a beta endpoint.** Microsoft documents it as removing phone numbers, Authenticator apps and software OATH tokens, and Graph's supported way is to DELETE each method. Community posts mention an undocumented beta action the portal calls; rejected because it can change without notice.

**Known-error matching picks the most specific entry.** With Entra and SharePoint added, generic patterns ("access denied", "insufficient privileges") would otherwise shadow the precise ones. The longest matched text wins within a group.

**End-user errors live in their own file and point at tools.** Each has the Workbench pages that fix it ("tools"), shown as buttons on the Home answer; only entries with no tool offer Check the web, and admin-side known errors never do (they have a fix). Error codes add a fixed bonus to the match score because "550 5.7.509" identifies the problem better than any phrase in it.

**Check the web strips identifying details.** Pasted errors often contain the user's address, tenant name, server names and correlation IDs; they're removed before the search goes to Bing/Google/DuckDuckGo.

**Sections 5 and 6 are by service, not risk.** Entra ID and SharePoint tools mix risks, so each tool keeps its own badge and confirmation; the four Exchange sections stay risk-based.

## 2026-12-03 – v1.2.0

**Dashboard tiles open the report, they don't just count.** Kevin's AdminDroid feedback was that it shows but can't change. Every tile opens the matching report already filled in and running, so the next click is the fix (row actions).

**Refresh runs only quick queries.** One Get-Mailbox pass gives counts by type, forwarding, holds and archive; inactive mailboxes, a 7-day quarantine count and the tenant settings are one call each. Suspicious rules and unused mailboxes check every mailbox one by one (minutes for ~470 mailboxes), so the tiles show the last full run of those reports instead (report cache), with its age. Rejected: running them on every Refresh (too slow), or showing nothing (Kevin's main use of AdminDroid is the rules view).

**Each dashboard section fails on its own.** A missing role (for example quarantine) shows the error on that tile; the rest still fill in.

**Snapshots per account, auto-refresh only when over an hour old.** Switching companies shows that company's numbers instantly, and opening the page doesn't re-query Exchange every time.

**"Forwarding outside" opens the forwarding report without inbox rules.** The tile counts mailbox-level forwarding; rule-based forwarding is covered by the Suspicious inbox rules tile, and skipping rules keeps the report fast.

**Unused = newer of LastUserActionTime and LastLogonTime.** Either alone misses cases (LastLogonTime includes background access; LastUserActionTime can be empty). It's labeled a list to review, not proof. Convert to shared is "hard to undo" because removing the license afterward breaks mailboxes over 50 GB or with an archive or hold.

**Purge Wizard: the policy status is shown on the Next step card itself.** Kevin couldn't see where "Wait for Success" would appear; the status lived only in a box further down. The card now has a Policy badge and last-checked time, the wait step's button is Check policy status, rows reflect the status ("Excluded – policy ready"), and a top-right Refresh does policy + sizes. The step buttons moved to their own row in step order, because squeezing them beside the add box hid one on narrower windows.

## 2026-12-03 – v1.1.0

**Renamed to Exchange Admin Workbench.** Kevin found "ExoDeck" not professional enough and wanted a name like his Email Workbench. He proposed "Exchange Admin Workbench" himself, over Mailbox Workbench, Exchange Workbench, Exchange Admin Console and Tenant Workbench. "Exchange" is used descriptively, as many third-party admin tools do. Data migrates from the old folder. The installer keeps the AppId but doesn't reuse the old install folder.

**Sections grouped by risk, not by Exchange area.** Kevin asked for main sections by what's being done (checks, safer fixes, advanced fixes, dangerous tenant-wide changes), each holding up to about 25 sub-tabs. Grouping by risk also tells the user how careful to be before they open a tool. Each section's sub-tab list scrolls and has a filter box so 25+ tools stay usable. Rejected: one long sidebar (doesn't scale) and tabs across the top (they'd overflow at 25).

**Every tool states whether it can be undone, and confirmations are graded.** This is Kevin's rule. Read-only tools run directly. Can-be-undone tools show the commands and the undo, then Proceed. Hard-to-undo tools need an "I understand" tick. Can't-be-undone and tenant-wide tools need an "I am aware" tick plus a typed word. Preview modes make some tools read-only until Apply/Restore is chosen (`risk_for`).

**Tools are data (a catalog), not hand-built pages.** Getting to about 25 tools per section means a tool must be cheap to add. Each catalog entry gives fields, a PowerShell builder, risk, undo text and optional row actions. One generic page provides the form, confirmation, background run, results table, filter and export. Only workflows with real state (Recoverable Items, Archive Fix, Purge Wizard, Mailboxes) stay as custom pages inside the sections.

**Reports can act on their rows.** Kevin pays for AdminDroid but can only read there. In particular, he can see the `.`/`..` attacker inbox rules but can't delete them. Row actions reuse the same risk and confirmation model, so Delete on rules is can't-be-undone (type DELETE), with Disable offered as the safer option.

**Suspicious-rule heuristics.** Flags: names of only dots or symbols, external forward or redirect, delete, moving mail to rarely viewed folders, mark-as-read plus hide, and payment/security keyword filters. These are the patterns in Microsoft's and security vendors' business email compromise guidance. Deliberately broad, because admins review the flags. Hidden rules are included via `-IncludeHidden` when the module supports it.

**Known-errors database with auto vs ask.** Kevin asked for known errors to trigger the alternate fix automatically or by asking, whichever is better. The rule used: if the fix only retries differently (GUID, wait, fresh session, browser sign-in), do it automatically. If it changes a setting, signs in, or can't be undone (org-wide auto-expanding archive, removing a disabled archive, Retry deployment, connecting Purview), ask. Settings can switch to always-ask or suggest-only. Sources are recorded per entry.

**The "What are you looking to do?" box is a local matcher, not an AI service.** It's offline, free and instant, sends no tenant data anywhere, and works for companies Kevin shares the app with. Keyword and phrase scoring with synonyms and required concepts covers the app's own features. Pasted errors match the known-errors database. Tasks without a tool get the Console command plus a web search. The trade-off is that it only understands what's in its intent list, which grows with the app.

**Purge Wizard leads with a Next step card.** Kevin didn't know where to go next: the step buttons were below the table and off-screen, and the step pills looked clickable but weren't. The card always shows the single most useful action, with its button. The pills are now clickable and show done/current/upcoming.

## 2026-12-03 – v1.0.0

**Name: ExoDeck (renamed in 1.1.0, see above).** "Exo" for Exchange Online plus "Deck", matching Kevin's Haunt Deck and HoliDeck. It's deliberately not tied to Recoverable Items, because more Exchange features are planned. Alternatives considered: Mailbox Medic (too narrow) and Exchange Command Center (generic).

**Desktop app with customtkinter, not Flask or a PWA.** The work has to run local PowerShell with the ExchangeOnlineManagement module. A PWA can't do that, and Microsoft Graph doesn't cover folder statistics, holds or the Managed Folder Assistant. customtkinter matches Kevin's other desktop apps (WMS Admin Utility, Desktop Icon Manager), so the geometry memory and packaging patterns carry over.

**One long-lived hidden PowerShell process per session, not one process per command.** Sign-in (MFA) happens once per session, and Exchange connections can't be passed between processes. Starting PowerShell and importing the module per command would also add 5–10 seconds each time. Cost: a stuck command needs Console › Restart sessions.

**Line protocol with base64 JSON.** Base64 avoids every quoting, newline and encoding problem between Python and PowerShell 5.1/7, and the id lets results be matched safely, even after a cancel.

**Separate Purview session with -EnableSearchOnlySession.** This was learned in the Benjamin/Mike cleanup: retention policy changes from a normal IPPS session fail with PolicyDeploymentException. Connecting Purview is optional, because only the Purge Wizard and policy detection need it.

**Hidden console (CREATE_NEW_CONSOLE + SW_HIDE) and browser sign-in by default.** WAM needs a parent window handle, and a hidden console might hide or break the WAM dialog. `-DisableWAM` (EXO 3.7.2+) uses the browser and works from a background process. The setting is per account, and the "Show the PowerShell windows" setting exists for troubleshooting.

**Saved credentials: profiles store the account; passwords only for non-MFA accounts, with DPAPI.** Kevin asked to "enter my credentials and save them" so the app can be shared with other companies. Microsoft blocks password-only (ROPC) sign-in for MFA accounts, so saving an MFA admin's password would not work. Three types instead:
- Interactive: saves the UPN and prompts for MFA.
- Certificate: fully unattended; the right choice for scheduled checks later.
- Password: non-MFA only. DPAPI ties it to the Windows user, and the blob format equals ConvertFrom-SecureString output, so PowerShell decrypts it and the plain password never appears in a script or log.

Rejected: storing passwords in plain text or base64, and Windows Credential Manager via pywin32 (an extra dependency for no real gain over DPAPI).

**Tenant is discovered, not entered.** After sign-in, Get-ConnectionInformation and Get-OrganizationConfig give the tenant ID and name, which are saved on the profile. Per-tenant data (the retention policy, cases-<id>.json) is keyed by profile, so companies never mix.

**Nothing tenant-specific is hard-coded.** Kevin's UPN and the Business Retention GUID were left out of the defaults because the app is meant to be shared. The policy is picked with "Detect policies" or entered by GUID. If a tenant has exactly one policy, it's chosen automatically.

**Batch policy exclusions.** All selected users are added in one Set-RetentionCompliancePolicy call, because each change restarts the policy deployment (hours, up to 24).

**Confirmation gates.** Excluding from the policy needs the word PURGE typed, because that is the point where held data becomes deletable. Start purge has its own confirmation. Re-adding a user who isn't Ready needs EARLY typed, because doing it early stops the purge. Original settings are recorded before any change, and Re-add restores only the values that differ.

**Exclusion detection uses both sources.** The policy's ExchangeLocationException list (names, matched against SMTP, alias, display name and GUID) and the mailbox's own `-mbx<guid>` InPlaceHolds entry. The second proves the exclusion actually reached the mailbox, so Exchange Admin Workbench warns at Start purge if it's missing.

**Per-user cases.** Kevin asked to recap each person separately because mixing two users' commands was confusing. Each user gets their own stage, events, originals, notes and size snapshots, and each case can be exported as its own text file.

**Org scan uses a light check, then Full check on demand.** The light check skips the archive statistics and the folder list, which roughly halves the per-mailbox calls. Mailboxes go 5 per command (configurable) to cut round-trip overhead while keeping the progress bar smooth.

**Mailbox report: one Get-Mailbox call, then Get-MailboxStatistics in batches of 20.** All filters run client-side, so changing a filter is instant and never re-queries Exchange. Archive sizes are opt-in because they double the calls.

**Classic cmdlets (Get-Mailbox, Get-MailboxStatistics) rather than the Get-EXO\* REST cmdlets.** The console shows commands Kevin already knows and can paste into his own PowerShell. Switching the bulk report to Get-EXOMailboxStatistics is an easy speed-up later for large tenants.

**Console trims long outputs in the UI but logs everything.** Bulk reports would flood the panel. The panel shows 60 lines plus a note, and the daily log file has the full output.

**No tray icon.** Unlike Desktop Icon Manager and WMS Admin Utility, closing the window exits, because a background Exchange session sitting in the tray holding admin tokens isn't desirable. As a result, the installer needs no `--quit-for-update`. `taskkill /F /T` (whole tree, including the hidden PowerShell processes) is the backstop.

**No security.py tamper-detection module.** That module protects stored secrets in Family Vault. Exchange Admin Workbench stores no secrets it can decrypt itself (DPAPI does that), and a debugger check would get in the way of running from source. This can be revisited if the app is distributed widely.

**Help content lives in one Python file** and feeds both the Help page and the PDF manual, which removes the drift risk the style guide warns about. SVG artwork is the source; PNGs are rendered by tools/render_assets.py, and the About banner's version text comes from version.py.

**Demo mode (--demo).** It exercises every page without a tenant. It was used for automated GUI testing in the sandbox and is useful for demos to other companies.
