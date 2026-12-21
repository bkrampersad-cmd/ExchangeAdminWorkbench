# Exchange Admin Workbench

A Windows console for Exchange Online and Microsoft 365 administration, for one company or many. The Workbench runs Exchange Online, Entra ID (Microsoft Graph) and SharePoint PowerShell in the background and shows each command and its result as it works. It does more than report: from the same screen you can fix what a report finds, with a clear note on whether each change can be undone.

**171 tools in 9 sections** (including 36 reports you can export to Excel, PDF, Word or CSV), plus a Dashboard, Favorites, Service health, Cases, Tasks, and a database of 132 known errors with their fixes.

> 📥 **Download:** Grab the latest installer from the **[Releases](../../releases)** panel on the right.

## Features

- 📊 **Dashboard:** the whole tenant at a glance (mailboxes, suspicious rules, forwarding, quarantine, holds, unused and inactive mailboxes, key settings). Click any number to open the report behind it and fix what it finds.
- 📑 **Reports:** 36 ready-made reports (mailbox sizes and quota, employee directory, license summary, subscriptions and renewal dates, wasted licenses, inactive users, MFA status, admins, password age, groups and members, empty groups, forwarding, permissions, every email address, SharePoint and OneDrive storage) exported to **Excel, PDF, Word or CSV**.
- 🟢 **Checks (read-only):** mailbox sizes and quotas, Recoverable Items health, **all mailbox rules with suspicious rules flagged** (dot-named rules, external forwarding, hidden or deleted mail), mailbox and calendar permissions, forwarding, message trace, groups, out-of-office, mobile devices, holds, quarantine, unused and inactive mailboxes, shared mailbox licenses, **everything one person can access** (Full Access, Send As, Send on Behalf, shared mailboxes, access through groups, calendar delegates, groups they own), **who uses an email address or alias** (users, shared mailboxes, groups, contacts, deleted mailboxes), **email domain health** (MX, SPF, DKIM and DMARC for every domain) and a tenant overview.
- ✋ **Act on what you find:** delete or disable inbox rules, remove permissions, turn off forwarding, release quarantined mail, hide or convert unused mailboxes and more, straight from the report.
- 🔵 **Everyday Changes (can be undone):** Full Access, Send As, Send on Behalf, out-of-office, calendar sharing, aliases (see them first, then add or remove), group membership, address list, forwarding, convert to shared.
- 🟠 **Advanced Fixes:** Archive Fix, Purge Wizard (for full Recoverable Items), litigation hold, retention, recover deleted email, mailbox quota, offboarding a leaver, wiping a lost phone.
- 🔴 **Tenant-wide:** auto-expanding archiving, archives for everyone, deleted-item retention, external forwarding, auditing, block or allow senders, external sender tag, SMTP AUTH, POP/IMAP defaults, DKIM, outbound limits, calendar sharing.
- 🏢 **M365 Admin Center:** laid out like Microsoft's admin center: active users, contacts, guests, deleted users, teams & groups, shared mailboxes, licenses, domains and service health. Entries marked ↗ jump to the tool, and Back returns.
- 👤 **User and group details:** double-click a user for their account, sign-ins, licenses, groups, roles and MFA methods, with buttons that open Authentication methods, Require MFA re-register, Reset password, Offboard and more with them filled in. Double-click a group or team to add or remove members and owners.
- 🟪 **Teams Admin Center:** all teams, teams with no owner, members and owners, channels, teams a person is in, archive or unarchive, and create a team.
- 🟣 **Entra ID Admin Center:** users and groups, add users, reset passwords (random, set, or must-change), block sign-in, licenses, groups, MFA methods, Temporary Access Pass, sign-in log, guests, deleted users, and a one-pass compromised account response.
- 🟢 **SharePoint & OneDrive:** give a manager a leaver's OneDrive, site access and members, sharing, locks, storage, deleted sites.
- 📧 **Email quarantine & Restricted entities:** release mail (and allow the sender), block senders, and unblock users Microsoft stopped from sending.
- 🔁 **Licenses follow conversions:** converting to shared removes the license when it's safe; converting back asks which free license to use.
- 📜 **Export session commands:** save everything that ran as a PowerShell script.
- 🛡️ **Safe by design:** every tool shows whether it can be undone. Hard-to-undo actions need an "I understand" tick, and irreversible or tenant-wide ones also need a typed word.
- 💡 **Known-errors database:** 53 admin-side errors plus 79 common end-user errors (bounce messages, sign-in codes, classic and new Outlook, Outlook on the web, Office, OneDrive, Teams). Paste one into Home's search box for the cause, the fix and a button to the tool that fixes it, or Check the web. Safe fixes are applied automatically, and anything else asks first.
- 🔎 **"What are you looking to do?":** ask in plain English or paste an error message, and the Workbench points you to the right tool.
- ‹ **Back button** after jumping between pages, and a warning before closing while a purge is being monitored.
- 🏢 **Multiple companies:** save an admin account per tenant (MFA, certificate, or saved password for accounts without MFA) and switch with a click.
- ☰ **Cases** keep each person's history and size chart separate. The **Console** shows everything that ran, under the pages or in its own window.
- 🎭 **Live and Demo mode:** try everything on a fictional company first (changes stick, like a real tenant, and ↺ Reset demo starts it over), then switch to your real tenant in Settings.
- 🕘 **Saved reports and Compare:** whole-tenant reports are kept (encrypted) with their date, even after closing or updating, and Compare shows what was added, removed or changed since the run before, exportable to Excel.
- ⭐ **Favorites:** your most-used tools on one page, per account, with suggested starters, headings, drag to reorder, and saved inputs that open ready to run.
- 💼 **Back up and restore settings:** export your accounts, Favorites and settings (and optionally saved passwords, in a password-protected file, plus saved reports and cases) and import them on another PC or after a reinstall.
- 🔄 **Check for updates:** one click in Settings finds a newer release on GitHub, downloads it and runs the installer.
- 🧹 **Reset everything / clean uninstall:** Settings › Reset everything (type RESET) starts over like a fresh install; the uninstaller asks whether to remove all your settings too (No, keep them for a reinstall, is the default). Installing over an existing version only updates the app.
- 🚀 **Ready when it opens:** a splash screen shows progress while every section is prepared, so nothing hesitates once you start clicking.
- 🩺 **Service health:** is it us or Microsoft? Open Microsoft 365 incidents and advisories for your tenant, a status-bar dot checked every 15 minutes, and links to the admin center and Microsoft's public status page.
- ⏱️ **Tasks:** long reports show progress and run in the background while you keep working; Tasks lists what's running, what Microsoft is still doing, and every past task, including any stopped by closing the app.

## Requirements

- Windows 10 or 11
- Windows PowerShell 5.1 (built in) or PowerShell 7: it uses the one on your PC, PowerShell 7 when installed (Settings › PowerShell shows which). SharePoint always uses 5.1.
- The ExchangeOnlineManagement module (the Workbench installs it for you); Microsoft.Graph.Authentication and the SharePoint Online Management Shell for the admin centers and SharePoint (installed when you first connect them)
- An Exchange administrator account, plus a Compliance administrator for retention policies, and User/License/SharePoint administrator roles for those sections

## License

The source is published so admins can see exactly what the app does. It isn't open source; see [LICENSE.md](LICENSE.md).

Free to use and share as unmodified copies. You may read the code, but not modify it, copy it into other projects, decompile the program (including with AI tools), or charge for it, without permission. Bug reports and suggestions are welcome as GitHub Issues; code contributions aren't accepted (see [CONTRIBUTING.md](CONTRIBUTING.md)).

© 2026 Beeran Rampersad. All rights reserved.
