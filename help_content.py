"""Help topics, used by both the in-app Help page and generate_manual.py.

Edit help here only; the PDF manual is rebuilt from this file, so the two
never drift. Block types: ("p", text), ("h", text), ("bullets", [..]), ("steps", [..]).
Images are SVGs in assets/help/ (PNG copies are made by tools/render_assets.py).
"""

TOPICS = [
    {
        "id": "start", "title": "Getting started", "image": "workflow",
        "blocks": [
            ("p", "The Workbench runs Exchange Online PowerShell for you in the background and shows every command and its "
                  "result in the console at the bottom of the window. You work with buttons and tables; the Workbench builds "
                  "and runs the commands."),
            ("steps", [
                "Accounts & Connect: add an account (company name and admin sign-in). The first time the Workbench opens it asks for one.",
                "Install the ExchangeOnlineManagement module if the Workbench says it's missing (one click, no admin rights).",
                "Sign in. Microsoft's sign-in window opens for your password and MFA.",
                "Checks: start with the Mailboxes report and All mailbox rules (suspicious rules are flagged).",
                "Checks \u203a Recoverable Items: scan the whole organization to catch hidden-folder quota problems early.",
                "Fix problems from Everyday Changes or Advanced Fixes. Track each person under Cases.",
                "Not sure where something is? Ask in the \u201cWhat are you looking to do?\u201d box on Home.",
            ]),
            ("p", "Everything runs one step at a time in the background, so the window stays responsive. The status bar shows "
                  "what's running; Cancel stops the current job and anything queued behind it."),
        ],
    },
    {
        "id": "sections", "title": "Sections and risk levels", "image": None,
        "blocks": [
            ("p", "Tools are grouped by how risky they are. Each section has its own list of sub-tabs in alphabetical order "
                  "(with a filter box), and every tool shows a badge saying whether it can be undone. The sidebar itself "
                  "runs from read-only to riskiest, so the sections stay in that order."),
            ("bullets", [
                "Checks (green, Read-only): reports and lookups. Nothing is changed. Some reports let you act on the rows "
                "you select, with the usual confirmation.",
                "Everyday Changes (blue, Can be undone): Full Access, Send As, out-of-office, calendar sharing, aliases, "
                "groups, forwarding, convert to shared. Each one names its undo.",
                "Advanced Fixes (orange, Hard to undo or Can't be undone): Archive Fix, Purge Wizard, litigation hold, "
                "retention, recover deleted email, offboard a leaver, wipe a device.",
                "Tenant-wide (red): settings that change every mailbox in the tenant.",
                "M365 Admin Center (pink): laid out like Microsoft's admin center: users, contacts, guests, deleted users, "
                "teams & groups, shared mailboxes, licenses, domains and service health. Entries marked \u2197 open the tool in "
                "its own section; Back returns.",
                "Entra ID Admin Center (purple): users, passwords, licenses, groups, MFA and sign-ins (Microsoft Graph).",
                "Teams Admin Center (indigo): teams, owners and members, channels, archive and create a team (Microsoft Graph).",
                "SharePoint & OneDrive (teal): OneDrive access for leavers, sites, members, sharing and locks.",
                "Reports (light blue, Read-only): ready-made reports to export to Excel, PDF, Word or CSV.",
            ]),
            ("p", "Every tool in the admin centers and SharePoint still shows its own risk badge and uses the same confirmations. "
                  "“All tools” (in this Help) lists every tool with what it does."),
            ("h", "Confirmations"),
            ("bullets", [
                "Can be undone: a confirmation that lists the exact commands and says how to undo them. Click Proceed.",
                "Hard to undo: you must tick \u201cI understand this is hard to undo\u201d before Proceed works.",
                "Can't be undone, or tenant-wide: you must tick \u201cI am aware\u2026\u201d and type a word (PROCEED, DELETE, "
                "WIPE or PURGE).",
                "Tools with a Preview mode (Recover deleted email, archives or retention for everyone) show what would happen "
                "first; switch to Apply/Restore when you're happy.",
            ]),
        ],
    },
    {
        "id": "diagnose", "title": "The two most common tickets: can't sign in, not getting email", "nav": "Can't sign in / no email", "image": None,
        "blocks": [
            ("p", "Two tools check everything at once and change nothing. Each prints one row per check with OK, Problem, Info "
                  "or Couldn't check, and every problem names the Workbench tool that fixes it. Problems are highlighted, "
                  "and the result exports like any other."),
            ("bullets", [
                "Entra ID Admin Center \u203a Why can't this person sign in?: does the account exist, is sign-in blocked, do they have "
                "a license, when the password was changed (and whether it's synced from on-premises Active Directory), "
                "which MFA methods are set up, and their sign-in attempts in the last 3 days with the failure reason "
                "(wrong password, locked out, Conditional Access ...). The sign-in history needs Entra ID P1.",
                "Checks \u203a Why isn't this person getting email?: mailbox full, forwarding that doesn't keep a copy, "
                "inbox rules that move, delete or forward, who may send to it (outside senders blocked), their own blocked "
                "senders, quarantine and the message trace. Add the sender's address to check one sender.",
            ]),
            ("p", "You can also just type the problem on Home (\u201cuser can't sign in\u201d, \u201cshared mailbox not "
                  "receiving external emails\u201d) or paste the error; the search points to these and to the known-error "
                  "fixes."),
            ("h", "New in 1.5.0: saved reports and Compare"),
            ("p", "Every report you run on the whole tenant is saved with its date and time: the Mailboxes report, every "
                  "report in Reports, and Checks run on everyone (or that have no person to pick). Open it again (even days "
                  "later, after closing the Workbench or installing an update) and the last results are there, marked "
                  "\u201csaved run, as of \u2026\u201d, ready to filter or export. The date of each saved run shows at the "
                  "right of the section's list. Run it again to refresh it."),
            ("bullets", [
                "Each account keeps the latest run and the one before it. Running a report again replaces the older one.",
                "Compare with previous (next to Export) opens a window with what changed between those two runs: rows "
                "Added, Removed, and Changed with exactly what changed (\u201cSize (GB): 41.2 \u2192 44.0 (+2.8)\u201d). "
                "Show only one kind, select a row to read everything that changed in it, and Export changes to Excel or "
                "CSV. Sign-in and sync times are left out unless you tick them, because they change every day.",
                "Rows are matched between runs by what identifies them (a mailbox's ID, a rule's ID, an address, a "
                "group): the window says which columns it used.",
                "Results show when they were run (\u201cas of\u201d next to the count), and every export carries that "
                "date: in the file name (\u201c\u2026 as of 2026-12-07 1958\u201d), on the report's title area or About "
                "sheet, and in a \u201cResults as of\u201d column in a CSV. Each export is a new file named with its date "
                "and time, so exporting again after a refresh doesn't overwrite the earlier one (Windows asks first if "
                "you pick an existing name).",
                "Saved results are encrypted for your Windows sign-in, so they can't be read if the files are copied to "
                "another PC or user; export to share them. They're in the Workbench's data folder, not the install "
                "folder, so updates keep them. Demo mode keeps its own, and Reset demo clears them.",
            ]),
            ("h", "Also new in 1.4.0"),
            ("bullets", [
                "Microsoft 365 groups: Everyday Changes \u203a Create a Microsoft 365 group; Advanced Fixes \u203a Delete a "
                "Microsoft 365 group; Entra ID Admin Center \u203a Deleted groups restores one deleted in the last 30 days.",
                "Entra ID Admin Center \u203a Password expiration: set a password to never expire, or back to the tenant policy.",
                "Checks \u203a Who uses this email address? (does this alias exist, and who has it?): type one or more "
                "addresses, just the name before the @ to find it on every domain, or choose Contains to search for "
                "part of an address. It lists the user, shared mailbox, room, group, contact or guest holding each one, "
                "whether it's their primary address or an alias, and deleted or inactive mailboxes that still hold it; "
                "\u201cNo\u201d means nothing in Exchange Online uses it. No export needed. (Contains reads every "
                "recipient, so it's slower in a big tenant.)",
                "Checks \u203a Email domain health: for every email domain, where mail is delivered (MX) and whether "
                "SPF, DKIM and DMARC are set up, so your mail isn't marked as spam or spoofed. Each problem says what "
                "to add or change at your DNS host; DKIM is turned on in Tenant-wide \u203a DKIM signing.",
                "Email aliases: the Addresses box only appears when you choose Add or Remove.",
                "Checks \u203a What can this person access?: every mailbox a person can open (Full Access) or send as "
                "(Send As, Send on Behalf), with each mailbox's type so shared mailboxes stand out. The Via column shows "
                "whether they have it directly or through a mail-enabled security group they're in. Options add groups "
                "they own, mailboxes forwarding mail to them, and calendar delegate, Inbox and top-of-mailbox folder "
                "permissions (slower: it checks three folders on every mailbox). Select rows and Remove selected access; "
                "access through a group is skipped with a note, because it's removed from the group instead.",
                "The other direction (who can get into one mailbox) is Checks \u203a Mailbox permissions, and "
                "Checks \u203a Calendar permissions for one calendar.",
                "SharePoint & OneDrive \u203a Give access to a user's OneDrive works like the admin center's Create link "
                "to files: leave \u201cPerson who gets access\u201d blank to give yourself access, or enter the manager "
                "for a leaver. When it finishes, a window shows each link with Copy link and Open in browser. Get the "
                "link only just looks the link up. Offboard a leaver shows the same window for its OneDrive step.",
                "Every results table: right-click a row to copy a cell or the row, or open or copy a link in it; Ctrl+C "
                "copies the selected rows ready to paste into Excel.",
            ]),
        ],
    },
    {
        "id": "reports", "title": "Reports and exporting", "image": None,
        "blocks": [
            ("p", "Reports (in the sidebar under Dashboard) holds read-only reports made to hand to someone: a manager, "
                  "finance, an auditor. Nothing is changed. Pick a report, set its options, click Run report, then "
                  "Export\u2026 and choose a format. The file is named after the report and today's date, and the "
                  "Workbench offers to open it."),
            ("bullets", [
                "Users: Employee directory (phone list with job title, department, office and manager), All users, "
                "Inactive users, Recently created users, Users without a manager, Guest users, Deleted users.",
                "Licenses: License summary, Subscriptions and renewal dates (trials, owned and used licenses, the next "
                "renewal or end date and the days left), Licensed users and their licenses, Blocked users still holding "
                "a license (licenses you can free), Unlicensed users.",
                "Security: MFA registration status, Admin role members, Password age, Email forwarding, Inbox rules.",
                "Groups: All groups (member and owner counts), Empty groups (no members, to clean up), Group members, "
                "Distribution list members.",
                "Mailboxes: Mailbox sizes and quota, Mailbox details, Archive mailboxes, Shared mailboxes, Unused mailboxes, "
                "Recently created mailboxes, Shared mailbox permissions, Holds.",
                "Email: Email addresses and aliases, Mobile devices, Mail protocols. (Checks \u203a Email domain health "
                "checks each domain's MX, SPF, DKIM and DMARC.)",
                "SharePoint & OneDrive: SharePoint sites, OneDrive storage, SharePoint overview. Tenant: Exchange settings overview.",
            ]),
            ("h", "Formats"),
            ("bullets", [
                "Excel (.xlsx): a real workbook with a filter on every column, the header frozen, and an \u201cAbout this "
                "report\u201d sheet saying what it is, which tenant and when.",
                "PDF and Word (.docx): a titled, printable report (landscape when there are many columns) with the tenant, "
                "date, options and row count. Offered for reports people read; very long lists are Excel and CSV only.",
                "CSV: plain data for other tools (opens in Excel with accents intact).",
            ]),
            ("p", "Every report and every other results table exports what the table shows: if you typed in Filter "
                  "results, only those rows, in the order you sorted them, and the export says it was filtered. Tools "
                  "outside Reports export to Excel or CSV. Entra ID reports need Entra ID connected, SharePoint ones "
                  "SharePoint (Sign in to all connects everything)."),
        ],
    },
    {
        "id": "dashboard", "title": "Dashboard", "image": None,
        "blocks": [
            ("p", "Dashboard shows the tenant at a glance. Every tile is a number with a colored dot: red needs a look now, "
                  "amber is worth checking, green is fine, gray is information. Click any tile to open the report behind "
                  "it (already filled in and running), where you can select rows and fix what it finds."),
            ("bullets", [
                "Mailboxes: all mailboxes, users, shared (with license needs), rooms and equipment.",
                "Security: suspicious inbox rules, mailbox forwarding outside the company, any forwarding, and quarantined "
                "mail in the last 7 days (phishing and malware called out).",
                "Retention & storage: litigation hold, delay hold, users without an archive, Recoverable Items cleanups in "
                "progress, unused mailboxes and inactive mailboxes.",
                "Tenant settings: mailbox auditing, external auto-forwarding, auto-expanding archiving and auto-archive.",
            ]),
            ("p", "Refresh runs a few quick read-only queries; tiles fill in as each part finishes. The dashboard refreshes by "
                  "itself when you open it if the numbers are more than an hour old. The last numbers are kept per account, "
                  "so switching companies shows that company's dashboard."),
            ("p", "Suspicious inbox rules and Unused mailboxes check every mailbox one by one (a few minutes for hundreds of "
                  "mailboxes), so Refresh doesn't run them. Their tiles show the result of the last time you ran those reports "
                  "for everyone; click the tile to run it again. Things to look at, at the top, lists every red and amber tile."),
            ("h", "Unused & inactive mailboxes"),
            ("p", "Checks \u203a Unused & inactive mailboxes lists mailboxes nobody has used in the number of days you pick "
                  "(the newer of last activity and last sign-in). Select rows to hide them from the address list (can be undone) "
                  "or convert them to shared (hard to undo: check size, archive and holds before removing a license). "
                  "Choose Inactive mailboxes to list deleted users whose mailbox is kept by a hold."),
        ],
    },
    {
        "id": "rules", "title": "All mailbox rules (suspicious rules)", "nav": "Mailbox rules", "image": None,
        "blocks": [
            ("p", "Checks \u203a All mailbox rules reads every inbox rule in every mailbox, including hidden rules "
                  "(Get-InboxRule -IncludeHidden) that Outlook doesn't show. Attackers who take over an account often add a "
                  "rule named \u201c.\u201d or \u201c..\u201d that forwards, deletes or hides mail so the owner doesn't notice."),
            ("bullets", [
                "Suspicious column: name made only of dots or symbols; forwards or redirects outside the company; deletes "
                "mail; moves mail to RSS Feeds, Conversation History, Junk or other hidden places; marks mail read and moves "
                "it; filters on invoice, payment, wire, bank or password keywords.",
                "Tick \u201cOnly show suspicious rules\u201d for a quick security sweep. Use Filter results to search the table.",
                "Select rules and click Disable (can be undone) to stop them while you investigate, or Delete (can't be "
                "undone; type DELETE). Export the report first if you want a record.",
                "If you find one, also reset the user's password, revoke their sessions and check their forwarding "
                "(Checks \u203a Forwarding & inbox rules).",
            ]),
            ("h", "Other reports you can act on"),
            ("bullets", [
                "Mailbox permissions: remove selected permissions.",
                "Forwarding & inbox rules: turn off selected forwarding.",
                "Groups & members: remove selected members.",
                "Out-of-office status: turn off selected replies.",
                "Calendar permissions: remove selected access.",
                "Mobile devices: remove company data from selected devices (can't be undone).",
                "Quarantine: release or delete selected messages.",
            ]),
        ],
    },
    {
        "id": "admincenters", "title": "M365 and Teams Admin Centers, user and group details", "nav": "Admin centers", "image": None,
        "blocks": [
            ("p", "The M365 Admin Center is laid out like Microsoft's: Users, Teams & groups, Billing, Settings and Health. "
                  "Active users and Active teams & groups work right there. Every entry marked \u2197 opens that tool in its own "
                  "section (nothing was moved); the Back button returns you to the admin center."),
            ("h", "User details"),
            ("p", "Double-click a user in Active users (or select one and click Open\u2026). The window shows their account, "
                  "sign-ins, licenses, groups, admin roles, sign-in methods and aliases, with buttons for what you usually do "
                  "next: Authentication methods, Require MFA re-register, Reset password, Block sign-in, Licenses, Mailbox, "
                  "OneDrive access, Offboard and more. Each button opens the tool with the person filled in; checks run "
                  "straight away, changes still wait for your confirmation. Back returns to the list."),
            ("h", "Group details"),
            ("p", "Double-click a group in Active teams & groups (or a team in All teams). Switch between Members, Owners and "
                  "Everyone; add people as members or owners, or select rows and Remove selected. Distribution lists and "
                  "mail-enabled security groups are changed through Exchange, the rest through Microsoft Graph. Dynamic "
                  "groups and groups synced from on-premises AD are read-only here."),
            ("h", "Teams Admin Center"),
            ("bullets", [
                "All teams, and Teams with no owner (every team should have at least two owners).",
                "Team members and owners: make someone an owner or a member, or remove them from the team.",
                "Add or remove from a team (as member or owner), Channels in a team, Teams a person is in.",
                "Archive or unarchive teams (archived teams are read-only), and Create a team (blank owner means you).",
            ]),
            ("p", "The first time you use a Teams tool, Microsoft asks you to accept the extra Teams permissions."),
            ("h", "Favorites on every page"),
            ("p", "Every page and tool has a \u2606 Favorite button at the top right, including Mailboxes, Mailbox health, "
                  "Archive Fix and Purge Wizard."),
            ("h", "Connecting\u2026"),
            ("p", "While a service is signing in, Home and Accounts & Connect show \u23f3 Connecting\u2026 next to the button, "
                  "so you don't have to watch the status bar."),
        ],
    },
    {
        "id": "entra", "title": "Entra ID Admin Center: users, passwords and licenses", "nav": "Entra ID Admin Center", "image": None,
        "blocks": [
            ("p", "The Entra ID Admin Center works with Microsoft Graph. Connect it once from Accounts & Connect (Connect Entra ID); "
                  "the first sign-in asks you to accept the permissions the Workbench uses."),
            ("bullets", [
                "Users: everyone with sign-in status, licenses and department (last sign-in needs Entra ID P1). Select "
                "users to block or allow sign-in, sign them out everywhere, or delete them.",
                "Add a user: name, sign-in name, a random or chosen password, must-change at first sign-in, license (pick "
                "from the ones with free seats) and groups. The mailbox appears a few minutes after the license.",
                "Reset password: Random (16 characters, shown once in the results), Set a password, or only require a "
                "change at next sign-in; optionally signs them out everywhere. Passwords never appear in the console, the "
                "log file or the session export.",
                "Licenses: owned, assigned and free. Assign or remove licenses picks from the ones with free seats.",
                "Groups a user is in, Group members (Microsoft 365 and security groups), Admin roles, Guest users, Deleted users "
                "(restore within 30 days).",
                "Require MFA re-register: the portal's \u201cRequire re-register multifactor authentication\u201d. Removes the "
                "user's phone numbers, Authenticator apps and code apps (password, security keys and Windows Hello stay), "
                "optionally signs them out, and they set MFA up again at next sign-in. Also a row action on Users and an "
                "option in Compromised account response.",
                "MFA methods (remove one method), Temporary Access Pass, MFA registration "
                "report and Sign-in log (the last two need Entra ID P1).",
                "Compromised account response: block sign-in, sign out everywhere, random password, list MFA methods to "
                "review, and (when signed in to Exchange) turn off forwarding and disable inbox rules that forward, delete or "
                "hide mail. Then check Restricted entities.",
            ]),
            ("h", "Converting mailboxes and licenses"),
            ("p", "Everyday Changes › Convert mailbox type removes the license automatically when a mailbox becomes "
                  "shared (or a room or equipment mailbox) and it's safe: under 50 GB, no archive, no litigation hold. If it "
                  "isn't safe, the license is kept and the results say why. Converting to a user mailbox first asks which free "
                  "license to assign; if none with a mailbox is free, the mailbox isn't converted. Both need Entra ID connected."),
        ],
    },
    {
        "id": "sharepoint", "title": "SharePoint & OneDrive", "image": None,
        "blocks": [
            ("p", "Connect SharePoint from Accounts & Connect. You need to be a SharePoint or Global Administrator."),
            ("bullets", [
                "Give access to a user's OneDrive: the usual leaver task. Enter the leaver and the manager; the Workbench "
                "finds the OneDrive, makes the manager a site admin and shows the link to open. Remove access the same way.",
                "Offboard a leaver (Advanced Fixes) can do this too, along with blocking sign-in and removing the license.",
                "Keep deleted users' OneDrive: how long a deleted user's OneDrive is kept (30\u20133650 days) so files can still be recovered.",
                "OneDrive sizes, SharePoint sites, Who has access to a site (remove people), Site admins, Site members "
                "(Owners, Members, Visitors), Site sharing, Lock or unlock a site, Site storage limit, Deleted sites & "
                "OneDrives (restore), the tenant overview and tenant-wide external sharing.",
            ]),
        ],
    },
    {
        "id": "navigation", "title": "Getting around", "image": None,
        "blocks": [
            ("h", "Live mode and Demo mode"),
            ("p", "The first time the Workbench starts, it asks whether to start in Live mode (your real tenant) or Demo "
                  "mode (a fictional company, Contoso: nothing connects to Microsoft and nothing real changes). The window "
                  "title and the badge under the version number (green LIVE MODE, orange DEMO MODE) always show which one "
                  "you're in. Switch any time in Settings \u203a Live or Demo mode: the Workbench restarts in the other mode. "
                  "Each mode keeps its own accounts, cases, tasks and settings."),
            ("p", "Demo mode behaves like a real tenant: a change you make (give Full Access, block a sender, add a "
                  "group member, change a tenant setting...) shows up afterwards in the matching check or report, and "
                  "it's still there the next time you open the demo. To start over, click \u21ba Reset demo under the "
                  "DEMO MODE badge (or Settings \u203a Live or Demo mode \u203a Reset the demo). It puts the Contoso "
                  "tenant, cases, tasks and favorites back to how they were the first time, keeps your appearance and "
                  "window settings, and restarts the Workbench. Live mode is never touched."),
            ("h", "Back up and restore (export and import settings)"),
            ("p", "Settings \u203a Back up and restore \u203a Export settings saves one .wbsettings file with what you "
                  "tick: Accounts, Saved passwords, Favorites, Settings, and (off by default, because it can be very "
                  "large) Saved reports and Purge Wizard cases. Saved passwords and reports are only exported in a file "
                  "protected with a password you choose (at least 8 characters; it can't be recovered). Import settings "
                  "opens the file, asks for its password, and lets you tick what to bring in: Merge (recommended) adds "
                  "what's missing and asks before replacing an account that's already there; Replace swaps in the "
                  "file's versions and removes accounts that aren't in it. Imported passwords are locked to the new "
                  "Windows user. Microsoft sign-ins aren't in the file: sign in once on the new PC. The Workbench "
                  "restarts after an import. Export and import are for Live mode; the demo isn't included."),
            ("h", "Reset everything (Live)"),
            ("p", "Settings \u203a Reset everything (the red box at the bottom, Live mode only) puts the Workbench back to "
                  "how it was when first installed: every saved account and sign-in (including saved passwords), Favorites, "
                  "all settings, Purge Wizard cases, Tasks, saved reports and logs are deleted. Your appearance, splash "
                  "screen, console and window settings and the demo are kept; nothing in any tenant changes. You tick "
                  "\u201cI understand\u201d and type RESET to confirm, then the Workbench restarts. \u201cReset these "
                  "settings\u201d (next to Save settings) only resets the options on the Settings page."),
            ("h", "Which PowerShell the Workbench uses"),
            ("p", "The Workbench runs its commands in PowerShell that's already on your PC; it doesn't bring its own. It "
                  "works with both Windows PowerShell 5.1 (part of Windows, always there) and PowerShell 7 (a free "
                  "install). Settings \u203a PowerShell shows which one it's using and whether PowerShell 7 is installed. "
                  "Engine: Automatic uses 7 when it's installed and 5.1 otherwise; you can also pick one. To install 7, "
                  "run winget install Microsoft.PowerShell, then Console \u203a Restart sessions. SharePoint always uses Windows "
                  "PowerShell 5.1, because Microsoft's SharePoint module only works there. The modules it needs are "
                  "installed per PowerShell, so after switching, Accounts & Connect may offer to install them again. "
                  "Accounts & Connect \u203a PowerShell and the Exchange module \u203a Check for updates shows the "
                  "PowerShell and module versions in use, whether newer ones are out, and a button to install or update "
                  "PowerShell 7 (with winget; Windows may ask for admin rights)."),
            ("h", "Updating and uninstalling"),
            ("bullets", [
                "Settings \u203a Updates \u203a Check for updates looks at the release on GitHub. If there's a newer "
                "version, it offers to download the installer and run it; the Workbench closes while it installs.",
                "Installing a new version over the one you have only updates the app: accounts, favorites, settings, cases "
                "and saved reports stay. They live in %LOCALAPPDATA%\\Exchange Admin Workbench, not in the install folder.",
                "Uninstalling asks whether to also remove all your settings. No (the default) keeps everything for a "
                "reinstall. Yes deletes accounts and saved sign-ins, favorites, settings, cases, saved reports, logs "
                "and the demo.",
            ]),
            ("h", "Moving around"),
            ("bullets", [
                "Back: when you jump somewhere (from a Dashboard tile, Home, or another tool), a \u2039 Back to \u2026 button "
                "appears above the page. It takes you to where you were, as many steps back as you need.",
                "Each section remembers the sub-tab you last used, and the window reopens where and how big you left it.",
                "The Workbench opens on Home. To open where you left off, or on a page you choose (Reports, Dashboard, "
                "Entra ID ...), use Settings \u203a When the Workbench opens.",
                "The sidebar: your work at the top; Accounts & Connect, Console, Settings and Help at the bottom.",
                "The console (every command and its result, read-only) can sit under the pages (drag the divider to "
                "resize), open in its own window you can move and size anywhere (\u2197 Own window, or Settings \u203a "
                "Console), or be hidden. Show/Hide console in the status bar brings it back the way you last had it.",
                "The Workbench starts in light mode; choose Dark or System in Settings \u203a Appearance and it remembers.",
                "While it starts, a splash screen shows the version, Live or Demo mode and a progress bar while every "
                "section is prepared, so nothing hesitates when you start clicking. Settings \u203a Splash screen turns "
                "it off (the window then opens sooner and sections are prepared in the background) or switches its "
                "style between Blue and Match Appearance; Preview shows it.",
                "Closing the window while a job runs or users are purging asks first: keep it open to monitor, or exit "
                "anyway (Microsoft keeps going in the background).",
            ]),
            ("h", "Tasks, and what happens when you close the Workbench"),
            ("bullets", [
                "Tasks (sidebar, under Cases) lists what's running now with its progress, Open and Cancel; work "
                "Microsoft is still doing; and a history of everything that ran, with how long it took and how it ended. "
                "Double-click a history row to open the tool again. The Tasks button shows how many are in progress.",
                "Reports, checks and changes run in the Workbench's own hidden PowerShell sessions on this PC. Closing "
                "the Workbench stops them: the Workbench asks first and lists them with how far they got. Anything already "
                "changed stays changed (for example the first 120 of 470 mailboxes); the next time you open the Workbench "
                "it tells you, and Tasks shows exactly where each one stopped so you can run it again.",
                "Work Microsoft does by itself carries on after you close: an email search and deletion (Remove an email "
                "from mailboxes), Purge Wizard purges and retention policy deployment. Tasks checks the search and deletion "
                "status when you open it (or click Check now). Check now also re-measures each purge's DiscoveryHolds "
                "and moves it to Ready to re-add when it's near 0; the Workbench does that by itself every few hours "
                "while Exchange is signed in (Settings), and the Purge Wizard and Cases can refresh it too.",
                "On closing, each PowerShell session is signed out properly (Disconnect-ExchangeOnline, "
                "Disconnect-MgGraph, Disconnect-SPOService), which also removes the temporary files Exchange creates, and "
                "then ends. A \u201cClosing the Workbench\u201d window shows each session as it signs out and closes, and "
                "the app exits by itself when they're done (usually a few seconds). A session still in the middle of a "
                "command is ended. If it takes unusually long, a note and Exit now appear: keep waiting so everything closes "
                "properly, or click Exit now; otherwise it exits on its own (a countdown shows when).",
                "If Windows restarts, shuts down or signs you out while the Workbench is open (an overnight update, for "
                "example), it signs every session out at once in the few seconds Windows allows, saves your settings and "
                "marks anything running as interrupted. Windows' \u201cclosing apps\u201d screen may briefly show "
                "\u201cSigning out of Microsoft 365\u2026\u201d. A session that can't finish in time is simply ended, "
                "which is harmless: nothing stays signed in on Microsoft's side, and the sign-in just expires. Tasks "
                "shows what was interrupted the next time you open it, and logs\\shutdown.log records it.",
            ]),
            ("h", "Favorites"),
            ("bullets", [
                "Favorites (sidebar, under Dashboard) keeps the tools you use most in one place. Each account has its own "
                "list, so switching accounts switches the list; a new account starts with six suggested tools (Why can't "
                "this person sign in?, Why isn't this person getting email?, Reset password, Mailbox folder sizes, Message "
                "trace and Email quarantine). Settings \u203a Favorites can use one list for every account instead.",
                "To add one: click \u2606 Favorite at the top of any tool's page (then Add to Favorites), right-click a tool in a "
                "section's list, or click Add a favorite\u2026 on the Favorites page and search. The star turns gold "
                "(\u2605) for tools that are in your favorites.",
                "Add with these inputs (the star's menu on a tool page) saves what you typed, for example a message trace "
                "for one sender, under a name you choose, so it opens ready to go. Read-only tools saved this way get a "
                "\u25b6 Run button that runs them straight away. Passwords are never saved.",
                "On the Favorites page: drag a card by its \u22ee\u22ee handle to change the order, add headings (+ "
                "Heading\u2026) and move cards under them, rename or remove a card (\u22ef menu), copy another "
                "account's list (Copy from another account\u2026), or start over (Reset to suggested). Each card shows "
                "when you last ran it. Home shows your first twelve favorites as quick links.",
            ]),
            ("h", "Service health (is it us or Microsoft?)"),
            ("bullets", [
                "Service health (sidebar, bottom group) shows Microsoft 365 service status for the account you're signed "
                "in to: open incidents (red: users can't use something) and advisories (amber: limited problems, often "
                "with a workaround), each with its latest update, and the status of every service. It's the same "
                "information as Service health in the Microsoft 365 admin center, read through the Entra ID sign-in.",
                "While you're signed in to Entra ID, the Workbench checks every 15 minutes (Settings \u203a Service "
                "health) and the Health dot in the status bar turns amber or red when Exchange Online, Microsoft Entra, "
                "SharePoint, OneDrive, Teams, Purview, Defender for Office 365 or the Microsoft 365 suite has an open "
                "issue; a note pops up when it gets worse. Click the dot to open the page. Tick Watch every service to "
                "count every service. The Dashboard has a Service health issues tile too.",
                "Open in admin center and Microsoft public status open those pages in your browser. Microsoft public "
                "status works without signing in and shows big outages that affect everyone. If Microsoft moves either "
                "page, paste the new address in Settings \u203a Service health.",
                "It needs an admin role that can read service health (Global Reader, Service Support Administrator, any "
                "service administrator or Global Administrator) and the ServiceHealth.Read.All permission: the first "
                "Entra ID sign-in after this update asks you to accept it. If it says access denied, sign out of Entra "
                "ID (Accounts & Connect) and sign in again to accept it.",
            ]),
            ("h", "Long reports run in the background"),
            ("bullets", [
                "While a report or tool runs, its page shows a progress bar, how far along it is (for example \u201c120 of "
                "470: Ben Carter\u201d), the time so far and a Cancel button. The status bar at the bottom shows the same.",
                "You can keep using the Workbench meanwhile: open other sections and tools, and look at results. Exchange, "
                "Purview, Entra ID and SharePoint each have their own connection, so a long Exchange report doesn't hold up "
                "an Entra ID or SharePoint task: those run at the same time. A second task on the same connection waits its "
                "turn (its page says so) and starts by itself.",
                "When a task that took a while finishes and you're on another page, a note at the bottom right says so, "
                "with Open to go back to the results.",
                "Cancel stops a long report at the next mailbox or user. With several tasks running, the status bar's "
                "Cancel asks which one.",
            ]),
        ],
    },
    {
        "id": "accounts", "title": "Accounts and signing in", "image": "connect",
        "blocks": [
            ("p", "An account is one company (Microsoft 365 tenant). Add as many as you manage and switch between them from "
                  "the Account menu at the top of the sidebar. Signing in links the Workbench to that account's tenant automatically; "
                  "The Workbench then remembers the tenant's name and ID. Each account has its own retention-policy setting and its "
                  "own cases, so nothing mixes between companies."),
            ("h", "Which sign-ins you need"),
            ("p", "Signing in to Exchange Online is the only sign-in you need to start. Purview, Entra ID and SharePoint "
                  "have their own sign-ins: the first time you open a tool that needs one, the Workbench asks \u201cSign in "
                  "and continue?\u201d, signs you in, and then runs the tool by itself. Sign in to all connects all four at "
                  "once, and \u201cWhen I sign in, also connect\u201d makes the normal Sign in connect the ones you tick."),
            ("p", "Settings \u203a Sign-in at startup: stay signed out (the default), sign in to the account you used last, "
                  "or sign in as a particular account when you have more than one."),
            ("h", "Sign-in types"),
            ("bullets", [
                "Interactive (MFA), recommended: the Workbench saves the admin account. Each sign-in opens Microsoft's window for the "
                "password and MFA approval. Browser sign-in is the default; choose WAM if your organization requires it.",
                "Certificate (app-only): no prompts at all. Needs an Entra ID app registration with the Exchange.ManageAsApp "
                "permission, an Exchange administrator role assigned to the app, and its certificate in your certificate store.",
                "Saved password: only for admin accounts without MFA. Microsoft blocks saved passwords for MFA accounts. "
                "The password is encrypted with Windows DPAPI, so it only works for your Windows user on this PC.",
            ]),
            ("h", "Four sessions"),
            ("p", "Each Microsoft 365 service runs in its own background PowerShell session, so their modules never clash. "
                  "Connect only what you need from Accounts & Connect; the status bar shows each one."),
            ("bullets", [
                "Exchange Online: the main session (ExchangeOnlineManagement).",
                "Purview (Security & Compliance): opened with -EnableSearchOnlySession. Needed for the Purge Wizard, "
                "detecting retention policies, and Remove an email from mailboxes.",
                "Entra ID: Microsoft Graph (the small Microsoft.Graph.Authentication module). The first sign-in asks you to "
                "accept the permissions the Workbench uses; a Global Administrator may need to approve them once.",
                "SharePoint: the SharePoint Online Management Shell, which runs in Windows PowerShell 5.1. The admin "
                "address (https://<tenant>-admin.sharepoint.com) is worked out from your tenant, or set it on the account.",
            ]),
            ("p", "The first time you connect Entra ID or SharePoint, the Workbench offers to install its module for your "
                  "Windows user (no admin rights needed)."),
            ("p", "Sign in to all connects all four, one after another: ones already connected are skipped, and if one "
                  "fails the others still connect (you're told which). Under \u201cWhen I sign in (or at startup), also "
                  "connect\u201d, tick Purview, Entra ID and/or SharePoint so the normal Sign in button, and signing in "
                  "automatically when the Workbench starts, connect those too."),
        ],
    },
    {
        "id": "mailboxes", "title": "Mailboxes report", "image": None,
        "blocks": [
            ("p", "Look up one person with View details, or run the mailbox report for everyone. The report reads every "
                  "mailbox's size, item count, deleted-items size, quota, archive, last sign-in, forwarding and email addresses. "
                  "Filters apply instantly, without running anything again."),
            ("bullets", [
                "Largest mailboxes: enter a size in GB to show only mailboxes over it.",
                "Near quota: show mailboxes over a percent of their send quota.",
                "Inactive mailboxes: no sign-in for a number of days (good for finding license savings).",
                "Forwarding audit: every mailbox that forwards mail, including to outside addresses.",
                "Email addresses & aliases: everyone with extra addresses.",
                "Archive not enabled: candidates for turning the archive on.",
            ]),
            ("p", "The last report is kept for each account and shows again the next time you open the Workbench, with "
                  "\u201cReport as of\u201d and the date and time it was run (amber once it's a day old). Refresh report "
                  "runs it again and replaces it; until the new one has started arriving, the old one stays on screen, and "
                  "if a refresh is canceled the last complete report comes back. The latest report and the one before "
                  "it are kept per account; Compare with previous shows what changed between them. Exports are "
                  "separate files you keep."),
            ("p", "Export (Excel or CSV) saves what the filters show (or everything), with aliases in one column, one row per "
                  "address, or without aliases. Double-click a row for full details: permissions (Full Access, "
                  "Send As, Send on Behalf), auto-reply status, Recoverable Items and every address."),
        ],
    },
    {
        "id": "ri", "title": "Recoverable Items explained", "image": "recoverable-items",
        "blocks": [
            ("p", "Every mailbox has a hidden Recoverable Items folder with its own quota: 100 GB when the mailbox is under a "
                  "hold or retention policy, 30 GB otherwise. When it fills, Exchange blocks writes. The usual symptom is "
                  "“Something went wrong” when saving or dragging calendar items, even for a brand-new appointment."),
            ("p", "Under a retention policy, almost everything lands in the DiscoveryHolds subfolder, and nothing there can be "
                  "purged while the hold applies. An org-wide policy doesn't show on the mailbox itself, only in "
                  "Get-OrganizationConfig; the Workbench reads both and names the policy in the verdict."),
            ("h", "Reading the verdict"),
            ("bullets", [
                "Over quota (red): 100% or more. The user is blocked.",
                "Critical (orange) and Warning (yellow): above the thresholds set in Settings (90% and 75% by default).",
                "OK (green). Error (purple): the mailbox couldn't be read; the message says why.",
                "“held by” names what keeps the items: an org-wide retention policy, litigation hold, eDiscovery hold, "
                "retention label or delay hold.",
                "“excluded” means the mailbox shows a -mbx entry for that policy: the exclusion has reached it.",
            ]),
            ("p", "Check users reads full detail (folder breakdown and archive). Scan whole organization is a faster quick view "
                  "of every mailbox; select rows and click Full check for detail."),
        ],
    },
    {
        "id": "archive", "title": "Archive Fix", "image": None,
        "blocks": [
            ("p", "Archive Fix turns on the archive and auto-expanding archive, waits for the archive to become Active, then "
                  "starts the Managed Folder Assistant. The Default MRM Policy's “Recoverable Items 14 days move to "
                  "archive” tag then moves items out of Recoverable Items over the following days."),
            ("bullets", [
                "Auto-expanding archiving can't be turned off once it's on. Disable-Mailbox -Archive disconnects the archive "
                "and deletes it after 30 days, so leave it on.",
                "Archiving regular mail doesn't reduce Recoverable Items; they're separate quotas.",
                "Tell users not to delete mail to free space. Under a hold it goes straight into Recoverable Items.",
                "Start-ManagedFolderAssistant prints nothing when it works. Error 0x80040200 is temporary: the Workbench retries "
                "with the mailbox's ExchangeGuid (usually works right away) and waits between attempts.",
            ]),
            ("p", "Items in DiscoveryHolds move slowly or not at all while the hold applies. If DiscoveryHolds is most of the "
                  "space, use the Purge Wizard."),
        ],
    },
    {
        "id": "purge", "title": "Purge Wizard", "image": "holds",
        "blocks": [
            ("p", "The Purge Wizard clears DiscoveryHolds by briefly excluding the user from the retention policy."),
            ("steps", [
                "Add users: from Recoverable Items (Purge Wizard →), or type them in.",
                "Exclude from policy: the Workbench records each user's original settings, then adds everyone to the policy's "
                "exclusion list in one change, so the deployment restarts only once. You type PURGE to confirm.",
                "Check the policy: deployment takes a few hours, up to 24. Click Check policy status (on the Next step card, "
                "the toolbar, or the Policy step pill). The Policy badge at the top of the Next step card and the Retention "
                "policy box turn green and say Success when it's done; the users' rows then say “Excluded – policy ready” and "
                "the card shows Start purge. The Workbench also checks every 15 minutes while it's open. “Enabled (Error) "
                "– We're still processing” usually clears; wait the day, then Retry deployment.",
                "Start purge: removes the 30-day delay hold that excluding adds, then starts the Managed Folder Assistant.",
                "Monitor: click Refresh sizes once a day. Expect 1–2 days. Under about 90 GB, ask the user to test by "
                "dragging a calendar appointment. A case is marked Ready when DiscoveryHolds is at or below 1 GB.",
                "Re-add to policy: removes the exclusion and restores any setting that changed. Re-adding early stops the "
                "purge partway, so the Workbench asks you to type EARLY if a user isn't Ready.",
            ]),
            ("p", "The Refresh button at the top right does both checks at once: the policy status (when Purview is connected) "
                  "and every user's sizes."),
            ("h", "Nudge"),
            ("p", "Purging is done by Microsoft's Managed Folder Assistant, a background process that visits each mailbox on "
                  "its own schedule. If a user's DiscoveryHolds hasn't dropped for about 2 days, click Nudge: it starts the "
                  "assistant for those users again (the GUID form is used automatically if the address form fails with "
                  "0x80040200) and then refreshes their sizes. Nudge is safe to repeat, but give it a day between nudges."),
            ("h", "Clickable steps"),
            ("p", "The six step buttons under the Next step card (Add, Exclude, Policy, Purge, Monitor, Re-add) can be "
                  "clicked: each runs that step for the users at that stage, or only for the rows you select. The Steps row "
                  "under the user box has the same actions plus Nudge."),
            ("h", "Closing the app while purging"),
            ("p", "If you close the Workbench while users are purging or waiting for the policy, it asks whether to keep it "
                  "open. Microsoft continues the purge and the deployment without the app; the Workbench only monitors, "
                  "nudges and tells you when to re-add. Your progress is saved, so open the Purge Wizard and click Refresh "
                  "next time."),
            ("h", "Never shorten the retention period to free space"),
            ("p", "When a policy is set to delete items automatically, shortening its retention period permanently deletes "
                  "everything older than the new period across every mailbox, SharePoint site, OneDrive and group it covers."),
        ],
    },
    {
        "id": "cases", "title": "Cases and monitoring", "image": None,
        "blocks": [
            ("p", "Each user the Workbench works on gets a case: their stage, original settings, every action with its time, notes, "
                  "and a size history chart (Recoverable Items, DiscoveryHolds and archive deleted items). Every check of a "
                  "user with a case adds a point to the chart."),
            ("bullets", [
                "Stalled: an Archive Fix or purging case whose size hasn't dropped in 2 days (Settings). Try Nudge assistant.",
                "Change the stage by hand to adopt a case you started outside the Workbench, or to close one.",
                "While the Workbench is open and signed in it checks the policy deployment every 15 minutes for users waiting on it, "
                "and refreshes open cases every 6 hours.",
                "Export log saves one person's complete history as a text file.",
            ]),
        ],
    },
    {
        "id": "console", "title": "Console", "image": None,
        "blocks": [
            ("p", "The console panel shows each command as PS> in blue, results in normal text, warnings in yellow and errors "
                  "in red. Drag the bar above it to resize, or hide it from the status bar. The Console page shows the full "
                  "log and lets you type your own commands into the Exchange or Purview session."),
            ("p", "By default the console shows the main cmdlets the Workbench runs. Turn on “Show full scripts” to see "
                  "the exact script, including the helper code that formats results. A log file of each day's session is kept "
                  "in the Workbench's data folder (Console › Open log folder)."),
            ("h", "Export session commands"),
            ("p", "Console › Export session commands saves every command that ran since the Workbench started as a "
                  "PowerShell script (.ps1): either the short commands shown in the console, or the full scripts exactly as "
                  "they ran. Each block notes the time, the session (Exchange, Purview, Entra or SharePoint) and whether "
                  "it worked. Passwords are never included."),
        ],
    },
    {
        "id": "trouble", "title": "Troubleshooting", "image": None,
        "blocks": [
            ("bullets", [
                "The sign-in window doesn't appear: switch the account's sign-in window to the other option, or turn on "
                "Settings › Show the PowerShell windows, then Console › Restart sessions.",
                "“module isn't installed”: Accounts & Connect › Install / update.",
                "Signing in: Microsoft's sign-in window opens from a hidden PowerShell (for Entra ID, from the Windows "
                "account window, which Microsoft now requires), and the Workbench brings it to the front for you. If you still don't see it, look for it on the taskbar; Home shows \u23f3 Connecting\u2026 "
                "until you finish.",
                "A command seems stuck: Stop it (or Cancel in the status bar). If it hasn't stopped after 20 seconds, the "
                "Workbench closes that PowerShell session so nothing else queues behind it (the same happens when a command "
                "times out): sign in again on Accounts & Connect. Console \u203a Restart sessions restarts them all.",
                "Policy changes fail with PolicyDeploymentException: the change is usually saved. Use Retry deployment, or "
                "re-submit the policy in the Purview portal.",
                "Get-RetentionCompliancePolicy shows ExchangeLocation {} without -DistributionDetail; the Workbench always adds it.",
                "Saved password fails with an MFA error: that account needs MFA, so switch the account to Interactive.",
                "Something misbehaved and you want details: Console \u203a Open log folder. errors.log records any error "
                "from a button or timer (with the time), shutdown.log records Windows restarts while the Workbench was "
                "open, and each day's console is saved there too.",
                "A session expired after a long time open (a Conditional Access sign-in frequency policy, a password "
                "change, or the PC sleeping): the Workbench recognizes it and offers Reconnect, then runs the command again.",
            ]),
        ],
    },
]


