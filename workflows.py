"""Jobs: each function takes a JobContext as its first argument and runs on
the engine's worker thread. UI callbacks (on_row etc.) are always delivered
through ctx.ui so they run on the UI thread.
"""

from . import exo
from . import m365
from . import known_errors as kb
from .psworker import PSError
from .engine import Canceled
from .storage import now_iso

GB = exo.GB


def require_exo(ctx):
    if not ctx.exo.connected:
        raise PSError("Not signed in to Exchange Online. Open Connect and sign in first.")


def require_ipps(ctx):
    if not ctx.ipps.connected:
        raise PSError("Not connected to Purview (Security & Compliance). Open Connect and click Connect Purview.")


def require_graph(ctx):
    if not ctx.graph.connected:
        raise PSError("Not connected to Entra ID (Microsoft Graph). Open Accounts & Connect and click Connect Entra ID.")


def require_spo(ctx):
    if not ctx.spo.connected:
        raise PSError("Not connected to SharePoint. Open Accounts & Connect and click Connect SharePoint.")


def require(ctx, key):
    {"exo": require_exo, "ipps": require_ipps, "graph": require_graph, "spo": require_spo}[key or "exo"](ctx)


def _first_error(res):
    return (res.errors[0] if res.errors else "Unknown error").splitlines()[0]


# ---------------------------------------------------------------------------
# Known-error recovery
# ---------------------------------------------------------------------------

def recover(ctx, err_text, op=None, handlers=None):
    """Match err_text against the known-errors database and, if the matching
    fix is available here, try it (auto) or offer it (ask).

    Returns (tried, result_of_fix). The console tip explaining the error is
    written by the engine when the error is logged, so it isn't repeated here.
    """
    e = kb.match(err_text, op)
    if not e or not e.get("action"):
        return False, None
    fn = (handlers or {}).get(e["action"])
    if not fn:
        return False, None
    mode = kb.effective_mode(e, ctx.cfg)
    # Signing in again needs no prompt when the account signs in without one.
    if (e["action"] == "reconnect" and mode == "ask" and ctx.cfg.get("known_fix_mode", "recommended") == "recommended"
            and (ctx.profile or {}).get("auth") in ("certificate", "password")):
        mode = "auto"
    if mode == "info":
        return False, None
    if mode == "ask":
        q = f"{e['cause']}\n\nKnown fix: {e['fix']}\n\nTry it now?"
        if not ctx.ask(e["title"], q):
            ctx.log(f"Skipped the known fix for \u201c{e['title']}\u201d.", "warn")
            return False, None
    ctx.log(f"Known issue \u2013 {e['title']}. Trying the fix: {e['fix']}", "tip")
    return True, fn()


def reconnect(ctx, session, fresh=False):
    """Sign the given session in again (optionally in a brand-new PowerShell process)."""
    prof = ctx.profile
    if not prof:
        raise PSError("No account selected.")
    if fresh:
        session.stop()
    if session is ctx.ipps:
        connect_ipps(ctx, prof, _recovering=True)
    elif session is ctx.graph:
        connect_graph(ctx, prof, _recovering=True)
    elif session is ctx.spo:
        connect_spo(ctx, prof, _recovering=True)
    else:
        connect(ctx, prof, _recovering=True)


# ---------------------------------------------------------------------------
# Module and connection
# ---------------------------------------------------------------------------

def module_status(ctx):
    ctx.exo.start()
    return ctx.run(ctx.exo, exo.module_status_script(), json_out=True).first() or {}


def module_check(ctx):
    """Accounts & Connect › PowerShell and modules: what's installed and what's newer. The latest versions are read
    over HTTPS from Python (PowerShell Gallery, GitHub), so a missing internet connection only skips that part."""
    from core import updates
    from core.psworker import powershell_info
    st = dict(module_status(ctx))
    try:
        st["Latest"] = updates.gallery_latest("ExchangeOnlineManagement")
    except Exception as e:
        st["Latest"], st["LatestError"] = "", str(e)
    info = powershell_info("pwsh")
    running7 = st.get("Edition") == "Core"          # the session itself is PowerShell 7
    st["Pwsh"] = info["pwsh_installed"] or running7
    st["PwshVersion"] = st.get("PSVersion") if running7 else (info["version"] if info["pwsh_installed"] else "")
    try:
        st["PwshLatest"] = updates.ps7_latest()
    except Exception:
        st["PwshLatest"] = ""
    import time as _t
    st["Checked"] = _t.strftime("%I:%M %p").lstrip("0")
    return st


def install_module(ctx):
    ctx.exo.start()
    ctx.log("Installing the ExchangeOnlineManagement module for your Windows user. This can take a minute.")
    res = ctx.run(ctx.exo, exo.module_install_script(), strict=True, timeout=900, recover=False)
    if not res.ok:
        tried, alt = recover(ctx, res.error_text, "install_module", {
            "install_alternative": lambda: ctx.run(ctx.exo, exo.module_install_alt_script(), strict=True, timeout=900,
                                                   recover=False)})
        if tried and alt is not None and alt.ok:
            res = alt
        else:
            raise PSError("Install failed: " + _first_error(alt if (tried and alt is not None) else res))
    ctx.log("ExchangeOnlineManagement installed.", "ok")
    return module_check(ctx)


