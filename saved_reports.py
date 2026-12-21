"""Saved results of whole-tenant reports, kept between runs (and app updates), and comparing two runs.

Each report keeps two copies per account: the latest run and the one before it. A new run moves the latest to
"previous" and saves itself as the latest, so Compare always shows what changed since the run before.

Files live in the data folder (%LOCALAPPDATA%\\Exchange Admin Workbench\\saved_reports\\<account id>\\), outside the
install folder, so updates and reinstalls keep them. The rows are compressed and encrypted with Windows DPAPI for the
current Windows user: copied to another PC or user they can't be read (exports are how data leaves the app). Each file
starts with a small plain header (title, date, row count) so lists can show "last run" without decrypting.
"""

import ctypes
import json
import os
import re
import sys
import zlib
from datetime import datetime

MAGIC = b"XDWBR1\n"


# ---------------------------------------------------------------------------
# Encryption (DPAPI, current user)
# ---------------------------------------------------------------------------

class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = _Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
    entropy_raw = b"Exchange Admin Workbench saved report"
    ebuf = ctypes.create_string_buffer(entropy_raw, len(entropy_raw))
    entropy = _Blob(len(entropy_raw), ctypes.cast(ebuf, ctypes.POINTER(ctypes.c_char)))
    if not fn(ctypes.byref(blob_in), None, ctypes.byref(entropy), None, None, 0, ctypes.byref(blob_out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _seal(payload: bytes) -> bytes:
    z = zlib.compress(payload, 6)
    if sys.platform == "win32":
        return b"D" + _dpapi(z, True)
    return b"P" + z                      # not Windows (the sandbox / tests): compressed only


def _open_sealed(data: bytes) -> bytes:
    kind, body = data[:1], data[1:]
    if kind == b"D":
        if sys.platform != "win32":
            raise RuntimeError("This saved report was encrypted on Windows.")
        body = _dpapi(body, False)
    return zlib.decompress(body)


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

def _folder(account_id):
    from .paths import data_dir
    d = os.path.join(data_dir(), "saved_reports", re.sub(r"[^\w.-]", "_", account_id or "none"))
    os.makedirs(d, exist_ok=True)
    return d


def _path(account_id, key, which="current"):
    safe = re.sub(r"[^\w.-]", "_", key)
    return os.path.join(_folder(account_id), f"{safe}.{which}.wbr")


def _write(path, header, payload):
    with open(path + ".tmp", "wb") as f:
        f.write(MAGIC + json.dumps(header, default=str).encode("utf-8") + b"\n" + _seal(payload))
    os.replace(path + ".tmp", path)


def _read_header(path):
    try:
        with open(path, "rb") as f:
            if f.read(len(MAGIC)) != MAGIC:
                return None
            return json.loads(f.readline().decode("utf-8"))
    except Exception:
        return None


def save(account_id, key, title, rows, values=None, extra=None):
    """Save a complete run as the latest; the latest before it becomes the previous one."""
    if not account_id:
        return None
    cur, prev = _path(account_id, key), _path(account_id, key, "previous")
    now = datetime.now()
    clean = [{k: v for k, v in r.items() if not str(k).startswith("_")} for r in rows]
    header = {"title": title, "when": now.isoformat(timespec="seconds"), "rows": len(clean), "key": key}
    body = json.dumps({"rows": clean, "values": values or {}, "extra": extra or {}}, default=str).encode("utf-8")
    if os.path.exists(cur):
        os.replace(cur, prev)
    _write(cur, header, body)
    return now


def load(account_id, key, which="current"):
    """{'title', 'when' (datetime), 'rows', 'values', 'extra'} or None."""
    if not account_id:
        return None
    path = _path(account_id, key, which)
    try:
        with open(path, "rb") as f:
            if f.read(len(MAGIC)) != MAGIC:
                return None
            header = json.loads(f.readline().decode("utf-8"))
            body = json.loads(_open_sealed(f.read()).decode("utf-8"))
    except FileNotFoundError:
        return None
    except Exception:
        return None                      # unreadable (another Windows user, damaged): treat as not saved
    return {"title": header.get("title"), "when": datetime.fromisoformat(header["when"]), "rows": body.get("rows") or [],
            "values": body.get("values") or {}, "extra": body.get("extra") or {}}


def info(account_id, key):
    """(latest datetime or None, previous datetime or None), from the plain headers only."""
    if not account_id:
        return None, None
    out = []
    for which in ("current", "previous"):
        h = _read_header(_path(account_id, key, which))
        out.append(datetime.fromisoformat(h["when"]) if h and h.get("when") else None)
    return tuple(out)


def all_latest(account_id):
    """{key: latest datetime} for every saved report of the account (for "last run" in lists)."""
    out = {}
    if not account_id:
        return out
    try:
        for name in os.listdir(_folder(account_id)):
            if name.endswith(".current.wbr"):
                h = _read_header(os.path.join(_folder(account_id), name))
                if h and h.get("when"):
                    out[h.get("key") or name[:-12]] = datetime.fromisoformat(h["when"])
    except Exception:
        pass
    return out


# ---------------------------------------------------------------------------
# Compare two runs
# ---------------------------------------------------------------------------

# Columns that identify a row, best first. A compare uses the fewest of these (present in both runs) that make every
# row unique, so the same mailbox / rule / setting is matched across runs even if its other columns changed.
KEY_CANDIDATES = ["Guid", "RuleIdentity", "Identity", "Id", "SkuId", "Url", "Mailbox", "User", "Upn", "Email", "Smtp",
                  "Address", "Group", "GroupEmail", "Domain", "Setting", "Sender", "Value", "License", "Role", "SignIn",
                  "Device", "Name", "Title", "Rule", "Permission", "Who", "Folder", "Member", "MemberEmail", "Check",
                  "Owner", "Login", "Site", "Kind", "Type", "ListType", "Room", "Recipient", "Subject", "Received"]

# Columns that change on their own between runs (sign-in and sync times, "days ago"); skipped unless asked for.
VOLATILE = re.compile(r"(last|ago|sync|logon|signin|sign-in|^when$|time|expires|daysleft|days left)", re.I)


def _text(v):
    if v is None:
        return ""
    if v is True:
        return "Yes"
    if v is False:
        return "No"
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".")
    if isinstance(v, (list, tuple)):
        return "; ".join(_text(x) for x in v)
    if isinstance(v, dict):
        return "; ".join(f"{k}: {_text(x)}" for k, x in v.items())
    return str(v)


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").replace("%", "").replace(" GB", "").replace(" MB", "").strip())
    except Exception:
        return None


def pick_key(old, new, preferred=None):
    cols = set()
    for r in old[:1] + new[:1]:
        cols |= set(r)
    order = [c for c in (preferred or []) if c in cols] + [c for c in KEY_CANDIDATES if c in cols and c not in (preferred or [])]
    key = []
    for c in order:
        key.append(c)
        if all(len({tuple(_text(r.get(k)) for k in key) for r in rows}) == len(rows) for rows in (old, new)):
            return key
        if len(key) >= 6:
            break
    return None                          # nothing unique: compare whole rows


def compare(old, new, key=None, include_volatile=False, columns=None):
    """Rows describing what changed from old to new: Change (Added / Removed / Changed), the key columns, and
    What changed ("Size (GB): 12.3 → 14.1 (+1.8)"). Returns (rows, summary dict, key used)."""
    key = key or pick_key(old, new)
    cols = columns or []
    if not cols:
        for r in old + new:
            for k in r:
                if k not in cols and not str(k).startswith("_"):
                    cols.append(k)
    watch = [c for c in cols if (include_volatile or not VOLATILE.search(str(c))) and c not in (key or [])]
    out, added, removed, changed = [], 0, 0, 0
    if key:
        def kv(r):
            return tuple(_text(r.get(k)).lower() for k in key)
        o = {kv(r): r for r in old}
        n = {kv(r): r for r in new}
        for k, r in n.items():
            if k not in o:
                added += 1
                out.append(dict({"Change": "Added"}, **{c: _text(r.get(c)) for c in key},
                                **{"What changed": "New in the latest run"}))
        for k, r in o.items():
            if k not in n:
                removed += 1
                out.append(dict({"Change": "Removed"}, **{c: _text(r.get(c)) for c in key},
                                **{"What changed": "Not in the latest run"}))
        for k, r in n.items():
            p = o.get(k)
            if p is None:
                continue
            diffs = []
            for c in watch:
                a, b = p.get(c), r.get(c)
                if _text(a) == _text(b):
                    continue
                na, nb = _num(a), _num(b)
                if na is not None and nb is not None:
                    d = nb - na
                    diffs.append(f"{c}: {_text(a)} → {_text(b)} ({'+' if d >= 0 else ''}{_text(round(d, 2))})")
                else:
                    diffs.append(f"{c}: {_text(a) or '(blank)'} → {_text(b) or '(blank)'}")
            if diffs:
                changed += 1
                out.append(dict({"Change": "Changed"}, **{c: _text(r.get(c)) for c in key}, **{"What changed": "; ".join(diffs)}))
    else:                                # no unique key: whole rows in one run and not the other
        def whole(r):
            return tuple(_text(r.get(c)) for c in watch)
        so = {whole(r) for r in old}
        sn = {whole(r) for r in new}
        for r in new:
            if whole(r) not in so:
                added += 1
                out.append(dict({"Change": "Added"}, **{c: _text(r.get(c)) for c in watch[:6]}))
        for r in old:
            if whole(r) not in sn:
                removed += 1
                out.append(dict({"Change": "Removed"}, **{c: _text(r.get(c)) for c in watch[:6]}))
    order = {"Added": 0, "Removed": 1, "Changed": 2}
    out.sort(key=lambda r: order.get(r["Change"], 3))
    summary = {"added": added, "removed": removed, "changed": changed, "same": len(new) - added - changed if key else None,
               "old_rows": len(old), "new_rows": len(new)}
    return out, summary, key
