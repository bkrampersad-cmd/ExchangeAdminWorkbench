"""Known Exchange Online / Purview errors and their fixes.

Each entry was collected from real cases (the first Recoverable Items cleanup) and
Microsoft / community documentation (see "source"). When a command fails,
The Workbench matches the error text against these patterns:

  - The console shows a tip with the cause and fix (Engine.log -> tip_for()).
  - If the entry has an "action" and the failing step knows how to perform it,
    The Workbench either tries it automatically ("auto") or asks first ("ask"),
    depending on the entry's mode and the user's Settings choice.

Modes: "auto" = safe, changes nothing beyond retrying a different way.
       "ask"  = changes a setting, signs in, or can't be undone.
       "info" = advice only; the Workbench can't fix it for you.

Add new entries at the end. Patterns are case-insensitive regular expressions.
"""

import re

ENTRIES = [
    # ---------------------------------------------------------------- sign-in
    {
        "id": "wam_window_handle",
        "title": "Sign-in window couldn't open (WAM window handle)",
        "patterns": [r"window handle must be configured", r"msal-net-wam", r"parent-window-handles",
                     r"0xffffffff80070520", r"logon session does not exist"],
        "ops": ["connect"],
        "cause": "Since module 3.7 the Windows sign-in broker (WAM) needs a parent window, and the background "
                 "session doesn't always provide one.",
        "fix": "Sign in with the browser instead (-DisableWAM, module 3.7.2 or later).",
        "action": "use_browser_signin", "mode": "auto",
        "source": "https://learn.microsoft.com/powershell/exchange/connect-to-exchange-online-powershell",
    },
    {
        "id": "msal_assembly_conflict",
        "title": "Sign-in library conflict (Microsoft.Identity.Client)",
        "patterns": [r"could not load file or assembly '?microsoft\.identity\.client", r"system\.identitymodel\.tokens\.jwt",
                     r"method not found.*withlogging", r"microsoft\.identity\.client.*0x80131621"],
        "ops": None,
        "cause": "Another Microsoft 365 module (Graph, Teams, PnP, Az) loaded a different version of the sign-in "
                 "library into the same PowerShell process.",
        "fix": "Start a fresh PowerShell session (The Workbench uses -NoProfile, so only the Exchange module loads) and sign in again.",
        "action": "fresh_session", "mode": "auto",
        "source": "https://office365itpros.com/2025/09/24/assembly-clash-microsoft-365-ps/",
    },
    {
        "id": "banner_null_reference",
        "title": "Connect failed while loading the banner",
        "patterns": [r"object reference not set to an instance of an object"],
        "ops": ["connect"],
        "cause": "A known module bug: the sign-in succeeds, then fetching the welcome banner fails.",
        "fix": "Connect with -ShowBanner:$false (The Workbench always does) and update the module if it keeps happening.",
        "action": "fresh_session", "mode": "auto",
        "source": "https://learn.microsoft.com/en-us/answers/questions/5605268/connect-exchangeonline-in-azure-shell-not-possible",
    },
    {
        "id": "mfa_required_password",
        "title": "Saved password rejected: account requires MFA",
        "patterns": [r"aadsts50076", r"aadsts50079", r"aadsts50158", r"multi-factor authentication",
                     r"you must use multi-factor"],
        "ops": ["connect"],
        "cause": "Microsoft doesn't allow password-only sign-in for accounts that use MFA.",
        "fix": "Edit the account and switch its sign-in type to Interactive (MFA), or use Certificate sign-in.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/powershell/exchange/connect-to-exchange-online-powershell",
    },
    {
        "id": "session_expired",
        "title": "Session expired or signed out",
        "patterns": [r"\bunauthori[sz]ed\b", r"token (has )?expired", r"access token.*expired", r"failed to acquire token silently",
                     r"refresh token.*expired", r"please (run|call) connect-exchangeonline", r"session.*(is not available|has been closed|broken)",
                     r"no valid connection", r"you must call the connect-exchangeonline"],
        "ops": None,
        "cause": "The Exchange Online session ended (tokens expire, your role activation changed, or the network dropped).",
        "fix": "Sign in again, then repeat the command.",
        "action": "reconnect", "mode": "ask",
        "source": "https://techcommunity.microsoft.com/blog/itopstalkblog/powershell-error-failed-to-acquire-token-silently/1624483",
    },
    {
        "id": "cmdlet_not_found_purview",
        "title": "Retention cmdlet not found: Purview isn't connected",
        "patterns": [r"(get|set|new)-retentioncompliance(policy|rule).*is not recognized",
                     r"'(get|set)-retentioncompliance\w*' is not recognized"],
        "ops": None,
        "cause": "Retention-policy cmdlets live in the Purview (Security & Compliance) session, not Exchange Online.",
        "fix": "Connect Purview with -EnableSearchOnlySession.",
        "action": "connect_purview", "mode": "ask",
        "source": "https://learn.microsoft.com/powershell/module/exchange/Set-RetentionCompliancePolicy",
    },
    {
        "id": "cmdlet_not_found_role",
        "title": "Cmdlet not available to this account",
        "patterns": [r"is not recognized as (the name of )?a cmdlet", r"commandnotfoundexception"],
        "ops": None,
        "cause": "Either the session isn't signed in, or your admin account doesn't have the Exchange role that "
                 "includes this cmdlet (for example Start-ManagedFolderAssistant needs the Mail Recipients / "
                 "Retention Management roles).",
        "fix": "Sign in again. If it still fails, add the account to Organization Management or Recipient Management "
               "in the Exchange admin center, then sign out and back in.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/en-us/answers/questions/5870041/start-managedfolderassistant-not-available-in-exch",
    },
    {
        "id": "access_denied_role",
        "title": "Access denied: missing admin role",
        "patterns": [r"access (is )?denied", r"isn't authorized", r"is not authorized", r"insufficient (privileges|permissions)",
                     r"operationnotallowed", r"you don't have (sufficient )?permissions"],
        "ops": None,
        "cause": "The signed-in account lacks the role this change needs, or a Privileged Identity Management "
                 "role activation expired.",
        "fix": "Activate or assign the role (Exchange Administrator, or Compliance Administrator for retention policies), "
               "then sign out and back in so the session picks it up.",
        "action": None, "mode": "info",
        "source": "https://techcommunity.microsoft.com/blog/exchange/final-deprecation-of-classic-exchange-admin-center-eac-in-exchange-online/3842424",
    },
    # ---------------------------------------------------------------- module
    {
        "id": "module_too_old",
        "title": "ExchangeOnlineManagement module is too old",
        "patterns": [r"parameter cannot be found that matches parameter name '(enablesearchonlysession|disablewam)'",
                     r"a parameter cannot be found.*(enablesearchonlysession|disablewam)"],
        "ops": None,
        "cause": "-EnableSearchOnlySession needs module 3.9.0+ (required for retention cmdlets since April 30, 2026) "
                 "and -DisableWAM needs 3.7.2+.",
        "fix": "Update the module (Accounts & Connect > Install / update), then restart sessions.",
        "action": "update_module", "mode": "ask",
        "source": "https://mc.merill.net/message/MC1213770",
    },
    {
        "id": "nuget_untrusted",
        "title": "Module install blocked (NuGet / untrusted gallery / signature)",
        "patterns": [r"nuget provider is required", r"unable to find package provider 'nuget'", r"untrusted repository",
                     r"unable to resolve package source", r"authenticode signature .* is not valid",
                     r"no match was found for the specified search criteria"],
        "ops": ["install_module"],
        "cause": "Older PowerShellGet needs the NuGet provider and a trusted PSGallery; some PowerShell 7 builds reject "
                 "the module's signature through Install-Module.",
        "fix": "Install with Install-PSResource (PowerShell 7.4+), or install the NuGet provider and trust PSGallery for "
               "your user, then try again.",
        "action": "install_alternative", "mode": "ask",
        "source": "https://techcommunity.microsoft.com/discussions/windowspowershell/powershell-error-when-using-install-module/4371626",
    },
    {
        "id": "scripts_disabled",
        "title": "Running scripts is disabled (execution policy)",
        "patterns": [r"running scripts is disabled", r"cannot be loaded because running scripts",
                     r"execution polic(y|ies)"],
        "ops": None,
        "cause": "A Group Policy execution policy overrides the Workbench's -ExecutionPolicy Bypass.",
        "fix": "Ask your IT/security admin to allow RemoteSigned for your user, or run the Workbench on a PC without that policy.",
        "action": None, "mode": "info",
        "source": "https://techcommunity.microsoft.com/discussions/exchange_general/problem-with-exchange-online-powershell/2005475",
    },
    # ---------------------------------------------------------------- identity
    {
        "id": "ambiguous_identity",
        "title": "Address matches more than one object",
        "patterns": [r"matches multiple entries", r"multiple recipients matching the identity",
                     r"managementobjectambiguousexception", r"specify a unique value"],
        "ops": None,
        "cause": "Exchange searches name, alias and addresses, so a duplicate or soft-deleted object can match too.",
        "fix": "Use the mailbox's ExchangeGuid, which is always unique.",
        "action": "use_guid", "mode": "auto",
        "source": "https://learn.microsoft.com/en-us/exchange/troubleshoot/move-mailboxes/migration-fails-multiple-entries-error",
    },
    {
        "id": "not_found",
        "title": "Mailbox not found",
        "patterns": [r"couldn't be found on", r"couldn't find (object|the object)", r"object '.*' couldn't be found",
                     r"managementobjectnotfoundexception"],
        "ops": None,
        "cause": "The address is misspelled, belongs to a different tenant, is a contact/user without a mailbox, or the "
                 "mailbox was deleted.",
        "fix": "Check the spelling and that you're signed in to the right account. Look the person up on the Mailboxes tab.",
        "action": None, "mode": "info",
        "source": "https://techcommunity.microsoft.com/t5/microsoft-365/adding-to-distribution-list/td-p/3037611",
    },
    # ---------------------------------------------------------------- throttling / transient
    {
        "id": "throttled",
        "title": "Exchange Online is throttling requests",
        "patterns": [r"server ?busy", r"too many requests", r"\b429\b", r"throttl", r"temporarily unavailable",
                     r"the operation has timed out", r"service unavailable", r"\b503\b"],
        "ops": None,
        "cause": "Microsoft slows down or rejects bursts of commands to protect the service.",
        "fix": "Wait a little and try again. Large scans go in smaller batches (Settings > mailboxes per command).",
        "action": "wait_retry", "mode": "auto",
        "source": "https://support.microsoft.com/help/2881759",
    },
    {
        "id": "micro_delay",
        "title": "Micro delay applied (throttling warning)",
        "patterns": [r"micro delay applied"],
        "ops": None,
        "cause": "Exchange Online added a short delay because many commands ran quickly. It's a warning, not an error.",
        "fix": "Nothing to do; the command still runs. For very large tenants, lower the batch size in Settings.",
        "action": None, "mode": "info",
        "source": "https://support.microsoft.com/help/2881759",
    },
    # ---------------------------------------------------------------- managed folder assistant
    {
        "id": "mfa_rpc",
        "title": "Managed Folder Assistant RPC error (0x80040200)",
        "patterns": [r"0x80040200", r"-2147220992", r"-2147220989", r"elchighpriorityassistant", r"mailbox assistants? service",
                     r"error from rpc is", r"startelcassistant"],
        "ops": ["mfa"],
        "cause": "A temporary error locating the mailbox for the assistant. Common, and usually fixed by using the GUID.",
        "fix": "Use the mailbox's GUID instead of the address (usually works right away), then wait and retry. As a "
               "third option the Workbench tries the primary GUID from Get-MailboxLocation.",
        "action": "mfa_alternates", "mode": "auto",
        "source": "https://learn.microsoft.com/en-us/archive/blogs/timmcmic/office-365-start-managedfolderassistant-in-office-365",
    },
    {
        "id": "mfa_primary_full",
        "title": "Assistant runs but nothing moves (primary mailbox nearly full)",
        "patterns": [r"primary mailbox.*(full|quota)", r"mailbox is full"],
        "ops": None,
        "cause": "Admins report the assistant doesn't process a mailbox whose primary store is above roughly 85–95% of quota.",
        "fix": "Free some space in the primary mailbox (or raise its quota), then start the assistant again.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/en-us/answers/a/8325574",
    },
    # ---------------------------------------------------------------- archive
    {
        "id": "autoexpand_org",
        "title": "Auto-expanding archive must be enabled for the organization",
        "patterns": [r"auto-?expanding archiv\w* (is not|isn't) enabled", r"set-organizationconfig -autoexpandingarchive",
                     r"autoexpandingarchive.*organization"],
        "ops": ["autoexpand"],
        "cause": "Hybrid tenants (and some configurations) can only turn on auto-expanding archiving organization-wide.",
        "fix": "Run Set-OrganizationConfig -AutoExpandingArchive. This applies to every mailbox and can't be turned off.",
        "action": "org_autoexpand", "mode": "ask",
        "source": "https://learn.microsoft.com/purview/enable-autoexpanding-archiving",
    },
    {
        "id": "disabled_archive",
        "title": "A previously disabled archive is in the way",
        "patterns": [r"removedisabledarchive", r"disabled archive", r"archive.*disabled more than 30 days"],
        "ops": ["archive"],
        "cause": "The mailbox had an archive that was disabled more than 30 days ago, so it can't be reconnected.",
        "fix": "Run Set-Mailbox -RemoveDisabledArchive, then enable the archive again. The old archive's contents are "
               "already gone after 30 days.",
        "action": "remove_disabled_archive", "mode": "ask",
        "source": "https://learn.microsoft.com/purview/enable-archive-mailboxes",
    },
    {
        "id": "archive_move_pending",
        "title": "Mailbox is being moved",
        "patterns": [r"can't enable or disable an archive while the mailbox is being moved", r"has move status",
                     r"useralreadybeingmigratedexception", r"already has a pending request"],
        "ops": None,
        "cause": "Microsoft is moving the mailbox between servers (an internal datacenter move).",
        "fix": "Wait a few hours and run Archive Fix again; the move finishes on its own.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/en-us/microsoft-365/troubleshoot/archive-mailboxes/enable-disable-issue",
    },
    {
        "id": "disconnect_receipts",
        "title": "Archive blocked by an old on-premises archive",
        "patterns": [r"missingdisconnectreceiptsexception", r"disconnect of shard"],
        "ops": ["archive"],
        "cause": "The mailbox was migrated from on-premises Exchange where it had an archive.",
        "fix": "Disable the archive on-premises, run directory sync, then enable it in Exchange Online. Often needs Microsoft support.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/en-ca/answers/questions/5216573/enable-mailbox-archive-problem",
    },
    # ---------------------------------------------------------------- retention policy
    {
        "id": "search_only_session",
        "title": "Policy change needs the search-only Purview session",
        "patterns": [r"enablesearchonlysession", r"policydeploymentexception", r"failed to be deployed"],
        "ops": None,
        "cause": "Since 2026 retention (Data Lifecycle Management) cmdlets require Connect-IPPSSession "
                 "-EnableSearchOnlySession. Without it the change saves but doesn't deploy.",
        "fix": "Reconnect Purview with -EnableSearchOnlySession (The Workbench's default), then Retry deployment.",
        "action": "reconnect_purview", "mode": "auto",
        "source": "https://michev.info/blog/post/7291/psa-more-cmdlets-require-connecting-to-the-scc-endpoint-via-the-enablesearchonlysession-switch",
    },
    {
        "id": "policy_pending",
        "title": "Policy is still deploying",
        "patterns": [r"distributionstatus\W+pending", r"policy.*(is|still) pending", r"wait until the policy status is no longer"],
        "ops": None,
        "cause": "Microsoft says to wait until a policy is no longer Pending before changing it again; every change restarts deployment.",
        "fix": "Wait for Success (a few hours, up to 24), then make the next change.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/en-us/microsoft-365/troubleshoot/retention/identify-errors-in-retention-and-retention-label-policies",
    },
    {
        "id": "policy_distribution_error",
        "title": "Policy deployment error",
        "patterns": [r"policysynctimeout", r"policynotifyerror", r"distributionstatus\W+error", r"still processing your policy",
                     r"something went wrong.*policy"],
        "ops": ["policy"],
        "cause": "Deployment didn't finish (sync timeout or a notification error). “We're still processing your policy” "
                 "usually clears on its own.",
        "fix": "Wait a few hours (two hours or more for PolicySyncTimeout), then Retry deployment.",
        "action": "retry_distribution", "mode": "ask",
        "source": "https://learn.microsoft.com/en-us/troubleshoot/microsoft-365/purview/retention/resolve-errors-in-retention-and-retention-label-policies",
    },
    {
        "id": "recipient_not_found_policy",
        "title": "Policy location not found",
        "patterns": [r"recipient not found", r"the location is ambiguous"],
        "ops": ["policy"],
        "cause": "A location or exception in the policy points at something that no longer exists or matches more than one object.",
        "fix": "Open the policy in the Purview portal, remove the bad location, and retry deployment.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/en-us/troubleshoot/microsoft-365/purview/retention/resolve-errors-in-retention-and-retention-label-policies",
    },
    {
        "id": "delay_hold_still_on",
        "title": "Delay hold keeps items after the exclusion",
        "patterns": [r"delayholdapplied\W+true", r"delayreleaseholdapplied\W+true"],
        "ops": None,
        "cause": "Removing a hold adds a 30-day delay hold, and the assistant re-applies it if it runs before the hold is removed.",
        "fix": "Run Set-Mailbox -RemoveDelayHoldApplied (and -RemoveDelayReleaseHoldApplied), then start the assistant. "
               "The Purge Wizard does both.",
        "action": None, "mode": "info",
        "source": "https://techcommunity.microsoft.com/discussions/microsoft-365/litigationhold-delayholdapplied-and-managed-folder-assistant/4479298",
    },
    # ---------------------------------------------------------------- Entra ID (Microsoft Graph), added 1.3.0
    {
        "id": "graph_consent",
        "title": "Entra ID sign-in needs admin approval (consent)",
        "patterns": [r"aadsts65001", r"aadsts90094", r"need admin approval", r"admin consent", r"consent_required"],
        "ops": ["connect_graph"],
        "cause": "The first time anyone uses Microsoft Graph PowerShell in a tenant, a Global Administrator has to approve "
                 "the “Microsoft Graph Command Line Tools” app and the permissions the Workbench asks for.",
        "fix": "Sign in once as a Global Administrator and tick “Consent on behalf of your organization”, then connect again.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/powershell/microsoftgraph/authentication-commands",
    },
    {
        "id": "graph_denied",
        "title": "Not allowed in Entra ID (insufficient privileges)",
        "patterns": [r"authorization_requestdenied", r"insufficient privileges to complete the operation", r"403 \(forbidden\)",
                     r"accessdenied"],
        "ops": None,
        "cause": "Your admin role doesn't cover this change (for example a User Administrator can't reset another "
                 "administrator's password), or the permission wasn't consented when you signed in.",
        "fix": "Use an account with the right role (User, License, Groups or Privileged Authentication Administrator), "
               "then reconnect Entra ID so the new permissions are picked up.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/entra/identity/role-based-access-control/privileged-roles-permissions",
    },
    {
        "id": "graph_usage_location",
        "title": "License needs a usage location",
        "patterns": [r"invalid usage location", r"usagelocation", r"usage location"],
        "ops": None,
        "cause": "A license can only be assigned when the user has a usage location (country).",
        "fix": "Fill in Usage location on the tool (for example US). The Workbench sets it before assigning the license.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/graph/api/user-assignlicense",
    },
    {
        "id": "graph_no_licenses_left",
        "title": "No licenses left to assign",
        "patterns": [r"does not have any available licenses", r"countviolation", r"license.*not available"],
        "ops": None,
        "cause": "Every license of that type is already assigned.",
        "fix": "Remove the license from someone who doesn't need it (for example a converted shared mailbox under 50 GB) "
               "or buy more. Entra ID Admin Center › Licenses shows what's free.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/microsoft-365/commerce/licenses/buy-licenses",
    },
    {
        "id": "graph_synced_user",
        "title": "User is synced from on-premises Active Directory",
        "patterns": [r"on-premises mastered directory sync", r"onpremisessyncenabled", r"synchronized from on-premises"],
        "ops": None,
        "cause": "This user comes from your on-premises Active Directory, so names, addresses and (usually) passwords "
                 "must be changed there and synced.",
        "fix": "Make the change in Active Directory Users and Computers, then wait for the next sync (or run a delta sync).",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/entra/identity/hybrid/connect/how-to-connect-sync-whatis",
    },
    {
        "id": "graph_password_policy",
        "title": "Password doesn't meet the policy",
        "patterns": [r"password does not comply", r"passwordprofile", r"password complexity", r"password.*too short",
                     r"passwordbanned"],
        "ops": None,
        "cause": "Entra ID requires at least 8 characters with three of: upper case, lower case, numbers, symbols, and "
                 "bans common passwords.",
        "fix": "Use Random (the Workbench makes a 16-character password) or choose a longer, less common one.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/entra/identity/authentication/concept-password-ban-bad",
    },
    {
        "id": "graph_premium_required",
        "title": "This report needs Entra ID P1",
        "patterns": [r"neither tenant is b2c or tenant doesn't have premium license", r"requires.*premium",
                     r"aad premium", r"authentication_requestfromnonpremiumtenantorb2ctenant"],
        "ops": None,
        "cause": "Sign-in logs, last sign-in dates and the MFA registration report need Entra ID P1 (included in "
                 "Microsoft 365 Business Premium and E3/E5).",
        "fix": "Use the Exchange checks instead (Unused mailboxes, Audit log search), or add Entra ID P1.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/graph/api/resources/signin",
    },
    {
        "id": "graph_module_missing",
        "title": "Microsoft Graph module missing or broken",
        "patterns": [r"connect-mggraph.*not recognized", r"invoke-mggraphrequest.*not recognized",
                     r"microsoft\.graph\.authentication.*(not found|could not be loaded)"],
        "ops": ["connect_graph"],
        "cause": "The Microsoft.Graph.Authentication module isn't installed for this Windows user, or an older copy is damaged.",
        "fix": "Install or update it (the Workbench offers to). It runs in its own PowerShell process, so it doesn't "
               "clash with the Exchange module.",
        "action": "update_module", "mode": "ask",
        "source": "https://learn.microsoft.com/powershell/microsoftgraph/installation",
    },
    # ---------------------------------------------------------------- SharePoint / OneDrive, added 1.3.0
    {
        "id": "spo_connect_failed",
        "title": "Couldn't connect to SharePoint Online",
        "patterns": [r"could not connect to sharepoint online", r"no valid oauth 2\.0 authentication session",
                     r"\(400\) bad request", r"the remote server returned an error: \(403\)"],
        "ops": ["connect_spo"],
        "cause": "Usually the admin URL is wrong (it must be https://<tenant>-admin.sharepoint.com), the account isn't a "
                 "SharePoint Administrator, or the module is old and can't do modern sign-in.",
        "fix": "Check the SharePoint admin URL on the account, use a SharePoint or Global Administrator, and update "
               "Microsoft.Online.SharePoint.PowerShell. The Workbench retries once in a fresh session.",
        "action": "fresh_session", "mode": "auto",
        "source": "https://learn.microsoft.com/sharepoint/troubleshoot/administration/connect-sposervice-error",
    },
    {
        "id": "spo_ps7",
        "title": "SharePoint module loaded in PowerShell 7",
        "patterns": [r"could not load type 'microsoft\.sharepoint", r"microsoft\.sharepoint\.client.*could not load",
                     r"usewindowspowershell"],
        "ops": None,
        "cause": "The SharePoint Online Management Shell only works in Windows PowerShell 5.1.",
        "fix": "The Workbench always runs SharePoint in Windows PowerShell 5.1. If you see this in your own scripts, use "
               "powershell.exe or Import-Module -UseWindowsPowerShell.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/powershell/sharepoint/sharepoint-online/connect-sharepoint-online",
    },
    # ---------------------------------------------------------------- Mail protection, added 1.3.0
    {
        "id": "unblock_limit",
        "title": "Unblock limit reached for this sender",
        "patterns": [r"unblock limit", r"exceeded.*unblock", r"contact microsoft support to unblock"],
        "ops": None,
        "cause": "Microsoft limits how many times a restricted account can be unblocked in a period.",
        "fix": "Open a Microsoft support request from the admin center. Make sure the account is secured first "
               "(password reset, MFA, no forwarding rules).",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/powershell/module/exchange/Remove-BlockedSenderAddress",
    },
    {
        "id": "allow_entry_not_allowed",
        "title": "Can't allow this sender (phishing or malware verdict)",
        "patterns": [r"high confidence phish.*allow", r"cannot.*allow.*(malware|high confidence)", r"allow entries.*not supported",
                     r"allowsender.*not"],
        "ops": None,
        "cause": "Microsoft doesn't let admins create allow entries for messages marked malware or high-confidence phishing.",
        "fix": "Release the message without Allow, then submit it to Microsoft as “Should not have been blocked” "
               "(Defender portal › Submissions). That creates the allow entry if Microsoft agrees.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/defender-office-365/tenant-allow-block-list-about",
    },
    {
        "id": "mobile_device_limit",
        "title": "Too many mobile device partnerships",
        "patterns": [r"partnerships out of the maximum", r"maximum.*device partnership", r"too many devices"],
        "ops": None,
        "cause": "A mailbox can have up to 100 mobile device partnerships; old phones and reinstalls count until removed.",
        "fix": "Everyday Changes › Clean up old mobile devices removes partnerships that haven't synced in a while "
               "(no wipe).",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/powershell/module/exchange/remove-mobiledevice",
    },
    # ---------------------------------------------------------------- more pasted-error coverage, added 1.3.0
    {
        "id": "graph_not_found",
        "title": "User or object not found in Entra ID",
        "patterns": [r"request_resourcenotfound", r"resource '.*' does not exist or one of its queried reference-property objects",
                     r"resource .* does not exist"],
        "ops": None,
        "cause": "The sign-in name is misspelled, the user was deleted, or it's a guest (guests' sign-in names contain #EXT#).",
        "fix": "Check the address in Entra ID Admin Center › Users (search by name). Deleted users are under Entra ID Admin Center › Deleted users.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/graph/errors",
    },
    {
        "id": "graph_already_member",
        "title": "Already a member of the group",
        "patterns": [r"one or more added object references already exist", r"added object references already exist"],
        "ops": None,
        "cause": "The user is already in that group, so there's nothing to add.",
        "fix": "Nothing to do. Entra ID Admin Center › Groups a user is in shows their groups.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/graph/api/group-post-members",
    },
    {
        "id": "graph_mail_enabled_group",
        "title": "Distribution lists can't be changed through Entra ID",
        "patterns": [r"cannot update a mail-enabled security groups? and or distribution list", r"mail-enabled security group.*distribution list"],
        "ops": None,
        "cause": "Microsoft only lets Exchange change distribution lists and mail-enabled security groups.",
        "fix": "Use Everyday Changes › Group membership (Exchange) for those groups.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/graph/api/resources/groups-overview",
    },
    {
        "id": "graph_token_expired",
        "title": "Entra ID sign-in expired",
        "patterns": [r"invalidauthenticationtoken", r"access token has expired or is not yet valid", r"lifetime validation failed, the token is expired",
                     r"authentication needed\. please call connect-mggraph"],
        "ops": None,
        "cause": "The Microsoft Graph sign-in token expired (usually after about an hour of no use) or was revoked.",
        "fix": "Connect Entra ID again (Accounts & Connect). The Workbench signs in again and retries when it can.",
        "action": "reconnect", "mode": "ask",
        "source": "https://learn.microsoft.com/powershell/microsoftgraph/troubleshooting",
    },
    {
        "id": "graph_tap_disabled",
        "title": "Temporary Access Pass isn't turned on",
        "patterns": [r"temporary ?access ?pass.*(not enabled|disabled|policy|not allowed)", r"temporaryaccesspass.*(policy|disabled)"],
        "ops": None,
        "cause": "Temporary Access Pass has to be enabled for the user in Entra ID Admin Center › Authentication methods › Policies.",
        "fix": "Enable Temporary Access Pass in the Entra admin center (Protection › Authentication methods), or use "
               "Require MFA re-register instead.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/entra/identity/authentication/howto-authentication-temporary-access-pass",
    },
    {
        "id": "graph_default_method",
        "title": "Can't remove the default sign-in method yet",
        "patterns": [r"default.{0,40}(method|authentication).{0,40}(cannot|can't|could not) be (deleted|removed)",
                     r"(cannot|can't) (delete|remove) .{0,30}default", r"phone.{0,40}default.{0,40}(delete|remove)"],
        "ops": None,
        "cause": "Entra won't delete the method that's the user's default while other methods depend on it.",
        "fix": "Use Require MFA re-register (it removes the other methods first and the main mobile number last), or "
               "remove the other methods first in MFA methods.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/graph/api/resources/authenticationmethods-overview",
    },
    {
        "id": "spo_wrong_admin_url",
        "title": "That isn't the SharePoint admin address",
        "patterns": [r"current site is not a tenant administration site", r"not a tenant administration site"],
        "ops": None,
        "cause": "Connect-SPOService needs the admin site (https://<tenant>-admin.sharepoint.com), not a normal site or OneDrive address.",
        "fix": "Edit the account and set SharePoint admin URL to https://<tenant>-admin.sharepoint.com (or clear it so the "
               "Workbench works it out), then Connect SharePoint again.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/powershell/sharepoint/sharepoint-online/connect-sharepoint-online",
    },
    {
        "id": "spo_access_denied",
        "title": "Not allowed in SharePoint",
        "patterns": [r"access denied\. you do not have permission to perform this action or access this resource",
                     r"unauthorizedaccessexception.*sharepoint", r"attempted to perform an unauthorized operation"],
        "ops": None,
        "cause": "The account isn't a SharePoint Administrator (or Global Administrator), or the site is locked (No access).",
        "fix": "Sign in with a SharePoint or Global Administrator. Locked sites: SharePoint › Lock or unlock a site › Unlock.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/sharepoint/sharepoint-admin-role",
    },
    {
        "id": "spo_site_not_found",
        "title": "Site or OneDrive not found",
        "patterns": [r"cannot get site", r"cannot find site", r"site .* (doesn't|does not) exist", r"no onedrive found"],
        "ops": None,
        "cause": "The address is wrong, the site was deleted, or the user never opened OneDrive (it's created on first use).",
        "fix": "Check SharePoint sites / OneDrive sizes for the right address, and Deleted sites & OneDrives to restore one. "
               "To create a OneDrive in advance, run Request-SPOPersonalSite -UserEmails user@domain in the Console (SharePoint).",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/sharepoint/pre-provision-accounts",
    },
    {
        "id": "proxy_in_use",
        "title": "Email address already in use",
        "patterns": [r"proxy address .* is already being used", r"is already being used by the proxy addresses or legacyexchangedn",
                     r"emailaddresses.*already (exists|in use)", r"already being used by (another|the) (recipient|object)"],
        "ops": None,
        "cause": "Another mailbox, group, contact, or a deleted mailbox still holds that address.",
        "fix": "Checks › Who uses this email address? finds it. A leftover deleted mailbox can be permanently deleted from "
               "Advanced Fixes › Deleted mailboxes.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/exchange/troubleshoot/user-and-shared-mailboxes/proxy-address-being-used",
    },
    {
        "id": "dkim_cname_missing",
        "title": "DKIM: DNS records not found yet",
        "patterns": [r"cname record does not exist for this config", r"no dkim keys saved for this domain", r"cname.*does not exist"],
        "ops": None,
        "cause": "DKIM can only be turned on after both selector CNAME records exist in your domain's DNS.",
        "fix": "Add the two CNAME records shown by Tenant-wide › DKIM signing at your DNS host, wait for DNS (up to a day), "
               "then turn it on again.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/defender-office-365/email-authentication-dkim-configure",
    },
    {
        "id": "audit_log_off",
        "title": "Audit log search isn't available",
        "patterns": [r"unifiedauditlogingestionenabled", r"audit log.*(not enabled|isn't enabled|turned off)", r"auditing is (not|isn't) (turned on|enabled)"],
        "ops": None,
        "cause": "Unified audit logging is off for the tenant (or was only just turned on; it takes up to an hour).",
        "fix": "Turn it on in the Purview portal (Audit) or run Set-AdminAuditLogConfig -UnifiedAuditLogIngestionEnabled $true in "
               "the Console, then wait an hour. Activity from before that isn't recorded.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/purview/audit-log-enable-disable",
    },
    {
        "id": "compliance_search_running",
        "title": "Search isn't finished yet",
        "patterns": [r"search .* (is|isn't|is not) (still running|completed)", r"compliance search.*not complete", r"searchname .* not completed"],
        "ops": None,
        "cause": "A purge can only start after the content search completes.",
        "fix": "Wait a few minutes and run Remove an email from mailboxes again (Preview shows when it's done).",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/purview/ediscovery-search-for-and-delete-email-messages",
    },
    {
        "id": "license_dependency",
        "title": "License depends on another one",
        "patterns": [r"dependent service plan", r"depends on .* service plan", r"mutually exclusive", r"conflicting service plans"],
        "ops": None,
        "cause": "Some licenses need another license first (add-ons like Exchange Online Archiving), or two licenses "
                 "include plans that can't be combined.",
        "fix": "Assign the base license first (for example Business Premium before an add-on), or remove the conflicting one.",
        "action": None, "mode": "info",
        "source": "https://learn.microsoft.com/entra/identity/users/licensing-group-problem-resolution-azure-portal",
    },
]