def _connect_attempt(ctx, s, profile):
    res = ctx.run(s, exo.connect_exo_script(profile), json_out=True, timeout=900, recover=False)
    info = res.first() or {}
    ok = res.ok and bool(info.get("UserPrincipalName") or info.get("TenantID"))
    return ok, res, info


def connect(ctx, profile, purview=False, _recovering=False):
    s = ctx.exo
    s.start()
    st = ctx.run(s, exo.module_status_script(), json_out=True, recover=False).first() or {}
    if not st.get("Installed"):
        raise PSError("The ExchangeOnlineManagement module isn't installed. Click Install / update on Accounts & Connect.")
    ctx.log(f"ExchangeOnlineManagement {st.get('Version')} on PowerShell {st.get('PSVersion')}.")
    if profile.get("auth") == "interactive":
        ctx.log("A Microsoft sign-in window will open. Finish sign-in and MFA there.")
    ctx.progress(0, 0, "Waiting for sign-in\u2026")
    ok, res, info = _connect_attempt(ctx, s, profile)
    if not ok and not _recovering:
        browser = dict(profile, sign_in="browser")

        def fresh():
            s.stop()
            s.start()
            return _connect_attempt(ctx, s, profile)

        def update():
            install_module(ctx)
            return fresh()
        tried, out = recover(ctx, res.error_text, "connect", {
            "use_browser_signin": (lambda: _connect_attempt(ctx, s, browser)) if profile.get("sign_in") != "browser" else fresh,
            "fresh_session": fresh,
            "update_module": update,
        })
        if tried and out:
            ok, res, info = out
            if ok and profile.get("sign_in") != "browser" and kb.match(res.error_text or "") is None:
                info["_switched_to_browser"] = True
    if not ok:
        msg = _first_error(res)
        e = kb.match(res.error_text, "connect")
        if e and e["id"] == "mfa_required_password":
            msg += "  (This account requires MFA, so a saved password can't be used. Switch the account to Interactive.)"
        raise PSError("Sign-in failed: " + msg)
    s.connected = True
    s.identity = info.get("UserPrincipalName") or profile.get("admin_upn") or profile.get("app_id")
    s.run(exo.PRELUDE, quiet=True, cancel=ctx.cancel)
    ctx.log("Loaded the Workbench helper functions into the Exchange session.")
    ctx.engine.org_holds = None
    ctx.log(f"Connected to {info.get('Organization') or 'tenant'} as {s.identity}.", "ok")
    if purview:
        connect_ipps(ctx, profile)
    return info


def connect_ipps(ctx, profile, _recovering=False):
    s = ctx.ipps
    s.start()
    ctx.progress(0, 0, "Connecting to Purview\u2026")
    res = ctx.run(s, exo.connect_ipps_script(profile, True), json_out=True, timeout=900, recover=False)
    if not res.ok and not _recovering:
        e = kb.match(res.error_text, "connect")
        if e and e["id"] == "module_too_old":
            tried, out = recover(ctx, res.error_text, "connect", {
                "update_module": lambda: (install_module(ctx), s.stop(), s.start(),
                                          ctx.run(s, exo.connect_ipps_script(profile, True), json_out=True, timeout=900,
                                                  recover=False))[-1]})
            if tried and out is not None:
                res = out
        elif "searchonly" in res.error_text.lower().replace(" ", "") and profile.get("auth") == "certificate":
            ctx.log("This sign-in type doesn't support -EnableSearchOnlySession; retrying without it.", "warn")
            res = ctx.run(s, exo.connect_ipps_script(profile, False), json_out=True, timeout=900, recover=False)
        else:
            tried, out = recover(ctx, res.error_text, "connect", {
                "use_browser_signin": lambda: ctx.run(s, exo.connect_ipps_script(dict(profile, sign_in="browser"), True),
                                                      json_out=True, timeout=900, recover=False),
                "fresh_session": lambda: (s.stop(), s.start(), ctx.run(s, exo.connect_ipps_script(profile, True),
                                                                       json_out=True, timeout=900, recover=False))[-1]})
            if tried and out is not None:
                res = out
    if not res.ok:
        raise PSError("Purview connection failed: " + _first_error(res))
    s.connected = True
    s.identity = ctx.exo.identity or profile.get("admin_upn")
    ctx.log("Connected to Purview (Security & Compliance).", "ok")
    return list_policies(ctx)


def list_policies(ctx):
    require_ipps(ctx)
    res = ctx.run(ctx.ipps, exo.policies_script(), json_out=True)
    pols = [{"name": p.get("Name"), "guid": p.get("Guid"), "enabled": p.get("Enabled"), "mode": p.get("Mode")}
            for p in res.items()]
    ctx.engine.policy_cache = pols
    return pols


# ---------------------------------------------------------------------------
# Entra ID (Microsoft Graph) and SharePoint
# ---------------------------------------------------------------------------

def _ensure_module(ctx, s, name, why):
    st = ctx.run(s, m365.module_check_script(name), json_out=True, recover=False).first() or {}
    if st.get("Installed"):
        ctx.log(f"{name} {st.get('Version')}.")
        return
    if not ctx.ask(f"Install {name}?",
                   f"{why} needs the {name} PowerShell module, which isn't installed. Install it now for your "
                   "Windows user (no admin rights needed, about a minute)?", "Install"):
        raise PSError(f"{name} isn't installed.")
    ctx.log(f"Installing {name} for your Windows user…")
    res = ctx.run(s, m365.module_install_script(name), strict=True, timeout=1200, recover=False)
    if not res.ok:
        raise PSError(f"Couldn't install {name}: " + _first_error(res))
    ctx.log(f"{name} installed.", "ok")