def _known_issues_topic():
    from core.known_errors import ENTRIES
    how = {"auto": "fixed automatically", "ask": "the Workbench asks, then fixes it", "info": "advice only"}
    admin = [f"{e['title']} ({how.get(e['mode'] if e.get('action') else 'info')}). {e['cause']} Fix: {e['fix']}"
             for e in ENTRIES if e.get("audience") != "user"]
    users = [f"{e['title']}. {e['cause']} Fix: {e['fix']}"
             + (" In the Workbench: " + ", ".join(lbl for lbl, _ in e["tools"]) + "." if e.get("tools") else "")
             for e in ENTRIES if e.get("audience") == "user"]
    return {
        "id": "known", "title": "Known errors and automatic fixes", "nav": "Known errors & fixes", "image": None,
        "blocks": [
            ("p", "The Workbench keeps a database of real Exchange Online, Purview, Entra ID and SharePoint errors, collected "
                  "from the original Recoverable Items cleanup and from Microsoft and community troubleshooting articles. When "
                  "a command fails with one of them, a TIP line in the console explains it, and the step tries the known fix: "
                  "automatically when it's safe, or after asking when it changes a setting or signs in. "
                  "Settings > Known errors changes this."),
            ("p", "Paste any error into the search box on Home: bounce messages (NDRs such as 550 5.1.10), sign-in errors "
                  "(AADSTS codes), and messages from classic Outlook, new Outlook, Outlook on the web, Office, OneDrive and "
                  "Teams. A known error shows its cause and fix, with buttons for the Workbench tools that fix it. If the "
                  "Workbench has no tool for it, or nothing matches, Check the web opens your default browser with a search "
                  "for the error (email addresses, GUIDs, links, server and tenant names are removed first; choose Bing, "
                  "Google or DuckDuckGo in Settings \u203a Web search)."),
            ("h", "Errors the Workbench runs into"),
            ("bullets", admin),
            ("h", "Errors your users report"),
            ("bullets", users),
        ],
    }


def _all_tools_topic():
    """Every catalog tool by section, straight from core/tools_catalog.py (never out of date)."""
    from core.tools_catalog import CATEGORIES, TOOLS, RISKS
    blocks = [("p", "Every tool, by section, with its risk badge. The full pages (Mailboxes report, Recoverable Items, Archive "
                    "Fix, Purge Wizard) have their own topics.")]
    for c in CATEGORIES:
        blocks.append(("h", c["title"]))
        blocks.append(("bullets", [f"{t['title']} ({RISKS[t['risk']]['label']}): {t['summary']}" for t in TOOLS if t["cat"] == c["key"]]))
    return {"id": "tools", "title": "All tools", "image": None, "blocks": blocks}


TOPICS.insert(len(TOPICS) - 1, _all_tools_topic())
TOPICS.insert(len(TOPICS) - 1, _known_issues_topic())
