"""Settings › Back up and restore: export the Workbench's settings to one .wbsettings file and import them on another
PC (or after a reinstall).

What can go in (the user ticks each):
  accounts   the account list (names, tenant, admin sign-in, sign-in method, retention policy...)
  passwords  saved passwords of those accounts (only with accounts)
  favorites  Favorites (per account and shared)
  settings   everything on the Settings page and other preferences (not window positions or caches)
  data       saved reports and Purge Wizard cases (can be large)

Saved passwords and saved reports are DPAPI-encrypted on disk, which only works for the same Windows user on the
same PC, so export decrypts them and the file encrypts everything with a password the user chooses:
PBKDF2-HMAC-SHA256 (600,000 rounds) derives an AES-256-GCM key. A password is required when passwords or reports
are included, optional otherwise. Import re-encrypts them with DPAPI for the new Windows user.

File: UTF-8 JSON. {"format": FORMAT, "version": 1, "manifest": {...plain summary...}, "encrypted": bool,
"kdf": {...}, "nonce": b64, "payload": b64 ciphertext | object}.
"""
import base64
import copy
import hashlib
import json
import os
import platform
import re
import zlib
from datetime import datetime

from version import APP_VERSION

FORMAT = "ExchangeAdminWorkbench-settings"
EXT = ".wbsettings"
ITERATIONS = 600_000
PARTS = ("accounts", "passwords", "favorites", "settings", "data")

# Config keys that aren't "settings": the account list, favorites (their own part), and things that belong to this PC
# or this session (window positions, caches, where the app was last).
NOT_SETTINGS = {"profiles", "active_profile", "favorites_shared", "favorites_all", "favorites_noaccount",
                "window_width", "window_height", "window_x", "window_y", "console_window", "dashboard_cache",
                "report_cache", "last_page", "last_location", "last_users", "tool_last_run", "connect_purview_too"}
FAVORITE_KEYS = ("favorites_shared", "favorites_all", "favorites_noaccount")


class WrongPassword(Exception):
    pass


# -- crypto -------------------------------------------------------------------------------------------------------
def _key(password, salt, iterations=ITERATIONS):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)


def _encrypt(data: bytes, password: str):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, nonce = os.urandom(16), os.urandom(12)
    ct = AESGCM(_key(password, salt)).encrypt(nonce, data, FORMAT.encode())
    return {"kdf": {"name": "PBKDF2-HMAC-SHA256", "iterations": ITERATIONS, "salt": base64.b64encode(salt).decode()},
            "cipher": "AES-256-GCM", "nonce": base64.b64encode(nonce).decode(), "payload": base64.b64encode(ct).decode()}


def _decrypt(doc, password):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    kdf = doc.get("kdf") or {}
    key = _key(password, base64.b64decode(kdf["salt"]), int(kdf.get("iterations") or ITERATIONS))
    try:
        return AESGCM(key).decrypt(base64.b64decode(doc["nonce"]), base64.b64decode(doc["payload"]), FORMAT.encode())
    except InvalidTag:
        raise WrongPassword("That password doesn't open this file.")


# -- what's here to export -----------------------------------------------------------------------------------------
def _data_files():
    """[(relative path, full path)] for saved reports and cases in the current data folder."""
    from .paths import data_dir
    root, out = data_dir(), []
    rep = os.path.join(root, "saved_reports")
    if os.path.isdir(rep):
        for acc in sorted(os.listdir(rep)):
            d = os.path.join(rep, acc)
            if os.path.isdir(d):
                out += [(f"saved_reports/{acc}/{n}", os.path.join(d, n)) for n in sorted(os.listdir(d)) if n.endswith(".wbr")]
    out += [(n, os.path.join(root, n)) for n in sorted(os.listdir(root)) if re.fullmatch(r"cases-[\w.-]+\.json", n)]
    return out


def summary(cfg):
    """Counts for the Export dialog."""
    profiles = cfg.get("profiles") or []
    files = _data_files()
    return {"accounts": len(profiles),
            "passwords": sum(1 for p in profiles if p.get("password_blob")),
            "data_files": len(files),
            "data_bytes": sum(os.path.getsize(f) for _r, f in files if os.path.exists(f)),
            "reports": sum(1 for r, _f in files if r.startswith("saved_reports/") and r.endswith(".current.wbr")),
            "cases": sum(1 for r, _f in files if r.startswith("cases-"))}


def needs_password(parts):
    return bool(parts.get("passwords") or parts.get("data"))