def connect_graph(ctx, profile, _recovering=False):
    s = ctx.graph
    s.start()
    ctx.progress(0, 0, "Connecting to Entra ID…")
    _ensure_module(ctx, s, m365.GRAPH_MODULE, "Entra ID")
    if profile.get("auth") != "certificate":
        ctx.log("A Microsoft sign-in page will open in your browser. The first time, it asks you to accept the "
                "permissions the Workbench uses.")
    res = ctx.run(s, m365.connect_graph_script(profile), json_out=True, timeout=900, recover=False)
    info = res.first() or {}
    if (not res.ok or not info.get("TenantId")) and not _recovering:
        tried, out = recover(ctx, res.error_text, "connect_graph", {
            "fresh_session": lambda: (s.stop(), s.start(),
                                      ctx.run(s, m365.connect_graph_script(dict(profile, sign_in="browser")), json_out=True,
                                              timeout=900, recover=False))[-1],
            "update_module": lambda: (ctx.run(s, m365.module_install_script(m365.GRAPH_MODULE), strict=True, timeout=1200,
                                              recover=False), s.stop(), s.start(),
                                      ctx.run(s, m365.connect_graph_script(profile), json_out=True, timeout=900,
                                              recover=False))[-1]})
        if tried and out is not None:
            res, info = out, out.first() or {}
    if not res.ok or not info.get("TenantId"):
        raise PSError("Entra ID sign-in failed: " + _first_error(res))
    s.connected = True
    s.identity = info.get("Account") or profile.get("admin_upn")
    if info.get("InitialDomain"):
        profile["initial_domain"] = info["InitialDomain"]
    if info.get("TenantId") and not profile.get("tenant_id"):
        profile["tenant_id"] = info["TenantId"]
    ctx.log(f"Connected to Entra ID ({info.get('Org') or info.get('TenantId')}) as {s.identity}.", "ok")
    return info


def connect_spo(ctx, profile, _recovering=False):
    s = ctx.spo
    s.start()
    ctx.progress(0, 0, "Connecting to SharePoint…")
    url = m365.spo_admin_url(profile)
    if not url and ctx.exo.connected:
        dom = (ctx.run(ctx.exo, m365.initial_domain_script(), recover=False).text or "").strip()
        if dom:
            profile["initial_domain"] = dom
            url = m365.spo_admin_url(profile, dom)
    if not url:
        raise PSError("The SharePoint admin address isn't known yet. Sign in to Exchange or Entra ID first, or enter it on "
                      "the account (Edit account › SharePoint admin URL, like https://contoso-admin.sharepoint.com).")
    _ensure_module(ctx, s, m365.SPO_MODULE, "SharePoint")
    if profile.get("auth") != "certificate":
        ctx.log("A Microsoft sign-in window will open. Finish sign-in and MFA there.")
    res = ctx.run(s, m365.connect_spo_script(profile, url), json_out=True, timeout=900, recover=False)
    if not res.ok and not _recovering:
        tried, out = recover(ctx, res.error_text, "connect_spo", {
            "fresh_session": lambda: (s.stop(), s.start(),
                                      ctx.run(s, m365.connect_spo_script(profile, url), json_out=True, timeout=900,
                                              recover=False))[-1]})
        if tried and out is not None:
            res = out
    if not res.ok:
        raise PSError("SharePoint sign-in failed: " + _first_error(res))
    s.connected = True
    s.identity = profile.get("admin_upn")
    profile["spo_admin_url"] = url
    ctx.log(f"Connected to SharePoint ({url}).", "ok")
    return {"url": url}


SERVICE_NAMES = {"exo": "Exchange Online", "ipps": "Purview", "graph": "Entra ID", "spo": "SharePoint"}


def connect_all(ctx, profile, services=("exo", "ipps", "graph", "spo")):
    """Sign in to several services in one go, one after another. Already-connected ones are skipped; if one fails,
    the rest still connect. Returns {"info": Exchange sign-in info, "results": {service: "connected" | "already" | error}}."""
    results, info = {}, {}
    steps = [s for s in ("exo", "ipps", "graph", "spo") if s in services]
    for i, key in enumerate(steps):
        ctx.check()
        sess = ctx.session(key)
        name = SERVICE_NAMES[key]
        if sess.connected:
            results[key] = "already connected"
            continue
        ctx.log(f"Sign in to all: {name} ({i + 1} of {len(steps)})\u2026")
        try:
            if key == "exo":
                info = connect(ctx, profile) or {}
            elif key == "ipps":
                if not ctx.exo.connected:
                    raise PSError("needs Exchange Online first")
                connect_ipps(ctx, profile)
            elif key == "graph":
                connect_graph(ctx, profile)
            else:
                connect_spo(ctx, profile)
            results[key] = "connected"
        except Canceled:
            raise
        except Exception as e:                     # one service failing shouldn't stop the others
            results[key] = f"failed: {e}"
            ctx.log(f"{name} didn't connect: {e}", "warn")
    ok = [SERVICE_NAMES[k] for k, v in results.items() if v != "already connected" and not v.startswith("failed")]
    bad = [SERVICE_NAMES[k] for k, v in results.items() if v.startswith("failed")]
    ctx.log("Sign in to all finished: " + (", ".join(ok) + " connected" if ok else "nothing new to connect")
            + (f"; {', '.join(bad)} didn't connect (see above)." if bad else "."), "warn" if bad else "ok")
    return {"info": info, "results": results}