# Common end-user errors (bounces, sign-in, Outlook classic/new/web, Office, OneDrive, Teams): see known_errors_users.py
from .known_errors_users import ENTRIES as _USER_ENTRIES   # noqa: E402
ENTRIES += _USER_ENTRIES

_CODE = re.compile(r"\b[245]\.\d\.\d{1,3}\b|aadsts\d{5,}|0x[0-9a-f]{6,}|\bcaa[0-9a-f]{4,}\b", re.I)
_COMPILED = [(e, [re.compile(p, re.I) for p in e["patterns"]]) for e in ENTRIES]
BY_ID = {e["id"]: e for e in ENTRIES}


def match(text, op=None):
    """Return the entry that best explains text.

    Entries for this step (op) win; then general entries; then entries for other steps. Within a group the
    most specific match wins (the longest matched text), so a precise Graph or SharePoint message beats a
    generic one like "access denied" that happens to appear in it too.
    """
    if not text:
        return None
    hits = []
    for e, pats in _COMPILED:
        best = 0
        for p in pats:
            m = p.search(text)
            if m:
                score = len(m.group(0)) or 1
                # An error code (bounce code 5.7.509, AADSTS50126, 0x8004010F, CAA5004B) is the most specific clue.
                if _CODE.search(m.group(0)):
                    score += 40
                best = max(best, score)
        if best:
            hits.append((best, e))
    if not hits:
        return None

    def top(group):
        return max(group, key=lambda h: h[0])[1] if group else None
    if op:
        e = top([h for h in hits if h[1].get("ops") and op in h[1]["ops"]])
        if e:
            return e
    return top([h for h in hits if not h[1].get("ops")]) or top(hits)


def effective_mode(entry, cfg):
    """Apply the user's Settings choice: recommended | ask | suggest."""
    pref = (cfg or {}).get("known_fix_mode", "recommended")
    mode = entry.get("mode", "info")
    if not entry.get("action") or mode == "info":
        return "info"
    if pref == "suggest":
        return "info"
    if pref == "ask":
        return "ask"
    return mode


def tip_text(e):
    return f"Known issue – {e['title']}. {e['cause']} Fix: {e['fix']}"
