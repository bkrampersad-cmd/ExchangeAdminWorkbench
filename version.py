"""Single source of truth for Exchange Admin Workbench's name, version and release history.

build_installer.bat reads APP_VERSION from this file, the About page and the
PDF manual read CHANGELOG from it. Bump APP_VERSION and add a CHANGELOG entry
(newest first) on every release.
"""

APP_NAME = "Exchange Admin Workbench"
APP_TAGLINE = "Exchange Online and Microsoft 365 administration for one or many companies"
APP_VERSION = "1.8.0"
VERSION_NAME = "Carry-On"
RELEASE_DATE = "2026-12-21"
COPYRIGHT = "© 2026 Beeran Rampersad. All rights reserved."

CHANGELOG = [
    {
        "version": "1.8.0",
        "name": "Carry-On",
        "date": "2026-12-21",
        "items": [
            "Settings \u203a Back up and restore: Export settings saves your accounts, Favorites and settings to one "
            ".wbsettings file, and Import settings brings them in on another PC, for another Windows user, or after a "
            "reinstall. Merge (the default) adds what's missing and asks before replacing an account that's already "
            "there; Replace swaps in the file's versions.",
            "Saved passwords can go along too, in a file protected with a password you choose (AES-256 encryption). "
            "On import they're locked to the new Windows user, just like passwords saved there.",
            "Saved reports and Purge Wizard cases are an extra option, off by default because they can be very large.",
        ],
    },
    {
        "version": "1.7.1",
        "name": "Steady",
        "date": "2026-12-18",
        "items": [
            "Fix: the Entra ID sign-in window still opened behind the Workbench. Microsoft.Graph 2.34 and later always "
            "sign in through the Windows account window (it can't use the browser anymore), and that window comes from "
            "Windows itself, so the Workbench now looks for it there too and brings it to the front.",
            "License: the source code is now published on GitHub for viewing, so admins can see exactly what the app "
            "does. It's source-available, not open source: it may be read, but not modified, copied into other "
            "projects or decompiled. Bug reports and suggestions are welcome as GitHub Issues (CONTRIBUTING.md).",
            "While you sign in, the Console notes any new window it brought forward, or left alone, to help if one "
            "is ever missed.",
        ],
    },
    {
        "version": "1.7.0",
        "name": "Steady",
        "date": "2026-12-10",
        "items": [
            "Settings \u203a Updates \u203a Check for updates: looks at the GitHub release; if there's a newer version it "
            "offers to download and run the installer (the Workbench closes while it installs, and your settings are kept).",
            "Microsoft's sign-in window now comes to the front when you sign in. It used to open behind the Workbench, "
            "so it looked like nothing was happening.",
            "Settings \u203a PowerShell says which PowerShell the Workbench is using (Windows PowerShell 5.1 or "
            "PowerShell 7) and whether 7 is installed; Help explains the difference.",
            "Accounts & Connect \u203a PowerShell and the Exchange module: Check for updates now compares the installed "
            "ExchangeOnlineManagement module with the newest on the PowerShell Gallery, shows the PowerShell version, and "
            "offers to install PowerShell 7 (or update it when a newer 7 is out). It always says when it last checked.",
            "Help: opening another topic starts at the top (it used to keep the old scroll position and look empty).",
            "Tasks: click a task in History to see its full details under the list (long details were cut off).",
            "Fix: a command that never comes back no longer blocks its sign-in. When it times out, or doesn't stop "
            "within 20 seconds of Stop, that PowerShell session is closed and shows as signed out, so the next thing "
            "you run there (Check service health, say) isn't stuck waiting behind it. Sign in again to continue.",
            "Fix: stopping a job no longer leaves the jobs waiting behind it stuck. Service health could show "
            "\u201cChecking\u2026\u201d forever (and Refresh did nothing) after you stopped something on the Entra sign-in.",
            "Fix: All teams, Teams with no owner and Entra ID \u203a Groups never finished: the list was read but never "
            "came back to the Workbench. The PowerShell side now keeps each request's details where a script can't "
            "overwrite them.",
            "All teams and Teams with no owner show each step as they work (finding teams, then reading owners and "
            "members 20 teams at a time), and Stop takes effect between steps.",
            "Installing over an existing version no longer asks \u201cThe folder already exists\u201d.",
        ],
    },
    {
        "version": "1.6.0",
        "name": "Admin Centers",
        "date": "2026-12-09",
        "items": [
            "New M365 Admin Center section, laid out like Microsoft's: Users (active, contacts, guests, deleted, add, "
            "reset password, licenses, delete, offboard), Teams & groups (active teams & groups, deleted groups, shared "
            "mailboxes, create group, shared mailbox or distribution list), Billing, Settings (domains) and Health. "
            "Active users and Active teams & groups work in place; entries marked \u2197 open the tool in its own "
            "section and Back returns. Nothing was moved.",
            "Entra ID is now the Entra ID Admin Center: Users and Groups are at the top of its list.",
            "User details: double-click a user (or select and click Open\u2026) for their account, sign-ins, licenses, "
            "groups, roles, sign-in methods and aliases, with buttons that open the right tool with them filled in: "
            "Authentication methods, Require MFA re-register, Reset password, Block sign-in, Licenses, Mailbox, "
            "OneDrive access, Offboard and more.",
            "Group details: double-click a group or team to see members and owners, add people as members or owners, "
            "or remove them. Distribution lists change through Exchange, the rest through Microsoft Graph; dynamic "
            "and on-premises-synced groups are read-only.",
            "New Teams Admin Center: all teams, teams with no owner, team members and owners (make owner or member, "
            "remove), add or remove from a team, channels, teams a person is in, archive or unarchive, create a team. "
            "The first use asks you to accept the Teams permissions.",
            "New in the M365 Admin Center: Contacts (hide, show or delete mail contacts) and Domains.",
            "Every page now has a Favorite button, including Mailboxes, Mailbox health, Archive Fix and Purge Wizard.",
            "Connecting\u2026: Home and Accounts & Connect show \u23f3 Connecting\u2026 next to the buttons while a "
            "service signs in, so you don't miss it in the status bar.",
            "Settings \u203a Reset everything (Live mode, in red): deletes saved accounts and sign-ins, Favorites, "
            "settings, cases, tasks, saved reports and logs and restarts like a fresh install. Tick \u201cI understand\u201d "
            "and type RESET to confirm. The old settings-only button is now \u201cReset these settings\u201d.",
            "Uninstalling asks whether to also remove all your settings (No, keeping them for a reinstall, is the "
            "default). Installing a new version over the current one still only updates the app.",
            "Sidebar: every entry has the same icon column, so all the names line up.",
            "Demo mode answers all the new tools, and changes to teams, groups and contacts stick until Reset demo.",
        ],
    },
    {
        "version": "1.5.0",
        "name": "Snapshot",
        "date": "2026-12-07",
        "items": [
            "Saved reports: every report run on the whole tenant (the Mailboxes report, all Reports, and Checks run on "
            "everyone or with no person to pick) is kept with its date and time, and shows again the next time you open "
            "it, even days later and after closing the Workbench or installing an update. Each account keeps the latest "
            "run and the one before it; running a report again replaces the older one.",
            "Compare with previous: shows what changed between those two runs (mailboxes or rows added or removed, and "
            "for the rest exactly what changed, like \u201cSize (GB): 41.2 \u2192 44.0 (+2.8)\u201d), filtered by "
            "Added / Removed / Changed, and exports to Excel or CSV. Sign-in and sync times are left out unless you "
            "ask for them, because they change every day.",
            "Saved results are encrypted for your Windows sign-in (unreadable if copied to another PC or user); exports "
            "are how the data leaves the Workbench. They live in the data folder, not the install folder, so updates "
            "keep them; Demo has its own, and Reset demo clears them.",
            "Results show when they were run: \u201cReport as of\u201d on the Mailboxes report (amber after a day; the "
            "button becomes Refresh report, the old report stays on screen until new data arrives and comes back if a "
            "refresh is canceled) and \u201cas of\u201d next to every tool's result count.",
            "Every export carries the date and time the results were run, not the export time: in the file name "
            "(\u201c\u2026 as of 2026-12-07 1958\u201d), the title area or About sheet, and a \u201cResults as "
            "of\u201d column. The Mailboxes report now exports to Excel as well as CSV.",
        ],
    },
    {
        "version": "1.4.0",
        "name": "Ledger",
        "date": "2026-12-07",
        "items": [
            "New Reports section (sidebar, under Dashboard): 34 read-only reports grouped as Users, Licenses, Security, "
            "Groups, Mailboxes, Email, SharePoint & OneDrive and Tenant, based on AdminDroid's report groups and the reports "
            "admins export most. New ones: Employee directory, Inactive users, Recently created users, Users without a manager, "
            "Blocked users still holding a license, Password age, All groups (member/owner counts), Group members, "
            "Distribution list members, Mailbox sizes and quota, Mailbox details, Archive mailboxes, Email addresses and aliases.",
            "Export to Excel (.xlsx), PDF, Word (.docx) or CSV, depending on the report. Exports carry the title, tenant, date, "
            "options and any filter; Excel has column filters and a frozen header; PDF and Word switch to landscape for wide "
            "reports. Every other results table now exports to Excel as well as CSV. Exports what the table shows, in its sort order.",
            "Email aliases: new Show current addresses action (the default) lists a mailbox's addresses without changing "
            "anything; after Add or Remove, the addresses it has now are listed.",
            "Section lists show group headings (Reports). Assistant: answers for reports, exporting, employee lists, license "
            "use, inactive users, password age, groups and seeing a mailbox's aliases.",
            "Section tool lists are wider, and long tool names are shortened with \u2026 (full name on hover) instead of "
            "being cut off at both ends.",
            "Accounts & Connect: Sign in to all (Exchange, Purview, Entra ID, SharePoint in one go; failures don't stop the "
            "rest), and \u201cWhen I sign in (or at startup), also connect\u201d checkboxes for Purview, Entra ID and SharePoint.",
            "Long tasks run in the background: each connection (Exchange, Purview, Entra ID, SharePoint) has its own "
            "queue, so tasks on different connections run at the same time and the app stays usable. A running tool shows "
            "a progress bar, \u201c120 of 470: name\u201d, the time so far and its own Cancel; long reports report each "
            "mailbox/user/group from PowerShell and stop at the next one when canceled. The status bar shows what's running "
            "and what's waiting, and a note with Open appears when a long task finishes while you're elsewhere.",
            "New Tasks page: running tasks (progress, Open, Cancel), work Microsoft is still doing (email searches and "
            "deletions are tracked and checked; Purge Wizard purges listed), and a history of every task with its result. "
            "Tasks stopped by closing the app are shown as Interrupted with where they stopped, and you're told at the next start.",
            "Closing signs each PowerShell session out properly (Disconnect-ExchangeOnline / Disconnect-MgGraph / "
            "Disconnect-SPOService) before ending it, with a \u201cClosing the Workbench\u201d window showing each session's "
            "progress until the app exits by itself; the exit warning lists what stops and what Microsoft keeps doing.",
            "Settings \u203a When the Workbench opens: Home (default), Where I left off, or any page. Previously it always "
            "reopened the last section.",
            "Console can open in its own resizable window (remembers size and place), stay under the pages, or be hidden.",
            "Sidebar: Accounts & Connect, Console, Settings and Help moved to the bottom under a fading divider. The "
            "sidebar shows \u201cVersion 1.4.0\u201d (the release nickname stays in Help \u203a About).",
            "Live and Demo mode built in: the first start asks which one; the title bar and a badge under the version show "
            "LIVE MODE or DEMO MODE; Settings switches between them (restarts the Workbench; each keeps its own data). "
            "run_demo.bat still forces Demo.",
            "Settings \u203a Sign-in at startup: stay signed out, sign in to the last-used account, or sign in as a chosen "
            "account (replaces the Connect page's on/off box, which still works).",
            "Only the Exchange Online sign-in is needed to start: a tool that needs Purview, Entra ID or SharePoint now "
            "offers \u201cSign in and continue\u201d and runs by itself once signed in. Home's Get started says so (and "
            "offers Sign in to all) instead of listing only Purview.",
            "Tabs open instantly: the other pages are built in the background after startup while you're idle, and long "
            "tool lists measure names once instead of on every redraw (first open of a section went from about 1\u20132 s to under 0.1 s).",
            "Sub-tabs in every section are now in alphabetical order (Reports: alphabetical under each heading). The main "
            "sidebar keeps its order: everyday pages first, then the sections from read-only to riskiest.",
            "Mailbox folder sizes starts with the whole mailbox against its quota (for example \u201c90 GB of 100 GB (90% "
            "full)\u201d), Recoverable Items and the archive against their own quotas (the archive is separate from the mailbox and, "
            "with auto-expanding archiving on, grows up to 1.5 TB), and shows each folder's size and share of the mailbox "
            "(\u201c9.6 GB (22.8% of the mailbox)\u201d). New option: also list the archive's biggest folders.",
            "From a last look at the most common help-desk tickets and Microsoft Q&A / Tech Community threads: Why can't "
            "this person sign in? (Entra ID) and Why isn't this person getting email? (Checks) diagnose the two most common "
            "tickets in one click; Create a Microsoft 365 group, Delete a Microsoft 365 group, Deleted groups (restore) and "
            "Password expiration (never expires).",
            "Search and known errors: 9 more entries from admin forums (451 4.7.500 server busy, can't send email, shared "
            "mailbox not getting outside mail, Convert to shared missing, mailbox gone after removing the license, "
            "Remove-DelayedDelicensingInfoInMailboxTable, recovering deleted groups, blocking forwarding, retention not "
            "working), dynamic distribution groups (Console command), and typed problems like \u201ccan't sign in\u201d "
            "or \u201cisn't getting email\u201d now match (can't / isn't are understood).",
            "New Favorites page (sidebar, under Dashboard): your most-used tools as cards with their section color, "
            "risk, summary and when you last ran them. Each account has its own list (Settings \u203a Favorites can share "
            "one list across accounts) and starts with six suggested tools. Add from the \u2606 star on any tool's "
            "page, by right-clicking a tool in a section list, or with Add a favorite\u2026; drag cards to reorder, add "
            "headings, rename, copy another account's list, or reset to the suggested set.",
            "Favorites with saved inputs: \u201cAdd with these inputs\u201d keeps what you typed (never passwords) under "
            "a name, so it opens filled in; read-only ones get \u25b6 Run to run straight away. Home shows your favorites "
            "as quick links, and section lists show a gold \u2605 next to favorites.",
            "New Service health page (sidebar, bottom group, above Accounts & Connect): Microsoft 365 incidents and "
            "advisories for your tenant with the latest update, and every service's status, read from Microsoft Graph "
            "(needs the Entra ID sign-in; adds the ServiceHealth.Read.All permission, accepted at the next Entra ID sign-in). "
            "A Health dot in the status bar is checked every 15 minutes (green, amber for an advisory, red for an incident "
            "on Exchange, Entra, SharePoint, OneDrive, Teams, Purview, Defender or the Microsoft 365 suite) with a note when "
            "it gets worse; a Dashboard tile shows the issue count. Open in admin center and Microsoft public status "
            "buttons, with their web addresses and the check interval editable in Settings \u203a Service health.",
            "Remove an email from mailboxes and Add a user check their inputs before running and say what's missing under the "
            "Run button, instead of a \u201cdidn't finish\u201d message.",
            "Pop-up windows (questions, Add a favorite, the console window, mailbox details, Closing the Workbench) "
            "no longer flash at a default size before they appear, and show the Workbench icon instead of customtkinter's.",
            "Splash screen at startup: name, version, Live/Demo badge, a rotating line (\u201cPutting the power in "
            "PowerShell for Exchange\u2026\u201d and 144 more, including IT-help-desk classics; each stays up 5.5 s), what it's preparing, a progress bar and the copyright. "
            "Every section is built behind it, so the first clicks don't hesitate. Settings \u203a Splash screen: on/off, "
            "Blue or Match Appearance, and Preview; --no-splash skips it once.",
            "Fixed during testing: closing with the X could do nothing on Windows. A question shown on closing (\u201cExit the "
            "Workbench?\u201d) could be re-hidden by customtkinter right after it appeared; every pop-up now uses one window "
            "class that colors its title bar itself while hidden. If closing ever fails, the Workbench now closes anyway, "
            "and errors from buttons and timers are kept in the logs folder (errors.log).",
            "Fixed during testing: with the splash screen on, the main window could stay hidden after the splash closed "
            "(Windows).",
            "Sidebar fits short windows and laptops at 125\u2013150% scaling: below about 880 points high it uses "
            "tighter spacing, so Tasks is no longer hidden behind the bottom group.",
            "Checks \u203a Who uses this email address? now takes several addresses at once, just the name before the @ "
            "(finds it on every domain) or Contains (part of an address), and shows the type (user, shared mailbox, room, "
            "group, contact, guest), whether it's the primary address or an alias, and deleted or inactive mailboxes "
            "that still hold it. Rows marked No are addresses nothing in Exchange Online uses. The assistant finds it from "
            "\u201cdoes this alias exist\u201d, \u201cis this address taken\u201d and similar.",
            "Email aliases: the Addresses box is hidden when the action is Show current addresses (it isn't needed). "
            "Any tool field marked change_only now hides while the tool is read-only.",
            "Windows restarts and shutdowns (an overnight update, signing out) while the Workbench is open: it now signs "
            "every session out in parallel within about 4 seconds, saves settings and marks running work as interrupted "
            "(shown in Tasks next time), shows \u201cSigning out of Microsoft 365\u2026\u201d on Windows' closing-apps "
            "screen, and notes it in logs\\shutdown.log.",
            "Tamper and decompilation check like Kevin's other apps (packaged exe only): a debugger or a known "
            "reverse-engineering tool shows a full-screen warning. The license (LICENSE.md and Help \u203a About \u203a "
            "License information) now names AI-assisted decompilation, and the program carries a notice telling AI tools "
            "not to reverse engineer it.",
            "Layout pass at 1280\u00d7800: long tool titles no longer push the \u2606 Favorite button off the page; tools "
            "with no options don't show an empty box; long field labels wrap; result columns size themselves to their "
            "contents; the \u201cCtrl+click to select several\u201d hint is never cut off; Help's topic list, the "
            "Mailboxes report and Cases fit a laptop screen. Fields used only when making a change (DKIM domain, outbound "
            "limits, trusted IPs, sharing level and more) hide while the tool is set to Show current setting.",
            "Three more tools (160 in all): Checks \u203a Email domain health (MX, SPF, DKIM and DMARC for every domain, "
            "with what to add or change); Reports \u203a Subscriptions and renewal dates (status, trials, owned and used "
            "licenses, next renewal or end date and days left); Reports \u203a Empty groups (distribution lists, Microsoft "
            "365 and security groups with no members).",
            "Tasks \u203a Check now also refreshes Purge Wizard purges (re-measures DiscoveryHolds and moves a case to Ready "
            "to re-add when it's near 0), and each purge shows its last DiscoveryHolds size. Demo: purges saved from an "
            "earlier run now carry on and finish within a few minutes instead of staying Purging forever.",
            "Demo mode now behaves like a real tenant: every change (permissions, out of office, forwarding, groups and "
            "members, protocols, holds, quotas, sign-in blocks, user details, licenses, SharePoint sites, tenant settings, "
            "blocked senders...) shows up afterwards in the matching check and report, and so do row actions like Remove "
            "selected. The demo tenant is saved, so changes are still there next time. New \u21ba Reset demo (under the "
            "DEMO MODE badge, and in Settings) puts the demo back to how it was the first time and restarts; look settings "
            "are kept and Live is never touched.",
            "Checks \u203a What can this person access? now shows each mailbox's name and type (shared mailboxes stand out) "
            "and a Via column, and also finds access through mail-enabled security groups they're in. Options add groups "
            "they own, mailboxes forwarding mail to them, and calendar delegate, Inbox and top-of-mailbox folder "
            "permissions. Remove selected access handles every kind of row, and skips (with the reason) access that comes "
            "from a group. Advanced Fixes \u203a Remove a person's access everywhere uses the same list.",
            "OneDrive access works like the admin center's Create link to files: leave the person blank to give yourself "
            "access; when it finishes a window shows each link with Copy link and Open in browser (Offboard a leaver too). "
            "New Get the link only. Every results table now has a right-click menu (copy cell, copy rows, open or copy a "
            "link) and Ctrl+C copies the selected rows for Excel.",
            "Needs two more packages (installed by build_exe.bat from requirements.txt): openpyxl and python-docx.",
        ],
    },
    {
        "version": "1.3.0",
        "name": "Reach",
        "date": "2026-12-03",
        "items": [
            "New Entra ID section (Microsoft Graph, its own session): Users (block/allow sign-in, sign out everywhere, delete), "
            "Add a user, Reset password (random shown once, set one, or require change; never logged), Block or allow sign-in, "
            "Licenses, Assign or remove licenses, Group members (M365 and security), Groups a user is in, Edit user details, "
            "Change sign-in name, Admin roles, MFA methods (remove lost phones), Temporary Access Pass, MFA registration report, "
            "Sign-in log, Guest users, Deleted users (restore), Delete a user, and Compromised account response.",
            "New SharePoint & OneDrive section (SharePoint Online Management Shell in Windows PowerShell 5.1): Give access to a "
            "user's OneDrive (with the link), OneDrive sizes, SharePoint sites, Who has access to a site, Site admins, Site "
            "members, Site sharing, Lock or unlock a site, Site storage limit, Deleted sites & OneDrives (restore), tenant "
            "overview, Keep deleted users' OneDrive, and tenant-wide external sharing.",
            "Checks: Email quarantine (renamed) can release + allow the sender or block the sender; new Restricted entities "
            "(unblock users blocked from sending), Tenant allow/block list, Who uses this email address?, Mailbox protocols, "
            "Recently created, Audit log search, Mail flow rules, Rooms & equipment, Mailbox folder sizes, Safe & blocked "
            "senders, What can this person access?, Group settings & owners. Mobile devices can remove old devices without wiping.",
            "Everyday Changes: Create a shared mailbox, Create a mail contact, Create a distribution list, Distribution list "
            "settings, Mailbox protocols, Clean up old mobile devices, Safe & blocked senders, Room booking settings, Primary "
            "email address, Shared mailbox sent items, Stop a mailbox appearing in Outlook, Message size & recipient limits.",
            "Convert mailbox type removes the license automatically when it's safe (under 50 GB, no archive, no litigation "
            "hold) and warns when it isn't; converting to a user mailbox asks which free license to assign and won't convert "
            "if none is free. Also converts to room or equipment mailboxes.",
            "Advanced Fixes: Remove an email from mailboxes (phishing cleanup via Purview search), Cancel a leaver's meetings, "
            "Copy a deleted mailbox into another, Deleted mailboxes, Remove all inbox rules, Remove a person's access "
            "everywhere, Turn the archive on or off. Offboard a leaver can also remove the license, block sign-in and give "
            "the manager the OneDrive.",
            "Tenant-wide: Block senders, Allow a sender, External sender tag, SMTP AUTH, POP & IMAP for new mailboxes, Focused "
            "Inbox, DKIM signing, Outbound sending limits, External calendar sharing, Trusted sending IP addresses.",
            "70 common end-user errors added to the errors database: bounce messages (5.1.10, 5.2.2, 5.7.57, 5.7.133, 5.7.520, "
            "5.7.509 ...), sign-in errors (AADSTS50126, 50053, 50057, 53003 ...), and classic Outlook, new Outlook, Outlook on "
            "the web, Office, OneDrive and Teams messages. Pasting one on Home explains it with buttons for the tools that "
            "fix it, or Check the web when the Workbench has none. Error codes now weigh most when matching.",
            "Home search box: when nothing matches, Check the web opens your default browser with a search for the "
            "question or pasted error, with email addresses, GUIDs, links and server/tenant names removed (search engine in "
            "Settings \u203a Web search).",
            "Back button: after jumping from the Dashboard, Home or another tool, ‹ Back to … returns to where you were.",
            "Console › Export session commands saves every command that ran as a .ps1 (short or full; passwords never included).",
            "Closing the app while users are purging or a job is running asks whether to keep it open to monitor.",
            "Purge Wizard: Nudge is explained on the card and in Help; the card points out the clickable step buttons.",
            "The app starts in light mode until you choose another appearance in Settings.",
            "Entra ID \u203a Require MFA re-register: like the portal button, removes phones, Authenticator apps and code apps "
            "so the user sets up MFA again (also a row action on Users and an option in Compromised account response).",
            "Dashboard: Blocked senders tile. Known-errors database: 53 entries, matched by the most specific pattern, so "
            "pasting a real error into Home's search box finds it (Graph consent, permissions, usage location, "
            "no free licenses, synced users, password policy, Entra ID P1, SharePoint connection, unblock limit, allow "
            "entries, device limit). Home assistant: about 40 new questions.",
        ],
    },
    {
        "version": "1.2.0",
        "name": "Overview",
        "date": "2026-12-03",
        "items": [
            "New Dashboard: the tenant at a glance. Mailbox counts, suspicious inbox rules, forwarding (and forwarding outside "
            "the company), quarantined mail, litigation and delay holds, users without an archive, cleanups in progress, "
            "unused and inactive mailboxes, auditing and other tenant settings. Click any tile to open its report, already "
            "running, where you can act on the rows. Things to look at lists every red and amber tile. Numbers are kept per "
            "account and refresh by themselves when more than an hour old.",
            "Checks \u203a Unused & inactive mailboxes: mailboxes not used in the days you pick (or inactive mailboxes kept "
            "by a hold). Select rows to hide them from the address list or convert them to shared.",
            "Purge Wizard: Check policy status button on the Next step card and the toolbar, and a Refresh button that checks "
            "the policy and everyone's sizes at once. A Policy badge at the top of the Next step card shows the deployment "
            "status and when it was last checked. Rows now update when the policy shows Success (\u201cExcluded \u2013 "
            "policy ready\u201d, next step Start purge) instead of still saying to wait.",
            "Reports remember a summary of their last run per account, used by the Dashboard tiles.",
        ],
    },
    {
        "version": "1.1.0",
        "name": "Insight",
        "date": "2026-12-03",
        "items": [
            "Renamed from ExoDeck to Exchange Admin Workbench. Settings, accounts and cases carry over automatically.",
            "New layout: four risk-grouped sections (Checks, Everyday Changes, Advanced Fixes, Tenant-wide), each with its own "
            "filterable list of sub-tabs. Every tool shows whether it can be undone; hard-to-undo actions need an "
            "\u201cI understand\u201d tick, and can't-be-undone or tenant-wide actions also need a typed word.",
            "Checks \u203a All mailbox rules: every inbox rule in every mailbox, including hidden ones, with suspicious rules "
            "(dot names, external forwarding, deleting or hiding mail, payment keywords) flagged. Select rules to disable, "
            "enable or delete them.",
            "36 new tools. Checks: mailbox permissions, forwarding & inbox rules, message trace, groups & members, "
            "out-of-office, mobile devices, calendar permissions, holds, quarantine, shared mailbox licenses, tenant overview. "
            "Everyday Changes: Full Access, Send As, Send on Behalf, out-of-office, calendar sharing, aliases, group membership, "
            "address list, forwarding, convert mailbox. Advanced Fixes: litigation hold, MRM policy, single item recovery, "
            "Managed Folder Assistant, delay hold, recover deleted email, quota, offboard a leaver, wipe a device. "
            "Tenant-wide: auto-expanding archiving, auto-archive at 90%, archives for everyone, deleted-item retention, "
            "external forwarding, auditing.",
            "Reports you can act on: remove permissions, turn off forwarding or out-of-office, remove group members or "
            "calendar access, release or delete quarantined mail, remove company data from a device.",
            "Known-errors database: 26 real Exchange Online / Purview errors researched from Microsoft and community sources. "
            "The console explains each one with a TIP line; safe fixes run automatically (GUID retry, wait and retry, "
            "fresh session, browser sign-in) and fixes that change settings or sign in ask first. Settings > Known errors.",
            "Home: new welcome banner with User Manual and Help buttons, and a \u201cWhat are you looking to do?\u201d box "
            "that answers questions in plain English, recognizes pasted error messages, and gives the Console command plus a "
            "web search for tasks without a button yet.",
            "Purge Wizard: a Next step card always shows what to do now with the button that does it; the step pills are "
            "clickable and show done / current / upcoming; actions moved above the table.",
            "Archive Fix: \u201cWhat's next\u201d card after a run; options column no longer gets cut off.",
            "Tables: headings line up with their columns; row height follows Windows display scaling.",
            "Help: new \u201cKnown errors and automatic fixes\u201d topic (also in the PDF manual).",
        ],
    },
    {
        "version": "1.0.1",
        "name": "Recovery",
        "date": "2026-12-03",
        "items": [
            "Demo mode opens straight into a ready-made Contoso (demo) account and keeps its data in its own folder (%LOCALAPPDATA%\\ExoDeck\\Demo), separate from real accounts.",
            "Fixed the account dialog getting stuck: dialogs now come to the front, fit on small or scaled screens, and always keep Save and Cancel visible.",
            "Mailbox details window opens in front of the main window.",
        ],
    },
    {
        "version": "1.0.0",
        "name": "Recovery",
        "date": "2026-12-03",
        "items": [
            "First release, built around a real Recoverable Items cleanup for two mailboxes.",
            "Background PowerShell engine: Exchange Online and Purview sessions run hidden; every command and its result shows in the console panel.",
            "Health Check: check one or many users, or scan the whole organization, with a color-coded verdict per mailbox.",
            "Archive Fix: enables archive and auto-expanding archive, waits for Active, then starts the Managed Folder Assistant with automatic GUID fallback and retry on 0x80040200.",
            "Purge Wizard: records original settings, excludes users from the retention policy in one deployment, tracks deployment, removes the delay hold, monitors DiscoveryHolds and re-adds users when it is safe.",
            "Cases: a separate log, size history chart and stall warning for each user.",
            "Console page for running your own Exchange Online or Purview commands.",
            "Built-in help with illustrations, plus a generated PDF user manual.",
        ],
    },
]