def disconnect(ctx, which="both"):
    if which in ("both", "all", "exo") and ctx.exo.alive:
        try:
            ctx.run(ctx.exo, exo.disconnect_script(), timeout=60)
        except Exception:
            pass
        ctx.exo.stop()
    if which in ("both", "all", "ipps") and ctx.ipps.alive:
        try:
            ctx.run(ctx.ipps, exo.disconnect_script(), timeout=60)
        except Exception:
            pass
        ctx.ipps.stop()
    if which in ("both", "graph", "all") and ctx.graph.alive:
        try:
            ctx.run(ctx.graph, ("Disconnect-MgGraph -ErrorAction SilentlyContinue | Out-Null", "Disconnect-MgGraph"), timeout=60)
        except Exception:
            pass
        ctx.graph.stop()
    if which in ("both", "spo", "all") and ctx.spo.alive:
        try:
            ctx.run(ctx.spo, ("Disconnect-SPOService -ErrorAction SilentlyContinue", "Disconnect-SPOService"), timeout=60)
        except Exception:
            pass
        ctx.spo.stop()
    ctx.engine.org_holds = None
    ctx.log("Disconnected.", "ok")


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

def org_holds(ctx):
    if ctx.engine.org_holds is None:
        res = ctx.run(ctx.exo, exo.org_holds_script(), json_out=True)
        ctx.engine.org_holds = [h for h in exo.as_list((res.first() or {}).get("Holds")) if h]
    return ctx.engine.org_holds


def _known_policies(ctx):
    known = list((ctx.profile or {}).get("known_policies") or [])
    if (ctx.profile or {}).get("policy_guid"):
        known.append({"name": ctx.profile.get("policy_name") or "Retention policy", "guid": ctx.profile["policy_guid"]})
    for p in ctx.engine.policy_cache or []:
        known.append(p)
    return known


def health(ctx, user, light=False):
    """Full health check of one mailbox; returns the parsed dict (level 'error' on failure)."""
    holds = org_holds(ctx)
    res = ctx.run(ctx.exo, exo.health_script(user), json_out=True, strict=True)
    if not res.ok or not res.first():
        return {"user": user, "level": "error", "verdict": "Error: " + _first_error(res), "error": _first_error(res)}
    h = exo.parse_health(res.first(), holds, _known_policies(ctx),
                         ctx.cfg.get("warn_pct", 75), ctx.cfg.get("critical_pct", 90))
    if ctx.cases.get(h["user"]) or ctx.cases.get(user):
        ctx.cases.snapshot(h["user"], h)
    return h


def check_users(ctx, users, on_row=None):
    require_exo(ctx)
    rows = []
    for i, u in enumerate(users):
        ctx.check()
        ctx.progress(i, len(users), f"Checking {u}")
        h = health(ctx, u)
        rows.append(h)
        if on_row:
            ctx.ui(on_row, h)
    ctx.log(f"Health check finished: {len(rows)} mailbox(es).", "ok")
    return rows


def scan_org(ctx, on_row=None, on_total=None):
    require_exo(ctx)
    holds = org_holds(ctx)
    res = ctx.run(ctx.exo, exo.mailbox_list_script(ctx.cfg.get("scan_include_shared", True)), json_out=True, timeout=1800)
    mbxs = res.items()
    if on_total:
        ctx.ui(on_total, len(mbxs))
    ctx.log(f"Scanning Recoverable Items for {len(mbxs)} mailboxes.")
    size = max(1, int(ctx.cfg.get("scan_batch_size", 5)))
    rows = []
    for i in range(0, len(mbxs), size):
        ctx.check()
        batch = mbxs[i:i + size]
        ctx.progress(i, len(mbxs), f"Scanning {i + 1}–{min(i + size, len(mbxs))} of {len(mbxs)}")
        r = ctx.run(ctx.exo, exo.scan_batch_script([m.get("Guid") for m in batch]), json_out=True, timeout=1800)
        by_guid = {m.get("Guid"): m for m in batch}
        for item in r.items():
            h = exo.parse_health(item, holds, _known_policies(ctx), ctx.cfg.get("warn_pct", 75), ctx.cfg.get("critical_pct", 90))
            if h.get("level") == "error":
                m = by_guid.get(item.get("Identity")) or {}
                h["user"] = m.get("Smtp") or h.get("user")
                h["display_name"] = m.get("Name", "")
            h["light"] = True
            rows.append(h)
            if on_row:
                ctx.ui(on_row, h)
    flagged = sum(1 for r in rows if r.get("level") in ("over", "critical", "warning"))
    ctx.log(f"Organization scan finished: {len(rows)} mailboxes, {flagged} need attention.", "ok")
    return rows


# ---------------------------------------------------------------------------
# Archive fix
# ---------------------------------------------------------------------------