# -- export --------------------------------------------------------------------------------------------------------
def build(cfg, parts, unprotect=None):
    """The payload for the ticked parts. unprotect(blob) -> password (core.secure.unprotect; injectable for tests)."""
    payload = {}
    if parts.get("accounts"):
        profs = []
        for p in copy.deepcopy(cfg.get("profiles") or []):
            blob = p.pop("password_blob", "")
            if not parts.get("favorites"):
                p.pop("favorites", None)
            if parts.get("passwords") and blob:
                if unprotect is None:
                    from .secure import unprotect
                p["password"] = unprotect(blob)
            profs.append(p)
        payload["profiles"] = profs
        payload["active_profile"] = cfg.get("active_profile") or ""
    if parts.get("favorites"):
        payload["favorites"] = {k: copy.deepcopy(cfg.get(k)) for k in FAVORITE_KEYS}
        if not parts.get("accounts"):        # per-account favorites travel without the rest of the account
            payload["favorites"]["by_account"] = {p["id"]: {"name": p.get("name"), "admin_upn": p.get("admin_upn"),
                                                            "favorites": p.get("favorites")}
                                                  for p in cfg.get("profiles") or [] if p.get("favorites")}
    if parts.get("settings"):
        payload["settings"] = {k: copy.deepcopy(v) for k, v in cfg.items() if k not in NOT_SETTINGS}
    if parts.get("data"):
        from .saved_reports import MAGIC, _open_sealed
        files = []
        for rel, full in _data_files():
            try:
                with open(full, "rb") as f:
                    raw = f.read()
                if rel.endswith(".wbr"):                         # DPAPI-sealed: store the plain report instead
                    head_end = raw.index(b"\n", len(MAGIC))
                    header = json.loads(raw[len(MAGIC):head_end].decode("utf-8"))
                    body = _open_sealed(raw[head_end + 1:])
                    files.append({"path": rel, "header": header, "body": base64.b64encode(zlib.compress(body)).decode()})
                else:
                    files.append({"path": rel, "body": base64.b64encode(zlib.compress(raw)).decode()})
            except Exception:
                continue                                         # unreadable (another Windows user's): skip it
        payload["data"] = files
    return payload


def manifest(cfg, parts, payload):
    return {"app_version": APP_VERSION, "exported": datetime.now().isoformat(timespec="seconds"),
            "computer": platform.node(), "parts": [k for k in PARTS if parts.get(k)],
            "accounts": [p.get("name") or p.get("admin_upn") for p in payload.get("profiles") or []],
            "passwords": sum(1 for p in payload.get("profiles") or [] if p.get("password")),
            "data_files": len(payload.get("data") or [])}


def write(path, cfg, parts, password=None, unprotect=None):
    if needs_password(parts) and not password:
        raise ValueError("A password is required when saved passwords or reports are included.")
    payload = build(cfg, parts, unprotect)
    doc = {"format": FORMAT, "version": 1, "manifest": manifest(cfg, parts, payload), "encrypted": bool(password)}
    if password:
        doc.update(_encrypt(json.dumps(payload).encode("utf-8"), password))
    else:
        doc["payload"] = payload
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
    os.replace(tmp, path)
    return doc["manifest"]


# -- import --------------------------------------------------------------------------------------------------------
def read(path):
    """The file's outer document (manifest readable without the password). Raises ValueError if it isn't one."""
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except Exception:
        raise ValueError("This isn't an Exchange Admin Workbench settings file.")
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise ValueError("This isn't an Exchange Admin Workbench settings file.")
    if int(doc.get("version") or 0) > 1:
        raise ValueError("This file was made by a newer version of the Workbench. Update the Workbench first.")
    return doc


def open_payload(doc, password=None):
    if not doc.get("encrypted"):
        return doc.get("payload") or {}
    if not password:
        raise WrongPassword("This file is protected with a password.")
    return json.loads(_decrypt(doc, password).decode("utf-8"))


def _same_account(a, b):
    if a.get("id") and a.get("id") == b.get("id"):
        return True
    ua, ub = (a.get("admin_upn") or "").lower(), (b.get("admin_upn") or "").lower()
    if ua and ua == ub:
        ta, tb = a.get("tenant_id") or "", b.get("tenant_id") or ""
        return not ta or not tb or ta == tb
    return False


def conflicts(cfg, payload):
    """Names of accounts in the file that already exist here (merge asks before replacing them)."""
    out = []
    for p in payload.get("profiles") or []:
        if any(_same_account(p, q) for q in cfg.get("profiles") or []):
            out.append(p.get("name") or p.get("admin_upn") or "(unnamed)")
    return out