def start_mfa(ctx, user, guid=None):
    """Start-ManagedFolderAssistant, with the known fixes for 0x80040200 / ambiguous identity:
    1) the address, 2) the mailbox's ExchangeGuid, 3) the primary GUID from Get-MailboxLocation,
    then wait and retry (settings: attempts and seconds between)."""
    tries = max(1, int(ctx.cfg.get("mfa_retries", 3)))
    wait = int(ctx.cfg.get("mfa_retry_seconds", 60))
    err = ""
    for attempt in range(1, tries + 1):
        ctx.check()
        res = ctx.run(ctx.exo, exo.mfa_script(user), strict=True, recover=False)
        if res.ok:
            ctx.cases.event(user, "Managed Folder Assistant started.", "ok")
            return True
        err = res.error_text
        e = kb.match(err, "mfa")
        known = bool(e and e["id"] in ("mfa_rpc", "ambiguous_identity", "throttled"))
        if e and not known:
            break                       # a different known problem (role, not found...): retrying won't help
        if attempt == 1 and kb.effective_mode(kb.BY_ID["mfa_rpc"], ctx.cfg) == "ask" and \
                not ctx.ask(kb.BY_ID["mfa_rpc"]["title"], kb.BY_ID["mfa_rpc"]["cause"] + "\n\nKnown fix: " +
                            kb.BY_ID["mfa_rpc"]["fix"] + "\n\nTry it now?"):
            break
        if not guid:
            st = ctx.run(ctx.exo, exo.archive_state_script(user), json_out=True, quiet=True, recover=False).first() or {}
            guid = st.get("ExchangeGuid")
        if guid:
            ctx.log(f"Known fix: retrying with the mailbox's ExchangeGuid ({guid}).", "tip")
            res = ctx.run(ctx.exo, exo.mfa_script(guid, f"{guid}   # ExchangeGuid of {user}"), strict=True, recover=False)
            if res.ok:
                ctx.cases.event(user, "Managed Folder Assistant started (ExchangeGuid form).", "ok")
                return True
            err = res.error_text
        loc = ctx.run(ctx.exo, exo.mailbox_location_script(user), json_out=True, quiet=True, recover=False).first() or {}
        pg = loc.get("MailboxGuid")
        if pg and pg != guid:
            ctx.log(f"Known fix: retrying with the primary mailbox GUID from Get-MailboxLocation ({pg}).", "tip")
            res = ctx.run(ctx.exo, exo.mfa_script(pg, f"{pg}   # primary GUID of {user}"), strict=True, recover=False)
            if res.ok:
                ctx.cases.event(user, "Managed Folder Assistant started (Get-MailboxLocation GUID).", "ok")
                return True
            err = res.error_text
        if attempt < tries:
            ctx.log(f"The error is usually temporary. Waiting {wait}s, then attempt {attempt + 1} of {tries}.", "tip")
            ctx.sleep(wait, f"Retrying Managed Folder Assistant for {user}")
    ctx.cases.event(user, "Managed Folder Assistant could not start: " + (err.splitlines()[0] if err else "unknown"), "err")
    ctx.log(f"Managed Folder Assistant didn't start for {user}. It also runs on its own about every 7 days.", "warn")
    return False


def _run_on_mailbox(ctx, builder, user, guid, op):
    """Run a per-mailbox change; on a known error try its fix (GUID, org setting, disabled archive...)."""
    r = ctx.run(ctx.exo, builder(user), strict=True, kb_op=op)
    if r.ok:
        return r
    handlers = {"use_guid": (lambda: ctx.run(ctx.exo, builder(guid), strict=True, recover=False)) if guid else None}
    if op == "archive":
        handlers["remove_disabled_archive"] = lambda: (
            ctx.run(ctx.exo, exo.remove_disabled_archive_script(user), strict=True, recover=False),
            ctx.run(ctx.exo, builder(user), strict=True, recover=False))[-1]
    if op == "autoexpand":
        handlers["org_autoexpand"] = lambda: (
            ctx.run(ctx.exo, exo.org_autoexpand_script(), strict=True, recover=False),
            ctx.run(ctx.exo, builder(user), strict=True, recover=False))[-1]
    tried, out = recover(ctx, r.error_text, op, {k: v for k, v in handlers.items() if v})
    return out if (tried and out is not None) else r


def archive_fix(ctx, users, enable=True, wait=True, mfa=True, on_status=None):
    require_exo(ctx)

    def status(u, step, text, kind="info"):
        if on_status:
            ctx.ui(on_status, u, step, text, kind)

    guids = {}
    for i, u in enumerate(users):
        ctx.check()
        ctx.progress(i, len(users), f"Archive: {u}")
        st = ctx.run(ctx.exo, exo.archive_state_script(u), json_out=True, strict=True)
        if not st.ok or not st.first():
            status(u, "archive", "Error: " + _first_error(st), "err")
            continue
        d = st.first()
        guids[u] = d.get("ExchangeGuid")
        ctx.cases.ensure(u, guid=guids[u])
        if enable:
            if d.get("ArchiveStatus") != "Active":
                r = _run_on_mailbox(ctx, exo.enable_archive_script, u, guids[u], "archive")
                if not r.ok:
                    status(u, "archive", "Error: " + _first_error(r), "err")
                    ctx.cases.event(u, "Enable archive failed: " + _first_error(r), "err")
                    continue
                ctx.cases.event(u, "Archive enabled.", "ok")
            if not d.get("AutoExpandingArchiveEnabled"):
                r = _run_on_mailbox(ctx, exo.enable_autoexpand_script, u, guids[u], "autoexpand")
                if r.ok:
                    ctx.cases.event(u, "Auto-expanding archive enabled.", "ok")
                else:
                    ctx.cases.event(u, "Auto-expanding archive failed: " + _first_error(r), "err")
        status(u, "archive", "Archive enabled" if d.get("ArchiveStatus") != "Active" else "Archive already on", "ok")
        c = ctx.cases.get(u)
        if c and c.get("stage") == "open":
            ctx.cases.set_stage(u, "archive")

    targets = [u for u in users if u in guids]
    if wait and targets:
        minutes = int(ctx.cfg.get("archive_wait_minutes", 30))
        waiting = set(targets)
        for minute in range(minutes + 1):
            for u in list(waiting):
                ctx.check()
                d = ctx.run(ctx.exo, exo.archive_state_script(u), json_out=True).first() or {}
                if d.get("ArchiveStatus") == "Active" and (d.get("AutoExpandingArchiveEnabled") or not enable):
                    waiting.discard(u)
                    status(u, "wait", "Active / auto-expanding True", "ok")
                else:
                    status(u, "wait", f"{d.get('ArchiveStatus') or '?'} – waiting", "info")
            if not waiting:
                break
            if minute < minutes:
                ctx.sleep(60, f"Waiting for archive to become Active ({len(waiting)} left, minute {minute + 1} of {minutes})")
        for u in waiting:
            status(u, "wait", "Still not Active. Try again later.", "warn")
            targets.remove(u)

    if mfa:
        for i, u in enumerate(targets):
            ctx.progress(i, len(targets), f"Managed Folder Assistant: {u}")
            ok = start_mfa(ctx, u, guids.get(u))
            status(u, "mfa", "Started" if ok else "Didn't start (see console)", "ok" if ok else "warn")
    ctx.log("Archive Fix finished. The move runs in the background over the next days; check Cases for progress.", "ok")
    return True


# ---------------------------------------------------------------------------
# Purge workflow (Purview + Exchange)
# ---------------------------------------------------------------------------

def _policy_guid(ctx):
    g = (ctx.profile or {}).get("policy_guid")
    if not g:
        raise PSError("No retention policy is selected for this account. Pick one on the Purge Wizard or Accounts page.")
    return g


def policy_status(ctx):
    require_ipps(ctx)
    res = ctx.run(ctx.ipps, exo.policy_status_script(_policy_guid(ctx)), json_out=True, strict=True)
    if not res.ok:
        raise PSError("Couldn't read the policy: " + _first_error(res))
    d = res.first() or {}
    st = {
        "name": d.get("Name"), "guid": d.get("Guid"), "enabled": d.get("Enabled"), "mode": d.get("Mode"),
        "status": d.get("DistributionStatus") or "Unknown",
        "locations": exo.as_list(d.get("ExchangeLocation")), "exceptions": exo.as_list(d.get("Exceptions")),
        "results": exo.as_list(d.get("DistributionResults")),
        "duration": d.get("RetentionDuration"), "action": d.get("RetentionAction"),
        "checked": now_iso(),
    }
    ctx.engine.policy_status = st
    return st


def retry_distribution(ctx):
    require_ipps(ctx)
    res = ctx.run(ctx.ipps, exo.retry_distribution_script(_policy_guid(ctx)), strict=True)
    if not res.ok:
        raise PSError("Retry failed: " + _first_error(res))
    ctx.log("Deployment retry requested. It can take a few hours (up to 24).", "ok")
    return policy_status(ctx)


def purge_exclude(ctx, users):
    require_exo(ctx)
    require_ipps(ctx)
    guid = _policy_guid(ctx)
    healths = {}
    for i, u in enumerate(users):
        ctx.check()
        ctx.progress(i, len(users), f"Recording original settings: {u}")
        h = health(ctx, u)
        if h.get("level") == "error":
            raise PSError(f"{u}: {h.get('error')}")
        healths[u] = h
        ctx.cases.ensure(h["user"], h.get("display_name"), h.get("guid"))
        ctx.cases.set_originals(h["user"], h["originals"])
        ctx.cases.snapshot(h["user"], h)
    st = policy_status(ctx)
    if st["status"] == "Pending" and not ctx.ask(
            "Policy is still deploying",
            f"\u201c{st['name']}\u201d is still deploying a previous change. Microsoft recommends waiting until it's no "
            "longer Pending; adding users now restarts the deployment.\n\nAdd them anyway?", "Add anyway"):
        raise PSError("Stopped: wait for the policy to finish deploying, then exclude the users.")
    to_add = [healths[u]["user"] for u in users if not exo.exception_matches(st["exceptions"], healths[u])]
    already = [healths[u]["user"] for u in users if healths[u]["user"] not in to_add]
    for u in already:
        ctx.cases.event(u, f"Already on the {st['name']} exclusion list.")
    if to_add:
        res = ctx.run(ctx.ipps, exo.add_exception_script(guid, to_add), strict=True)
        if not res.ok:
            err = res.error_text
            if "deploy" in err.lower():
                ctx.log("The exclusion was saved but deployment reported a problem. Use Retry deployment, or "
                        "re-submit the policy in the Purview portal.", "warn")
            else:
                raise PSError("Couldn't add the exclusion: " + _first_error(res))
        for u in to_add:
            ctx.cases.event(u, f"Added to the {st['name']} exclusion list (deployment restarted).", "ok")
    for u in users:
        ctx.cases.set_stage(healths[u]["user"], "excluded", "Wait for the policy to show Success.")
    ctx.log("Exclusion submitted. Deployment takes a few hours, up to 24. The Workbench checks it while it's open.", "ok")
    return policy_status(ctx)