def apply(cfg, payload, parts, replace=False, replace_existing=True, protect=None):
    """Applies the ticked parts of an opened payload to cfg (in place) and writes reports and cases to the data folder.
    replace: Replace everything (the ticked parts replace what's here) instead of Merge.
    replace_existing: in Merge, accounts that already exist are updated from the file (else kept as they are).
    protect(password) -> blob (core.secure.protect). Returns a list of what was done, for the summary."""
    from . import storage
    done = []
    idmap = {}                                    # account id in the file -> account id here
    if parts.get("accounts") and payload.get("profiles") is not None:
        if protect is None and parts.get("passwords"):
            from .secure import protect
        mine = [] if replace else list(cfg.get("profiles") or [])
        added = updated = kept = pw = 0
        for p in copy.deepcopy(payload["profiles"]):
            password = p.pop("password", "")
            if not parts.get("favorites"):
                p.pop("favorites", None)
            match = next((q for q in mine if _same_account(p, q)), None)
            if match is not None and not replace_existing:
                idmap[p.get("id")] = match["id"]
                kept += 1
                continue
            new = storage.normalize_profile(p)
            if "favorites" in p:
                new["favorites"] = p["favorites"]
            if match is not None:
                new["id"] = match["id"]
                if not (parts.get("passwords") and password):
                    new["password_blob"] = match.get("password_blob", "")
                if "favorites" not in p and "favorites" in match:
                    new["favorites"] = match["favorites"]
                mine[mine.index(match)] = new
                updated += 1
            else:
                mine.append(new)
                added += 1
            if parts.get("passwords") and password:
                new["password_blob"] = protect(password)
                pw += 1
            idmap[p.get("id")] = new["id"]
        cfg["profiles"] = mine
        ids = {q["id"] for q in mine}
        act = idmap.get(payload.get("active_profile"))
        if replace or not cfg.get("active_profile") or cfg.get("active_profile") not in ids:
            cfg["active_profile"] = act if act in ids else (mine[0]["id"] if mine else "")
        bits = [f"{added} added" if added else "", f"{updated} updated" if updated else "",
                f"{kept} kept as they were" if kept else ""]
        done.append("Accounts: " + (", ".join(b for b in bits if b) or "none"))
        if parts.get("passwords"):
            done.append(f"Saved passwords: {pw}")
    else:
        for p in payload.get("profiles") or []:  # for mapping favorites and data onto accounts already here
            match = next((q for q in cfg.get("profiles") or [] if _same_account(p, q)), None)
            if match:
                idmap[p.get("id")] = match["id"]
    if parts.get("favorites") and payload.get("favorites"):
        fav = payload["favorites"]
        for k in FAVORITE_KEYS:
            if k in fav and (replace or fav.get(k) is not None):
                cfg[k] = copy.deepcopy(fav[k])
        n = 0
        for old_id, rec in (fav.get("by_account") or {}).items():
            match = next((q for q in cfg.get("profiles") or []
                          if _same_account({"id": old_id, "admin_upn": rec.get("admin_upn")}, q)), None)
            if match:
                match["favorites"] = copy.deepcopy(rec.get("favorites"))
                n += 1
        done.append("Favorites" + (f" (for {n} account{'s' if n != 1 else ''})" if n else ""))
    if parts.get("settings") and payload.get("settings"):
        for k, v in payload["settings"].items():
            if k not in NOT_SETTINGS:
                cfg[k] = copy.deepcopy(v)
        done.append("Settings")
    if parts.get("data") and payload.get("data"):
        done.append(_write_data(payload["data"], idmap, replace))
    return done


def _write_data(files, idmap, replace):
    from .paths import data_dir
    from .saved_reports import _write
    root = data_dir()
    reps = cases = 0
    for item in files:
        rel = item.get("path") or ""
        try:
            body = zlib.decompress(base64.b64decode(item["body"]))
            m = re.fullmatch(r"saved_reports/([\w.-]+)/([\w.-]+\.wbr)", rel)
            if m:
                acc = re.sub(r"[^\w.-]", "_", idmap.get(m.group(1), m.group(1)))
                d = os.path.join(root, "saved_reports", acc)
                os.makedirs(d, exist_ok=True)
                target = os.path.join(d, m.group(2))
                if os.path.exists(target) and not replace:
                    from .saved_reports import _read_header
                    mine = (_read_header(target) or {}).get("when", "")
                    if mine >= (item.get("header") or {}).get("when", ""):
                        continue                         # the copy here is as new or newer
                _write(target, item.get("header") or {}, body)
                reps += 1
                continue
            m = re.fullmatch(r"cases-([\w.-]+)\.json", rel)
            if m:
                pid = re.sub(r"[^\w.-]", "_", idmap.get(m.group(1), m.group(1)))
                target = os.path.join(root, f"cases-{pid}.json")
                incoming = json.loads(body.decode("utf-8")).get("cases", {})
                here = {}
                if os.path.exists(target) and not replace:
                    with open(target, encoding="utf-8") as f:
                        here = (json.load(f) or {}).get("cases", {})
                merged = dict(incoming)
                merged.update(here)                      # merge: a case already here wins
                with open(target + ".tmp", "w", encoding="utf-8") as f:
                    json.dump({"cases": merged}, f, indent=1)
                os.replace(target + ".tmp", target)
                cases += 1
        except Exception:
            continue
    return f"Saved reports: {reps} file{'s' if reps != 1 else ''}; Purge Wizard cases: {cases} account{'s' if cases != 1 else ''}"


def default_name():
    return f"Exchange Admin Workbench settings {datetime.now():%Y-%m-%d}{EXT}"