def purge_start(ctx, users, force=False):
    require_exo(ctx)
    if ctx.ipps.connected:
        st = policy_status(ctx)
        if st["status"] in ("Error", "PolicySyncTimeout") and not force:
            recover(ctx, "DistributionStatus : Error " + " ".join(st.get("results") or []), "policy",
                    {"retry_distribution": lambda: retry_distribution(ctx)})
        if st["status"] != "Success" and not force:
            raise PSError(f"Policy deployment is '{st['status']}'. Start the purge after it shows Success.")
    elif not force:
        raise PSError("Connect Purview first so the Workbench can confirm the policy deployment shows Success.")
    for i, u in enumerate(users):
        ctx.check()
        ctx.progress(i, len(users), f"Purging: {u}")
        h = health(ctx, u)
        if h.get("level") == "error":
            ctx.log(f"{u}: {h.get('error')}", "err")
            continue
        if not h.get("excluded_policies"):
            ctx.log(f"{u}: the mailbox doesn't show the exclusion yet (no -mbx entry in InPlaceHolds). "
                    "Continuing, but the purge may not start until it does.", "warn")
        r = _run_on_mailbox(ctx, exo.remove_delay_hold_script, u, h.get("guid"), "delay")
        ctx.cases.event(u, "Delay hold removed." if r.ok else "Remove delay hold: " + _first_error(r), "ok" if r.ok else "warn")
        if h.get("delay_release_hold"):
            r = _run_on_mailbox(ctx, lambda x: exo.remove_delay_hold_script(x, release=True), u, h.get("guid"), "delay")
            ctx.cases.event(u, "Delay release hold removed." if r.ok else "Remove delay release hold: " + _first_error(r),
                            "ok" if r.ok else "warn")
        start_mfa(ctx, u, h.get("guid"))
        ctx.cases.set_stage(u, "purging", "Expect 1–2 days. Refresh daily.")
    ctx.log("Purge started. DiscoveryHolds usually empties over 1–2 days.", "ok")
    return True


def purge_refresh(ctx, users, nudge=False):
    require_exo(ctx)
    threshold = float(ctx.cfg.get("restore_threshold_gb", 1.0)) * GB
    test_gb = float(ctx.cfg.get("calendar_test_gb", 90.0)) * GB
    rows = []
    for i, u in enumerate(users):
        ctx.check()
        ctx.progress(i, len(users), f"Refreshing {u}")
        ctx.cases.ensure(u)
        h = health(ctx, u)
        rows.append(h)
        if h.get("level") == "error":
            continue
        c = ctx.cases.get(h["user"])
        stage = (c or {}).get("stage")
        if stage == "purging" and h["dh_bytes"] <= threshold:
            ctx.cases.set_stage(h["user"], "ready", f"DiscoveryHolds is {exo.fmt_gb(h['dh_bytes'])}; safe to re-add to the policy.")
        if stage in ("purging", "archive") and h["ri_bytes"] < test_gb and not (c or {}).get("calendar_note"):
            c["calendar_note"] = now_iso()
            ctx.cases.event(h["user"], f"Recoverable Items is under {exo.fmt_gb(test_gb, 0)}. Ask the user to test by dragging a calendar appointment.", "ok")
        if nudge and stage in ("purging", "archive"):
            start_mfa(ctx, h["user"], h.get("guid"))
    return rows


def purge_restore(ctx, users):
    require_exo(ctx)
    require_ipps(ctx)
    guid = _policy_guid(ctx)
    st = policy_status(ctx)
    present = [u for u in users if exo.exception_matches(st["exceptions"], u)]
    if present:
        res = ctx.run(ctx.ipps, exo.remove_exception_script(guid, present), strict=True)
        if not res.ok and "deploy" not in res.error_text.lower():
            raise PSError("Couldn't remove the exclusion: " + _first_error(res))
    for u in users:
        ctx.check()
        c = ctx.cases.get(u) or {}
        orig = c.get("originals") or {}
        h = health(ctx, u)
        if orig and h.get("level") != "error":
            for k in exo.ORIGINAL_KEYS:
                if k in orig and orig[k] is not None and str(orig[k]) != str(h["originals"].get(k)):
                    built = exo.restore_setting_script(u, k, orig[k])
                    if built[0]:
                        r = ctx.run(ctx.exo, built, strict=True)
                        ctx.cases.event(u, f"Restored {k} = {orig[k]}" if r.ok else f"Restore {k} failed: {_first_error(r)}",
                                        "ok" if r.ok else "err")
        ctx.cases.event(u, f"Removed from the {st['name']} exclusion list; the policy applies again. Archive left on.", "ok")
        ctx.cases.set_stage(u, "done")
    ctx.log("Users re-added to the policy. Deployment restarts; nothing else to do.", "ok")
    return policy_status(ctx)


def refresh_open_cases(ctx):
    users = [c["user"] for c in ctx.cases.open_cases() if c.get("stage") in ("archive", "excluded", "purging", "ready", "open")]
    if not users:
        return []
    ctx.log(f"Refreshing {len(users)} open case(s).")
    return purge_refresh(ctx, users)


# ---------------------------------------------------------------------------
# Mailboxes tab
# ---------------------------------------------------------------------------

def mailbox_report(ctx, types, include_archive=False, on_rows=None, on_total=None):
    require_exo(ctx)
    res = ctx.run(ctx.exo, exo.mailbox_report_list_script(types), json_out=True, timeout=1800)
    mbxs = res.items()
    if on_total:
        ctx.ui(on_total, len(mbxs))
    rows = []
    size = 20
    for i in range(0, len(mbxs), size):
        ctx.check()
        batch = mbxs[i:i + size]
        ctx.progress(i, len(mbxs), f"Mailbox sizes {i + 1}–{min(i + size, len(mbxs))} of {len(mbxs)}")
        st = ctx.run(ctx.exo, exo.mailbox_stats_batch_script([m.get("Guid") for m in batch], include_archive),
                     json_out=True, timeout=1800, quiet=i > 0)
        stats = {s.get("Guid"): s for s in st.items()}
        out = [exo.merge_mailbox_row(m, stats.get(m.get("Guid"))) for m in batch]
        rows += out
        if on_rows:
            ctx.ui(on_rows, out)
    ctx.log(f"Mailbox report finished: {len(rows)} mailboxes.", "ok")
    return rows


def mailbox_detail(ctx, user):
    require_exo(ctx)
    lst = ctx.run(ctx.exo, exo.mailbox_report_list_script([], identity=user), json_out=True, strict=True)
    if not lst.ok or not lst.first():
        raise PSError(f"{user}: " + _first_error(lst))
    m = lst.first()
    st = ctx.run(ctx.exo, exo.mailbox_stats_batch_script([m.get("Guid")], True), json_out=True).first()
    row = exo.merge_mailbox_row(m, st)
    row["health"] = health(ctx, user)
    perms = ctx.run(ctx.exo, exo.mailbox_permissions_script(user), json_out=True)
    row["permissions"] = [{"type": p.get("Type"), "who": p.get("Who"), "rights": p.get("Rights")} for p in perms.items()]
    ar = ctx.run(ctx.exo, exo.auto_reply_script(user), json_out=True).first() or {}
    row["auto_reply"] = ar.get("AutoReplyState") or "Unknown"
    return row


# ---------------------------------------------------------------------------
# Catalog tools (Checks, Everyday Changes, Advanced Fixes, Tenant-wide)
# ---------------------------------------------------------------------------

def run_tool(ctx, tool_id, values, targets, emit):
    """Run one tool from core/tools_catalog.py. emit(row) sends a result row to the page."""
    from .tools_catalog import BY_ID
    t = BY_ID[tool_id]
    key = t.get("session", "exo")
    require(ctx, key)
    sess = ctx.session(key)

    def out(row):
        ctx.ui(emit, row)
    if t.get("custom"):
        t["custom"](ctx, values, targets, out)
    elif t.get("batch"):
        ctx.progress(0, 0, t["title"] + "…")
        res = ctx.run(sess, t["batch"](values, targets), json_out=True, timeout=3600, kb_op=tool_id)
        rows = res.items()
        if not res.ok and not rows:
            raise PSError(_first_error(res))
        for r in rows:
            out(r)
        if not rows:
            ctx.log(f"{t['title']}: nothing found.", "ok")
    else:
        for i, u in enumerate(targets or []):
            ctx.check()
            ctx.progress(i, len(targets), f"{t['title']}: {u}")
            res = ctx.run(sess, t["each"](u, values), json_out=True, strict=True, timeout=1800, kb_op=tool_id,
                          secret=bool(t.get("secret")))
            base = {"Mailbox": u, "Result": "Done" if res.ok else "Error: " + _first_error(res)}
            items = res.items()
            if items:
                for it in items:
                    out({**base, **it})
            else:
                out(base)
            if res.ok and t["cat"] != "checks" and ctx.cases.get(u):
                ctx.cases.event(u, f"{t['title']}: done.", "ok")
    ctx.log(f"{t['title']} finished.", "ok")
    return True


def run_row_action(ctx, tool_id, action_index, rows, on_result):
    """Run a report's row action (e.g. delete inbox rules) on the selected rows."""
    from .tools_catalog import BY_ID
    t = BY_ID[tool_id]
    act = t["row_actions"][action_index]
    key = act.get("session") or t.get("session", "exo")
    require(ctx, key)
    sess = ctx.session(key)
    done = failed = 0
    label = act["label"].rstrip("\u2026")
    for i, r in enumerate(rows):
        ctx.check()
        built = act["build"](r)
        if not built or isinstance(built, str):      # a build can say why it skips a row
            ctx.ui(on_result, r, False, "Skipped: " + (built or "nothing to change on this row") + ".")
            continue
        ctx.progress(i, len(rows), f"{label}: {i + 1} of {len(rows)}")
        res = ctx.run(sess, built, strict=True, kb_op=tool_id)
        if res.ok:
            done += 1
            ctx.ui(on_result, r, True, "Done")
        else:
            failed += 1
            ctx.ui(on_result, r, False, "Error: " + _first_error(res))
    ctx.log(f"{label}: {done} done" + (f", {failed} failed" if failed else "") + ".",
            "ok" if not failed else "warn")
    return done
